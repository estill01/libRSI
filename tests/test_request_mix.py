"""Repeated requests may veto a candidate. They never buy more evidence or calls."""

import hashlib
import json
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, Budget, ImpactPolicy, Objective, Target
from librsi.tuning import Case, capture, prepare, prepare_operation, study


@pytest.mark.parametrize("defer", [False, True])
def test_repeated_traffic_vetoes_an_apparent_win_without_inflating_groups(
    monkeypatch: pytest.MonkeyPatch,
    defer: bool,
) -> None:
    tick = 0
    calls = []

    class Clock:
        @staticmethod
        def perf_counter_ns() -> int:
            return tick

    monkeypatch.setattr(study, "time", Clock)

    def lookup(n: int, *, mode: Literal["old", "new"] = "old") -> int:
        nonlocal tick
        calls.append((n, mode))
        tick += 20 if mode == "old" else (40 if n % 8 == 0 else 1)
        return n * 2

    window = capture(lookup, capacity=32)
    for n in range(24):
        times = 32 if n % 8 == 0 and (not defer or n >= 16) else 1
        for _ in range(times):
            assert window(n) == 2 * n
    assert window.summary()["duplicates"] == (31 if defer else 93)
    calls.clear()
    trial = window.prepare()
    assert trial.plan["request_mix"]["qualification"] == {
        "requests": 39,
        "distinct": 8,
        "largest": 32,
        "duplicates": 31,
    }
    assert trial.plan["maximum_calls"] == 144 and not calls
    receipt = trial.run()
    result = receipt.result
    assert not receipt.config and trial.choice() == {"mode": "old"}
    assert len(calls) == result.resource_usage["compute_units"] == (144 if defer else 96)
    if defer:
        # Unique cases have a positive adjusted lower bound. Per-request work rose.
        contrast = result.improvements["qualification"]
        metric = contrast["metrics"]["elapsed_ns"]
        assert not contrast["accepted"] and metric["n"] == 8 and metric["lower"] > 0
        mix = contrast["request_mix"]
        assert result.disposition == "rejected"
    else:
        assert result.disposition == "no-eligible-proposal"
        assert "qualification" not in result.improvements
        assert all(i < 16 for i, _ in calls)
        assert result.experiments[0]["reward"] == 0
        mix = result.experiments[0]["request_mix"]
    assert not mix["accepted"]
    assert Fraction(*mix["metrics"]["elapsed_ns"]["ratio"]) == Fraction(39 * 20 - 32 * 40 - 7, 39)


def test_upfront_counts_choose_a_safer_finalist_without_sending_counts_to_the_operation() -> None:
    traffic = []

    def invoke(message: bytes) -> bytes:
        payload = json.loads(message)
        assert set(payload) == {"operation", "version", "config", "schema", "input"}
        key = payload["input"]
        mode = payload["config"]["mode"]
        traffic.append((key, mode))
        value = {"old": 100, "mixed": 200 if key % 10 == 0 else 10, "steady": 60}[mode]
        return json.dumps(
            dict(
                schema="librsi.operation.result/v1",
                request_sha256=hashlib.sha256(message).hexdigest(),
                output=value,
            )
        ).encode()

    cases = [Case(i, frequency=20 if i % 10 == 0 else None) for i in range(30)]
    trial = prepare_operation(
        "catalog.read",
        cases,
        invoke=invoke,
        version="1",
        initial={"mode": "old"},
        space={"mode": ["old", "mixed", "steady"]},
        objective="minimize work",
        measure=lambda output, _: {"work": output},
    )
    result = trial.run().result
    assert result.disposition == "qualified" and trial.choice() == {"mode": "steady"}
    assert result.experiments[0]["scores"] == (-29,)
    assert not result.experiments[0]["request_mix"]["accepted"]
    assert result.experiments[0]["reward"] == 0 and result.experiments[1]["reward"] > 0
    assert result.frontier == ({"mode": "steady"},)
    assert len(traffic) == len(set(traffic)) == 80
    assert all(mode != "mixed" for i, mode in traffic if i >= 20)
    assert result.improvements["qualification"]["request_mix"]["requests"] == 29


def _lookup(n: int, *, mode: Literal["old", "new"] = "old") -> int:
    if mode == "old":
        return 100
    return 210 if n == 100 else 10


def _cost(output: int, _: Case) -> dict[str, int]:
    return {"cost": output}


