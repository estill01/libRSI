"""Known-answer binding fixtures and predeclared lifetime error checks."""

import json
import math
from dataclasses import replace
from random import Random

import pytest

from examples.session_support import ACCURACY as ROUTING_REQUEST
from examples.session_support import registration
from librsi.identity import canonical_json
from librsi.sessions import Request, Sessions
from librsi.sessions.metrics import Criterion, Goal, Metric, assess, look_alpha, measure

ACCURACY = Metric(
    "accuracy",
    "fraction",
    "maximize",
    "correct assignments / eligible tickets",
    "eligible tickets",
    "router-check-v1",
    "ticket-labels-v1",
    "rate",
    "zero",
)
LATENCY = Metric(
    "latency",
    "ms",
    "minimize",
    "receipt to last response byte",
    "fixed-load-v2",
    "clock-v1",
    "monotonic-clock-v1",
    "p95",
)


def test_ext_001_metric_binding():
    answers = ["A", "A", "B", "A", "A", "B", "A", "A", "B", "B"]
    predictions = ["A", "A", "B", "B", "A", "B", None, "A", "B", "B"]
    observations = [
        {"accuracy": None if predicted is None else predicted == answer}
        for answer, predicted in zip(answers, predictions, strict=True)
    ]
    assert ACCURACY.measure(observations) == {
        "value": 0.8,
        "numerator": 8,
        "denominator": 10,
        "count": 10,
        "unit": "fraction",
        "metric": ACCURACY.root,
    }
    original = Goal((Criterion(ACCURACY), Criterion(LATENCY, role="constraint")))
    units = {"accuracy": "fraction", "latency": "ms"}
    bindings = {m.key: m.root for m in original.metrics}
    cases = [
        {**x, "latency": i, "_units": units, "_bindings": bindings}
        for i, x in enumerate(observations)
    ]
    assert measure(original, cases) == {"accuracy": 0.8, "latency": 9}
    encoded = canonical_json(original.to_dict())
    copy = Goal.from_dict(json.loads(encoded))
    assert copy.root == original.root and copy == original
    assert copy.criteria[0].root == original.criteria[0].root
    for metric, change in (
        (LATENCY, {"unit": "s"}),
        (LATENCY, {"aggregation": "mean"}),
        (LATENCY, {"formula": "time to first byte"}),
        (ACCURACY, {"population": "all users"}),
        (ACCURACY, {"missing": "reject"}),
        (ACCURACY, {"reference": "ticket-labels-v2"}),
        (ACCURACY, {"evaluator": "router-check-v2"}),
        (ACCURACY, {"version": "2"}),
    ):
        changed = Metric.from_dict({**metric.to_dict(), **change})
        revision = Goal(
            tuple(
                replace(c, metric=changed) if c.metric == metric else c for c in original.criteria
            )
        )
        assert revision.root != original.root and changed.root != metric.root
        with pytest.raises(ValueError, match="incompatible"):
            measure(revision, cases)
        with pytest.raises(ValueError, match="contract changed"):
            measure(revision, [{**cases[0], "_contract": original.root}])
    with pytest.raises(ValueError):
        replace(ACCURACY, evaluator="")
    with pytest.raises(ValueError, match="version"):
        Goal.from_dict({**original.to_dict(), "schema": 2})


def test_declared_scale_and_missing_rules_are_executable():
    for values in (
        {"key": "_id"},
        {"direction": "neutral"},
        {"aggregation": "p50"},
        {"bounds": (0, 100)},
        {"bounds": (1, 1)},
        {"missing": "drop"},
    ):
        with pytest.raises(ValueError):
            replace(ACCURACY, **values)
    with pytest.raises(ValueError, match="binary"):
        ACCURACY.measure([{"accuracy": 0.7}])
    with pytest.raises(ValueError, match="bounds"):
        replace(LATENCY, bounds=(0, 100)).measure([{"latency": -1}])
    with pytest.raises(ValueError, match="observations"):
        ACCURACY.measure([])
    for value in (None, float("nan"), True, "1"):
        with pytest.raises(ValueError, match="finite"):
            LATENCY.measure([{"latency": value}])
    with pytest.raises(ValueError, match="missing"):
        ACCURACY.measure([{}])


def test_reject_unpaired_or_partial_evidence_and_invalid_allocations():
    goal = Goal((Criterion(ACCURACY),))
    row = {"accuracy": 1, "_id": 1, "_cluster": "x"}
    for wrong in (
        [],
        [row, row],
        [row, {**row, "_id": 2, "_cluster": None}],
        [{**row, "_cluster": "y"}],
        [{**row, "_id": 2}],
        [row, {**row, "_id": 2}],
    ):
        with pytest.raises(ValueError):
            assess(goal, [row], wrong, alpha=0.05)
    for alpha in (0.0, 0.06, 5e-324):
        with pytest.raises(ValueError):
            assess(goal, [row], [row], alpha=alpha)
    for alpha, index in ((0.0, 1), (0.05, 0), (0.05, True)):
        with pytest.raises(ValueError):
            look_alpha(alpha, index)


