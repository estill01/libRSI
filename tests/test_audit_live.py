"""Signed service evidence is independent of the optimizer and of simulation metadata."""

from __future__ import annotations

import hmac
import json
import secrets
from dataclasses import replace
from pathlib import Path

import pytest

from examples.session_support import SUPPORT, registration
from librsi.identity import digest
from librsi.service import RegisteredSessions
from librsi.sessions import (
    Batch,
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Goal,
    Host,
    Metric,
    OutcomeReceipt,
    OutcomeSource,
    Request,
    Scope,
    Sessions,
    outcome_message,
)
from librsi.sessions.studies import bind_study
from tests.test_goal_contracts import SECRET, session_host


def _survey_host(fault: str = "") -> tuple[Host, list[str]]:
    """Stand in for a pinned observer and an adapter forwarding its signed responses."""
    secret = secrets.token_bytes(32)
    calls: list[str] = []
    signed: dict[int, OutcomeReceipt] = {}

    def verify(message, signature):
        calls.append("authenticate")
        if fault == "verifier":
            raise TimeoutError("local key unavailable")
        return hmac.compare_digest(hmac.digest(secret, message, "sha256"), signature)

    source = OutcomeSource(reference="survey-service-v1", key_id="key-1", max_age=5, verify=verify)

    def panel(name):
        return Cohort(name, [Case(f"{name}-{i}", {"ticket": f"{name}-{i}"}) for i in range(48)])

    groups = Cohorts(panel("dev"), (panel("confirm"),), (panel("verify"),), (panel("audit"),))
    metric = Metric(
        "satisfaction",
        "fraction",
        "maximize",
        "positive replies / eligible requests",
        "matched service requests",
        "router-v1",
        source.reference,
        aggregation="rate",
    )

    def observe(config, cohort, operation_id):
        arm = config["route"]
        rows = [
            {
                "satisfaction": arm,
                "resolution": arm,
                "_id": case.case_id,
                "_candidate": digest(config),
                "_protocol": "matched-v1",
                "_response_rate": 1,
                "_source": source.reference,
            }
            for case in cohort.cases
        ]
        if cohort.name != "audit":
            return Batch(rows)
        change = fault if arm else ""
        if change in ("no-gain", "mixed"):
            for row in rows:
                row["satisfaction"] = 0
        if change == "wrong-protocol":
            rows[-1]["_protocol"] = "not-the-study"
        at = {"stale": 0, "pre-dispatch": 9, "future": 11}.get(change, 10)
        message = outcome_message(
            operation_id=operation_id,
            configuration={"route": 0} if change == "arm" else config,
            cohort=groups.development if change == "panel" else cohort,
            rows=rows,
            observed_at=at,
        )
        return Batch(rows, outcome=OutcomeReceipt(at, hmac.digest(secret, message, "sha256")))

    def evaluate(config, cohort, *, operation_id):
        calls.append(cohort.name)
        batch = observe(config, cohort, operation_id)
        if batch.outcome is None:
            return batch
        arm = config["route"]
        if fault == "missing-baseline" and not arm:
            return Batch(batch.rows)
        if fault == "replay" and arm in signed:
            return replace(batch, outcome=signed[arm])
        signed[arm] = batch.outcome
        if fault == "label" and arm:
            rows = [dict(row) for row in batch.rows]
            rows[-1]["satisfaction"] = 0
            return replace(batch, rows=rows)
        if fault == "forged" and arm:
            return replace(batch, outcome=replace(batch.outcome, signature=b"untrusted"))
        return batch

    base = Host(
        "routing",
        {"route": 0},
        Scope({"route": [0, 1]}),
        groups,
        evaluate,
        {metric.key: metric},
        {"dollars": 4},
        {k: {"dollars": 1} for k in ("search", "confirmation", "verification", "audit")},
        candidates=({"route": 1},),
        goal=Goal((Criterion(metric),)),
        evaluator_id=metric.evaluator,
    )
    if fault == "mixed":
        other = replace(metric, key="resolution", formula="resolved / eligible requests")
        base = replace(
            base,
            metrics={metric.key: metric, other.key: other},
            goal=Goal(
                (Criterion(metric), Criterion(other)),
                weights={metric.key: 1, other.key: 9},
            ),
        )
    bound = bind_study(
        base,
        outcome="satisfaction",
        effect=1,
        sd=0.1,
        permissions=("randomized",),
        protocol="matched-v1",
        minimum_response=0.95,
    )
    return replace(bound, outcome_source=source), calls


def test_signed_audit_requires_both_arms_and_expires_on_read(tmp_path: Path) -> None:
    host, calls = _survey_host()
    now = [10]
    with Sessions(tmp_path, host, clock=lambda: now[0]) as sessions:
        plan = sessions.plan(Request())
        assert plan["ready"] and plan["sources"]["live_outcomes"]["key_id"] == "key-1"
        assert not calls
        report = sessions.start("one", Request())
        assert report["audit_supported"] and report["live_claim"]
        assert calls.count("authenticate") == 2
        proof = report["audit"]["service_outcome"]
        assert proof["reference"] == "survey-service-v1" and len(proof["receipt_root"]) == 64
        assert "signature" not in json.dumps(report)
        assert report["spent"] == {"dollars": 4}
    calls.clear()
    with Sessions(tmp_path, host, clock=lambda: now[0]) as reopened:
        assert reopened.start("one", Request()) == report
        assert reopened.public_report("one")["live_claim"]
        now[0] = 15
        stale = reopened.public_report("one")
        assert stale["audit_supported"] and not stale["live_claim"]
        assert stale["outcome_root"] != report["outcome_root"]
        assert stale["receipts"] == report["receipts"]
        assert not calls


