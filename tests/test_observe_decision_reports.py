"""Compare downloads with the owner's ordinary records, including visible prefixes."""

import json
from dataclasses import replace

from examples.application_opportunities import choose
from librsi.identity import digest
from librsi.observatory import Observatory
from librsi.observatory.native import Native
from librsi.observatory.opportunities import submit_opportunity
from librsi.observatory.reports import report
from librsi.observatory.service import Service
from librsi.sessions import Request, Sessions

from . import test_dsc_controller as dsc
from .test_learning_model_receipts import (
    _ACCOUNT,
    _MODEL,
    SHADOW,
    _completion,
    _open,
    _session,
    _train,
)
from .test_observe_native import _files
from .test_observe_recursion import _nested
from .test_observe_service import _client
from .test_session_routes import _host


def _key(watcher, kind):
    (entry,) = [row for row in watcher.view()["journals"] if row["kind"] == kind]
    return entry["id"]


def _download(service, key, *, through=None):
    view = service.read(key, through=through)
    route = f"/api/runs/{key}/report"
    params = {"revision": view["revision"], "through": view["seq"]}
    with _client(service) as api:
        source = api.get(route, params={**params, "style": "json"})
        downloaded = api.get(route, params=params)
        assert source.json() == view
        assert downloaded.status_code == 200
        rendered = downloaded.text
        assert rendered == report(view)
        assert view["revision"] in rendered
        assert api.get(route, params={"revision": "changed"}).status_code == 409
    return view, rendered


def test_ordinary_model_pass_download_preserves_actions_gates_and_operator_labels(tmp_path):
    path = tmp_path / "adaptive"
    path.mkdir()
    ledger, session = _session(path, _completion)
    with _open(path) as host:
        engine = _train(host, session)
        result = engine.learn("private-pass", shadow_cases=SHADOW, activate=True)
        (attempt,) = engine.history()
    before = _files(path)
    assert result.disposition == "verified"
    native = Native(path, labels={result.strategy_after.root: "Approved revision caption"})
    key = _key(native, "learning")
    with Observatory(tmp_path / "reader", readonly=True) as reader:
        service = Service(reader, native=native)
        view, text = _download(service, key)
        assert result.native.root in text and result.strategy_after.root in text
        assert "Approved revision caption" in text
        assert "active changed yes" in text and "repeated cases 2" in text
        assert "verification mode repeat" in text and "Strategy applied" in text
        assert text.count("Token debit  128") == text.count("USD debit  0.0001") == 1
        assert "usage measured" in text and "cost measured" in text
        assert digest(_MODEL) in text and "SHA-256" in text
        assert view["usage"]["tokens"] == ledger.usage["tokens"] == 128
        for word in (_ACCOUNT, _MODEL, "private-pass", "offsets", "shadow-b"):
            assert word not in text + json.dumps(view)
        for row in attempt.report()["criteria"]:
            assert f"stage {row['stage']} · role" in text
            assert f"threshold {row['threshold']:.12g} · decision {row['decision']}" in text
        for event in view["events"]:
            evidence = event["evidence"]
            if evidence.get("stage") == "selection":
                assert "Screen  basis sole-leader · winner 1" in text
                assert "Screened candidate  ordinal 1 · eligible yes · rank 1" in text
                assert evidence["handoff_root"] in text and evidence["screen_root"] in text
                before_screen = report(service.read(key, through=event["seq"] - 1))
                assert "Screened candidate" not in before_screen
                assert evidence["handoff_root"] not in before_screen
            if evidence.get("stage") == "governance":
                assert "Governance  independent review accepted" in text
                assert evidence["approval_root"] in text
            if "child" in evidence:
                assert evidence["child"]["journal"] in text
            if event["kind"] == "routing":
                assert evidence["request_root"] in text and evidence["receipt_root"] in text
        _, early = _download(service, key, through=1)
        assert "Approved revision caption" not in early
        assert "Token debit" not in early and digest(_MODEL) not in early
        assert result.native.root not in early and "active changed" not in early
        assert "No terminal decision" in early and "Missing amounts are unknown" in early
        for position in range(1, view["seq"]):
            prefix = report(service.read(key, through=position))
            assert result.native.root not in prefix
            assert "Basis for this decision" not in prefix
    assert _files(path) == before and len(session.receipts) == 1