@pytest.mark.parametrize("tag", ["_id", "_cluster", "_group"])
def test_paired_measurements_require_matching_canonical_identities(tag):
    goal = Goal((Criterion(ACCURACY),))
    baseline = [{"accuracy": 0, tag: {"key": [1]}}]
    compatible = [{"accuracy": 1, tag: {"key": (1,)}}]
    assert assess(goal, baseline, compatible, alpha=0.05, census=True)["qualified"]
    for key in (True, 1.0):
        # Python considers True, 1 and 1.0 equal. These are different
        # canonical identities for evidence reservation and cluster counts.
        mismatched = [{"accuracy": 1, tag: {"key": [key]}}]
        with pytest.raises(ValueError, match="paired cohorts"):
            assess(goal, baseline, mismatched, alpha=0.05, census=True)
        with pytest.raises(ValueError, match="paired cohorts"):
            assess(goal, baseline, compatible, incumbent=mismatched, alpha=0.05, census=True)


def test_cluster_counts_and_unknown_bounds_widen_the_interval():
    goal = Goal((Criterion(ACCURACY),))
    base = [{"accuracy": 0}] * 120
    trial = [{"accuracy": 1}] * 120
    assert assess(goal, base, trial, alpha=0.05)["qualified"]
    for counts in ((120,), (119, 1), (60, 60)):
        tags = [k for k, n in enumerate(counts) for _ in range(n)]
        arms = [
            [
                {**observation, "_cluster": group}
                for observation, group in zip(rows, tags, strict=True)
            ]
            for rows in (base, trial)
        ]
        report = assess(goal, *arms, alpha=0.05)
        summary = report["metrics"]["accuracy"]
        assert report["inconclusive"] and summary["n"] == len(counts)
        assert summary["effective_n"] == pytest.approx(120**2 / sum(n * n for n in counts))
    mean = Goal((Criterion(replace(LATENCY, aggregation="mean"), kind="level", target=2),))
    assert assess(mean, [{"latency": 4}] * 100, [{"latency": 1}] * 100, alpha=0.05)["inconclusive"]
    bounded = Goal(
        (Criterion(replace(LATENCY, aggregation="mean", bounds=(0, 5)), kind="level", target=2),)
    )
    assert assess(bounded, [{"latency": 4}] * 100, [{"latency": 1}] * 100, alpha=0.05)["target_met"]


def test_tail_quantiles_use_joint_bounds_and_do_not_infer_a_precise_tail_from_a_tiny_sample():
    goal = Goal((Criterion(LATENCY),))
    base, trial = [{"latency": 200}], [{"latency": 100}]
    small = assess(goal, base * 20, trial * 20, alpha=0.05)
    assert small["inconclusive"]
    assert small["metrics"]["latency"]["candidate_interval"] == [100, None]
    ample = assess(goal, base * 2000, trial * 2000, alpha=0.05)
    assert ample["qualified"]
    assert ample["metrics"]["latency"]["lower"] == 100
    assert LATENCY.measure([{"latency": x} for x in range(1, 21)])["value"] == 19


def test_ext_015_repeated_testing(tmp_path):
    # Prespecified simulation. 192 independent sessions, four fresh looks
    # each, two endpoints with no true effect, a familywise limit of .05.
    sessions, looks, size, risk = 192, 4, 64, 0.05
    goal = Goal(
        (Criterion(ACCURACY), Criterion(replace(ACCURACY, key="other"))),
        priorities=("accuracy", "other"),
        alpha=risk,
    )
    rng = Random(920351)

    def null_rows():
        return [{"accuracy": rng.getrandbits(1), "other": rng.getrandbits(1)} for _ in range(size)]

    false_decisions = 0
    for _ in range(sessions):
        accepted = False
        for index in range(1, looks + 1):
            result = assess(goal, null_rows(), null_rows(), alpha=look_alpha(risk, index))
            accepted |= result["qualified"]
        false_decisions += int(accepted)
    # Exact one-sided binomial test at the declared false-positive ceiling.
    tail = math.fsum(
        math.comb(sessions, i) * risk**i * (1 - risk) ** (sessions - i)
        for i in range(false_decisions + 1)
    )
    assert tail < 0.05
    # A high-signal control still qualifies on the final look.
    strong = assess(
        goal,
        [{"accuracy": 0, "other": 0}] * size,
        [{"accuracy": 1, "other": 1}] * size,
        alpha=look_alpha(risk, looks),
    )
    assert strong["qualified"]
    assert strong["metrics"]["accuracy"]["alpha"] == look_alpha(risk, looks) / 12
    assert math.fsum(look_alpha(risk, i) for i in range(1, 10001)) < risk

    # Exercise the same schedule through a real restart and approval, including
    # the separate audit look and the durable evidence guard across requests.
    host = replace(registration(accuracy=True), caps={"dollars": 200})
    request = Request(ROUTING_REQUEST)
    with Sessions(tmp_path, host) as client:
        first = client.start("routing", request)
        assert first["status"] == "paused" and first["audit"]["look"] == first["looks"]
    with Sessions(tmp_path, host) as client:
        assert client.start("routing", request) == first
        later = client.resume("routing", first["checkpoint"], "one-more", 15)
        seen = [row[gate] for row in later["rounds"] for gate in ("confirmation", "verification")]
        seen.extend(row["result"] for row in later["audits"])
        assert later["looks"] > first["looks"]
        assert sorted(row["look"] for row in seen) == list(range(1, later["looks"] + 1))
        assert len({row["cohort"] for row in seen}) == later["looks"]
        assert all(row["alpha"] == look_alpha(risk, row["look"]) for row in seen)
        assert later["audit"]["alpha"] < first["audit"]["alpha"]
        repeated = client.start("new-name", request)
        assert repeated["looks"] == 0 and repeated["reason"] == "inadequate_evidence"
        assert not repeated["target_met"] and repeated["best"] is None
