"""Offline intake for requests that can be bound without inventing definitions."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from ..intake.records import IntakeNeedsInformation, IntakeRequest
from .metrics import Criterion, Goal, Metric


@dataclass(frozen=True)
class Intent:
    goal: Goal
    dollars: float | None
    review: bool


def _words(text: str) -> str:
    return " ".join(text.lower().replace("_", " ").replace("-", " ").split())


def _metric(registry: Mapping[str, Metric], words: str, supplied: tuple[Metric, ...]) -> Metric:
    name = _words(words.strip(" ()"))
    # Match the supplied registry, including the host's own terminology.
    aliases = {
        "customer satisfaction": {"satisfaction", "csat"},
        "response latency": {"latency", "latency p95", "p95 latency"},
        "existing behavior": {"behavior", "functionality"},
        "functionality": {"behavior"},
        "per request operating cost": {"operating cost"},
        "p95 latency": {"latency p95"},
    }
    exact, partial = {}, {}
    for alias, metric in registry.items():
        for term in (_words(alias), _words(metric.key)):
            if term == name or term in aliases.get(name, set()):
                exact[metric.root] = metric
            elif term.endswith(" " + name):
                partial[metric.root] = metric
    choices = exact or partial
    if len(choices) > 1:
        # A typed binding can resolve an ambiguous shorthand, but only when
        # it names exactly one of the registered interpretations.
        pinned = {m.root for m in supplied} & choices.keys()
        if len(pinned) == 1:
            return choices[next(iter(pinned))]
        names = sorted({item.key for item in choices.values()})
        if len(names) < len(choices):
            raise IntakeNeedsInformation(f"Which registered revision defines {name}?")
        raise IntakeNeedsInformation(
            f"Which measurement of {name} should be used ({', '.join(names)})?"
        )
    if not choices:
        raise IntakeNeedsInformation(f"Which registered measurement defines {name}?")
    return next(iter(choices.values()))


_ACTION = r"(?:improve|increase|maximize|minimize|decrease|reduce)"
_CLAUSES = re.compile(rf"(?:[.,;] (?:and )?| and )(?={_ACTION} )")
_TARGET = re.compile(
    rf"(?P<action>{_ACTION}) "
    r"(?P<name>.+?)(?: by (?:at least )?(?P<value>\d+(?:\.\d+)?)"
    r"(?P<units> ?%| percent| percentage points?| ms| milliseconds?| s| seconds?)"
    r"(?P<relative> relative(?: to (?:the )?(?:current system|current version|baseline))?)?)?"
)
_UNITS = re.compile(r"\b(ms|milliseconds?|s|seconds?)\b")
# These clauses are parsed separately so unsupported qualifiers cannot be
# silently discarded. The numerical definition of "worthwhile" remains pinned
# to the approved policy, never inferred from the wording.
_REVIEW = re.compile(
    r"(?:\. |, | and )(?:keep improving|continue improving|continue|keep investigating(?: after the target)?)"
    r"(?: while (?:the )?gains (?:are|remain) worthwhile| until (?:returns diminish|(?:sustained )?diminishing returns))"
    r"(?:\. when (?:further )?progress (?:becomes small|slows), "
    r"(?:show|report) what changed, how far we might get and what another round would cost)?"
    r"(?:\. explain what another round could buy)?"
    r"(?:(?:\. |, | and )(?:wait for my decision|ask before continuing|pause for (?:my )?(?:approval|review)))?$"
)


def _unit(token: str) -> str:
    if token in ("ms", "millisecond", "milliseconds"):
        return "ms"
    if token in ("s", "second", "seconds"):
        return "s"
    return token


def _criterion(
    registry: Mapping[str, Metric], phrase: str, supplied: tuple[Metric, ...], *, protect: bool
) -> Criterion:
    item = _TARGET.fullmatch(phrase)
    if item is None:
        raise IntakeNeedsInformation("Which measured outcome, direction and gain should apply?")
    name = item["name"]
    units = _UNITS.findall(name)
    if units:
        name = _UNITS.sub("", name).strip(" ()")
        name = name.removesuffix(" in")
    metric = _metric(registry, name, supplied)
    action = item["action"]
    direction = "maximize" if action in ("maximize", "increase") else "minimize"
    if action != "improve" and direction != metric.direction:
        raise IntakeNeedsInformation(f"Which direction is intended for {metric.key}?")
    kind, target = "absolute", None
    if item["value"]:
        target = float(item["value"])
        token = item["units"].strip()
        if token == "%" or token.startswith("percent"):
            if token in ("%", "percent"):
                if not item["relative"]:
                    raise IntakeNeedsInformation("Is the gain relative or in percentage points?")
                kind = "relative"
            elif item["relative"] or metric.unit not in ("fraction", "probability", "rate"):
                raise IntakeNeedsInformation("Which absolute unit should the gain use?")
            # Apply the percent scale before rounding once to a binary float.
            target = float(f"{item['value']}e-2")
        else:
            units.append(token)
    if any(_unit(token) != _unit(metric.unit.lower()) for token in units):
        raise IntakeNeedsInformation(
            f"Can you specify {metric.key} in its registered unit {metric.unit}?"
        )
    if item["relative"] and kind != "relative":
        raise IntakeNeedsInformation("Which gain should be expressed as a relative percentage?")
    if protect and target is not None:
        raise IntakeNeedsInformation("What non-regression margin is authorized?")
    return Criterion(
        metric, role="constraint" if protect else "objective", kind=kind, target=target
    )


def interpret(
    request: IntakeRequest,
    registry: Mapping[str, Metric],
    *,
    supplied: tuple[Criterion, ...] = (),
) -> Intent:
    """Resolve a complete supported sentence or ask. Never discard trailing qualifiers."""
    text = " ".join(request.goal.lower().split()).removesuffix(".")
    text = text.removeprefix("here is my application. ")
    preface = re.match(
        r"(?:here is my (?:support )?agent, (?:ticket )?history and a )?\$(\d+(?:\.\d{1,2})?) (?:limit|budget)\. ",
        text,
    )
    dollars = None
    if preface:
        dollars = float(preface[1])
        text = text[preface.end() :]
    tail = _REVIEW.search(text)
    review = tail is not None
    if tail:
        text = text[: tail.start()]
    objectives = tuple(c.metric for c in supplied if c.role == "objective")
    constraints = tuple(c.metric for c in supplied if c.role == "constraint")
    criteria, guards = [], []
    text, _, preserve = text.partition(". preserve ")
    for clause in _CLAUSES.split(text):
        objective, *protections = clause.split(" without ")
        criteria.append(_criterion(registry, objective, objectives, protect=False))
        for protection in protections:
            guards.extend(re.split(r" and (?=(?:increasing|decreasing) )", protection))
    for guard in guards:
        # "without increasing latency" protects a lower-is-better outcome.
        if guard.startswith("increasing "):
            phrase = "minimize " + guard.removeprefix("increasing ")
        elif guard.startswith("decreasing "):
            phrase = "maximize " + guard.removeprefix("decreasing ")
        else:
            raise IntakeNeedsInformation("Which measurement must not regress?")
        criteria.append(_criterion(registry, phrase, constraints, protect=True))
    if preserve:
        for term in re.split(r", (?:and )?| and ", preserve):
            metric = _metric(registry, term, constraints)
            if _words(term) == "p95 latency" and (
                metric.aggregation != "p95" or metric.direction != "minimize"
            ):
                raise IntakeNeedsInformation("Which registered measurement defines p95 latency?")
            if _words(term) == "per request operating cost" and (
                metric.aggregation != "mean" or metric.direction != "minimize"
            ):
                raise IntakeNeedsInformation(
                    "Which registered measurement defines mean operating cost per request?"
                )
            scope = (
                "case"
                if _words(term) in {"existing behavior", "behavior", "functionality"}
                else "aggregate"
            )
            criteria.append(Criterion(metric, role="constraint", scope=scope))
    seen: dict[str, Criterion] = {}
    for c in criteria:
        if c.metric.key in seen:
            raise IntakeNeedsInformation(
                f"Which single role and threshold should apply to {c.metric.key}?"
            )
        seen[c.metric.key] = c
    return Intent(Goal(tuple(criteria)), dollars, review)
