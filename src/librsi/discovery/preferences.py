"""Ask only decision-changing preference questions about feasible alternatives.

The learning space is deliberately finite. A host supplies possible priorities,
or accepts one hypothesis per leading objective. Revising the goal invalidates
every old evaluation for future decisions.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import combinations
from typing import Any

from ..identity import FrozenMap, digest
from ..sessions.host import total
from ..sessions.metrics import Goal, _scores, _utility, select
from .records import label, number

type Reports = Mapping[str, Mapping[str, Any]]


@dataclass(frozen=True)
class Preference:
    question: str
    response: str
    cost: float

    def __post_init__(self) -> None:
        label(self.question)
        if self.response not in {"left", "right", "tie", "uncertain", "decline"}:
            raise ValueError("unknown preference response")
        number(self.cost, positive=True)


@dataclass(frozen=True)
class Review:
    scope: str
    previous: Goal
    revision: Goal | None
    status: str
    responses: tuple[Preference, ...]
    comparison: FrozenMap | None
    candidate_root: str
    possibilities: int

    @property
    def cost(self) -> float:
        return total(*({"dollars": v.cost} for v in self.responses)).get("dollars", 0)

    @property
    def root(self) -> str:
        return digest(
            [
                self.scope,
                self.previous.root,
                self.revision.root if self.revision else None,
                self.status,
                [vars(v) for v in self.responses],
                self.comparison,
                self.candidate_root,
                self.possibilities,
            ]
        )

    def approve(self, *, scope: str, expected: str, accept: bool) -> Goal:
        """Return a prospective contract only. This confers no authority to spend."""
        if scope != self.scope or expected != self.root or type(accept) is not bool:
            raise ValueError("preference review is out of scope or stale")
        if not accept:
            return self.previous
        if (
            self.revision is None
            or self.revision.criteria != self.previous.criteria
            or self.revision.alpha != self.previous.alpha
        ):
            raise PermissionError(
                "no unambiguous preference revision preserving every hard constraint"
            )
        return self.revision


def review(
    goal: Goal,
    reports: Reports,
    *,
    scope: str,
    responses: Sequence[Preference] = (),
    price: float = 0,
    hypotheses: Sequence[Goal] = (),
) -> Review:
    """Choose a pair that most evenly separates remaining decision rules.

    A response is identified by the comparison and the answer. Retransmission
    preserves its original charge. Different answers remain visible as evidence
    of disagreement.
    """
    label(scope)
    number(price, positive=True)
    if any(
        r.get("source", "development") != "development" or r.get("look") is not None
        for r in reports.values()
    ):
        raise PermissionError("do not elicit preferences on private gate results")
    frontier = select(goal, reports)["frontier"]
    metrics = tuple(m.key for m in goal.objectives)
    prior = list(hypotheses) or [
        replace(
            goal, weights={}, optimize=None, priorities=(key, *(k for k in metrics if k != key))
        )
        for key in metrics
    ]
    if any(rule.criteria != goal.criteria or rule.alpha != goal.alpha for rule in prior):
        raise PermissionError("preference rules cannot change constraints, goals or confidence")
    if len({rule.root for rule in prior}) != len(prior):
        raise ValueError("repeated preference hypothesis")
    candidates = digest([goal.root, scope, reports, [r.root for r in prior]])

    # Each proposal orders only metrics. Use the original feasible frontier,
    # without relabeling old observations as evidence for the revised goal.
    def preference(rule: Goal, left: str, right: str) -> str:
        lhs, rhs = reports[left]["metrics"], reports[right]["metrics"]
        if rule.weights:
            # Match select's exact rate counts and rounding bounds for means.
            x, dx = _utility(rule, lhs, "candidate")
            y, dy = _utility(rule, rhs, "candidate")
            if x - dx > y + dy:
                return "left"
            return "right" if y - dy > x + dx else "tie"
        if not (rule.priorities or rule.optimize):
            return "tie"
        a, b = _scores(rule, lhs), _scores(rule, rhs)
        return "left" if a > b else "right" if b > a else "tie"

    comparisons = {}
    for left, right in combinations(frontier, 2):
        key = digest([candidates, left, right, price])
        comparisons[key] = (
            left,
            right,
            {rule.root: preference(rule, left, right) for rule in prior},
        )
    remaining = {r.root for r in prior}
    asked = set()
    answers: dict[tuple[str, str], Preference] = {}
    declined = False
    for item in responses:
        if item.question not in comparisons or item.cost > price:
            raise ValueError("response does not match the authorized comparison")
        identity = (item.question, item.response)
        if identity in answers:
            if answers[identity].cost != item.cost:
                raise ValueError("conflicting charge for the same preference response")
            continue
        answers[identity] = item
        asked.add(item.question)
        if item.response == "decline":
            declined = True
        elif item.response != "uncertain":
            votes = comparisons[item.question][2]
            remaining = {k for k in remaining if votes[k] == item.response}
    selected = None
    proposal = None
    status = "ambiguous"
    if declined:
        status = "declined"
    elif not remaining:
        status = "inconsistent"
    elif len(frontier) < 2:
        status = "no_tradeoff"
    elif len(remaining) == 1 and any(item.response != "uncertain" for item in answers.values()):
        proposal = next(rule for rule in prior if rule.root in remaining)
        status = "review"
    else:
        choices = []
        for key, (_, _, votes) in comparisons.items():
            if key in asked:
                continue
            counts = Counter(votes[k] for k in remaining)
            if len(counts) > 1:
                choices.append((max(counts.values()), key))
        if choices:
            _, key = min(choices)
            left, right, _ = comparisons[key]
            selected = FrozenMap(dict(id=key, left=left, right=right, price=price, scope=scope))
            status = "question"
    return Review(
        scope, goal, proposal, status, tuple(answers.values()), selected, candidates, len(remaining)
    )
