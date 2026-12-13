"""Session gates compare event-level observations under one versioned policy."""

import gzip
import json
from dataclasses import replace
from pathlib import Path

import pytest

from examples.session_support import SUPPORT, registration
from librsi import application_command_from_action, record_from_dict, serialize_record
from librsi.identity import canonical_json, digest
from librsi.runtime import Action
from librsi.sessions import Case, Cohort, Cohorts, Host, Request, Scope, Sessions
from librsi.sessions.metrics import (
    Criterion,
    Goal,
    Metric,
    assess,
    measure,
    progress,
    select,
    thresholds,
)


def metric(key, direction="maximize", **kwargs):
    return Metric(
        key,
        kwargs.pop("unit", "points"),
        direction,
        "direct event reading",
        "eligible requests",
        "meter-v1",
        "reference-v1",
        **kwargs,
    )


def exact(goal, base, trial, active=None):
    return assess(goal, base, trial, incumbent=active, alpha=goal.alpha, census=True)


def test_ext_009_vector():
    for n in (1, 2, 5, 12):
        objective = Goal(
            tuple(
                Criterion(metric(f"m{i}", "maximize" if i % 2 == 0 else "minimize"))
                for i in range(n)
            )
        )
        baseline = [{m.key: 10 for m in objective.metrics}]
        candidate = [{m.key: 10 + m.sign for m in objective.metrics}]
        report = exact(objective, baseline, candidate)
        assert report["qualified"] and report["target_met"]
        assert len(report["metrics"]) == len(report["scores"]) == n
        assert all(v["increment"] == 1 for v in report["metrics"].values())

    mean = metric("mean", "minimize", unit="ms")
    tail = replace(mean, key="tail", aggregation="p95")
    goal = Goal((Criterion(mean), Criterion(tail, role="constraint")))
    baseline = [{"mean": 100, "tail": 100}] * 100
    improved_mean_only = [{"mean": v, "tail": v} for v in [10] * 94 + [180] * 6]
    report = exact(goal, baseline, improved_mean_only)
    assert report["metrics"]["mean"]["gain"] > 0
    assert report["metrics"]["tail"]["candidate"] == 180
    assert report["status"] == "infeasible"
    assert not report["qualified"] and not report["feasible"]
    with pytest.raises(ValueError, match="duplicate"):
        Goal((Criterion(mean), Criterion(mean, role="constraint")))
    with pytest.raises(ValueError, match="missing measurement"):
        exact(goal, baseline, [{"mean": 10}] * 100)
    with pytest.raises(ValueError, match="incompatible"):
        measure(goal, [{"mean": 1, "tail": 1, "_units": {"mean": "ms", "tail": "s"}}])


def test_case_and_subgroup_protections_cannot_be_averaged_away():
    accuracy = Criterion(metric("quality"))
    budget = Criterion(
        metric("cost", "minimize", unit="USD/request"),
        role="constraint",
        kind="level",
        target=5,
    )
    base = [{"quality": 2, "cost": 4, "_group": group} for group in ("a", "b")]
    trial = [{**row, "quality": 5, "cost": cost} for row, cost in zip(base, (1, 6), strict=True)]
    aggregate = Goal((accuracy, budget))
    assert exact(aggregate, base, trial)["qualified"]
    per_case = Goal((accuracy, replace(budget, scope="case")))
    result = exact(per_case, base, trial)
    assert result["metrics"]["cost"]["failed_cases"] == 1
    assert not result["feasible"]
    group = Goal((accuracy, replace(budget, scope="subgroup", subgroup="b")))
    assert measure(group, trial)["cost"] == 6
    assert not exact(group, base, trial)["qualified"]
    with pytest.raises(ValueError, match="subgroup observations"):
        measure(group, trial[:1])
    with pytest.raises(ValueError, match="subgroup assignment"):
        measure(group, [{"quality": 2, "cost": 4}])
    guard = Criterion(budget.metric, role="constraint", tolerance=2, scope="case")
    assert exact(Goal((accuracy, guard)), base, trial)["qualified"]
    incumbent = [dict(row, cost=3) for row in base]
    assert not exact(Goal((accuracy, guard)), base, trial, incumbent)["feasible"]


