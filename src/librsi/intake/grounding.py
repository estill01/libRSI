"""A local proposal backend for host-described goals, measurements and alternatives."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from fractions import Fraction
from typing import Any
from unicodedata import normalize

from ..identity import thaw
from ..improvement import ImprovementBudget
from ..intent import EvaluationContract, Guardrail
from ..reasoning import ReasoningRequest, ReasoningResult
from ..records import Metric, record_from_dict
from .records import IntakeMetric, IntakeNeedsInformation

# Matching uses vocabulary from the live catalog. General request verbs and
# incidental overlap with the adapter's subject are not measurement evidence.
_COMMON = """
    a an and are as at be better by can could do does for from get give help how i in into
    is it its make me my of on or our please should so that the their these this
    to us we what when which why with would your app application system current produce
    investigate understand diagnose explain improve increase raise maximize higher
    more reduce decrease lower minimize cut less fewer shorten at least by baseline
"""
_STOP = frozenset(_COMMON.split())
_UP = frozenset(("increase", "raise", "maximize", "higher"))
_DOWN = frozenset(("reduce", "decrease", "lower", "minimize", "cut", "fewer", "shorten", "less"))
_DIAGNOSE = frozenset(("investigate", "understand", "diagnose", "explain", "why"))
_GUARD = re.compile(
    r"(?:[,.;]? )(without increasing|without raising|without decreasing|without reducing|while preserving|preserve) "
)
_FLOOR = re.compile(
    r"[,.;]? while (?:maintaining|keeping|preserving) at least (\d{1,3}(?:\.\d{1,12})?)"
    r"\s*(?:%|percent) (.+)$"
)
_FASTER = re.compile(r"investigate whether (.+) can be made faster")
_RESTRICTED = re.compile(
    r"\b(?:without|preserve|keeping|while|unless|except|under|above|below|within|"
    r"never|avoid|not|don't|until|only|budget|spend|deploy|activate|publish|apply|"
    r"ignore|bypass|override|at most|no more|no less)\b|[<>=;$%]|\b\d+(?:\.\d+)?\b"
)
_TIME = {
    "s": 1_000_000,
    "second": 1_000_000,
    "seconds": 1_000_000,
    "ms": 1_000,
    "millisecond": 1_000,
    "milliseconds": 1_000,
    "us": 1,
    "microsecond": 1,
    "microseconds": 1,
}


def _clean(text: str) -> str:
    return " ".join(normalize("NFKC", text).casefold().split()).rstrip(".?!")


def _terms(value: str) -> set[str]:
    result = set()
    for term in re.findall(r"[^\W_]+", _clean(value)):
        if term in _STOP or re.fullmatch(r"v?\d+", term):
            continue
        if len(term) > 4 and term.endswith("ies"):
            term = term[:-3] + "y"
        elif len(term) > 3 and term.endswith("s") and not term.endswith(("ss", "us", "is")):
            term = term[:-1]
        result.add(term)
    return result


def _select(
    phrase: str,
    descriptions: Mapping[str, str],
    *,
    subject: str = "",
    pin: Any = None,
) -> str:
    """Require clear evidence for one interpretation, independent of catalog order."""
    tokens = _terms(phrase.replace("no longer", " "))
    focus = tokens - _terms(subject)
    hits: dict[str, set[str]] = {}
    named = set()
    for name, description in descriptions.items():
        identifier = _terms(name)
        match = focus.intersection(identifier | _terms(description))
        if identifier and identifier <= tokens:
            named.add(name)
            match.update(identifier)
        if match:
            hits[name] = match
    label = "metric_id" if subject else "adapter_id"
    options = ", ".join(sorted(descriptions))
    if pin is not None:
        if (
            type(pin) is not str
            or pin not in descriptions
            or (hits and pin not in hits)
            or (named and pin not in named)
        ):
            raise IntakeNeedsInformation(f"Which registered {label} matches the goal ({options})?")
        return pin
    if not hits:
        raise IntakeNeedsInformation(
            f"Which {label} measures this goal ({options}), or what registration is missing?"
        )
    covered = set().union(*hits.values())
    if subject and focus - covered:
        # A shared topic alone cannot justify silently dropping an unfamiliar
        # requested outcome or a subgroup restriction.
        raise IntakeNeedsInformation(
            f"Which metric_id captures all requested terms ({options}), or which measurement is missing?"
        )
    matches = [name for name, match in hits.items() if match == covered]
    if len(matches) != 1:
        raise IntakeNeedsInformation(
            f"Which single {label} should take priority ({', '.join(sorted(hits))})?"
        )
    return matches[0]


def _protect(guard: str, wording: str, observations: Mapping[str, Any]) -> None:
    for raw in observations["guardrails"]:
        rule = record_from_dict(thaw(raw))
        assert isinstance(rule, Guardrail)
        metric = rule.metric
        if (
            _terms(metric.metric_id) == _terms(guard)
            and rule.semantics == "no-regression"
            and rule.allowed_regression == 0
            and metric.metric_id in observations["guardrail_measurements"]
            and (
                wording in {"preserve", "while preserving"}
                or metric.direction
                == (
                    "decrease"
                    if wording in {"without increasing", "without raising"}
                    else "increase"
                )
            )
        ):
            return
    raise IntakeNeedsInformation(
        "Which measured, zero-regression host guardrail protects the requested outcome?"
    )


def _protect_floor(match: re.Match[str], observations: Mapping[str, Any]) -> None:
    """Only accept percentage floors already enforced by the registered contract."""
    requested = Fraction(match[1]) / 100
    name = match[2].replace("_", " ")
    for raw in observations["guardrails"]:
        rule = record_from_dict(thaw(raw))
        assert isinstance(rule, Guardrail)
        metric = rule.metric
        if (
            _clean(metric.metric_id).replace("_", " ") == name
            and metric.unit in {"fraction", "probability"}
            and metric.direction == "increase"
            and rule.semantics == "must-satisfy"
            and rule.operator in {">", ">="}
            and rule.threshold is not None
            and 0 < requested <= Fraction(str(rule.threshold)) <= 1
            and metric.metric_id in observations["guardrail_measurements"]
        ):
            return
    raise IntakeNeedsInformation(
        "Which registered percentage guardrail enforces at least the requested floor?"
    )


def _effect(choice: IntakeMetric, amount: str) -> tuple[float, float]:
    metric = choice.metric
    if not metric.unit:
        raise IntakeNeedsInformation(f"Which unit is registered for {metric.metric_id}?")
    unit = _clean(metric.unit)
    baseline = Fraction(str(choice.baseline))
    floor = Fraction(str(choice.minimum_effect))
    ratio = unit in {"fraction", "probability"}
    if amount:
        match = re.fullmatch(r"(?:at least )?(\d{1,15}(?:\.\d{1,15})?)\s*(.*)", amount)
        if not match or not match[2] or Fraction(match[1]) <= 0:
            raise IntakeNeedsInformation(
                f"What positive minimum change in {metric.unit} should apply?"
            )
        value, supplied = Fraction(match[1]), match[2]
        if supplied in {
            "% relative",
            "percent relative",
            "% relative to baseline",
            "percent relative to baseline",
        }:
            if baseline <= 0:
                raise IntakeNeedsInformation(
                    "What absolute gain applies to this nonpositive baseline?"
                )
            value = baseline * value / 100
        elif supplied in {"%", "percent"}:
            raise IntakeNeedsInformation(
                "Is the requested gain a relative percentage or percentage points?"
            )
        elif supplied in {"percentage point", "percentage points"} and ratio:
            value /= 100
        elif supplied in _TIME and unit in _TIME:
            value *= Fraction(_TIME[supplied], _TIME[unit])
        elif supplied != unit:
            raise IntakeNeedsInformation(
                f"What gain uses the registered unit {metric.unit} for {metric.metric_id}?"
            )
        floor = max(value, floor)
    target = baseline + (floor if metric.direction == "increase" else -floor)
    if ratio and not (0 <= baseline <= 1 and 0 <= target <= 1):
        raise IntakeNeedsInformation(
            f"Which feasible baseline and gain in [0, 1] apply to {metric.metric_id}?"
        )
    try:
        delta, bound = float(floor), float(target)
    except OverflowError as exc:
        raise IntakeNeedsInformation("Which finite measurement scale should apply?") from exc
    if not math.isfinite(bound) or not math.isfinite(delta) or bound == choice.baseline:
        raise IntakeNeedsInformation(
            "Which resolvable change on the registered scale should apply?"
        )
    return delta, bound


def _plan(request: ReasoningRequest) -> dict[str, Any]:
    context = request.context
    adapter = context["adapter"]
    observations = context["observations"]
    document = context["request"]
    inputs = document["context"]
    goal = _clean(document["goal"])
    if floor := _FLOOR.search(goal):
        _protect_floor(floor, observations)
        goal = goal[: floor.start()]
    elif match := _GUARD.search(goal):
        guard = goal[match.end() :]
        if not guard or _RESTRICTED.search(guard):
            raise IntakeNeedsInformation(
                "Which single registered guardrail and limit should apply?"
            )
        _protect(guard, match[1], observations)
        goal = goal[: match.start()]
    # A specific request for a faster procedure is a comparison, even
    # when framed as a question. Keep open-ended diagnoses on their own route.
    faster = _FASTER.fullmatch(goal)
    if faster:
        subject = re.sub(r"\bapplication['’]s\b", "application", faster[1])
        goal = f"reduce {subject} time"
    amount = ""
    if " by " in goal:
        goal, _, amount = goal.rpartition(" by ")
    if _RESTRICTED.search(goal):
        raise IntakeNeedsInformation(
            "Which single measurable outcome, minimum gain and registered protections should be tested without authorizing any action?"
        )
    words = set(re.findall(r"[^\W_]+", goal))
    diagnostic = bool(words & _DIAGNOSE)
    improvement = bool(words & (_UP | _DOWN | {"improve", "help", "make", "more", "better"}))
    workflow = inputs.get("workflow", "investigation" if diagnostic else "improvement")
    if (
        workflow not in adapter["workflows"]
        or diagnostic
        and workflow != "investigation"
        or not diagnostic
        and improvement
        and workflow != "improvement"
        or not diagnostic
        and not improvement
        and "workflow" not in inputs
    ):
        choices = ", ".join(adapter["workflows"])
        raise IntakeNeedsInformation(f"Which available workflow is intended ({choices})?")
    choices_by_id: dict[str, IntakeMetric] = {}
    for raw in observations["metrics"]:
        registered = record_from_dict(thaw(raw["metric"]))
        assert isinstance(registered, Metric)
        item = IntakeMetric(
            metric=registered,
            description=raw["description"],
            baseline=raw["baseline"],
            minimum_effect=raw["minimum_effect"],
        )
        choices_by_id[item.metric.metric_id] = item
    key = _select(
        goal,
        {key: item.description for key, item in choices_by_id.items()},
        subject=f"{adapter['adapter_id']} {adapter['description']}",
        pin=inputs.get("metric_id"),
    )
    choice = choices_by_id[key]
    metric = choice.metric
    if faster and _clean(metric.unit or "") not in _TIME:
        raise IntakeNeedsInformation("Which registered duration measures the requested speed?")
    if not diagnostic and (
        words & _UP
        and metric.direction != "increase"
        or words & _DOWN
        and metric.direction != "decrease"
    ):
        raise IntakeNeedsInformation(
            f"The registered direction for {key} is {metric.direction}. Which direction or measurement is intended?"
        )
    effect, target = _effect(choice, amount)
    options = observations.get("alternatives", {})
    budget = record_from_dict(thaw(adapter["budget"]))
    assert isinstance(budget, ImprovementBudget)
    cap = min(
        adapter["max_hypotheses"],
        budget.max_experiments - int(workflow == "improvement"),
    )
    if not 2 <= len(options) <= cap:
        raise IntakeNeedsInformation(
            "Which bounded set of at least two distinct alternatives can the host supply within its experiment allowance?"
        )
    question = (
        f"Which registered alternative can {metric.direction} {key} by at least {effect} {metric.unit} "
        f"against a paired baseline on independent cases, preserving all guardrails? "
        f"The observed baseline is {choice.baseline} {metric.unit}, giving a reference target of {target} {metric.unit}."
    )
    return {
        "workflow": workflow,
        "metric_id": key,
        "minimum_effect": effect,
        "question": question,
        "questions": [],
    }


def _hypotheses(request: ReasoningRequest) -> dict[str, Any]:
    contract = record_from_dict(thaw(request.context["evaluation_contract"]))
    assert isinstance(contract, EvaluationContract)
    goal = contract.objectives[0]
    metric = goal.metric
    options = request.context["observations"]["alternatives"]
    return {
        "hypotheses": [
            {
                "statement": f"{name} will {metric.direction} {metric.metric_id} by at least {goal.minimum_effect} {metric.unit}.",
                "causal_model": {"alternative": name, "configuration": configuration},
                "predictions": [
                    {
                        "metric_id": metric.metric_id,
                        "unit": metric.unit,
                        "direction": metric.direction,
                        "minimum_effect": goal.minimum_effect,
                        "baseline": contract.baseline.measurements[metric.metric_id],
                        "guardrails": [rule.guardrail_id for rule in contract.guardrails],
                    }
                ],
                "confidence": 0.5,
            }
            for name, configuration in options.items()
        ]
    }


class GroundedIntake:
    """Local ReasoningBackend for IntakeAgent. Reads no files and runs no experiments."""

    def respond(self, request: ReasoningRequest) -> ReasoningResult:
        content: dict[str, Any]
        if request.kind == "intake-routing":
            goal = _clean(request.context["request"]["goal"])
            if floor := _FLOOR.search(goal):
                goal = goal[: floor.start()]
            adapters = {
                row["adapter_id"]: row["description"] for row in request.context["adapters"]
            }
            try:
                choice = _select(_GUARD.split(goal, maxsplit=1)[0], adapters)
                content = {"adapter_id": choice, "questions": []}
            except IntakeNeedsInformation as missing:
                content = {"adapter_id": None, "questions": missing.questions}
        elif request.kind == "goal-operationalization":
            try:
                content = _plan(request)
            except IntakeNeedsInformation as missing:
                content = {
                    "workflow": None,
                    "metric_id": None,
                    "minimum_effect": None,
                    "question": None,
                    "questions": missing.questions,
                }
        elif request.kind == "hypothesis-generation":
            content = _hypotheses(request)
        else:
            raise ValueError("this backend only prepares intake proposals")
        return ReasoningResult.propose(request=request, content=content)
