"""Withdraw authority from another thread during the last local deployment read."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import Literal

import pytest

from librsi.autonomous import RSI, ImpactPolicy
from librsi.resources import Budget, Cancelled, Ledger
from librsi.tuning import (
    Activity,
    Case,
    FollowUp,
    Pilot,
    PilotStudy,
    PricedAdvice,
    Trial,
    TrialEstimate,
    pilot_record,
    prepare_operation,
    prepare_pilot,
    verify_followup,
)

Mode = Literal["each", "batch", "fixed"]
PRICE = ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=1)


def _cases(start: int) -> list[Case]:
    return [Case(i, i, group=f"device-{i}") for i in range(start, start + 2)]


class Host:
    def __init__(self) -> None:
        self.reads = 0
        self.before_call: list[int] = []
        self.work: list[int] = []
        self.paused = Event()
        self.release = Event()
        self.pause_at = 0

    def version(self) -> str:
        self.reads += 1
        if self.reads == self.pause_at:
            # Simulate a scheduler pause. Only the separate owner calls cancel().
            self.paused.set()
            assert self.release.wait(5)
        return "v1"

    def invoke(self, raw: bytes) -> bytes:
        self.before_call.append(self.reads)
        request = json.loads(raw)
        self.work.append(request["config"]["level"])
        return json.dumps(
            {
                "schema": "librsi.operation.result/v1",
                "request_sha256": hashlib.sha256(raw).hexdigest(),
                "output": request["input"],
            }
        ).encode()

    def score(self, result: int, case: Case) -> dict[str, int]:
        assert result == case.value
        return {"work": self.work[-1]}

    def trial(self, path: Path | None = None, name: str = "pack") -> Trial:
        return prepare_operation(
            name,
            _cases(0),
            qualification=_cases(2),
            invoke=self.invoke,
            version="v1",
            current_version=self.version,
            initial={"level": 8},
            space={"level": [8, 1]},
            trials=1,
            objective="minimize work",
            measure=self.score,
            profile=RSI.open(path) if path else None,
            run_id=name,
            case_key=b"k" * 32,
        )

    def interrupt(
        self,
        action: Callable[[], object],
        cancel: Callable[[], None],
        *,
        at_read: int,
        after_calls: int,
        reason: str,
    ) -> None:
        self.pause_at = at_read
        with ThreadPoolExecutor(1) as pool:
            work = pool.submit(action)
            try:
                assert self.paused.wait(5)
                assert len(self.work) == after_calls
                cancel()
            finally:
                self.release.set()
            with pytest.raises(Cancelled, match=reason):
                work.result(timeout=5)
        assert len(self.work) == after_calls


def _pilot(*trials: Trial) -> PilotStudy:
    activity = Activity()
    proposals = []
    for index, trial in enumerate(trials):
        activity.record_total(trial.plan["component"], calls=100, elapsed_ns=200, work=800 - index)
        proposals.append(
            Pilot(
                TrialEstimate(trial, next_cost=2),
                setting={"level": 1},
                cases=_cases(10 + 2 * index),
                cost=1,
            )
        )
    return prepare_pilot(
        activity, proposals, available=10, maximum_calls=16, unit="work", focus="work"
    )


@pytest.mark.parametrize("persistent", [False, True])
def test_cancel_pilot_during_final_read_preserves_only_issued_work(
    tmp_path: Path, persistent: bool
) -> None:
    # Locate the last check before the second call using an uncancelled run.
    control = Host()
    approved = _pilot(control.trial(tmp_path / "control" if persistent else None)).run()
    assert approved.report["selected"] == "pack" and len(control.work) == 4

    host = Host()
    path = tmp_path / "study" if persistent else None
    trial = host.trial(path)
    pilot = _pilot(trial)
    ledger = Ledger(Budget(evaluations=2, compute_units=4))
    host.interrupt(
        lambda: pilot.run(ledger=ledger),
        pilot.cancel,
        at_read=control.before_call[1],
        after_calls=1,
        reason="pilot cancelled",
    )
    report = pilot.report
    assert report and report["state"] == "aborted" and report["selected"] is None
    charged = 2 if persistent else 1
    assert ledger.usage["evaluations"] == report["resource_usage"]["evaluations"] == 2
    assert ledger.usage["compute_units"] == report["resource_usage"]["compute_units"] == charged
    if path:
        record = pilot_record(RSI.open(path), "pack")
        assert record and record["report"] == report
        assert (record["issued"], record["confirmed"], record["unresolved"]) == (2, 1, 1)
    with pytest.raises(RuntimeError, match="interrupted"):
        pilot.run()
    # The pilot was withdrawn. A separately authorized main run still pays for it.
    answer = trial.run()
    assert answer.result.pilot and answer.result.pilot["resource_usage"]["compute_units"] == charged
    assert len(host.work) == 9 and not answer.result.adopted


def test_withdraw_another_pilot_member_during_the_dispatch_check() -> None:
    control = Host()
    assert _pilot(control.trial(), Host().trial(name="other")).run().report["selected"]
    host, other = Host(), Host()
    withdrawn = other.trial(name="other")
    pilot = _pilot(host.trial(), withdrawn)
    host.interrupt(
        pilot.run,
        withdrawn.cancel,
        at_read=control.before_call[0],
        after_calls=0,
        reason="comparison cancelled",
    )
    assert not other.work and pilot.report and pilot.report["state"] == "aborted"
    assert pilot.report["resource_usage"]["compute_units"] == 0


def test_cancel_during_final_pilot_decision_retains_all_confirmed_work(tmp_path: Path) -> None:
    control = Host()
    approved = _pilot(control.trial(tmp_path / "control")).run()
    assert approved.report["selected"] == "pack" and control.reads > control.before_call[-1]
    host = Host()
    path = tmp_path / "study"
    pilot = _pilot(host.trial(path))
    host.interrupt(
        pilot.run,
        pilot.cancel,
        at_read=control.reads,
        after_calls=4,
        reason="pilot cancelled",
    )
    record = pilot_record(RSI.open(path), "pack")
    assert record and record["state"] == "aborted" and record["report"] == pilot.report
    assert record["issued"] == record["confirmed"] == 4 and record["unresolved"] == 0
    assert pilot.report and pilot.report["selected"] is None
    assert pilot.report["resource_usage"]["compute_units"] == 4


def test_cancel_followup_before_second_dispatch_retains_first_invoice(tmp_path: Path) -> None:
    control = Host()
    original = control.trial(tmp_path / "control")
    original.run()
    assert original.prepare_followup(_cases(20), mode="fixed", impact=PRICE).run()["accepted"]
    assert len(control.work) == 12

    host = Host()
    trial = host.trial(tmp_path / "study")
    answer = trial.run()
    review = trial.prepare_followup(_cases(20), mode="fixed", impact=PRICE)
    host.interrupt(
        review.run,
        review.cancel,
        at_read=control.before_call[9],
        after_calls=9,
        reason="follow-up cancelled",
    )
    record = trial.followup_record()
    assert record and record["state"] == "aborted"
    receipt = record["report"]
    assert receipt["reason"] == "cancelled" and not receipt["accepted"]
    assert receipt["resource_usage"]["evaluations"] == 2
    assert receipt["resource_usage"]["compute_units"] == 1
    with pytest.raises(Cancelled):
        review.run()
    assert trial.run() is answer and len(host.work) == 9


@pytest.mark.parametrize("mode", ["each", "batch", "fixed"])
@pytest.mark.parametrize("priced", [False, True])
def test_withdraw_followup_at_final_handoff_preserves_original_evidence(
    mode: Mode, priced: bool
) -> None:
    host = Host()
    trial = host.trial()
    answer = trial.run()
    review = trial.prepare_followup(_cases(20), mode=mode, impact=PRICE, retain_measurements=True)
    report = review.run()
    assert report["accepted"] and not report["deployment_authorized"]
    source: FollowUp | PricedAdvice = review.account() if priced else review
    record = trial.followup_record()

    def handoff():
        if mode == "fixed":
            return source.fixed_setting()
        if mode == "batch":
            return source.choices_for(_cases(30))[0]
        return source.choice_for(30)

    start = host.reads
    assert handoff() == {"level": 1}
    checks = host.reads - start
    assert checks > 0
    host.interrupt(
        handoff,
        review.cancel,
        at_read=host.reads + checks,
        after_calls=12,
        reason="follow-up cancelled",
    )
    with pytest.raises(Cancelled):
        handoff()
    assert trial.followup_record() == record
    verify_followup(answer.result, review.plan, report, expected_root=report["root"])