def test_ext_010_relative():
    correct = metric("accuracy", aggregation="rate", unit="fraction")
    rule = Criterion(correct, kind="relative", target=0.1)
    relative = Goal((rule,))
    absolute = Goal((replace(rule, kind="absolute"),))
    level = Goal((replace(rule, kind="level", target=0.88),))

    def cases(successes):
        return [{"accuracy": i < successes} for i in range(100)]

    base, trial = cases(80), cases(88)
    assert thresholds(relative, measure(relative, base)) == {"accuracy": 0.88}
    assert thresholds(absolute, measure(absolute, base)) == {"accuracy": 0.90}
    confirmed = exact(relative, base, trial, cases(85))
    assert confirmed["target_met"] and confirmed["gain"] == 0.08 and confirmed["increment"] == 0.03
    assert confirmed["metrics"]["accuracy"]["relative"] == pytest.approx(0.10)
    assert confirmed["metrics"]["accuracy"]["contrast_lower"] == 0
    assert exact(absolute, base, trial)["status"] == "improved"
    assert not exact(absolute, base, trial)["target_met"]
    assert exact(level, base, trial)["target_met"]
    assert not exact(relative, base, trial, cases(89))["qualified"]
    noisy = assess(relative, base, trial, alpha=0.05)
    assert noisy["inconclusive"] and not noisy["target_met"]
    assert noisy["metrics"]["accuracy"]["contrast_lower"] < 0
    assert not assess(absolute, base, trial, alpha=0.05)["target_met"]
    well_powered = assess(relative, base * 100, cases(98) * 100, alpha=0.05)
    assert well_powered["target_met"]
    assert well_powered["metrics"]["accuracy"]["relative_interval"][0] > 0.1
    with pytest.raises(ValueError, match="unstable"):
        thresholds(relative, {"accuracy": 0})
    with pytest.raises(ValueError, match="impossible"):
        thresholds(relative, {"accuracy": 0.95})
    zero = exact(relative, cases(0), trial)
    assert not zero["target_met"] and zero["metrics"]["accuracy"]["unstable_baseline"]
    assert zero["metrics"]["accuracy"]["relative"] is None

    delay = metric("latency", "minimize", aggregation="p95", unit="ms", bounds=(0, 1000))
    faster = Goal((Criterion(delay, kind="relative", target=0.1),))
    assert thresholds(faster, {"latency": 200}) == {"latency": 180}
    assert exact(faster, [{"latency": 200}], [{"latency": 180}])["target_met"]
    assert not exact(faster, [{"latency": 200}], [{"latency": 181}])["target_met"]
    with pytest.raises(ValueError, match="impossible"):
        thresholds(Goal((Criterion(delay, target=201),)), {"latency": 200})


