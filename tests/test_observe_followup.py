"""Host-published historical evidence must never dispatch the application."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event, current_thread
from typing import Any, Literal

import pytest

from examples.observatory_followup import run_studies
from librsi.autonomous import RSI, ImpactPolicy
from librsi.identity import FrozenMap, digest
from librsi.observatory import Observatory
from librsi.observatory.contracts import canonical
from librsi.observatory.followup import publish_followup
from librsi.observatory.journal import Conflict
from librsi.observatory.opportunities import submit_opportunity
from librsi.resources import Cancelled
from librsi.tuning import Activity, Case, FollowUp, PricedAdvice, TrialEstimate, prepare, prioritize


def _review(
    owner: Observatory,
    *,
    later: Callable[[], None] | None = None,
    revision: Callable[[], str] | None = None,
    panels: int = 1,
    retain: bool = True,
    profile: Path | None = None,
    unpriced: bool = False,
    mode: Literal["each", "batch", "fixed"] = "each",
) -> FollowUp:
    counts: list[int] = []

    def app(n: int, *, chunk: Literal[1, 2, 4] = 1) -> int:
        if later and n >= 4000:
            later()
        counts.append(120 // chunk)
        return n

    def sample(first: int) -> dict[str, list[Case]]:
        return {
            f"private-panel-{i}": [Case(x, x) for x in (first + i * 2, first + i * 2 + 1)]
            for i in range(panels)
        }

    activity = Activity()
    activity.record_total("private-app", calls=10, elapsed_ns=500, work=1200)
    policy = ImpactPolicy(
        uses=500,
        value_per_unit=1,
        compute_unit_cost=1,
        cost_per_second=1 if profile else 0,
        controls={"private-fix": {"chunk": 2}},
    )
    trial = prepare(
        app,
        [Case(n, n) for n in range(8)],
        verification=None if unpriced else sample(1000),
        name="private-app",
        objective="minimize work",
        measure=lambda x, _: {"work": counts[-1]},
        impact=None if unpriced else policy,
        profile=RSI.open(profile) if profile else None,
        version="private-version",
        run_id="private-native",
        case_key=b"test-only-" * 4,
    )
    decision = prioritize(
        activity,
        [TrialEstimate(trial, next_cost=1)],
        available=50,
        unit="work",
        current_revision=revision,
    )
    source = submit_opportunity(owner, decision, submission="private-source")
    assert owner.wait(source, timeout=15)["outcome"]["decision"] == "recommend"
    return trial.prepare_followup(
        sample(4000), mode=mode, retain_measurements=retain, impact=policy if unpriced else None
    )


def _save(owner: Observatory, review: FollowUp | PricedAdvice, key: str) -> dict[str, Any]:
    run = publish_followup(
        owner, review, submission=key, source_submission="private-source", disclose=lambda: True
    )
    record = owner.wait(run, timeout=15)
    assert record["state"] == "completed"
    assert record["usage"] == {} and not record["plan"]["limits"]
    assert "private-" not in json.dumps(record)
    return record


def test_real_sql_observations_costed_against_existing_and_direct_controls(tmp_path: Path) -> None:
    supported, held = run_studies(tmp_path)
    with pytest.raises(ValueError, match="empty"):
        run_studies(tmp_path)
    with Observatory(tmp_path, readonly=True) as reader:
        assert not reader.history(mode="demo") and len(reader.history(mode="live")) == 4
        for study, later, calls, total in ((supported, 376, 24, 1140), (held, 416, 32, 1188)):
            source = reader.read(study["source"])
            saved = reader.read(study["run"])
            summary = source["outcome"]["evidence"]["decision"]
            body = saved["outcome"]["evidence"]["decision"]
            assert body.pop("root") == digest(body) == study["root"]
            assert body["summary_root"] == summary["root"]
            assert body["source_revision"] == source["revision"]
            assert body["source_root"] == summary["result"]["result_root"]
            assert body["decision_root"] == summary["decision_root"]
            assert body["forecast"] == dict(
                ordinal=1,
                unit="work",
                next_cost=1412,
                marginal_gain_per_use=6.25,
                future_uses=512,
                expected_net=1788,
                ranking_net=1788,
            )
            assert body["original"]["total_cost"] == 62
            assert body["original"]["worst"]["mean"] == 3
            assert body["original"]["usage"]["compute_units"] == 54
            assert body["followup"]["extra_cost"] == study["initial_reads"] == 678
            assert body["followup"]["prior_cost"] == 740
            assert body["followup"]["usage"]["compute_units"] == calls
            assert body["account"]["extra_cost"] == study["fresh_reads"] == later
            assert body["account"]["total_cost"] == total and not saved["usage"]
            assert body["verification"] == "recomputed" and not body["deployment_authorized"]
            assert body["realized_impact"] is None
            initial, registered, *more = body["comparisons"]
            assert (initial["baseline"], initial["candidate"], initial["mean"]) == (33, 5, 28)
            assert (registered["original_control"], registered["mean"]) == (1, 4)
            if study is supported:
                assert body["reason"] == "supported" and not more
                assert registered["priced"]["lower"] == study["worst"]["lower"] == 610
                assert body["account"]["first_passing_use"] == 326
            else:
                assert body["reason"] == "hold" and len(more) == 1
                direct = more[0]
                assert direct["kind"] == "setting" and direct["original_control"] is None
                assert direct["ties"] == 8 and "insufficient-effect" in direct["reasons"]
                assert direct["priced"]["upper"] == study["worst"]["lower"] == -1438


def test_requires_disclosure_including_the_worker_and_never_repeats_work(tmp_path: Path) -> None:
    main = current_thread()
    waiting, answered = Event(), Event()
    counts: list[int] = []
    with Observatory(tmp_path) as owner:
        check = _review(owner, later=lambda: counts.append(1))
        check.run()
        price = check.account()
        before = len(counts)

        def revoked() -> bool:
            if current_thread() is main:
                return True
            waiting.set()
            assert answered.wait(5)
            raise PermissionError("private-withdrawal")

        def send(disclose: Callable[[], bool]) -> str:
            return publish_followup(
                owner,
                price,
                source_submission="private-source",
                submission="private-key",
                disclose=disclose,
            )

        with pytest.raises(PermissionError):
            send(lambda: False)
        assert len(owner.history()) == 1
        run = send(revoked)
        try:
            assert waiting.wait(5)
            assert not owner.read(run)["outcome"]
        finally:
            answered.set()
        result = owner.wait(run, timeout=10)
        assert result["state"] == "failed" and result["events"][-1]["reason"] == "permission"
        assert not result["outcome"] and not any(e.get("evidence") for e in result["events"])
        assert "private-" not in json.dumps(result) and price.report["root"] not in json.dumps(
            result
        )
        assert send(lambda: True) == run
        assert owner.read(run) == result and len(counts) == before == 6
    with Observatory(tmp_path, readonly=True) as reader, pytest.raises(PermissionError):
        _save(reader, price, "private-write")


def test_pending_and_cancelled_callback_preserve_uncertainty_and_first_debit(
    tmp_path: Path,
) -> None:
    waiting, answered = Event(), Event()

    def pause() -> None:
        waiting.set()
        assert answered.wait(10)

    with Observatory(tmp_path) as owner, ThreadPoolExecutor(max_workers=1) as pool:
        check = _review(owner, later=pause)
        with pytest.raises(ValueError, match="reservation"):
            _save(owner, check, "before")
        task = pool.submit(check.run)
        try:
            assert waiting.wait(5)
            first = _save(owner, check, "during")
            running = first["outcome"]["evidence"]["decision"]
            assert running["reason"] == "pending" and running["censored"]
            assert running["followup"]["usage"] is None and running["report_root"] is None
            assert running["followup"]["maximum_calls"] == 6
            check.cancel()
        finally:
            answered.set()
        with pytest.raises(Cancelled):
            task.result(timeout=10)
        with pytest.raises(Conflict):
            _save(owner, check, "during")
        final = _save(owner, check, "after")
        stopped = final["outcome"]["evidence"]["decision"]
        assert owner.read(first["id"]) == first
        assert stopped["state"] == "aborted" and stopped["reason"] == "cancelled"
        assert stopped["verification"] == "incomplete" and stopped["censored"]
        assert stopped["followup"]["usage"]["compute_units"] == 1
        assert stopped["followup"]["total_cost"] is None and not stopped["comparisons"]
        assert final["outcome"]["decision"] == "hold"


def test_repricing_requires_separate_bound_publication_and_only_adds_holds(tmp_path: Path) -> None:
    with Observatory(tmp_path) as owner:
        check = _review(owner, retain=False, mode="fixed")
        check.run()
        first = _save(owner, check, "initial")
        cheap = check.account()
        dear = check.account(extra_per_use_cost=31)
        assert cheap.report["accepted"] and not dear.report["accepted"]
        unpriced = first["outcome"]["evidence"]["decision"]
        assert unpriced["reason"] == "unpriced" and unpriced["account"] is None
        assert unpriced["mode"] == "fixed" and unpriced["followup"]["lookups"] == 0
        assert unpriced["verification"] == "native-only"
        assert first["outcome"]["decision"] == "hold"
        supported = _save(owner, cheap, "costed")
        assert _save(owner, cheap, "costed") == supported
        with pytest.raises(Conflict):
            publish_followup(
                owner,
                cheap,
                submission="different",
                source_submission="costed",
                disclose=lambda: True,
            )
        with pytest.raises(Conflict):
            _save(owner, dear, "costed")
        held = _save(owner, dear, "higher")
        row = held["outcome"]["evidence"]["decision"]["comparisons"][-1]
        assert row["projection"]["clears_net"] and not row["priced"]["clears_net"]
        assert "additional-cost" in row["reasons"]
        assert owner.read(supported["id"]) == supported
        assert owner.read(first["id"]) == first


@pytest.mark.parametrize("state", ["stale", "denied", "cancelled", "unconfirmed"])
def test_historical_positive_result_never_claims_current_authority(
    tmp_path: Path, state: str
) -> None:
    changed = False

    def revision() -> str:
        if changed and state == "denied":
            raise PermissionError("private-client")
        if changed and state == "unconfirmed":
            raise RuntimeError("private-unknown")
        return "private-replaced" if changed else "private-first"

    with Observatory(tmp_path) as owner:
        check = _review(owner, revision=revision, mode="batch")
        check.run()
        price = check.account()
        assert price.report["accepted"]
        if state == "cancelled":
            check.cancel()
        changed = True
        saved = _save(owner, price, "record")
        assert saved["outcome"]["decision"] == "hold"
        decision = saved["outcome"]["evidence"]["decision"]
        assert decision["freshness"] == decision["reason"] == state
        assert decision["account"]["accepted"] and not decision["deployment_authorized"]
        assert decision["mode"] == "batch" and decision["followup"]["lookups"] == 2


def test_reject_unknown_source_changed_summary_or_rehashed_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with Observatory(tmp_path) as owner:
        check = _review(owner)
        check.run()
        price = check.account()
        with pytest.raises(ValueError, match="Missing"):
            publish_followup(
                owner, price, submission="key", source_submission="missing", disclose=lambda: True
            )
        read = owner.read

        def changed(run_id: str) -> dict[str, Any]:
            original = read(run_id)
            original["outcome"]["evidence"]["decision"]["candidates"][0]["next_cost"] = 999
            return original

        with monkeypatch.context() as patch:
            patch.setattr(owner, "read", changed)
            with pytest.raises(ValueError, match="changed"):
                _save(owner, price, "tampered")
        forged = price.report.to_dict()
        del forged["root"]
        forged["accepted"] = False
        object.__setattr__(price, "report", FrozenMap(dict(forged, root=digest(forged))))
        with pytest.raises(ValueError, match="final price"):
            _save(owner, price, "repriced")
        assert len(owner.history()) == 1


def test_page_order_bounds_redaction_and_full_digests(tmp_path: Path) -> None:
    with Observatory(tmp_path) as owner:
        check = _review(owner, panels=20)
        check.run()
        saved = _save(owner, check.account(), "large")
        decision = saved["outcome"]["evidence"]["decision"]
        source = owner.read(decision["source_run"])["outcome"]["evidence"]
        assert source["page_counts"]["comparisons"] == decision["comparison_count"] == 40
        assert len(canonical(saved["outcome"]["evidence"])) <= 16384
        assert len(decision["comparisons"]) <= 4
        rows: list[dict[str, Any]] = []
        for event in saved["events"]:
            data = event.get("evidence", {})
            assert len(canonical(data)) <= 16384
            if page := data.get("followup_page"):
                assert page["root"] == decision["root"] and page["offset"] == len(rows)
                assert page["total"] == 40
                rows.extend(page["rows"])
        assert len(rows) == 40 and rows[-1]["panel"] == 20
        decision["comparisons"] = rows
        assert decision.pop("root") == digest(decision)

        def stop_after_first_page() -> bool:
            latest = owner.read(owner.history(mode="live")[0]["id"])
            # The previous publication remains immutable when checking a new request.
            return latest["id"] == saved["id"] or not any(
                e.get("evidence", {}).get("followup_page") for e in latest["events"]
            )

        limited = publish_followup(
            owner,
            check.account(),
            source_submission="private-source",
            submission="withheld",
            disclose=stop_after_first_page,
        )
        stopped = owner.wait(limited, timeout=10)
        assert stopped["state"] == "failed" and not stopped["outcome"]
        assert stopped["events"][-1]["reason"] == "permission"
        sent = [e for e in stopped["events"] if e.get("evidence", {}).get("followup_page")]
        assert len(sent) == 1 and len(sent[0]["evidence"]["followup_page"]["rows"]) < 40


def test_durable_invoice_is_read_without_updates_and_corruption_blocks_release(
    tmp_path: Path,
) -> None:
    profile = tmp_path / "private-profile"
    workspace = tmp_path / "host"
    with Observatory(workspace) as owner:
        check = _review(owner, profile=profile)
        report = check.run()
        priced = check.account(extra_per_use_cost=0.25)
    ledger = profile / "investigations.sqlite"
    before = ledger.read_bytes()
    with Observatory(workspace) as owner:
        saved = _save(owner, priced, "price")
        record = saved["outcome"]["evidence"]["decision"]
        assert (
            record["report_root"] == report["root"]
            and record["account_root"] == priced.report["root"]
        )
        assert record["account"]["followup_seconds"] >= record["account"]["charged_seconds"]
        assert ledger.read_bytes() == before
        with closing(sqlite3.connect(ledger)) as db, db:
            db.execute("UPDATE tuning_followups_v1 SET root='untrusted'")
        with pytest.raises(ValueError, match="integrity"):
            _save(owner, priced, "new")
        assert owner.read(saved["id"]) == saved and len(owner.history()) == 2


def test_later_first_pricing_does_not_rewrite_the_original_control_family(tmp_path: Path) -> None:
    with Observatory(tmp_path) as owner:
        check = _review(owner, unpriced=True)
        check.run()
        saved = _save(owner, check.account(), "later")
        verdict = saved["outcome"]["evidence"]["decision"]
        assert verdict["original"]["total_cost"] is None and verdict["original"]["worst"] is None
        assert verdict["followup"]["prior_cost"] == verdict["original"]["usage"]["compute_units"]
        original, added = verdict["comparisons"]
        assert original["kind"] == "baseline" and added["kind"] == "setting"
        assert added["original_control"] is None and added["mean"] == 30
