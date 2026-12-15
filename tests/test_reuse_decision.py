"""A matched recommendation remains revocable by cost, protected losses or scope change."""

from dataclasses import replace

import pytest

from librsi.autonomous import RSI, Budget, Target
from librsi.reuse import ReuseOutcome, assess_reuse

ASSIGNMENTS = {"north": ("a", "b"), "south": ("c", "d"), "west": ("e", "f")}
SCOPE = "routing/v2"


def pilot():
    return [
        ReuseOutcome(SCOPE, stream, arm, dict.fromkeys(jobs, gain), count, setup=setup)
        for stream, jobs in ASSIGNMENTS.items()
        for arm, gain, count, setup in (
            ("recursive", 10, 8, 4),
            ("original", 6, 4, 0),
            ("reinvest", 8, 8, 0),
        )
    ]


def decide(rows, **kw):
    return assess_reuse(rows, scope=SCOPE, assignments=ASSIGNMENTS, price=0.25, **kw)


def test_positive_pilot_plans_only_at_observed_horizon_without_running_host(tmp_path):
    decision = decide(pilot(), settings=2)
    assert decision.supports(SCOPE, jobs=2)
    assert not decision.supports(SCOPE, jobs=3)
    assert not decision.supports("other", jobs=2)
    assert decision.streams == 3 and decision.violations == 0
    assert decision.effects["original"]["mean"] == 3.5
    assert decision.effects["reinvest"]["lower"] == 2.0
    assert decision.effects["unchanged"]["mean"] == 9
    assert decision.effects["unchanged"]["alpha"] == pytest.approx(0.05 / 6)
    assert decision == decide(list(reversed(pilot())), settings=2)
    assert decision.evidence_root != decide(pilot()).evidence_root
    profile = RSI.open(tmp_path / "pilot")

    def plan(jobs):
        return profile.plan(
            target=Target("routing", {"lane": 0}, {"lane": [0, 1, 2, 3]}),
            evaluator=lambda *_: pytest.fail("not authorized to measure"),
            objective="minimize loss",
            development_cases=(1, 2, 3, 4),
            qualification_cases=(5, 6),
            budget=Budget(evaluations=200),
            recursive=decision.supports(SCOPE, jobs=jobs),
        )

    assert plan(2)["recursive_evaluations"] > 0
    assert plan(3)["recursive_evaluations"] == 0
    assert not (tmp_path / "pilot").exists()


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"violations": ("b",)}, "protected-loss"),
        ({"stress_cost": 20.0}, "cost-risk/reinvest"),
        ({"other_cost": 10.0}, "insufficient-net-gain/reinvest"),
        ({"changes": {"a": 10.0, "b": -1.0}}, "insufficient-net-gain/reinvest"),
    ],
)
def test_critical_failures_overhead_and_uncertainty_override_positive_means(change, reason):
    rows = pilot()
    rows[0] = replace(rows[0], **change)
    decision = decide(rows)
    assert decision.effects["reinvest"]["mean"] > 0
    assert reason in decision.reasons and not decision.supports(SCOPE, jobs=2)


def test_declined_jobs_missing_controls_and_mismatched_invoices_cannot_be_hidden():
    rows = pilot()
    for bad in (rows[:-1], rows + rows[:1]):
        with pytest.raises(ValueError):
            decide(bad)
    invalid: list[tuple[int, dict]] = [
        (0, dict(scope="old")),
        (1, dict(evaluations=3)),
        (2, dict(evaluations=7)),
        (0, dict(changes={"a": 10})),
        (0, dict(evaluations=True)),
        (1, dict(changes={"a": float("nan"), "b": 6})),
        (0, dict(violations=("c",))),
    ]
    for k, change in invalid:
        with pytest.raises(ValueError):
            decide(rows[:k] + [replace(rows[k], **change)] + rows[k + 1 :])
    with pytest.raises(ValueError, match="incomplete"):
        decide(rows, controls=("memory",))
    with pytest.raises(ValueError, match="repeated job"):
        assess_reuse(rows, scope=SCOPE, assignments={**ASSIGNMENTS, "west": ("a", "j")}, price=0.0)