def test_ext_011_tradeoff(tmp_path):
    criteria = tuple(
        Criterion(metric(k, "minimize" if k == "cost" else "maximize", bounds=(0, bound)))
        for k, bound in (
            ("quality", 100),
            ("cost", 1),
            ("speed", 10),
            ("accuracy", 10),
            ("safety", 10),
        )
    ) + (Criterion(metric("ceiling", "minimize"), role="constraint"),)
    goal = Goal(criteria)
    baseline = dict(quality=30, cost=0.8, speed=4, accuracy=3, safety=2, ceiling=5)
    candidates = {
        "a": dict(baseline, quality=90, cost=0.6),
        "b": dict(baseline, quality=60, cost=0.2),
        "dominated": dict(baseline, quality=40, cost=0.8),
        "unsafe": dict(baseline, quality=100, cost=0, ceiling=6),
    }

    def decisions(policy):
        return {name: exact(policy, [baseline], [row]) for name, row in candidates.items()}

    outcome = select(goal, decisions(goal))
    assert outcome == {"frontier": ["a", "b"], "winner": None, "status": "review"}
    reversed_goal = Goal(tuple(reversed(criteria)))
    assert select(reversed_goal, decisions(reversed_goal)) == outcome
    explicit = replace(goal, priorities=("quality", "cost", "speed", "accuracy", "safety"))
    assert select(explicit, decisions(explicit))["winner"] == "a"
    constrained = replace(goal, optimize="cost")
    assert select(constrained, decisions(constrained))["winner"] == "b"
    weights = {m.key: 1 for m in goal.objectives}
    weighted = replace(goal, weights={**weights, "cost": 10})
    assert select(weighted, decisions(weighted))["winner"] == "b"
    assert weighted.utility(candidates["b"]) == decisions(weighted)["b"]["scores"][0]
    with pytest.raises(ValueError, match="explicit weights"):
        goal.utility(baseline)
    weights["quality"] = 100
    assert weighted.weights["quality"] == 1
    weighted = replace(goal, weights=weights)
    assert select(weighted, decisions(weighted))["winner"] == "a"
    assert select(weighted, {"bad": decisions(weighted)["unsafe"]})["winner"] is None
    with pytest.raises(ValueError, match="different decision contracts"):
        select(weighted, decisions(goal))

    # An explicitly tolerated sacrifice can improve utility. The same sacrifice
    # cannot be presumed safe if the protected margin is smaller.
    active = dict(baseline, cost=0.4)
    proposal = candidates["a"]
    assert not exact(goal, [active], [proposal])["qualified"]
    assert exact(weighted, [active], [proposal])["qualified"]
    protected = replace(
        weighted,
        criteria=tuple(
            replace(c, tolerance=0.1) if c.metric.key == "cost" else c for c in criteria
        ),
    )
    assert not exact(protected, [active], [proposal])["qualified"]

    def cohort(stage):
        return Cohort(stage, [Case(f"{stage}-{i}", [stage, i]) for i in range(3)])

    def readings(config, group):
        values = baseline if config["design"] == "original" else candidates[config["design"]]
        return [dict(values) for _ in group.cases]

    host = Host(
        "competing-designs",
        {"design": "original"},
        Scope({"design": ["original", *candidates]}),
        Cohorts(
            cohort("dev"),
            [cohort(f"confirm-{i}") for i in range(4)],
            [cohort(f"verify-{i}") for i in range(4)],
            [cohort("audit")],
        ),
        readings,
        {m.key: m for m in goal.metrics},
        {"dollars": 20},
        {stage: {"dollars": 1} for stage in ("search", "confirmation", "verification", "audit")},
        candidates=tuple({"design": name} for name in candidates),
        census=True,
    )
    cheap = replace(goal, weights={m.key: (10 if m.key == "cost" else 1) for m in goal.objectives})
    for name, policy, expected in (
        ("quality", weighted, "a"),
        ("cost", cheap, "b"),
        ("open", goal, None),
    ):
        with Sessions(tmp_path / name, host) as client:
            result = client.start("design", Request(policy))
        assert {row["design"] for row in result["frontier"]} == {"a", "b"}
        assert result["active"] == host.initial
        assert not result["rounds"][-1]["search"]["feasible"]
        if expected:
            assert result["recommended"] == {"design": expected} and result["target_met"]
        else:
            assert result["status"] == "paused" and result["reason"] == "tradeoff_review"
            assert result["publication"] is None


