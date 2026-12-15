"""Callback accounting stays separate from study authority, cost and result eligibility."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.exchange.bridge import MeasurementProgress, MeasurementStatus
from librsi.exchange.recipient import Agent
from librsi.resources import BudgetExceeded, Cancelled

from .test_exchange_bridge import Study, meter
from .test_exchange_field import source as source
from .test_exchange_recipient import Workflow, batch, measure
from .test_field_dispatch import Host


@pytest.mark.parametrize("monitor", [False, True])
def test_withdrawn_study_still_has_an_outstanding_callback(tmp_path: Path, monitor: bool) -> None:
    study = Workflow(tmp_path)
    if monitor:
        assert study.paired().status == "eligible"
        study.advise()
    ledger = meter()
    entered, release = threading.Event(), threading.Event()
    seen = []
    progress = MeasurementProgress(seen.append)
    assert progress.snapshot() == MeasurementStatus()

    def blocked(config, case):
        entered.set()
        assert release.wait(5)
        return measure(config, case)

    with ThreadPoolExecutor(max_workers=1) as pool:
        if monitor:
            future = pool.submit(study.monitor, batch("second"), blocked, ledger, progress=progress)
        else:
            future = pool.submit(study.paired, measure=blocked, ledger=ledger, progress=progress)
        try:
            assert entered.wait(5)
            before = progress.snapshot()
            assert before.stage == "measuring" and before.withdrawn is False
            assert before.entered == before.outstanding == 1
            assert before.returned == before.failed == before.suppressed == 0
            with Agent(study.path, profile="west") as other:
                other.revoke("routing", reason="private details must stay here")
            active = progress.snapshot()
            assert not future.done() and active == replace(before, withdrawn=True)
        finally:
            release.set()
        with pytest.raises(PermissionError, match="withdrawn"):
            future.result(timeout=5)

    finished = progress.snapshot()
    assert (
        finished
        == seen[-1]
        == MeasurementStatus(
            stage="stopped",
            withdrawn=True,
            stop_reason="withdrawn",
            prepaid_evaluations=512,
            cost_usd=5 if monitor else 20,
            entered=1,
            returned=1,
            suppressed=511,
        )
    )
    assert finished.cost_usd == ledger.usage["cost_usd"]
    assert finished.prepaid_evaluations == ledger.usage["evaluations"]
    audit = study.agent.audit("routing")
    assert (audit["monitors"][0] if monitor else audit)["impact"] is None
    assert MeasurementStatus.from_dict(finished.to_dict()) == finished
    raw = json.dumps([r.to_dict() for r in seen])
    assert not any(word in raw for word in ("private", "routing", "west", "second"))


@pytest.mark.parametrize("after", [0, 1, 2])
def test_revocation_in_failing_observer_prevents_next_call_or_reduction(
    tmp_path: Path, after: int
) -> None:
    study = Study(tmp_path)
    reductions = []
    calls = []

    def observer(status: MeasurementStatus):
        if status.returned == after:
            study.journal.revoke("paired", reason="host withdrawal")
            raise RuntimeError("private observer failure")

    def record(config, case):
        calls.append(case)
        return measure(config, case)

    progress = MeasurementProgress(observer)
    with pytest.raises(PermissionError, match="withdrawn"):
        study.trial(
            progress=progress, measure=record, on_pair=lambda *pair: reductions.append(pair)
        )
    status = progress.snapshot()
    assert not reductions and len(calls) == status.entered == status.returned == after
    assert status.suppressed == 512 - after and status.outstanding == 0
    assert status.observer_errors == 1 and status.withdrawn and status.stop_reason == "withdrawn"
    assert (
        study.ledger.usage["cost_usd"] == 20 and study.journal.history()["paired"]["result"] is None
    )


@pytest.mark.parametrize(
    "error,reason",
    [
        (Cancelled("private"), "host_cancelled"),
        (BudgetExceeded("private"), "budget_exceeded"),
        (PermissionError("private"), "permission_lost"),
        (KeyboardInterrupt(), "interrupted"),
    ],
)
def test_callback_stop_is_not_a_durable_withdrawal(tmp_path: Path, error, reason: str) -> None:
    study = Study(tmp_path)
    progress = MeasurementProgress()

    def fail(config, case):
        raise error

    with pytest.raises(type(error)) as caught:
        study.trial(progress=progress, measure=fail)
    assert caught.value is error
    state = progress.snapshot()
    assert state.stop_reason == reason and state.withdrawn is False
    assert state.entered == state.failed == 1 and state.outstanding == state.returned == 0
    assert state.suppressed == 511 and "private" not in json.dumps(state.to_dict())


def test_settled_measurements_distinguish_a_bad_arm_and_no_work_on_replay(tmp_path: Path) -> None:
    study = Study(tmp_path)
    observed = []
    calls = []

    def observer(status):
        observed.append(status)
        raise RuntimeError("offline observer")

    def partial(config, case):
        calls.append(case)
        if len(calls) == 1:
            raise ValueError("unavailable")
        return measure(config, case)

    progress = MeasurementProgress(observer)
    result = study.trial(progress=progress, measure=partial)
    status = progress.snapshot()
    assert result.groups == 255 and result.failures == 1
    assert status.stage == "settled" and status.stop_reason is None
    assert len(observed) == status.observer_errors == status.failed == 1
    assert status.entered == status.prepaid_evaluations == 512 and status.returned == 511
    assert status.outstanding == status.suppressed == 0
    with pytest.raises(ValueError, match="fresh progress"):
        study.trial(progress=progress)
    replay = MeasurementProgress()
    assert study.trial(progress=replay, measure=partial) == result
    assert len(calls) == 512 and replay.snapshot() == MeasurementStatus()
    with pytest.raises(ValueError, match="inconsistent"):
        replace(status, suppressed=1)


def test_field_settlement_counts_each_family_once_after_withdrawal(tmp_path: Path, source) -> None:
    host = Host(tmp_path / "panel.db", source)

    def authorize(study):
        grant = host.authorize(study)
        if host.calls:
            raise PermissionError("withdrawn")
        return grant

    def first_loss(study, screen):
        row = host.observe(study, screen)
        return replace(row, outcome=replace(row.outcome, benefit=-50))

    report = host.collect(authorize=authorize, observe=first_loss)
    summary = report.settlement()
    assert len(host.calls) == 1 and len(host.accounts) == 199
    assert all(reason == "not_dispatched" for _, reason in host.accounts)
    assert report.decision == "hold" and not report.scope
    assert summary == dict(
        assignments=200,
        held=100,
        losses=1,
        missed=0,
        censored=199,
        charge=402,
        authorization_lost=True,
    )
    assert "settlement" not in report.to_dict()
    host.check_spent(report)


def test_final_observer_withdrawal_blocks_publication_after_all_calls_return(
    tmp_path: Path,
) -> None:
    study = Study(tmp_path)

    def observer(status):
        if status.stage == "settled":
            study.journal.revoke("paired", reason="stop before publication")

    progress = MeasurementProgress(observer)
    with pytest.raises(PermissionError, match="withdrawn"):
        study.trial(progress=progress)
    state = progress.snapshot()
    assert state.stage == "settled" and state.withdrawn
    assert state.returned == 512 and state.outstanding == state.suppressed == 0
    assert study.journal.history()["paired"]["result"] is None


def test_cancellation_at_admission_spends_the_reservation_without_dispatch(tmp_path: Path) -> None:
    study = Study(tmp_path)

    def stop(stage):
        if stage == "measure":
            study.ledger.cancel()

    progress = MeasurementProgress()
    with pytest.raises(Cancelled):
        study.trial(progress=progress, checkpoint=stop, measure=lambda *_: pytest.fail("called"))
    state = progress.snapshot()
    assert state.stop_reason == "host_cancelled" and state.withdrawn is False
    assert state.entered == state.outstanding == 0
    assert state.suppressed == state.prepaid_evaluations == study.ledger.usage["evaluations"] == 512
