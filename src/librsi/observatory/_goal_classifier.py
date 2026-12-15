"""Deterministic local example. Count rule probes rather than simulating a bill."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..facade.learning_records import LearningCase
from ..intake import IntakeContext, IntakeMetric
from ..intent import Guardrail
from ..records import Constraint, Metric, TargetRef, TargetSnapshot
from ._goal_target import GoalTarget

_RULES = {
    "invoice": "accounts",
    "receipt": "accounts",
    "restock": "warehouse",
    "repair": "workshop",
    "retailer": "sales",
    "delay": "dispatch",
    "return": "warehouse",
    "tracking": "dispatch",
}


def _observe() -> IntakeContext:
    snapshot = TargetSnapshot(
        target=TargetRef(target_id="inbox", kind="procedure"), state={"rules": "scan"}, revision="1"
    )
    constraint = Constraint(
        statement="Classify at least 98% of the evaluation cases correctly.", target=snapshot.target
    )
    guard = Guardrail.create(
        guardrail_id="accuracy-floor",
        constraint=constraint,
        metric=Metric(
            metric_id="accuracy", role="guardrail", direction="increase", unit="fraction"
        ),
        semantics="must-satisfy",
        operator=">=",
        threshold=0.98,
    )
    return IntakeContext(
        snapshot=snapshot,
        metrics=(
            IntakeMetric(
                Metric(metric_id="cost", direction="decrease", unit="probes"),
                len(_RULES),
                1,
                "Rule lookups per request",
            ),
        ),
        alternatives={
            "Index rules by tag": {"rules": "index"},
            "Always route to accounts": {"rules": "constant"},
        },
        constraints=(constraint,),
        guardrails=(guard,),
        guardrail_measurements={"accuracy": 1.0},
    )


def _score(config: Mapping[str, Any], case: LearningCase) -> Mapping[str, float]:
    tag = case.payload["tag"]
    probes = 0
    answer = "unassigned"
    match config["rules"]:
        case "scan":
            for rule, owner in _RULES.items():
                probes += 1
                if tag == rule:
                    answer = owner
        case "index":
            probes += 1
            answer = _RULES.get(tag, "unassigned")
        case "constant":
            answer = "accounts"
        case _:
            raise ValueError("Unknown rule set")
    return {"accuracy": float(answer == case.payload["owner"]), "cost": probes}


def _cases(*rows: tuple[str, str]) -> tuple[LearningCase, ...]:
    # Independent answers come from the fixture, never the implementation.
    return tuple(LearningCase(tag, {"tag": tag, "owner": answer}) for tag, answer in rows)


def classifier() -> GoalTarget:
    return GoalTarget(
        id="classifier",
        title="Message classification",
        summary="Reduce the cost of a classification workflow on a synthetic inbox.",
        example="Reduce the cost of my classification workflow while maintaining at least 98% accuracy.",
        observe=_observe,
        measure=_score,
        scorer_id="tag-probes-v1",
        development=_cases(
            ("invoice", "accounts"),
            ("repair", "workshop"),
            ("delay", "dispatch"),
            ("return", "warehouse"),
        ),
        qualification=_cases(
            ("restock", "warehouse"), ("tracking", "dispatch"), ("retailer", "sales")
        ),
        max_units=18,
        allow_reflection=True,
    )