def test_ext_012_gates(tmp_path):
    speed = Criterion(
        metric("latency", "minimize", unit="ms", aggregation="p95"), role="constraint"
    )
    goal = Goal((Criterion(metric("score")), speed))
    base = [{"score": 1, "latency": 30}] * 20
    trial = [{"score": 2, "latency": 20}] * 20
    result = exact(goal, base, trial)
    assert result["qualified"] and result["contract"] == goal.root
    assert thresholds(goal, measure(goal, base)) == {"score": 1, "latency": 30}
    persisted = canonical_json(goal.to_dict())
    restored = Goal.from_dict(json.loads(persisted))
    assert restored == goal and restored.root == digest(json.loads(persisted))
    assert exact(restored, base, trial) == result
    later = [{"score": 3, "latency": 35}] * 20
    assert not exact(goal, base, later)["feasible"]
    assert goal.root != replace(goal, criteria=(goal.criteria[0], replace(speed, tolerance=1))).root

    # Existing scalar/vector actions retain their separate native wire format.
    fixture = Path(__file__).parent / "fixtures" / "application_actions.json.gz"
    raw = json.loads(gzip.decompress(fixture.read_bytes()))["cf8dbc3"]
    action = record_from_dict(raw)
    assert isinstance(action, Action)
    policy = application_command_from_action(action).risk_policy
    assert policy.root == "bf9f0bf3cdee3545f59e3057e61fb3ea2d241c74954f1d13a4cca98cafaae9db"
    assert policy.paired is None and policy.minimum_valid_trials == 2
    assert serialize_record(action) == canonical_json(raw)

    host = registration(allow_adoption=True, monitor_drift=True)
    with Sessions(tmp_path, host) as client:
        study = client.start("gates", Request(SUPPORT))
    winner = next(row for row in study["rounds"] if row["config"] == study["recommended"])
    for evidence in (
        winner["search"],
        winner["confirmation"],
        winner["verification"],
        study["audit"],
    ):
        assert evidence["contract"] == study["goal_root"] and evidence["target_met"]
        assert evidence["metrics"]["latency"]["gain"] == 35
        assert evidence["metrics"]["satisfaction"]["candidate"] == 0.8
    with Sessions(tmp_path, host) as client:
        monitored = client.monitor("gates")
    report = monitored["monitoring"][-1]["report"]
    assert report["contract"] == study["goal_root"]
    assert report["gain"] > 0 and report["metrics"]["latency"]["hard_failed"]
    assert not report["target_met"] and not report["qualified"]
    assert monitored["active"] == study["baseline"]


def test_refuse_incompatible_vector_definitions():
    quality = metric("quality")
    rule = Criterion(quality)
    for options in (
        {"role": "exchange"},
        {"kind": "relative"},
        {"target": -1},
        {"scope": "case"},
        {"scope": "subgroup"},
        {"subgroup": "a"},
        {"tolerance": -0.1},
    ):
        with pytest.raises(ValueError):
            replace(rule, **options)
    with pytest.raises(TypeError):
        Criterion("quality")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Goal((quality,))
    with pytest.raises(TypeError):
        Goal.from_dict({"criteria": [rule.to_dict()], "weights": [1]})
    for settings in (
        {"optimize": "missing"},
        {"weights": {"quality": 1}},
        {"weights": {"quality": 1}, "priorities": ("quality",)},
        {"priorities": ("other",)},
        {"alpha": 0},
    ):
        with pytest.raises(ValueError):
            Goal.from_dict({"criteria": [rule.to_dict()], **settings})
    with pytest.raises(ValueError, match="missing baseline"):
        thresholds(Goal((rule,)), {})
    with pytest.raises(ValueError, match="outside metric bounds"):
        thresholds(Goal((Criterion(replace(quality, bounds=(0, 5))),)), {"quality": 6})


