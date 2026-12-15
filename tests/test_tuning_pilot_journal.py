"""Check a shared pilot under real profile ownership, interruption and replay."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Event
from typing import Literal

import pytest

from librsi.autonomous import RSI
from librsi.resources import Budget, Ledger
from librsi.tuning import (
    Activity,
    Case,
    Pilot,
    PilotStudy,
    TrialEstimate,
    pilot_record,
    prepare,
    prepare_pilot,
    resume_pilot,
)


def rows(start: int, n: int = 6) -> list[Case]:
    return [Case(i, group=f"customer-{i}") for i in range(start, start + n)]


def proposed(
    profile: RSI,
    calls: list[int],
    name: str,
    *,
    hook: Callable[[], None] | None = None,
    first: int = 1,
    pilot_start: int = 51,
    run: str | None = None,
) -> Pilot:
    def service(n: int, *, index: Literal[0, 1] = 0) -> int:
        calls.append(n)
        if hook:
            hook()
        return n + 25 - index * (8 if name == "stock" else 3)

    trial = prepare(
        service,
        rows(first),
        name=name,
        objective="minimize work",
        measure=lambda output, c: {"work": output},
        profile=profile,
        case_key=b"shared-case-key-" * 2,
        run_id=run or "main-" + name,
        version="v1",
    )
    return Pilot(
        TrialEstimate(trial, next_cost=5), cost=3, cases=rows(pilot_start, 4), setting={"index": 1}
    )


def plan(*pilots: Pilot) -> PilotStudy:
    activity = Activity()
    for name in ("stock", "quotes"):
        activity.record_total(name, calls=20, elapsed_ns=100, work=800)
    return prepare_pilot(activity, pilots, unit="work", available=12, maximum_calls=28)


def test_atomic_family_recovers_once_without_spending_again(tmp_path: Path) -> None:
    profile = RSI.open(tmp_path)
    calls: list[int] = []

    def new() -> PilotStudy:
        return plan(proposed(profile, calls, "stock"), proposed(profile, calls, "quotes"))

    study = new()
    assert pilot_record(profile, "main-stock") is None and not list(tmp_path.iterdir())
    capped = Ledger(Budget(evaluations=4, compute_units=16))
    decision = study.run(ledger=capped)
    assert decision.report["selected"] == "stock"
    assert len(calls) == 16 and capped.remaining_compute_units == 0
    saved = pilot_record(RSI.open(tmp_path), "main-stock")
    assert saved and saved == pilot_record(profile, "main-quotes")
    assert saved["report"] == decision.report and saved["state"] == "completed"
    assert saved["issued"] == saved["confirmed"] == 16 and not saved["unresolved"]
    assert "customer-51" not in str(saved) and "shared-case-key" not in str(saved)
    replay = new().run(ledger=capped)
    assert replay.report == decision.report and len(calls) == 16
    first = replay.run()
    assert first.config == {"index": 1} and len(calls) == 28
    assert new().run().run().result.to_dict() == first.result.to_dict() and len(calls) == 28
    changed = proposed(profile, calls, "stock")
    with pytest.raises(ValueError, match="different pilot"):
        plan(replace(changed, cost=2), proposed(profile, calls, "quotes")).run()
    with pytest.raises(ValueError, match="already used"):
        proposed(profile, calls, "quotes", first=51, run="other").estimate.trial.run()
    assert len(calls) == 28


def test_cannot_sample_an_already_exposed_group_even_under_another_run(tmp_path: Path) -> None:
    profile = RSI.open(tmp_path)
    calls: list[int] = []
    trial = proposed(profile, calls, "stock", run="old").estimate.trial
    assert trial.run().config
    calls.clear()
    new = proposed(profile, calls, "stock", first=20, pilot_start=100)
    # All inputs are distinct. Only one family is shared with an earlier qualification.
    reused = replace(new, cases=[Case(300, group="customer-6"), *rows(400, 3)])
    with pytest.raises(ValueError, match="already used"):
        plan(proposed(profile, calls, "quotes", first=30), reused).run()
    assert not calls and pilot_record(profile, "main-quotes") is None
    with pytest.raises(ValueError, match="already used"):
        plan(proposed(profile, calls, "stock")).run()  # previously used main qualification
    assert not calls and pilot_record(profile, "main-stock") is None
    assert plan(proposed(profile, calls, "quotes"), new).run().investigation and len(calls) == 16


def test_shared_profile_claim_excludes_competing_studies_until_abort(tmp_path: Path) -> None:
    calls: list[int] = []
    begun, finish = Event(), Event()
    profile = RSI.open(tmp_path)

    def hold() -> None:
        begun.set()
        if not finish.wait(timeout=10):
            raise AssertionError("test did not release callback")
        raise TimeoutError("stopped")

    def study() -> PilotStudy:
        return plan(
            proposed(profile, calls, "stock", hook=hold),
            proposed(profile, calls, "quotes", hook=hold),
        )

    with ThreadPoolExecutor(1) as pool:
        worker = pool.submit(study().run)
        try:
            assert begun.wait(timeout=5)
            progress = pilot_record(profile, "main-quotes")
            assert progress and progress["issued"] == 1 and progress["state"] == "pending"
            with pytest.raises(RuntimeError, match="owns this target"):
                study().run()
            with pytest.raises(RuntimeError, match="owns this target"):
                proposed(profile, calls, "stock").estimate.trial.run()
        finally:
            finish.set()
        with pytest.raises(TimeoutError, match="stopped"):
            worker.result(timeout=5)
    stopped = pilot_record(profile, "main-stock")
    assert stopped and stopped["state"] == "aborted"
    assert (
        stopped["issued"] == stopped["report"]["resource_usage"]["compute_units"] == len(calls) == 1
    )
    with pytest.raises(RuntimeError, match="already aborted"):
        study().run()
    assert len(calls) == 1


INTERRUPT = """
import os,sys
from pathlib import Path
from librsi.autonomous import RSI
from librsi.tuning import Activity,Case,Pilot,TrialEstimate,prepare,prepare_pilot

