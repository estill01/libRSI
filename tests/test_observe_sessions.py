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