@pytest.mark.parametrize(
    "fault",
    [
        "missing-baseline",
        "forged",
        "verifier",
        "wrong-protocol",
        "arm",
        "panel",
        "label",
        "stale",
        "pre-dispatch",
        "future",
        "no-gain",
    ],
)
def test_invalid_or_unfavorable_audit_cannot_claim_live_benefit(tmp_path: Path, fault: str) -> None:
    host, _ = _survey_host(fault)
    with Sessions(tmp_path, host, clock=lambda: 10) as sessions:
        report = sessions.start("one", Request())
    assert report["target_met"] and not report["live_claim"]
    assert not report["audit_supported"] and report["spent"] == {"dollars": 4}
    assert report["receipts"][-1]["status"] == ("settled" if fault == "no-gain" else "failed")


def test_receipt_replay_cannot_cross_profiles_with_identical_sessions(tmp_path: Path) -> None:
    host, _ = _survey_host("replay")
    with Sessions(tmp_path / "first", host, clock=lambda: 10) as sessions:
        genuine = sessions.start("same", Request())
    with Sessions(tmp_path / "another", host, clock=lambda: 10) as sessions:
        replay = sessions.start("same", Request())
    assert genuine["plan_root"] == replay["plan_root"]
    assert genuine["live_claim"] and not replay["live_claim"]
    assert replay["receipts"][-1]["status"] == "failed"


def test_weighted_gain_cannot_certify_a_flat_survey(tmp_path: Path) -> None:
    host, _ = _survey_host("mixed")
    with Sessions(tmp_path, host, clock=lambda: 10) as sessions:
        result = sessions.start("one", Request())
    assert result["audit_supported"]
    assert result["audit"]["metrics"]["satisfaction"]["gain"] == 0
    assert not result["live_claim"]


def test_host_must_pin_an_independent_fresh_survey(tmp_path: Path) -> None:
    host, _ = _survey_host()
    source = host.outcome_source
    assert source
    service = RegisteredSessions(tmp_path, {"router": host})
    with pytest.raises(ValueError, match="invalid session request"):
        service.request("plan", "router", {"request": {"outcome_source": source.to_dict()}})
    with pytest.raises(ValueError, match="randomized"):
        replace(registration(), outcome_source=source)
    with pytest.raises(ValueError, match="randomized"):
        replace(host, outcome_source=replace(source, reference=host.evaluator_id))
    with pytest.raises(ValueError, match="fresh"):
        replace(host, cohorts=replace(host.cohorts, provenance={"simulated": True}))
    audit = host.cohorts.audits[0]
    past = replace(audit, cases=[replace(c, outcome_time=1) for c in audit.cases])
    with pytest.raises(ValueError, match="fresh"):
        replace(host, cohorts=replace(host.cohorts, audits=(past,)))
    rotated = replace(host, outcome_source=replace(source, key_id="key-2"))
    with Sessions(tmp_path, host, clock=lambda: 10) as sessions:
        assert sessions.start("one", Request())["live_claim"]
    with (
        Sessions(tmp_path, rotated, clock=lambda: 10) as changed,
        pytest.raises(ValueError, match="changed"),
    ):
        changed.report("one")


def test_simulator_cannot_authorize_its_own_claim(tmp_path: Path) -> None:
    host = registration()
    with Sessions(tmp_path / "control", host) as sessions:
        control = sessions.start("one", Request(SUPPORT))
        assert control["audit_supported"] and not control["live_claim"]

    def forged(config, cohort):
        batch = host.evaluate(config, cohort)
        assert isinstance(batch, Batch)
        if cohort == host.cohorts.audits[0]:
            return replace(batch, evidence={"live_claim": True})
        return batch

    with Sessions(tmp_path / "forged", replace(host, evaluate=forged)) as sessions:
        report = sessions.start("one", Request(SUPPORT))
        assert report["receipts"][-1]["status"] == "failed"
        assert not report["audit_supported"] and not report["live_claim"]
        assert report["spent"]["dollars"] == 13


def test_public_python_report_matches_registered_read_without_operator_evidence(
    tmp_path: Path,
) -> None:
    host = session_host()
    service = RegisteredSessions(tmp_path, {"router": host})
    with Sessions(tmp_path / digest("router"), host) as sessions:
        trusted = sessions.start("one", Request())
        assert trusted["best"]["evidence"]["debug"] == SECRET
        public = sessions.public_report("one")
        assert sessions.report("one") == trusted
    assert service.request("report", "router", {"session_id": "one"})["data"] == public
    assert SECRET not in json.dumps(public)
    assert "checkpoint" not in public and "evidence" not in public["audit"]
    for key in ("goal_root", "policy_root", "outcome_root", "recommended", "spent"):
        assert public[key] == trusted[key]