def test_weighted_utility_ties_cannot_authorize_changes():
    goal = Goal(
        (
            Criterion(metric("quality", bounds=(0, 10))),
            Criterion(metric("cost", "minimize", bounds=(0, 100))),
        ),
        weights={"quality": 3, "cost": 1},
    )
    reference = [{"quality": 0, "cost": 0}]
    for i in (1, 2, 3):
        change = [{"quality": i, "cost": 30 * i}]
        tied = exact(goal, reference, change)
        assert goal.utility(reference[0]) == goal.utility(change[0]) == 0.25
        assert progress(goal, tied) == 0 and not tied["qualified"]
        assert not exact(goal, change, reference)["qualified"]
    # Subtracting floats before weighting used to break these exact ties.
    equal = Goal(
        (
            Criterion(metric("quality", bounds=(0, 1))),
            Criterion(metric("cost", "minimize", bounds=(0, 1))),
        ),
        weights={"quality": 1, "cost": 1},
    )
    alternatives = {
        str(i): exact(
            equal, [{"quality": 0, "cost": 1}], [{"quality": i / 10, "cost": (7 + i) / 10}]
        )
        for i in range(4)
    }
    assert all(r["scores"] == [0.15] for r in alternatives.values())
    assert select(equal, alternatives) == {
        "frontier": ["0", "1", "2", "3"],
        "winner": None,
        "status": "review",
    }


def test_rate_utility_preserves_exact_counts_when_fractions_repeat():
    goal = Goal(
        tuple(Criterion(metric(key, aggregation="rate", unit="fraction")) for key in ("a", "b")),
        weights={"a": 1, "b": 1},
    )
    split = [{"a": i == 0, "b": i > 0} for i in range(3)]
    concentrated = [{"a": 1, "b": 0}] * 3
    first = exact(goal, split, concentrated)
    second = exact(goal, concentrated, split)
    assert first["scores"] == second["scores"] == [0.5]
    assert progress(goal, first) == progress(goal, second) == 0
    assert not first["qualified"] and not second["qualified"]
    assert select(goal, {"a": first, "b": second})["status"] == "review"
    assert goal.utility(split[0]) == 0.5
    sampled = assess(goal, split * 30, concentrated * 30, alpha=0.05)
    lower = sum(item["lower"] for item in sampled["metrics"].values()) / 2
    assert lower < 0 and progress(goal, sampled, "lower") == pytest.approx(lower)
    assert not sampled["qualified"]
    for field, value in (("denominator", 0), ("numerator", 0)):
        invalid = exact(goal, split, concentrated)
        invalid["metrics"]["a"][field] = value
        with pytest.raises(ValueError, match="denominator"):
            select(goal, {"a": invalid})


def test_rounded_mean_tradeoff_stays_open_after_serialization():
    goal = Goal(
        tuple(Criterion(metric(key, bounds=(0, 1))) for key in ("a", "b")),
        weights={"a": 1, "b": 1},
    )
    baseline = [{"a": 0, "b": 0}] * 3
    split = [{"a": int(i == 0), "b": int(i > 0)} for i in range(3)]
    concentrated = [{"a": 1, "b": 0}] * 3
    choices = {
        "split": exact(goal, baseline, split),
        "concentrated": exact(goal, baseline, concentrated),
    }
    # Means of 1/3 and 2/3 rounded individually can sum to just below 1.
    assert select(goal, json.loads(canonical_json(choices)))["status"] == "review"
    weighted = replace(goal, weights={"a": 3, "b": 1})
    tied = exact(weighted, [{**row, "b": 0} for row in split], [{"a": 0, "b": 1}] * 3)
    assert not tied["qualified"] and progress(weighted, tied) == 0
    choices["improved"] = exact(goal, baseline, [{"a": 1, "b": 0.000001}] * 3)
    assert select(goal, choices)["winner"] == "improved"


@pytest.mark.parametrize(
    ("direction", "before", "after", "count", "increase"),
    [
        ("maximize", 10, 11, 11, 0.1),
        ("maximize", 4, 5, 11, 0.25),
        ("minimize", 10, 9, 11, 0.1),
    ],
)
def test_census_targets_compare_exact_counts_at_repeating_boundaries(
    direction, before, after, count, increase
):
    bound = metric("events", direction, unit="fraction", aggregation="rate")
    goal = Goal((Criterion(bound, kind="relative", target=increase),))

    def events(n):
        return [{"events": i < n} for i in range(count)]

    result = exact(goal, events(before), events(after))
    details = result["metrics"]["events"]
    assert result["target_met"] and details["contrast"] == 0
    assert details["candidate"] == details["threshold"] == after / count
    assert details["relative"] == increase
    assert details["relative_interval"] == [increase, increase]
    assert not exact(goal, events(before), events(after - bound.sign))["target_met"]
    assert not assess(goal, events(before), events(after), alpha=0.05)["target_met"]