root=Path(sys.argv[1])
profile=RSI.open(root)
def service(n,*,fast=0):
    with (root/'receipts').open('a') as f:
        print(n,fast,file=f)
    if fast:
        os._exit(17)
    return n
trial=prepare(service,[Case(i) for i in range(8)],space={'fast':[0,1]},profile=profile,
    run_id='work',version='v1',case_key=b'k'*32,objective='minimize work',measure=lambda v,c:{'work':v})
option=Pilot(TrialEstimate(trial,next_cost=1),cost=1,cases=[Case(100),Case(200)],setting={'fast':1})
activity=Activity()
activity.record_total('service',calls=20,elapsed_ns=10,work=400)
pilot=prepare_pilot(activity,[option],unit='work',maximum_calls=20,available=4)
try:
    pilot.run()
except RuntimeError as error:
    if 'already pending' not in str(error):
        raise
    sys.exit(18)
sys.exit(19)
"""


@pytest.mark.parametrize("mode", ["delete", "wal"])
def test_uncertain_dispatch_survives_process_exit_without_another_callback(
    tmp_path: Path, mode: str
) -> None:
    profile = RSI.open(tmp_path)
    profile.configure_journal(mode)
    for expected in (17, 18):
        result = subprocess.run(
            [sys.executable, "-B", "-c", INTERRUPT, str(tmp_path)], timeout=45, check=False
        )
        assert result.returncode == expected
        record = pilot_record(profile, "work")
        assert record and record["state"] == "pending" and record["report"] is None
        assert record["issued"] == 2 and record["confirmed"] == record["unresolved"] == 1
        assert record["observations"]["service"]["baseline"] == ({"work": 100.0},)
        assert (tmp_path / "receipts").read_text().splitlines() == ["100 0", "100 1"]


@pytest.mark.parametrize(
    "change",
    [
        "DELETE FROM tuning_pilot_rows_v1 WHERE position=0",
        "UPDATE tuning_pilot_rows_v1 SET body=replace(body,'work','miss') WHERE position=1",
        "UPDATE tuning_pilots_v1 SET seal='other'",
        "DELETE FROM splits WHERE name='stock' AND kind='families'",
        "DELETE FROM tuning_pilot_claims_v1 WHERE request=(SELECT min(request) FROM tuning_pilot_claims_v1)",
    ],
)
def test_edited_journal_or_missing_reservation_refuses_replay(tmp_path: Path, change: str) -> None:
    profile = RSI.open(tmp_path)
    calls: list[int] = []

    def new() -> PilotStudy:
        return plan(proposed(profile, calls, "stock"), proposed(profile, calls, "quotes"))

    new().run()
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        assert db.execute(change).rowcount > 0
    with pytest.raises(ValueError):
        new().run()
    assert len(calls) == 16


def test_one_local_profile_and_distinct_run_ids_required(tmp_path: Path) -> None:
    calls: list[int] = []
    profile = RSI.open(tmp_path)
    a, b = proposed(profile, calls, "stock"), proposed(profile, calls, "quotes", run="main-stock")
    with pytest.raises(ValueError, match="distinct explicit"):
        plan(a, b)
    with pytest.raises(ValueError, match="one shared"):
        plan(a, proposed(RSI.open(tmp_path / "more"), calls, "quotes"))
    assert not calls and not list(tmp_path.iterdir())


def test_resume_selected_trial_without_unrelated_activity_or_pilot_records(tmp_path: Path) -> None:
    calls: list[int] = []
    profile = RSI.open(tmp_path)
    decision = plan(proposed(profile, calls, "stock"), proposed(profile, calls, "quotes")).run()
    root = decision.report["root"]
    reopened = RSI.open(tmp_path)
    trial = proposed(reopened, calls, "stock", pilot_start=1000).estimate.trial
    for mismatch in (
        proposed(reopened, calls, "quotes"),
        proposed(reopened, calls, "stock", first=111),
    ):
        with pytest.raises(ValueError, match="selected trial"):
            resume_pilot(mismatch.estimate.trial, expected_root=root)
    with pytest.raises(ValueError, match="different pilot"):
        resume_pilot(trial, expected_root="f" * 64)
    stored = resume_pilot(trial, expected_root=root)
    assert decision.investigation and stored.investigation
    assert stored.investigation.lead == decision.investigation.lead
    assert stored.investigation.alternatives == decision.investigation.alternatives
    assert len(calls) == 16
    assert stored.run().config == {"index": 1} and len(calls) == 28
    assert resume_pilot(trial, expected_root=root).run().config and len(calls) == 28
    path = tmp_path / "bindings.sqlite"
    moved = path.with_suffix(".old")
    path.rename(moved)
    with pytest.raises(ValueError, match="missing stored target"):
        resume_pilot(trial, expected_root=root)
    assert not path.exists()


def test_failed_later_binding_cannot_claim_an_earlier_name_or_its_evidence(tmp_path: Path) -> None:
    calls: list[int] = []
    profile = RSI.open(tmp_path)
    # Pin the live version of stock and then attempt admission of a whole
    # family with a conflicting revision on its second item.
    prior = proposed(profile, calls, "stock", run="earlier")
    assert prior.estimate.trial.run().config
    calls.clear()

    def changed(n: int, *, index: Literal[0, 1] = 0) -> int:
        pytest.fail("cannot run a new implementation under an existing name")

    update = prepare(
        changed,
        rows(10),
        name="stock",
        objective="minimize work",
        measure=lambda v, c: {"work": v},
        profile=profile,
        case_key=b"shared-case-key-" * 2,
        run_id="main-stock",
        version="v2",
    )
    b = replace(prior, estimate=TrialEstimate(update, next_cost=5))
    a = proposed(profile, calls, "quotes")
    with pytest.raises(ValueError, match="target revision"):
        plan(a, b).run()
    assert not calls
    with closing(sqlite3.connect(tmp_path / "bindings.sqlite")) as db:
        assert db.execute("SELECT 1 FROM bindings WHERE name='quotes'").fetchone() is None
    assert pilot_record(profile, "main-quotes") is None
    assert plan(a, proposed(profile, calls, "stock", first=10)).run().investigation
    assert len(calls) == 16
