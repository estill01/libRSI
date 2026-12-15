"""Small cross-interface controls for discovery profile isolation and recovery."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from librsi.cli import main
from librsi.discovery.client import Discovery
from librsi.discovery.contracts import DiscoverySpec
from librsi.discovery.onboarding import inspect_project
from librsi.errors import RSICapabilityError
from librsi.http import HTTPTokenPolicy, create_http_app
from librsi.identity import FrozenMap, digest
from librsi.mcp import create_mcp_server
from librsi.resources import Ledger
from librsi.service import LibRSIService, ServiceLimits
from librsi.sessions import Batch, Cohort, Host, Request, Sessions
from tests.test_dsc_controller import _activation, _scoped
from tests.test_dsc_information import _adapter, _inquiry
from tests.test_dsc_interfaces import _host, trusted_factory
from tests.test_goal_contracts import SECRET
from tests.test_session_routes import _host as simulator

type Row = dict[str, Any]


def test_incomplete_registration_keeps_private_inventory_local(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "customer_data.py").write_text("not valid python!\n")
    inspection = inspect_project(source)
    profiles = {"app": inspection}
    for role in ("read", "mutate"):
        client = Discovery(tmp_path, profiles, role=role)
        plan = client.preview("app", Request())
        assert plan["status"] == "needs-information"
        assert "inventory" not in plan and "customer_data.py" not in json.dumps(plan)
    owner = Discovery(tmp_path, profiles)
    draft = owner.preview("app", Request())
    assert draft["inventory"] == inspection.to_dict()
    assert draft["inventory_root"] == inspection.root
    assert (
        owner.run(
            "app", Request(expected_plan=draft["root"]), request_id="draft", plan_root=draft["root"]
        )
        == draft
    )
    with pytest.raises(ValueError, match="stale"):
        owner.preview("app", Request(expected_plan="stale"))
    assert not (tmp_path / "discovery").exists()


def test_incomplete_registration_refuses_foreign_paths_and_read_only_run(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    inspection = inspect_project(source)
    client = Discovery(tmp_path, {"app": inspection}, role="read")
    plan = client.preview("app", Request())
    with pytest.raises(PermissionError):
        client.run("app", Request(), request_id="valid", plan_root=plan["root"])
    with pytest.raises(PermissionError):
        client.preview("app", Request(target="../other/project"))
    with pytest.raises(ValueError):
        Discovery(tmp_path, {"../other": inspection})
    with pytest.raises(ValueError, match="identifier"):
        Discovery(tmp_path, {"app": inspection}, role="mutate").run(
            "app", Request(), request_id="../other", plan_root=plan["root"]
        )
    assert not (tmp_path / "discovery").exists()


def foreign_factory(*, data_directory: str, limits: ServiceLimits) -> LibRSIService:
    foreign = replace(
        _host(), discovery=DiscoverySpec("registered-v1", "operator", profile="other")
    )
    return LibRSIService.local(data_directory, discovery_targets={"app": foreign}, limits=limits)


def test_foreign_profile_and_unauthorized_path_on_all_transports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    owner = Discovery(tmp_path, {"app": _host()})
    request = Request("Increase accuracy by 10% relative to the current version.")
    root = owner.preview("app", request)["root"]
    approved = dict(request_id="once", plan_root=root)
    document = dict(request=request.to_dict(), **approved)
    owner_result = owner.run("app", request, **approved)
    assert owner_result["spent"]["dollars"] == 4
    original = owner.replay("app", "once")
    path = "../foreign/local/project"
    with pytest.raises(PermissionError):
        owner.run("app", replace(request, target=path), **approved)
    foreign = Discovery(
        tmp_path,
        {
            "app": replace(
                _host(), discovery=DiscoverySpec("registered-v1", "operator", profile="other")
            )
        },
    )
    with pytest.raises(ValueError, match="stale"):
        foreign.run("app", request, **approved)
    with pytest.raises(RSICapabilityError):
        foreign.report("app", "once")

    payload_path = tmp_path / "payload.json"
    tokens = HTTPTokenPolicy.from_tokens(read_token="read", mutate_token="write")
    headers = {"authorization": "Bearer write"}
    # Portable failures map to a client error on each wire. MCP masks host messages.
    probes = [
        (
            "run",
            {**document, "request": {**document["request"], "target": path}},
            PermissionError,
            403,
        ),
        ("run", {**document, "profile": "other"}, ValueError, 400),
        ("run", {**document, "path": path}, ValueError, 400),
    ]
    for factory, cases in (
        (trusted_factory, probes),
        (
            foreign_factory,
            [
                ("run", document, ValueError, 400),
                ("report", {"request_id": "once"}, RSICapabilityError, 409),
                ("export", {"request_id": "once"}, RSICapabilityError, 409),
            ],
        ),
    ):
        with factory(data_directory=str(tmp_path), limits=ServiceLimits()) as service:
            with TestClient(
                create_http_app(service, token_policy=tokens, close_service=False)
            ) as http:
                for operation, payload, expected, code in cases:
                    with pytest.raises(expected):
                        service.discovery(operation, "app", payload, role="mutate")
                    payload_path.write_text(json.dumps(payload))
                    assert (
                        main(
                            [
                                "--data-dir",
                                str(tmp_path),
                                "discovery",
                                operation,
                                "app",
                                "--factory",
                                f"{factory.__module__}:{factory.__name__}",
                                "--input",
                                str(payload_path),
                            ]
                        )
                        == 2
                    )
                    failure = capsys.readouterr()
                    assert not failure.out
                    cli = json.loads(failure.err)
                    assert cli["error_type"] == expected.__name__
                    result = http.post(
                        f"/v1/discovery/app/{operation}", headers=headers, json=payload
                    )
                    assert result.status_code == code and result.json() == cli
                    assert SECRET not in result.text and path not in result.text

            async def verify_mcp(adapter: LibRSIService, samples: list[Any]) -> None:
                async with Client(create_mcp_server(adapter)) as client:
                    for operation, payload, _, _ in samples:
                        reply = await client.call_tool(
                            "librsi_discovery",
                            {"name": "app", "operation": operation, "payload": payload},
                        )
                        assert reply.is_error and not reply.structured_content
                        assert SECRET not in str(reply.content) and path not in str(reply.content)

            asyncio.run(verify_mcp(service, cases))
    assert owner.report("app", "once") == owner_result
    assert owner.replay("app", "once") == original


_GATES = {
    "preparation": "preparation",
    "search": "development",
    "confirmation": "confirmation-0",
    "verification": "verification-0",
    "audit": "audit",
}


def _metered(calls: dict[str, str], interrupt: str = "") -> Host:
    """One preparation and one independent two-arm measurement at each gate."""
    base = simulator((0.80, 0.95))

    def effect(label: str, ledger: Ledger, operation_id: str) -> None:
        assert operation_id not in calls and label not in calls.values()
        calls[operation_id] = label
        ledger.charge(cost_usd=0.25)
        if label == interrupt:
            raise KeyboardInterrupt

    def prepare(ledger: Ledger, operation_id: str) -> Row:
        effect("preparation", ledger, operation_id)
        return {"notes": "prepared"}

    def evaluate(
        config: Mapping[str, Any], cohort: Cohort, ledger: Ledger, operation_id: str
    ) -> Batch:
        effect(f"{cohort.name}:{config['variant']}", ledger, operation_id)
        score = 0.95 if config["variant"] else 0.80
        return Batch([{"quality": score}], actual={"dollars": 0.25})

    return replace(
        base,
        discovery=DiscoverySpec("local", "owner"),
        prepare=prepare,
        evaluate=evaluate,
        development=evaluate,
        costs={stage: {"dollars": 1} for stage in _GATES},
    )


def _assert_unknown(controller: Sessions, calls: dict[str, str], key: str, minimum: float) -> None:
    prior = dict(calls)
    pending = controller.start("study", Request())
    assert pending["reason"] == "pending_receipt"
    assert pending["reserved"] == {"dollars": 1}
    assert controller.replay("study")["invoice"]["unknown"] == [key]
    if minimum:
        with pytest.raises(ValueError, match="below"):
            controller.reconcile("study", key, {"dollars": 0})
    controller.reconcile("study", key, {"dollars": minimum})
    controller.reconcile("study", key, {"dollars": minimum})
    with pytest.raises(ValueError, match="conflicting"):
        controller.reconcile("study", key, {"dollars": minimum + 0.25})
    finished = controller.start("study", Request())
    assert not finished["audit_supported"] and finished["active"] == finished["baseline"]
    assert finished["reserved"] == {"dollars": 0}
    assert finished["spent"]["dollars"] == pending["spent"]["dollars"] + minimum
    receipt = controller.store.receipt("study", key)
    assert receipt is not None and receipt["status"] == "failed"
    invoice = controller.replay("study")["invoice"]
    assert invoice["complete"] and invoice["spent"] == finished["spent"]
    assert calls == prior


@pytest.mark.parametrize("stage", _GATES)
def test_interruption_at_each_host_callback(tmp_path: Path, stage: str) -> None:
    """An unknown effect on either arm is never replayed or used for qualification."""
    arms = (
        ("preparation",)
        if stage == "preparation"
        else tuple(f"{_GATES[stage]}:{i}" for i in (0, 1))
    )
    for index, label in enumerate(arms):
        path = tmp_path / str(index)
        calls: dict[str, str] = {}
        host = _metered(calls, interrupt=label)
        with Sessions(path, host, clock=lambda: 1) as session:
            with pytest.raises(KeyboardInterrupt):
                session.start("study", Request())
            receipt = session.store.receipts("study")[-1]
            assert receipt["stage"] == stage and receipt["status"] == "dispatched"
            minimum = (index + 1) * 0.25
            assert receipt["minimum"] == {"dollars": minimum}
            assert list(calls.values())[-1] == label
        with Sessions(path, host, clock=lambda: 2) as session:
            _assert_unknown(session, calls, receipt["action_id"], minimum)


@pytest.mark.parametrize("stage", _GATES)
def test_recovery_at_each_durable_execution_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    """Interrupt just after the database commit and before control returns."""
    for boundary in ("reserve", "dispatch", "settle"):
        calls: dict[str, str] = {}
        host = _metered(calls)
        path = tmp_path / boundary
        with Sessions(path, host, clock=lambda: 1) as session:
            original = getattr(session.store, boundary)

            def interrupted(
                sid: str, key: str, *args: Any, original: Any = original, **kwargs: Any
            ) -> Any:
                result = original(sid, key, *args, **kwargs)
                if key.split(":")[0] == stage:
                    raise KeyboardInterrupt
                return result

            with monkeypatch.context() as patch:
                patch.setattr(session.store, boundary, interrupted)
                with pytest.raises(KeyboardInterrupt):
                    session.start("study", Request())
            current = session.store.receipts("study")[-1]
            assert current["stage"] == stage
            assert (
                current["status"]
                == {"reserve": "reserved", "dispatch": "dispatched", "settle": "settled"}[boundary]
            )
        with Sessions(path, host, clock=lambda: 2) as session:
            if boundary == "dispatch":
                _assert_unknown(session, calls, current["action_id"], 0)
                continue
            report = session.start("study", Request())
            assert report["status"] == "completed" and report["audit_supported"]
            assert report["recommended"] == {"variant": 1}
            assert report["spent"] == {"dollars": 3}
            assert len(calls) == 9 and len(report["receipts"]) == 5
            assert session.start("study", Request()) == report
            assert session.replay("study")["invoice"]["complete"]


def _lose_acknowledgement(patch: pytest.MonkeyPatch, store: Any, method: str) -> None:
    """Commit the operation, then simulate losing its reply to the caller."""
    perform = getattr(store, method)

    def interrupted(*args: Any, **kwargs: Any) -> None:
        perform(*args, **kwargs)
        raise KeyboardInterrupt

    patch.setattr(store, method, interrupted)


def test_deferred_delivery_and_answer_commit_recover_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    delivered: list[str] = []
    observed: list[Any] = []

    def vanished(question: FrozenMap) -> None:
        delivered.append(str(question["id"]))
        raise KeyboardInterrupt

    host = _adapter(_inquiry(handler=vanished), observed)
    with Sessions(tmp_path, host, clock=lambda: 1) as session, pytest.raises(KeyboardInterrupt):
        session.start("ask", Request())
    (key,) = delivered
    answer: Row = dict(
        source="catalog",
        version="v1",
        respondent="owner",
        reference="authorized-reference",
        actual={"dollars": 2},
    )
    with Sessions(tmp_path, host, clock=lambda: 2) as session:
        pending = session.start("ask", Request())
        assert pending["reserved"]["dollars"] == 3
        assert pending["reason"] == "pending_receipt" and delivered == [key]
        with monkeypatch.context() as patch:
            _lose_acknowledgement(patch, session.store, "_settle")
            with pytest.raises(KeyboardInterrupt):
                session.answer("ask", key, **answer)
        assert not observed
    with Sessions(tmp_path, host, clock=lambda: 3) as session:
        assert session.status("ask")["spent"]["dollars"] == 2
        report = session.answer("ask", key, **answer)
        assert session.answer("ask", key, **answer) == report
        assert report["spent"]["dollars"] == 3
        assert len(observed) == 1 and observed[0]["reference"] == answer["reference"]
        assert delivered == [key] and session.replay("ask")["invoice"]["complete"]
        with pytest.raises(ValueError, match="conflicting"):
            session.answer("ask", key, **{**answer, "reference": "different"})


@pytest.mark.parametrize("accepted", [True, False])
def test_scope_review_commit_recovers_without_another_grant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, accepted: bool
) -> None:
    host = _scoped()
    with Sessions(tmp_path, host) as session:
        pending = session.start("scope", Request())
        decision: Row = dict(
            plan=pending["discovery"]["scope_review"]["plan"],
            checkpoint=pending["checkpoint"],
            approval_id="review",
            accept=accepted,
        )
        with monkeypatch.context() as patch:
            _lose_acknowledgement(patch, session.store, "resume")
            with pytest.raises(KeyboardInterrupt):
                session.review_scope("scope", **decision)
    with Sessions(tmp_path, host) as session:
        recovered = session.review_scope("scope", **decision)
        assert recovered["spent"] == pending["spent"]
        assert len(recovered["discovery"]["scope_decisions"]) == 1
        assert session.store.load("scope")["allowance"] == host.caps
        with pytest.raises(ValueError, match="another"):
            session.review_scope("scope", **{**decision, "accept": not accepted})
        # A saved approval is a decision. Starting the same request continues it.
        done = session.start("scope", Request())
        assert done["spent"]["dollars"] == (21 if accepted else 11)
        assert done["recommended"] == {"variant": 2 if accepted else 1}
        assert session.review_scope("scope", **decision) == done
        assert session.replay("scope")["invoice"]["complete"]


@pytest.mark.slow
def test_lost_post_application_observation_is_never_reissued(tmp_path: Path) -> None:
    base = _activation()
    observed: list[str] = []

    def evaluate(config: Mapping[str, Any], cohort: Cohort, operation_id: str) -> Any:
        if cohort.name == "after":
            observed.append(operation_id)
            raise KeyboardInterrupt
        return base.evaluate(config, cohort)

    host = replace(base, evaluate=evaluate)
    with Sessions(tmp_path, host) as session:
        initial = session.start("application", Request())
        approval = dict(
            artifact_root=digest(initial["recommended"]),
            target_root=initial["active_version"],
            approval_id="owner",
        )
        with pytest.raises(KeyboardInterrupt):
            session.apply("application", **approval)
        assert len(observed) == 1
    with Sessions(tmp_path, host) as session:
        held = session.apply("application", **approval)
        assert held["reason"] == "pending_receipt"
        assert not held["discovery"]["application_current"]
        assert held["reserved"]["dollars"] == 2
        with pytest.raises(ValueError, match="another|bound"):
            session.apply("application", **{**approval, "approval_id": "other"})
        session.reconcile("application", "monitoring:0", {"dollars": 1})
        report = session.apply("application", **approval)
        assert report["active"] == initial["baseline"]
        assert report["discovery"]["application"]["status"] == "rolled_back"
        assert report["spent"]["dollars"] == initial["spent"]["dollars"] + 2
        assert session.apply("application", **approval) == report
        assert len(observed) == 1 and session.replay("application")["invoice"]["complete"]


def test_audit_returning_after_lease_expiry_needs_a_current_worker(tmp_path: Path) -> None:
    from librsi.sessions import Policy, Schedule

    now = [1]
    calls: dict[str, str] = {}
    base = _metered(calls)

    def delayed(
        config: Mapping[str, Any], cohort: Cohort, ledger: Ledger, operation_id: str
    ) -> Any:
        result = base.evaluate(config, cohort, ledger=ledger, operation_id=operation_id)
        if cohort.name == "audit" and config["variant"]:
            now[0] += 3
        return result

    host = replace(
        base,
        evaluate=delayed,
        policy=Policy(on_target="stop"),
        schedule=Schedule(cadence=5, period_caps={"dollars": 10}, period_seconds=10, expires_at=60),
    )
    with Sessions(tmp_path, host, clock=lambda: now[0]) as session:
        session.start("study", Request())
        with pytest.raises(ValueError, match="lease"):
            session.run_due("study", worker="late", ttl=2)
        stale = session.report("study")
        assert not stale["audit_supported"] and not stale["audits"]
        assert stale["spent"]["dollars"] == 3 and stale["active"] == stale["baseline"]
        assert len(calls) == 9
    before = dict(calls)
    with Sessions(tmp_path, host, clock=lambda: now[0]) as session:
        done = session.run_due("study", worker="current")
        assert done["audit_supported"] and done["status"] == "completed"
        assert done["spent"] == stale["spent"] and calls == before
        assert session.replay("study")["invoice"]["complete"]
