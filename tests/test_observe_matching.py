"""Derive the explanation from actual Discovery trials and closing invoices."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from librsi.observatory import _matching_demo as matching
from librsi.observatory._matching import Catalog
from librsi.observatory.catalog import demo
from librsi.observatory.contracts import Context, Document
from librsi.observatory.lessons import guidance
from librsi.observatory.native import Native
from librsi.observatory.supervisor import Cancelled, Observatory
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.sessions import Sessions
from librsi.sessions.store import SessionStore


def _unexpected() -> None:
    pytest.fail("Reopening must not call the investigator")


def test_matched_probes_real_invoices_and_reversed_closing_check(tmp_path: Path) -> None:
    events: list[Document] = []
    task = demo("matching")
    assert task is matching.DEMO and "simulated" in guidance()[task.key]["boundary"]
    assert task.limits == dict(evaluations=576, scenario_usd=12, cost_usd=0, model_calls=0)
    outcome = task.run(Context("check", tmp_path, events.append, lambda: None))
    assert outcome.decision == "hold" and outcome.active == outcome.baseline
    assert outcome.usage == dict(evaluations=480, scenario_usd=4, cost_usd=0, model_calls=0)
    assert not outcome.evidence["adopted"]
    public = json.dumps([events, outcome.to_dict()])
    assert all(
        word not in public for word in ("SUP", "ITEM-", "line-", "supplier-index", str(tmp_path))
    )
    findings = [e for e in events if e["kind"] == "finding"]
    assert [e["sample"]["value"] if e["sample"] else None for e in findings] == [6, 6, None, 0]
    assert [e["disposition"] for e in findings] == ["audit-supported"] * 2 + ["hold"] * 2
    assert [e["usage"]["evaluations"] for e in findings] == [144, 288, 336, 480]
    assert [e["usage"]["scenario_usd"] for e in findings] == [2, 2, 2, 4]
    rows = {e["evidence"]["mix"]: e["evidence"] for e in findings}
    assert set(rows) == {"aliases", "format", "unreadable", "shift"}
    assert len({r["provenance"]["menu"] for r in rows.values()}) == 1
    assert len({r["provenance"]["plan"] for r in rows.values()}) == 4
    for mix, row in rows.items():
        assert outcome.evidence["runs"][mix] == {
            k: v for k, v in row.items() if k not in ("decision", "provenance")
        }
        assert row["cases"] == 12 and row["baseline_correct"] == 4
        assert row["probe_evaluations"] == 48
        assert not row["adopted"]
        catalog = Catalog(mix, _unexpected)
        path = tmp_path / mix
        reader = Native(path)
        [item] = reader.view()["journals"]
        decision = row["decision"]
        assert reader.read(item["id"])["events"][-1]["evidence"]["decision"] == decision
        assert decision["saved_active"] == "baseline" and decision["diagnostic_rounds"] == 2
        assert all(not step["qualified"] for step in decision["history"][:2])
        with Sessions(path, catalog.registration(), clock=lambda: 2) as session:
            invoice = session.replay("matching")["invoice"]
            token, receipts = session.store.snapshot("matching")
        assert invoice["root"] == row["provenance"]["invoice"] and invoice["complete"]
        assert invoice["spent"] == decision["invoice"]["spent"]
        assert token["spent"]["evaluations"] == row["evaluations"]
        assert [r["actual"] for r in receipts[:2]] == [dict(evaluations=24)] * 2
        if mix == "unreadable":
            assert row["method"] == "none" and row["audit"] is None
            assert all(p["correct"] == 4 and p["gain"] == 0 for p in row["probes"].values())
            assert decision["reason"] == "search_exhausted"
            assert len(receipts) == 2 and not row["acquisition"]
            continue
        trial, [other] = decision["selected"], decision["alternatives"]
        assert trial["basis"] == "matched_development" and trial["expected_gain"] == 0.5
        assert other["expected_gain"] == pytest.approx(2 / 12)
        assert row["probes"][row["method"]] == dict(correct=10, gain=0.5)
        assert decision["history"][-1]["confirmation"] == "qualified"
        assert decision["history"][-1]["verification"] == "qualified"
        assert decision["target_met"]
        assert row["audit"] == dict(
            baseline=4, correct=4 if mix == "shift" else 10, cases=12, supported=mix != "shift"
        )
        assert decision["audit_supported"] == row["audit"]["supported"]
        acquired = [r for r in receipts if r["stage"] == "acquisition"]
        if mix == "format":
            assert row["method"] == "normalize" and trial["kind"] == "implementation"
            assert other["kind"] == "acquisition" and other["quoted_dollars"] == 3
            assert not acquired and row["acquisition"] is None
        else:
            assert row["method"] == "aliases" and trial["kind"] == "acquisition"
            assert other["kind"] == "implementation" and other["quoted_dollars"] == 0
            [answer] = acquired
            assert answer["actual"] == dict(dollars=2) and trial["quoted_dollars"] == 3
            assert answer["result"]["reference"] == catalog.index
            assert row["acquisition"] == dict(checked=True, entries=48)
    base, shift = rows["aliases"], rows["shift"]
    assert base["decision"]["history"] == shift["decision"]["history"]
    assert base["provenance"]["development"] == shift["provenance"]["development"]
    assert base["provenance"]["closing"] != shift["provenance"]["closing"]


def test_same_label_with_swapped_invoice_lines_changes_the_trial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Keep the session name, supplied menu, objective, prices and inquiry fixed.
    def swap(mix, checkpoint):
        catalog = Catalog(mix, checkpoint)
        catalog.cohorts = Catalog("format", checkpoint).cohorts
        return catalog

    monkeypatch.setattr(matching, "Catalog", swap)
    ctx = Context("test", tmp_path, lambda _: None, lambda: None)
    row = matching._investigate(ctx, "aliases", {})
    assert row["method"] == "normalize" and row["scenario_usd"] == 0
    assert row["decision"]["selected"]["kind"] == "implementation"
    assert row["probes"]["aliases"]["correct"] == 6
    assert row["audit"]["correct"] == 10


def test_no_free_alias_table_or_uncapped_price_lookups() -> None:
    host = Catalog("aliases", lambda: None)
    ledger = Ledger(Budget(evaluations=1))
    panel = host.cohorts.audits[0]
    with pytest.raises(PermissionError, match="preview"):
        host.evaluate({"rule": "preview"}, panel, ledger=ledger)
    for data in (None, {"reference": "another-table"}):
        with pytest.raises(PermissionError, match="matching catalog"):
            host.evaluate({"rule": "aliases"}, panel, ledger=ledger, information=data)
    with pytest.raises(PermissionError, match="unauthorized"):
        host.evaluate(
            {"rule": "exact"}, panel, ledger=ledger, information={"reference": host.index}
        )
    assert host.evaluations == 0
    with pytest.raises(BudgetExceeded):
        host.evaluate({"rule": "exact"}, panel, ledger=ledger)
    assert host.evaluations == 1 and host.audit == {}


def test_changed_returned_price_invalidates_recount_without_losing_charges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    check = Catalog.check_audit

    def change(host, method):
        returned = host.audit[method]
        returned[next(iter(returned))] = -1
        return check(host, method)

    monkeypatch.setattr(Catalog, "check_audit", change)
    events: list[Document] = []
    with pytest.raises(ValueError, match="Recount differs"):
        matching.run(Context("test", tmp_path, events.append, lambda: None))
    assert all(e["kind"] != "finding" for e in events)
    assert events[-1]["evidence"]["settled"] == dict(evaluations=144, scenario_usd=2)
    assert events[-1]["evidence"]["complete"] and events[-1]["disposition"] == "hold"


def test_cancel_after_acquisition_keeps_probes_and_pending_floor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = Catalog("aliases", lambda: None)

    def stop() -> None:
        if host.evaluations == 53:
            raise Cancelled

    host.checkpoint = stop
    monkeypatch.setattr(matching, "Catalog", lambda *args: host)
    events: list[Document] = []
    with pytest.raises(Cancelled):
        matching.run(Context("test", tmp_path, events.append, stop))
    with SessionStore(tmp_path / "aliases" / "sessions.sqlite") as store:
        token, receipts = store.snapshot("matching")
    assert token["status"] == "cancelled" and not (tmp_path / "format").exists()
    assert receipts[-1]["status"] == "dispatched" and receipts[-1]["actual"] is None
    assert receipts[-1]["minimum"] == dict(evaluations=5)
    checkpoint = events[-1]
    assert checkpoint["kind"] == "checkpoint" and checkpoint["disposition"] == "hold"
    assert checkpoint["evidence"] == dict(
        settled=dict(evaluations=48, scenario_usd=2),
        pending_minimum=dict(evaluations=5),
        reserved=dict(evaluations=24, scenario_usd=0),
        pending=1,
        complete=False,
    )
    assert checkpoint["usage"] == dict(evaluations=53, scenario_usd=2, cost_usd=0, model_calls=0)


def test_demo_reopens_without_host_or_changes_to_live_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with Observatory(tmp_path) as observer:
        ref = observer.submit(matching.DEMO, mode="demo", submission="first")
        report = observer.wait(ref, timeout=30)
        assert report["state"] == "completed"
        assert report["outcome"]["evidence"]["runs"]["shift"]["audit"]["supported"] is False
        assert observer.submit(matching.DEMO, mode="demo", submission="first") == ref
    monkeypatch.setattr(Catalog, "evaluate", lambda *a, **kw: _unexpected())
    with Observatory(tmp_path, readonly=True) as reader:
        from librsi.observatory.reports import report as as_text

        assert reader.read(ref) == report
        text = as_text(report)
        assert text.count("Controller  workflow discovery") == 4
        assert text.count("Closing recount  ") == 3
        assert "target met yes" in text and "audit supported no" in text
        assert "No closing audit linked to a recommendation." in text
        assert text.count("probe evaluations 48") == 4
        first, *_, last = [e for e in report["events"] if e["kind"] == "finding"]
        early = as_text(reader.read(ref, through=first["seq"]))
        assert "All dollar amounts in this example are simulated" in early
        assert "audit supported no" not in early
        assert last["evidence"]["provenance"]["closing"] in text
        assert last["evidence"]["provenance"]["closing"] not in early
        assert not reader.history(mode="live")
        assert reader.history(mode="demo")[0]["usage"] == report["usage"]