def test_final_impact_panel_can_refuse_a_profitable_group_projection() -> None:
    ordinary = [Case(i) for i in range(40, 60)]
    shifted = [Case.call((i,), frequency=200 if i == 100 else 1) for i in range(100, 120)]
    trial = prepare(
        _lookup,
        [Case(i) for i in range(9)],
        objective="minimize cost",
        measure=_cost,
        verification={"routine": ordinary, "shift": shifted},
        impact=ImpactPolicy(uses=10, value_per_unit=1, compute_unit_cost=0.01),
    )
    report = trial.run()
    result = report.result
    assert result.improvements["qualification"]["accepted"]
    assert result.disposition == "impact-hold" and report.config is None and report.impact
    assert report.impact["reasons"] == (
        {"panel": "shift", "control": "baseline", "reason": "request-mix"},
    )
    shifted_row = report.impact["panels"]["shift"]["baseline"]
    assert shifted_row["comparison"]["metrics"]["cost"]["n"] == 20
    assert shifted_row["projection"]["clears_net"]
    assert shifted_row["comparison"]["request_mix"]["requests"] == 219
    assert not shifted_row["comparison"]["request_mix"]["accepted"]
    assert result.resource_usage["compute_units"] == trial.plan["maximum_calls"] == 98


def test_frequency_changes_bind_profiles_without_redefining_a_fresh_case(tmp_path: Path) -> None:
    options: dict[str, Any] = dict(
        measure=_cost,
        objective="minimize cost",
        profile=RSI.open(tmp_path),
        version="one",
        case_key=b"k" * 32,
        run_id="trial",
    )
    rows = [Case(v, frequency=v + 1) for v in range(9)]
    original = prepare(_lookup, rows, **options)
    assert original.run().config == {"mode": "new"}
    assert prepare(_lookup, rows, **options).run().result == original.run().result
    changed = rows[:-1] + [Case(8, frequency=5)]
    retry = prepare(_lookup, changed, **options)
    assert original.plan["workload_root"] != retry.plan["workload_root"]
    with pytest.raises(ValueError, match="run id"):
        retry.run()
    options["run_id"] = "second"
    with pytest.raises(ValueError, match="evidence|reserved|overlap|already|reuse|protected"):
        prepare(_lookup, changed, **options).run()
    with pytest.raises(ValueError, match="protected criteria"):
        prepare(_lookup, [Case(v) for v in range(20, 29)], **options).run()


def test_exact_counts_reject_secondary_loss_masked_by_rounded_absolute_means() -> None:
    goal = Objective(maximize="benefit", minimize="expense")
    top = 2**53
    original = [goal.measure({"benefit": 1, "expense": top}) for _ in range(24)]
    candidate = [
        goal.measure({"benefit": 2, "expense": top + (1 if i == 0 else -1)}) for i in range(24)
    ]
    result = goal.compare(original, candidate, frequencies=[24, *([1] * 23)])
    assert result["metrics"]["expense"]["lower"] > 0 and not result["accepted"]
    mix = result["request_mix"]["metrics"]["expense"]
    assert not mix["accepted"] and mix["ratio"] == [-1, 47]


def test_invalid_split_counts_and_unreviewed_automatic_use_stop_before_dispatch(
    tmp_path: Path,
) -> None:
    def never(*args: object) -> None:
        pytest.fail("unapproved evaluator")

    args: dict[str, Any] = dict(
        target=Target("t", {"x": 0}, {"x": [0, 1, 2]}),
        budget=Budget(evaluations=16),
        objective="maximize hits",
        evaluator=never,
        development_cases=[1, 2],
        qualification_cases=[3, 4],
    )
    profile = RSI.open(tmp_path)
    for value in (False, 0, -1, 1.0, 2**63):
        with pytest.raises(ValueError, match="frequency"):
            Case(3, frequency=value)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="frequency"):
            profile.plan(**args, frequencies={"development": [1, 1], "qualification": [1, value]})
    for counts in ({}, {"development": [1, 1]}, {"development": [1], "qualification": [1, 1]}):
        with pytest.raises(ValueError, match="frequenc"):
            profile.plan(**args, frequencies=counts)
    with pytest.raises(ValueError, match="recommendation"):
        profile.improve(
            **args,
            adoption="automatic_if_qualified",
            frequencies={"development": [1, 1], "qualification": [1, 1]},
        )