def test_retained_model_allowance_stays_unconfirmed(tmp_path):
    def missing(call):
        raise TimeoutError("private-untrusted-detail")

    ledger, session = _session(tmp_path, missing)
    with _open(tmp_path) as host:
        engine = _train(host, session)
        assert engine.learn("private-pass", shadow_cases=SHADOW).disposition == "failed"
    watcher = Native(tmp_path)
    with Observatory(tmp_path / "reader", readonly=True) as reader:
        view = Service(reader, native=watcher).read(_key(watcher, "learning"))
    text = report(view)
    assert "Attempt 1  unconfirmed" in text
    assert "Planned panel overlap  2" in text and "repeated cases" not in text
    assert "unknown charges 1" in text and "retained allowance" in text
    assert "usage unknown" in text and "cost unknown" in text
    assert view["usage"]["tokens"] == ledger.usage["tokens"] > 0
    assert "private-" not in text and "cost measured" not in text


def test_discovery_report_preserves_prior_option_estimates_and_closing_audit(tmp_path):
    dsc.test_dsc_048_integrate(tmp_path)
    source = tmp_path / "0"
    before = _files(source)
    watcher = Native(source)
    key = _key(watcher, "session")
    with Observatory(tmp_path / "reader", readonly=True) as reader:
        service = Service(reader, native=watcher)
        view, text = _download(service, key)
        decision = view["outcome"]["evidence"]["decision"]
        assert decision["selected"]["kind"] == "acquisition"
        assert "kind acquisition · origin proposal" in text
        assert "expected gain 0.14 · quoted dollars 15" in text
        assert "Alternative  kind invention · expected gain 0.09" in text
        assert "closing audit" in text.lower() and "audit supported yes" in text
        assert "At first target hit  dollars 29" in text
        assert "Included in spending · acquisition  dollars 3" in text and "dollars  30" in text
        assert "saved active baseline" in text and "recommendation round 3" in text
        assert "new-index" not in text and "table-reference" not in text
        _, early = _download(service, key, through=view["seq"] - 1)
        assert "Actual  dollars" in early
        assert "Missing amounts are unknown" in early
        assert "recommendation round" not in early and "audit supported" not in early
        assert "quoted dollars 15" not in early and "At first target hit" not in early
    assert _files(source) == before


def test_session_stop_preserves_unsettled_charge_until_reconciled(tmp_path):
    calls: list[object] = []

    def timeout(config, cohort):
        calls.append(config)
        raise TimeoutError("private-diagnostic")

    with (
        Sessions(tmp_path, replace(_host((0.8, 0.95)), evaluate=timeout)) as session,
        Observatory(tmp_path / "viewer", readonly=True) as reader,
    ):
        session.start("private-key", Request())
        session.cancel("private-key")
        watcher = Native(tmp_path)
        service = Service(reader, native=watcher)
        key = _key(watcher, "session")
        view, pending = _download(service, key)
        assert view["outcome"] is None
        assert "Invoice  complete no · pending 1" in pending
        assert "Still reserved  dollars 8" in pending and "Actual  unknown" in pending
        assert "private-" not in pending and "reason cancelled" in pending
        session.reconcile("private-key", "search:0", {"dollars": 2})
        _, settled = _download(service, key)
        assert "Invoice  complete yes · pending 0 · failed 1" in settled
        assert "Still reserved" not in settled and "Actual  dollars 2" in settled
        assert len(calls) == 1


def test_nested_rejection_keeps_single_inclusive_bill_and_independent_target_result(tmp_path):
    result = _nested(tmp_path)
    watcher = Native(tmp_path)
    key = _key(watcher, "investigation")
    with Observatory(tmp_path / "viewer", readonly=True) as reader:
        service = Service(reader, native=watcher)
        view, text = _download(service, key)
        assert view["usage"] == result.resource_usage and "evaluations  61 of 430" in text
        assert "26 evaluations including deeper work" in text
        assert "55 evaluations including deeper work" in text
        assert "Nested bills overlap" in text
        assert "depth 2 · stop reason no-development-gain" in text
        assert "Direct alternatives  unknown" in text
        assert "qualification yes · adopted no" in text
        assert "strategy " in text and digest(result.best_candidate) in text
        assert "Basis for this decision" not in report(service.read(key, through=2))


