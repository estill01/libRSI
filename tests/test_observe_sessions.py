"""The operator sees only checked decisions from the saved session controller."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.discovery import DiscoveryClient
from librsi.observatory.native import Native
from librsi.sessions import Policy, Request, Route, Sessions
from tests import test_dsc_controller as dsc
from tests.test_session_routes import _host

_PRIVATE = "private-host-identity"


def _read(path: Path):
    native = Native(path)
    [item] = native.view()["journals"]
    record = native.read(item["id"])
    assert record["steps"] == item["steps"]
    assert _PRIVATE not in json.dumps(record)
    return record, record["events"][-1]["evidence"]["decision"]


def test_three_discovery_outcomes_from_dsc_048(tmp_path):
    # Reuse the actual controller run and its original assertions about plans,
    # generated proposals, audits, active state and settlement in all three arms.
    dsc.test_dsc_048_integrate(tmp_path)
    for i, (kind, spent, other) in enumerate(
        [("acquisition", 30, "invention"), ("invention", 27, "acquisition"), ("probe", 16, None)]
    ):
        path = tmp_path / str(i)
        before = {file: file.read_bytes() for file in path.iterdir() if file.is_file()}
        record, decision = _read(path)
        assert {file: file.read_bytes() for file in path.iterdir() if file.is_file()} == before
        assert decision["workflow"] == "discovery"
        assert decision["diagnostic_rounds"] == 2
        assert decision["selected"]["kind"] == kind
        assert decision["invoice"]["spent"] == record["usage"] == {"dollars": spent}
        assert decision["invoice"]["complete"]
        if other:
            assert decision["forecast"]["status"] == "unavailable"
            assert decision["forecast"]["gain"] is None
        else:
            assert decision["forecast"]["reason"] == "no_spend"
            assert decision["forecast"]["status"] == "current"
            assert decision["forecast"]["gain"] == 0
        assert decision["saved_active"] == "baseline"
        assert decision["target_met"] == decision["audit_supported"] == (i < 2)
        if other:
            assert decision["reason"] == "target_reached"
            assert decision["recommendation_round"] == decision["first_hit_round"] == 3
            assert decision["first_hit_usage"]["dollars"] == spent - 1
            assert decision["eligible_count"] == 2
            assert decision["selected"]["origin"] == "proposal"
            assert decision["selected"]["basis"] == "matched_development"
            assert decision["selected"]["level"] == ("parameter" if i == 0 else "architecture")
            assert decision["selected"]["expected_gain"] == pytest.approx(0.14)
            assert decision["development"]["gain"] == pytest.approx(0.14)
            [alternative] = decision["alternatives"]
            assert alternative["kind"] == other
            assert alternative["expected_gain"] == pytest.approx(0.09)
        else:
            assert decision["reason"] == "search_exhausted"
            assert decision["recommendation_round"] is decision["first_hit_usage"] is None
            assert decision["alternatives"] == []
        if i == 0:
            assert decision["selected"]["quoted_dollars"] == 15
            assert decision["invoice"]["by_stage"]["acquisition"] == {"dollars": 3}
        encoded = json.dumps(record)
        for value in (
            "new-index",
            "table-reference",
            "variant",
            "buy",
            "procedure",
            "reformulate",
            "owner",
        ):
            assert value not in encoded
        # All outcome information belongs to the final checkpoint, even
        # though the latest receipt for each action is independently visible.
        prefix = Native(path).read(record["id"], through=record["steps"] - 1)
        assert all("decision" not in event["evidence"] for event in prefix["events"])
        assert not any(prefix[k] for k in ("verified", "active", "usage", "limits", "approved"))


def test_registered_read_decision_card_agrees_without_loading_host(tmp_path, monkeypatch):
    app = DiscoveryClient(tmp_path, {"app": dsc._activation()})
    request = Request()
    plan = app.preview("app", request)
    app.run("app", request, request_id="once", plan_root=plan["root"])
    report = app.report("app", "once")
    card = report["review"]

    def denied(*args, **kwargs):
        pytest.fail("watch must not initialize the controller or issue a callback")

    monkeypatch.setattr(Sessions, "__init__", denied)
    record, view = _read(tmp_path)
    assert view["reason"] == report["reason"]
    assert view["first_hit_usage"] == card["milestone"]["cost"]
    assert view["target_met"] == card["milestone"]["met"]
    assert view["invoice"]["spent"] == card["spent"]
    assert view["invoice"]["by_stage"] == card["by_stage"]
    assert view["invoice"]["pending"] == len(card["pending"])
    assert "depth" not in json.dumps(record)


def test_host_records_local_approval_without_exposing_it_or_renewing_it(tmp_path):
    from librsi.exchange.bridge import MeasurementProgress
    from tests.test_exchange_bridge import Study, permission

    study = Study(tmp_path)
    progress = MeasurementProgress()
    observed = study.trial(progress=progress)
    settled = progress.snapshot()
    assert observed.gain == pytest.approx(0.36)
    assert settled.returned == settled.prepaid_evaluations == 512
    assert settled.withdrawn is False
    with pytest.raises(PermissionError):
        study.bind()
    approval = study.approve()
    bound = study.bind()
    assert permission(bound)
    path = tmp_path / "receiving-app"
    with Sessions(path, bound) as runs:
        report = runs.start(_PRIVATE, Request())
        [intent] = runs.replay(_PRIVATE)["decisions"]
    assert intent["policy"]["approval"] == approval
    assert intent["policy"]["choice"] == "reuse"
    record, decision = _read(path)
    assert decision["advice_counts"] == {"exchange": 1}
    assert decision["invoice"]["spent"] == report["spent"]
    assert decision["history"][0]["advice"] == intent["policy"]["source"] == "exchange"
    assert decision["audit_supported"] and decision["saved_active"] == "baseline"
    for protected in (approval, study.root, "reuse", "variant"):
        assert protected not in json.dumps(record)
    study.journal.revoke("paired", reason=_PRIVATE)
    assert not permission(bound)
    with pytest.raises(PermissionError):
        study.approve()
    assert _read(path)[1] == decision  # historical evidence only
    assert progress.snapshot() == settled  # counters at loop exit
    with Sessions(tmp_path / "revoked", study.bind()) as runs:
        assert runs.start(_PRIVATE, Request())["rounds"][0]["method"] == "current"
    _, fallback = _read(tmp_path / "revoked")
    assert fallback["advice_counts"] == {} and fallback["history"][0]["advice"] is None


def test_host_can_distinguish_a_qualified_learned_policy_from_exchange(tmp_path):
    from tests import test_dsc_learning as learning

    # Fit, qualify, approve, run and inspect the stored development episode.
    learning.test_zero_dollar_session_consumes_the_pinned_revision(tmp_path)
    record, decision = _read(tmp_path / "local")
    assert decision["advice_counts"] == {"learned_policy": 1}
    [row] = decision["history"]
    assert row["advice"] == "learned_policy"
    assert row["development_gain"] == pytest.approx(0.16)
    assert row["confirmation"] == row["verification"] == "qualified"
    assert row["qualified"] and row["target_met"] and not row["learning_withheld"]
    assert "shape" not in json.dumps(record) and "smooth" not in json.dumps(record)


def test_history_shows_failed_confirmation_without_releasing_direct_scores(tmp_path):
    with Sessions(tmp_path, _host((0.8, 0.751983, 0.96))) as runs:
        runs.start(_PRIVATE, Request())
    record, decision = _read(tmp_path)
    rejected, accepted = decision["history"]
    assert rejected["development_gain"] == pytest.approx(0.12)
    assert not rejected["qualified"] and rejected["confirmation"] == "rejected"
    assert rejected["verification"] is None
    assert accepted["confirmation"] == accepted["verification"] == "qualified"
    assert decision["recommendation_round"] == accepted["round"] == 2
    first, second = record["events"][-1]["round_history"]["rows"]
    assert first["receipt_steps"] == {"search": 1, "confirmation": 2}
    assert first["charges"] == {"dollars": 9} and second["charges"] == {"dollars": 10}
    assert "0.751983" not in json.dumps(record)


def test_protected_overlap_withholds_the_development_comparison(tmp_path):
    from tests import test_exchange_lineage as lineage

    lineage.test_protected_exchange_panel_withholds_automatic_retraining(tmp_path)
    record, protected = _read(tmp_path / "reused")
    assert protected["history"][0]["learning_withheld"]
    assert protected["history"][0]["development_gain"] is protected["development"] is None
    first = record["events"][-1]["round_history"]["rows"][0]
    assert first["learning_withheld"] and first["development"] is first["development_gain"] is None
    assert first["receipt_steps"]["search"] > 0 and first["charges"]["dollars"] > 0
    for private in ("source-user", "private body", "record-renamed"):
        assert private not in json.dumps(record)
    _, fresh = _read(tmp_path / "fresh")
    assert not fresh["history"][0]["learning_withheld"]
    assert fresh["development"]["gain"] == pytest.approx(0.15)


def test_history_keeps_earlier_recommendation_and_recent_rounds(tmp_path):
    host = _host((0.8, 0.99, 0.95, 0.97, 0.94, 0.87, 0.92, 0.88, 0.91, 0.94))
    with Sessions(tmp_path, host) as runs:
        runs.start(_PRIVATE, Request())
    _, decision = _read(tmp_path)
    assert decision["rounds"] == 9 and decision["recommendation_round"] == 1
    assert [h["round"] for h in decision["history"]] == [1, 5, 6, 7, 8, 9]
    assert decision["selected"]["round"] == 9


def test_session_decline_prices_next_attempt_separately_from_sunk_costs(tmp_path):
    host = _host(
        (0.80, 0.91, 0.90),
        (
            Route(_PRIVATE, expected_gain=0.10, search_cost={"dollars": 13}),
            Route("small", expected_gain=0.10, search_cost={"dollars": 7}),
        ),
    )
    policy = Policy(economic=True, periods=2, uses_per_period=30, dollars_per_unit=2)
    with Sessions(tmp_path, host) as session:
        session.start(_PRIVATE, Request(policy=policy))
        report = session.public_report(_PRIVATE)
    record, decision = _read(tmp_path)
    assert decision["workflow"] == "session"
    assert decision["selected"]["origin"] == "supplied"
    assert decision["reason"] == report["reason"] == "low_value"
    assert decision["target_met"] and decision["audit_supported"]
    assert decision["eligible_count"] is decision["alternatives"] is None
    assert decision["first_hit_usage"] == report["first_hit_usage"] == {"dollars": 9}
    assert decision["invoice"]["spent"] == report["spent"] == {"dollars": 10}
    [estimated] = decision["estimates"]
    assert estimated["net"] == pytest.approx(-3)
    assert estimated["cost"] == 15
    assert "variant" not in json.dumps(record)


def test_paused_scope_review_awaits_authority_and_decline_releases_no_new_trial(tmp_path):
    with Sessions(tmp_path, dsc._scoped()) as session:
        paused = session.start(_PRIVATE, Request())
        record, view = _read(tmp_path)
        assert record["state"] == "paused" and view["reason"] == "scope_review"
        assert view["selected"]["pending"] and view["selected"]["kind"] == "invention"
        assert view["scope"] == dict(
            level="architecture",
            status="pending",
            quoted={"dollars": 10},
            closing_reserve={"dollars": 1},
        )
        assert view["invoice"]["complete"] and view["invoice"]["pending"] == 0
        assert record["events"][-1]["evidence"]["available"] == {"dollars": 0}
        assert view["invoice"]["spent"] == {"dollars": 10}
        session.review_scope(
            _PRIVATE,
            plan=paused["discovery"]["scope_review"]["plan"],
            checkpoint=paused["checkpoint"],
            approval_id=_PRIVATE,
            accept=False,
        )
        _, declined = _read(tmp_path)
        assert declined["reason"] == "scope_declined"
        assert declined["scope"]["status"] == "declined"
        assert declined["rounds"] == 1
        assert declined["invoice"]["spent"] == {"dollars": 11}


def test_applied_and_rolled_back_do_not_change_earlier_target_evidence(tmp_path):
    with Sessions(tmp_path, dsc._activation(drift=True)) as session:
        original = session.start(_PRIVATE, Request())
        session.apply(_PRIVATE, **dsc._approval(original))
        _, applied = _read(tmp_path)
        assert applied["saved_active"] == "recommendation"
        assert applied["application"] == "verified" and applied["latest_monitor_met"]
        session.monitor(_PRIVATE)
        record, rolled = _read(tmp_path)
    assert rolled["application"] == "rolled_back"
    assert rolled["saved_active"] == "baseline"
    assert rolled["target_met"] and rolled["audit_supported"]
    assert rolled["latest_monitor_met"] is False and rolled["monitoring_checks"] == 2
    assert "rolled back" in record["events"][-1]["title"]
    assert "withdrawal" in record["next_step"]


def test_corrupt_inner_decision_with_valid_account_digest_is_withheld(tmp_path):
    with Sessions(tmp_path, dsc._scoped()) as session:
        session.start(_PRIVATE, Request())
        account = session.store.load(_PRIVATE)
        account["state"]["pending"]["intent"]["costs"]["replace"] = 0
        session.store.cas(_PRIVATE, account["revision"], account["state"])
    with pytest.raises(ValueError) as failure:
        _read(tmp_path)
    assert _PRIVATE not in str(failure.value)


def test_pending_charge_survives_cancellation_and_late_reconciliation(tmp_path):
    calls = []

    def evaluate(config, cohort):
        calls.append(config)
        raise TimeoutError(_PRIVATE)

    with Sessions(tmp_path, replace(_host((0.8, 0.95)), evaluate=evaluate)) as session:
        session.start(_PRIVATE, Request())
        record, pending = _read(tmp_path)
        assert pending["reason"] == "pending_receipt"
        assert pending["invoice"]["spent"] == {} and record["usage"] == {"dollars": 0}
        assert pending["invoice"]["pending"] == 1
        assert not pending["invoice"]["complete"]
        assert record["events"][-1]["evidence"]["reserved"] == {"dollars": 8}
        session.cancel(_PRIVATE)
        record, cancelled = _read(tmp_path)
        assert cancelled["reason"] == "cancelled"
        assert cancelled["invoice"] == pending["invoice"]
        assert "Reconcile" in record["next_step"]
        session.reconcile(_PRIVATE, "search:0", {"dollars": 2})
        _, settled = _read(tmp_path)
        assert settled["invoice"]["complete"] and settled["invoice"]["failed"] == 1
        assert settled["invoice"]["spent"] == {"dollars": 2}
        assert len(calls) == 1 and settled["recommendation_round"] is None


@pytest.mark.parametrize("origin", ["search", "preparation", "supplied", "proposal"])
def test_discovery_choice_seals_the_origin_even_for_a_duplicate_offer(tmp_path, origin):
    from librsi.discovery import Action, DiscoverySpec, Proposal

    def propose(view):
        return [Proposal({"variant": 1}, Route("search"))]

    base = _host((0.8, 0.94))
    spec = DiscoverySpec(
        "app",
        "operator",
        actions={"search": Action("invention", level="implementation")},
        propose=propose if origin in ("supplied", "proposal") else None,
    )
    host = replace(
        base,
        discovery=spec,
        candidates=base.candidates if origin == "supplied" else (),
        routes=(Route("search"),) if origin == "supplied" else (),
        prepare=(lambda: {"candidates": [{"variant": 1}]}) if origin == "preparation" else None,
        costs={**base.costs, "preparation": {"dollars": 2}},
        policy=Policy(on_target="stop"),
    )
    with Sessions(tmp_path, host) as session:
        report = session.start("s", Request())
        [intent] = session.replay("s")["decisions"]
        assert intent["construction"] == dict(
            origin=origin, level="implementation", basis="assumed"
        )
        assert report["rounds"][0]["intent"]["id"] == intent["id"]
        _, view = _read(tmp_path)
        assert view["selected"]["origin"] == origin
        assert view["selected"]["level"] == "implementation"
        assert view["eligible_count"] == 1
        account = session.store.load("s")
        account["state"]["rounds"][0]["intent"]["construction"]["level"] = "architecture"
        session.store.cas("s", account["revision"], account["state"])
        with pytest.raises(ValueError, match="altered decision"):
            session.replay("s")
        with pytest.raises(ValueError):
            _read(tmp_path)


def test_pre_extension_pending_intent_reopens_without_relabeling(tmp_path, monkeypatch):
    from librsi.discovery import journal

    original = journal.intent

    def historical(token, options, index, point, decision):
        # Issue the original sealed v1 body, including its old identity.
        previous = [
            {k: v for k, v in opt.items() if k not in ("origin", "level")} for opt in options
        ]
        return original(token, previous, index, point, decision)

    with monkeypatch.context() as patch, Sessions(tmp_path, dsc._scoped()) as session:
        patch.setattr(journal, "intent", historical)
        paused = session.start("s", Request())
        old = session.replay("s")["decisions"]
        assert all("construction" not in item for item in old)
    with Sessions(tmp_path, dsc._scoped()) as session:
        assert session.replay("s")["decisions"] == old
        _, saved = _read(tmp_path)
        assert saved["selected"]["origin"] is saved["selected"]["level"] is None
        assert saved["scope"]["level"] == "architecture"
        session.review_scope(
            "s",
            plan=paused["discovery"]["scope_review"]["plan"],
            checkpoint=paused["checkpoint"],
            approval_id="allow",
            accept=True,
        )
        after = session.replay("s")["decisions"]
        assert [item["id"] for item in after] == [item["id"] for item in old]
        assert all("construction" not in item for item in after)
        assert _read(tmp_path)[1]["scope"]["status"] == "accepted"
