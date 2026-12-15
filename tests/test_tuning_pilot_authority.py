"""Exercise the boundary between pilot receipts, host authority and native admission."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Event

import pytest

from librsi.autonomous import RSI, journal
from librsi.autonomous.contracts import Request
from librsi.identity import FrozenMap, digest
from librsi.resources import Budget, Ledger
from librsi.tuning import pilot_record, resume_pilot, verify_pilot
from tests.test_tuning_pilot_journal import plan, proposed


@pytest.mark.parametrize("resume", [False, True])
def test_selected_main_requires_its_profile_at_dispatch(tmp_path: Path, resume: bool) -> None:
    calls: list[int] = []
    live = tmp_path / "live"
    archive = tmp_path / "archive"
    profile = RSI.open(live)
    decision = plan(proposed(profile, calls, "stock")).run()
    root = decision.report["root"]
    if resume:
        trial = proposed(profile, calls, "stock").estimate.trial
        decision = resume_pilot(trial, expected_root=root)
    live.rename(archive)
    with pytest.raises(ValueError, match="pilot profile"):
        decision.run()
    assert not live.exists() and len(calls) == 8

    def reopen():
        trial = proposed(RSI.open(archive), calls, "stock").estimate.trial
        return resume_pilot(trial, expected_root=root)

    paid = reopen().run()
    assert paid.config == {"index": 1}
    assert reopen().run().result.to_dict() == paid.result.to_dict()
    assert len(calls) == 20


def test_profile_object_cannot_redirect_sampling_or_handoff(tmp_path: Path) -> None:
    calls: list[int] = []
    profile = RSI.open(tmp_path / "prepared")
    study = plan(proposed(profile, calls, "stock"))
    profile.directory = tmp_path / "other"
    with pytest.raises(ValueError, match="profile directory changed"):
        study.run()
    assert not calls and not list(tmp_path.iterdir())

    profile.directory = tmp_path / "prepared"
    decision = plan(proposed(profile, calls, "stock")).run()
    profile.directory = tmp_path / "other"
    with pytest.raises(ValueError, match="profile directory changed"):
        decision.run()
    assert len(calls) == 8 and not profile.directory.exists()


@pytest.mark.parametrize("change", ["bindings", "claim", "decision"])
def test_resume_rechecks_exact_receipt_under_the_native_lease(tmp_path: Path, change: str) -> None:
    calls: list[int] = []
    profile = RSI.open(tmp_path / "live")
    root = plan(proposed(profile, calls, "stock")).run().report["root"]
    trial = proposed(profile, calls, "stock").estimate.trial
    resumed = resume_pilot(trial, expected_root=root)
    if change == "bindings":
        (profile.directory / "bindings.sqlite").rename(tmp_path / "old.sqlite")
    elif change == "claim":
        with closing(sqlite3.connect(profile.directory / "investigations.sqlite")) as db, db:
            db.execute("DELETE FROM tuning_pilot_claims_v1")
    else:
        # The replacement profile is valid and has the same native request,
        # but a different paid pilot. It cannot satisfy this approval.
        other = RSI.open(tmp_path / "other")
        study = plan(proposed(other, [], "stock", pilot_start=200))
        assert study.run().report["root"] != root
        profile.directory.rename(tmp_path / "old")
        other.directory.rename(profile.directory)
    with pytest.raises(ValueError, match="missing stored target|pilot receipt"):
        resumed.run()
    assert len(calls) == 8 and not profile.history()
    if change == "bindings":
        assert not (profile.directory / "bindings.sqlite").exists()


def test_live_claim_blocks_conflicting_targets_and_refused_attempt_bills_nothing(
    tmp_path: Path,
) -> None:
    calls: list[int] = []
    profile = RSI.open(tmp_path)
    ledger = Ledger(Budget(evaluations=4, compute_units=16))
    begun, finish = Event(), Event()

    def hold() -> None:
        begun.set()
        assert finish.wait(timeout=10)

    owner = plan(proposed(profile, calls, "stock", hook=hold))
    competitor = plan(proposed(profile, calls, "stock", hook=hold))
    assert owner.plan == competitor.plan
    with ThreadPoolExecutor(1) as pool:
        work = pool.submit(owner.run, ledger=ledger)
        try:
            assert begun.wait(timeout=5)
            with pytest.raises(RuntimeError, match="owns this target"):
                competitor.run(ledger=ledger)
            assert competitor.report and not competitor.report["observations"]
            refused = competitor.report["resource_usage"]
            assert refused["compute_units"] == refused["evaluations"] == 0
            unrelated = proposed(profile, calls, "quotes", first=200, run="main-stock")
            with pytest.raises(ValueError, match="different main request"):
                unrelated.estimate.trial.run()
            assert len(calls) == 1
        finally:
            finish.set()
        decision = work.result(timeout=5)
    billed = decision.report["resource_usage"]
    assert billed["compute_units"] == ledger.usage["compute_units"] == len(calls) == 8
    assert billed["evaluations"] == ledger.usage["evaluations"] == 2
    with pytest.raises(ValueError, match="different main request"):
        proposed(profile, calls, "stock", first=200).estimate.trial.run()
    assert len(calls) == 8
    assert decision.run().config == {"index": 1} and len(calls) == 20


def test_claim_arriving_between_preflight_and_reservation_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = RSI.open(tmp_path)
    calls: list[int] = []
    study = plan(proposed(profile, calls, "stock"))
    competitor = proposed(profile, calls, "quotes", first=200, run="main-stock")
    check = journal.check_pilot

    def interleave(
        db: sqlite3.Connection, run_id: str, request: Request, expected_root: str | None
    ) -> FrozenMap | None:
        key = check(db, run_id, request, expected_root)
        assert key is None and not db.in_transaction
        assert study.run().report["selected"] == "stock"
        return key

    with monkeypatch.context() as patch:
        patch.setattr(journal, "check_pilot", interleave)
        with pytest.raises(ValueError, match="pilot claim changed"):
            competitor.estimate.trial.run()
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db:
        assert not db.execute("SELECT 1 FROM splits WHERE name='quotes'").fetchone()
        assert not db.execute("SELECT 1 FROM runs").fetchone()
    assert len(calls) == 8
    assert study.run().run().config == {"index": 1} and len(calls) == 20


def test_aborted_retry_cannot_claim_old_charges_or_grant_main_authority(tmp_path: Path) -> None:
    calls: list[int] = []
    profile = RSI.open(tmp_path)
    ledger = Ledger(Budget(evaluations=4, compute_units=16))

    def fail_once() -> None:
        if len(calls) == 1:
            raise TimeoutError("application stopped")

    first = plan(proposed(profile, calls, "stock", hook=fail_once))
    retry = plan(proposed(profile, calls, "stock", hook=fail_once))
    with pytest.raises(TimeoutError):
        first.run(ledger=ledger)
    with pytest.raises(RuntimeError, match="already aborted"):
        retry.run(ledger=ledger)
    assert first.report and retry.report
    assert first.report["schema"] == "librsi.pilot-decision/v2"
    assert len(calls) == 1
    for meter in ("evaluations", "compute_units"):
        assert first.report["resource_usage"][meter] == ledger.usage[meter] == 1
        assert retry.report["resource_usage"][meter] == 0
    trial = proposed(profile, calls, "stock", hook=fail_once).estimate.trial
    with pytest.raises(ValueError, match="no completed pilot"):
        resume_pilot(trial, expected_root=first.report["root"])
    # The host may separately authorize this exact main request.
    assert trial.run().config == {"index": 1} and len(calls) == 13
    saved = pilot_record(profile, "main-stock")
    assert saved and saved["report"] == first.report and not saved["review"]


def test_legacy_receipts_are_verifiable_but_cannot_fund_new_work(tmp_path: Path) -> None:
    profile = RSI.open(tmp_path)
    calls: list[int] = []
    study = plan(proposed(profile, calls, "stock"))
    # Reproduce the old plan shape and group-only price with actual observations.
    fields = study.plan.to_dict()
    fields.pop("root")
    fields["schema"] = "librsi.pilot-plan/v1"
    for field in ("native_request", "grid_rank", "shared_knobs", "family_root"):
        fields["trials"]["stock"].pop(field)
    old = FrozenMap({**fields, "root": digest(fields)})
    prior = replace(study, plan=old, _state=replace(study._state, plan=old))
    report = prior.run().report
    assert report["schema"] == "librsi.pilot-decision/v1"
    saved = pilot_record(profile, "main-stock")
    assert saved and saved["review"] == ("legacy-pilot-plan",)
    assert verify_pilot(saved["plan"], saved["report"], expected_root=report["root"]) == report
    trial = proposed(profile, calls, "stock").estimate.trial
    with pytest.raises(ValueError, match="legacy-pilot-plan"):
        resume_pilot(trial, expected_root=report["root"])
    with pytest.raises(ValueError, match="legacy-pilot-plan"):
        trial.run()
    assert len(calls) == 8 and not profile.history()


def test_prior_native_collision_flags_review_without_changing_the_receipt(tmp_path: Path) -> None:
    calls: list[int] = []
    profile = RSI.open(tmp_path / "live")
    decision = plan(proposed(profile, calls, "stock")).run()
    # Simulate a writer that ignored the pilot's claim and completed another run.
    other = RSI.open(tmp_path / "other")
    assert proposed(other, [], "stock", first=120).estimate.trial.run().config
    with closing(sqlite3.connect(other.directory / "investigations.sqlite")) as original:
        prior = original.execute("SELECT * FROM runs WHERE id='main-stock'").fetchone()
    with closing(sqlite3.connect(profile.directory / "investigations.sqlite")) as db, db:
        db.execute("INSERT INTO runs VALUES(?,?,?,?)", prior)
    saved = pilot_record(profile, "main-stock")
    assert saved and saved["report"] == decision.report
    assert saved["review"] == ("conflicting-main-run",)
    offer = proposed(profile, calls, "stock")
    with pytest.raises(ValueError, match="conflicting-main-run"):
        resume_pilot(offer.estimate.trial, expected_root=decision.report["root"])
    with pytest.raises(ValueError, match="conflicting-main-run"):
        plan(offer).run()
    with pytest.raises(ValueError, match="conflicting-main-run"):
        decision.run()
    assert len(calls) == 8