def test_application_trial_separates_estimate_native_result_and_realized_return(tmp_path):
    with Observatory(tmp_path) as owner:
        service = Service(owner)
        key = submit_opportunity(owner, choose(), submission="private-key")
        final = owner.wait(key, timeout=10)
        view, text = _download(service, key)
        decision = final["outcome"]["evidence"]["decision"]
        assert view == final and decision["result"]["result_root"] in text
        assert text.count("Operation 1  decision selected") == 1
        assert "Panel 1 against control 1" in text
        assert "net lower 3818" in text and "total cost 3982" in text
        assert "realized impact unknown" in text and "deployment authorized no" in text
        assert "application calls 54" in text
        assert all(word not in text for word in ("uploads", "exports", "private-key"))
        plan = next(e for e in view["events"] if e["kind"] == "plan")
        _, preview = _download(service, key, through=plan["seq"])
        assert decision["decision_root"] in preview and "ranking net" in preview
        assert decision["result"]["result_root"] not in preview
        assert "net lower" not in preview and "realized impact" not in preview
        denied = submit_opportunity(owner, choose(deny=True), submission="unavailable")
        refused = report(owner.wait(denied, timeout=10))
        assert "decision not-permitted" in refused and "Projected net" not in refused


def test_previous_pilot_is_separate_from_new_application_dispatch(tmp_path):
    from librsi.tuning import prepare_pilot

    from .test_tuning_pilot import _activity, _option

    calls: list[tuple[str, int, int]] = []
    choice = prepare_pilot(
        _activity(),
        [_option("rare", calls, gain=10), _option("busy", calls, gain=1)],
        unit="work",
        available=10,
        maximum_calls=28,
    ).run()
    with Observatory(tmp_path) as owner:
        key = submit_opportunity(owner, choice, submission="pilot")
        run = owner.wait(key, timeout=10)
        pilot = next(event for event in run["events"] if "pilot" in event.get("evidence", {}))
        prior = report(owner.read(key, through=pilot["seq"]))
        full = report(run)
    assert "Earlier pilot usage outside this trial  compute_units 16" in prior
    assert "No resource totals recorded" in prior
    assert "compute_units  12" in full and "compute_units  28" not in full
    assert len(calls) == 28 and "rare" not in full and "busy" not in full


def test_complete_round_history_matches_each_decision_and_omits_protected_scores(tmp_path):
    source = tmp_path / "long"
    host = _host((0.8, 0.99, 0.751983, 0.97, 0.94, 0.87, 0.92, 0.88, 0.91, 0.94))
    with Sessions(source, host) as runs:
        result = runs.start("private-session", Request())
        original = runs.replay("private-session")
        account, receipts = runs.store.snapshot("private-session")
    before = _files(source)
    watcher = Native(source)
    key = _key(watcher, "session")
    with Observatory(tmp_path / "reader", readonly=True) as reader:
        service = Service(reader, native=watcher)
        view, text = _download(service, key)
        history = view["events"][-1]["round_history"]
        decision = view["outcome"]["evidence"]["decision"]
        assert history["schema"] == "librsi.session-rounds/v1"
        assert [row["round"] for row in decision["history"]] == [1, 5, 6, 7, 8, 9]
        assert decision["recommendation_round"] == 1
        assert history["audits"] == [{"round": 1, "step": 27}]
        assert receipts[26]["action_id"] == "audit:0" and receipts[26]["actual"]["dollars"] == 1
        assert original["invoice"]["spent"] == result["spent"] == view["usage"] == {"dollars": 90}
        steps = []
        for n, (row, actual, saved) in enumerate(
            zip(history["rows"], account["state"]["rounds"], original["decisions"], strict=True), 1
        ):
            assert row["round"] == n
            assert row["development_gain"] == actual["search"]["gain"]
            assert row["qualified"] == actual["qualified"] == (n != 2)
            assert row["target_met"] == actual["target_met"]
            assert saved["candidate"] == digest(actual["config"])
            assert row["charges"]["dollars"] == (9 if n == 2 else 10)
            for stage, step in row["receipt_steps"].items():
                steps.append(step)
                assert receipts[step - 1]["action_id"] == actual[stage + "_action"]
                assert view["events"][step - 1]["seq"] == step
            assert f"Round {n}  kind search" in text
        assert sorted(steps) == list(range(1, 27))
        assert "Saved comparisons  9 of 9 rounds" in text
        assert "Receipts by step  search 4 · confirmation 5" in text
        assert "Audit of round 1  Receipt at step 27" in text
        assert "confirmation rejected" in text
        for private in ("0.751983", "private-session", receipts[0]["invoice"]):
            assert private not in text and private not in json.dumps(view)
        prefix, earlier = _download(service, key, through=27)
        assert "round_history" not in json.dumps(prefix)
        assert "Saved comparisons" not in earlier and "Receipts by step" not in earlier
    assert _files(source) == before
