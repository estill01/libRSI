"""Check billing, fresh data and revision changes through public application adapters."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any, Literal

import pytest

from librsi.identity import FrozenMap
from librsi.resources import Budget, Ledger
from librsi.tuning import (
    Activity,
    Case,
    Pilot,
    Project,
    TrialEstimate,
    prepare,
    prepare_operation,
    prepare_pilot,
)


def _profile(name: str) -> Activity:
    activity = Activity()
    activity.record_total(name, calls=50, work=2000, elapsed_ns=50000)
    return activity


@pytest.mark.parametrize("outcome", ["ok", "raises", "stale"])
def test_pay_for_actual_project_calls_and_keep_tests_out_of_effect(
    tmp_path: Path, outcome: str
) -> None:
    code = """from typing import Literal
calls=[]
def lookup(number, *, index: Literal[0,1]=0):
    calls.append((number,index))
    hook()
    return number if not index or number != 0 else -1
"""

    def hook() -> None:
        if outcome == "raises":
            raise TimeoutError
        if outcome == "stale":
            file.write_text(code + "# changed\n")

    file = tmp_path / "app.py"
    file.write_text(code)
    (tmp_path / "test_app.py").write_text(
        "from app import lookup\ndef test_zero():\n    assert lookup(0) == 0\n"
    )
    host = ModuleType("app")
    host.hook = hook  # type: ignore[attr-defined]
    exec(compile(code, str(file), "exec", dont_inherit=True), vars(host))
    project = Project.inspect(tmp_path)
    trial = prepare(
        host.lookup,
        [Case(i, i) for i in range(1, 7)],
        project=project,
        measure=lambda v, c: {"work": 20 if host.calls[-1][-1] == 0 else 1},
        objective="minimize work",
    )
    opt = Pilot(
        TrialEstimate(trial, next_cost=5),
        setting={"index": 1},
        cases=[Case(i, i) for i in (10, 11, 12)],
        cost=4,
    )
    study = prepare_pilot(
        _profile("app:lookup"),
        [opt],
        available=9,
        maximum_calls=64,
        unit="work",
        application=project.application,
    )
    assert study.plan["pilot_calls"] == 8 and not host.calls
    ledger = Ledger(Budget(compute_units=8))
    if outcome != "ok":
        with pytest.raises(TimeoutError if outcome == "raises" else ValueError):
            study.run(ledger=ledger)
        assert host.calls == [(0, 0)] and ledger.usage["compute_units"] == 1
        assert study.report and study.report["resource_usage"]["compute_units"] == 1
        return
    result = study.run(ledger=ledger)
    assert len(host.calls) == ledger.usage["compute_units"] == 8
    assert not result.investigation
    effect = result.report["trials"]["app:lookup"]["comparison"]
    assert effect["metrics"]["work"]["n"] == 3
    assert effect["violations"] == ("matches_reference",)


def test_operation_uses_matched_output_identity_and_exact_quote() -> None:
    calls = []

    def service(data: bytes) -> bytes:
        request = json.loads(data)
        calls.append(request)
        return json.dumps(
            dict(
                schema="librsi.operation.result/v1",
                request_sha256=hashlib.sha256(data).hexdigest(),
                output=request["input"],
            )
        ).encode()

    def price(v: Any, c: Case) -> dict[str, int]:
        return {"work": 10 if not calls[-1]["config"]["cache"] else 4}

    trial = prepare_operation(
        "queue",
        [Case(i, i) for i in range(12)],
        invoke=service,
        version="v1",
        initial={"cache": False},
        space={"cache": [False, True]},
        objective="minimize work",
        measure=price,
    )
    probe = Pilot(
        TrialEstimate(trial, next_cost=40),
        setting={"cache": True},
        cases=[Case(i, i) for i in range(15, 19)],
        cost=12,
    )
    study = prepare_pilot(_profile("queue"), [probe], unit="work", maximum_calls=32, available=52)
    with pytest.raises(ValueError, match="changed pilot approval"):
        replace(study, plan=FrozenMap({**study.plan, "available": 1})).run()
    assert not calls
    decision = study.run()
    assert len(calls) == 8 and [r["input"] for r in calls] == [15, 15, 16, 16, 17, 17, 18, 18]
    assert decision.report["trials"]["queue"]["net_ratio"] == (248, 1)
    assert decision.run().config == {"cache": True} and len(calls) == 32
    assert all(r["input"] < 12 for r in calls[8:])


def test_repeated_timing_paid_once_per_dispatch_and_groups_collapse() -> None:
    calls = []

    def scale(value: int, *, variant: Literal[1, 2] = 1) -> int:
        calls.append(value)
        return value

    trial = prepare(scale, [Case(i, i) for i in range(4)], repeats=3)
    options = Pilot(
        TrialEstimate(trial, next_cost=1),
        setting={"variant": 2},
        cases=[Case(i, i, group=str(i // 2)) for i in range(10, 14)],
        cost=1,
    )
    study = prepare_pilot(_profile("scale"), [options], maximum_calls=48, available=2)
    result = study.run()
    comparison = result.report["trials"]["scale"]["comparison"]
    assert comparison["metrics"]["elapsed_ns"]["n"] == 2
    assert len(calls) == result.report["resource_usage"]["compute_units"] == 24
    assert result.report["resource_usage"]["evaluations"] == 2


def test_dropped_window_or_one_ineligible_member_holds_the_entire_family() -> None:
    def host(v: int, *, batch: Literal[0, 1] = 0) -> int:
        pytest.fail("no dispatch without a complete planning window")

    trial = prepare(host, [Case(i, i) for i in range(4)])
    pilot = Pilot(
        TrialEstimate(trial, next_cost=1),
        setting={"batch": 1},
        cases=[Case(i, i) for i in (10, 11)],
        cost=1,
    )
    other = replace(
        pilot,
        estimate=TrialEstimate(
            prepare(host, [Case(i, i) for i in range(4)], name="other"), next_cost=1
        ),
    )
    activity = Activity(limit=1)
    activity.record_total("host", calls=8, elapsed_ns=800)
    missing = prepare_pilot(activity, [pilot, other], maximum_calls=80, available=3)
    assert missing.plan["reasons"][0]["reason"] == "no-supported-signal"
    activity.record_total("partial", calls=1, elapsed_ns=1)
    dropped = prepare_pilot(activity, [pilot], maximum_calls=80, available=3)
    assert dropped.plan["reasons"][0]["reason"] == "dropped-observations"
    assert not dropped.run().investigation and not missing.run().investigation