def test_progress_uses_the_policy_axis_and_simultaneous_limits():
    goal = Goal(
        (
            Criterion(metric("quality", bounds=(0, 10))),
            Criterion(metric("cost", "minimize", bounds=(0, 100))),
        ),
        weights={"quality": 3, "cost": 1},
    )
    original = [{"quality": 1, "cost": 50}]
    current = [{"quality": 3, "cost": 60}]
    proposed = [{"quality": 4, "cost": 70}]
    report = exact(goal, original, proposed, current)
    assert report["gain"] == 3 and report["increment"] == 1
    assert report["scores"] == [0.375] and report["qualified"]
    assert progress(goal, report) == 0.175
    assert progress(goal, report, "increment") == 0.05
    assert progress(goal, report, "increment_lower") == 0.05
    sampled = assess(goal, original * 400, proposed * 400, incumbent=current * 400, alpha=0.05)
    for field in ("lower", "upper", "increment_lower", "increment_upper"):
        details = sampled["metrics"]
        expected = (3 * details["quality"][field] / 10 + details["cost"][field] / 100) / 4
        assert progress(goal, sampled, field) == pytest.approx(expected)
    unknown = assess(goal, original, proposed, alpha=0.05)
    assert progress(goal, unknown, "lower") is None
    assert progress(goal, unknown, "upper") is None
    focused = replace(goal, weights={}, optimize="cost")
    assert progress(focused, exact(focused, original, proposed)) == -20
    assert progress(focused, assess(focused, original, proposed, alpha=0.05), "lower") is None
    with pytest.raises(ValueError, match="decision contracts"):
        progress(focused, report)
    with pytest.raises(ValueError, match="signed gain"):
        progress(goal, report, "candidate")


def test_selection_refuses_partial_or_inconsistent_hard_protections():
    goal = Goal(
        (
            Criterion(metric("value", bounds=(0, 1))),
            Criterion(
                metric("latency", "minimize", aggregation="p95", unit="ms"), role="constraint"
            ),
        )
    )
    base = [{"value": 0, "latency": 10}]
    report = exact(goal, base, [{"value": 1, "latency": 9}])
    assert select(goal, {"x": report})["winner"] == "x"
    missing = {"value": report["metrics"]["value"]}
    with pytest.raises(ValueError, match="complete assessment"):
        select(goal, {"x": {**report, "metrics": missing}})
    for change in (
        {"metric": "stale"},
        {"unit": "seconds"},
        {"role": "objective"},
        {"tolerance": 20},
        {"hard_failed": True},
        {"feasible": 1},
    ):
        stale = {**missing, "latency": {**report["metrics"]["latency"], **change}}
        with pytest.raises(ValueError, match="inconsistent"):
            select(goal, {"x": {**report, "metrics": stale}})
    failed = exact(goal, base, [{"value": 1, "latency": 11}])
    with pytest.raises(ValueError, match="protections"):
        select(goal, {"x": {**failed, "feasible": True}})
    for protection in ({"target_met": False}, {"increment_lower": -1}):
        stale = {**missing, "latency": {**report["metrics"]["latency"], **protection}}
        with pytest.raises(ValueError, match="unsupported protection"):
            select(goal, {"x": {**report, "metrics": stale}})
    report["metrics"]["value"]["candidate"] = 2
    with pytest.raises(ValueError, match="outside declared bounds"):
        select(goal, {"x": report})
