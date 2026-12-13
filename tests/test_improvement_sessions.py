"""The four projections share decisions, durable IDs, grants and redactions."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from librsi.cli import main
from librsi.errors import RSICapabilityError
from librsi.http import HTTPTokenPolicy, create_http_app
from librsi.identity import digest
from librsi.mcp import create_mcp_server
from librsi.service import LibRSIService, RegisteredSessions, ServiceLimits
from librsi.sessions import Request, Sessions
from librsi.sessions.host import Schedule
from librsi.sessions.metrics import Criterion, Goal
from tests.test_goal_contracts import ACCURACY, LATENCY, SECRET, session_host


def trusted_factory(*, data_directory: str, limits: ServiceLimits) -> LibRSIService:
    return LibRSIService.local(
        data_directory, limits=limits, session_hosts={"routing": session_host()}
    )


def test_ext_027_interfaces(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def cli(operation: str, payload: dict[str, Any], *options: str) -> str:
        source = tmp_path / "input.json"
        source.write_text(json.dumps(payload), encoding="utf-8")
        assert (
            main(
                [
                    "--data-dir",
                    str(tmp_path),
                    "session",
                    operation,
                    "routing",
                    "--factory",
                    f"{__name__}:trusted_factory",
                    "--input",
                    str(source),
                    *options,
                ]
            )
            == 0
        )
        return capsys.readouterr().out

    host = session_host()
    request = Request("Increase accuracy by at least 10% relative to the current system.")
    preview = {"request": request.to_dict()}
    inspection = {"session_id": "route-1"}
    with Sessions(tmp_path / "sessions" / digest("routing"), host) as controller:
        plan = controller.plan(request)
    assert plan["ready"]
    approved = replace(request, expected_plan=plan["root"])
    start = {**inspection, "request": approved.to_dict()}
    assert plan["goal_root"] == json.loads(cli("plan", preview))["data"]["goal_root"]
    cli_result = json.loads(cli("start", start))
    text = cli("report", inspection, "--human")
    assert "0.8 to 0.9" in text and SECRET not in text
    assert "10 percentage points or 12.5% relative" in text

    with Sessions(tmp_path / "sessions" / digest("routing"), host) as controller:
        original = controller.start(inspection["session_id"], approved)
    expected = cli_result["data"]
    for key in (
        "goal_root",
        "policy_root",
        "plan_root",
        "outcome_root",
        "checkpoint",
        "recommended",
        "recommended_version",
        "active_version",
        "baseline_version",
        "spent",
    ):
        assert expected[key] == original[key]
    assert expected["active_version"] == expected["baseline_version"]
    assert expected["recommended_version"] != expected["active_version"]
    assert expected["recommended_version"] in text and expected["active_version"] in text
    assert expected["best"]["metrics"]["accuracy"]["metric"] == ACCURACY.root
    assert original["best"]["evidence"]["debug"] == SECRET
    assert SECRET not in json.dumps(cli_result)
    assert expected["spent"] == {"dollars": 4, "model_calls": 0}
    assert expected["recommended"] == {"depth": 1}
    assert expected["active"] == {"depth": 0}
    assert expected["target_met"] and expected["audit"]["qualified"]

    tokens = HTTPTokenPolicy.from_tokens(read_token="read", mutate_token="run", apply_token="apply")
    route = "/v1/sessions/routing/"
    read = {"authorization": "Bearer read"}
    mutate = {"authorization": "Bearer run"}
    with trusted_factory(data_directory=str(tmp_path), limits=ServiceLimits()) as service:
        assert service.capabilities()["data"]["session_hosts"] == ["routing"]
        assert service.session("start", "routing", start, role="mutate") == cli_result
        with TestClient(
            create_http_app(service, token_policy=tokens, close_service=False)
        ) as client:
            assert (
                client.post(route + "plan", json=preview, headers=read).json()["data"]["root"]
                == plan["root"]
            )
            assert client.post(route + "start", json=start, headers=mutate).json() == cli_result
            reading = client.post(route + "report", json=inspection, headers=read).json()
            assert "checkpoint" not in reading["data"] and SECRET not in json.dumps(reading)
            assert reading["data"]["outcome_root"] == expected["outcome_root"]
            assert client.post(route + "status", json=inspection).status_code == 403
            assert client.post(route + "start", json=start, headers=read).status_code == 403
            assert (
                client.post("/v1/sessions/other/plan", json=preview, headers=read).status_code
                == 404
            )
            forbidden = (
                ({"request": {"caps": {"dollars": 101}}}, 403),
                ({"request": {"policy": {"on_target": "stop"}}}, 403),
                ({"request": {"mode": "automatic_if_qualified"}}, 403),
                ({"request": {"evaluator": {"callable": "os:system"}}}, 400),
                ({**preview, "role": "apply"}, 400),
            )
            for extra, code in forbidden:
                assert (
                    client.post(
                        route + "start", json={**inspection, **extra}, headers=mutate
                    ).status_code
                    == code
                )
            invalid = client.post(
                route + "start",
                json={**inspection, "request": {"objective": "Improve accuracy"}},
                headers=mutate,
            )
            assert invalid.status_code == 409 and SECRET not in invalid.text
        with TestClient(create_http_app(service, close_service=False)) as public:
            assert public.post(route + "start", json=start).status_code == 403

        async def exercise() -> None:
            async with Client(create_mcp_server(service)) as client:
                manifest = {tool.name: tool for tool in (await client.list_tools()).tools}
                props = manifest["librsi_session"].input_schema["properties"]
                assert set(props) == {"name", "operation", "payload"}
                for operation, payload in (
                    ("plan", preview),
                    ("start", start),
                    ("report", inspection),
                ):
                    reply = await client.call_tool(
                        "librsi_session",
                        {"name": "routing", "operation": operation, "payload": payload},
                    )
                    result = reply.structured_content
                    assert result and not reply.is_error and SECRET not in json.dumps(result)
                    if operation == "plan":
                        assert result["data"]["root"] == plan["root"]
                    else:
                        assert result["data"] == expected

        asyncio.run(exercise())
        assert (
            service.session("status", "routing", inspection)["data"]["spent"] == expected["spent"]
        )


def test_session_control_is_bound_to_approval_and_application_role(tmp_path: Path) -> None:
    host = replace(
        session_host(two_candidates=True),
        allow_adoption=True,
        schedule=Schedule(
            cadence=10,
            period_seconds=60,
            period_caps={"dollars": 100},
            expires_at=4102444800,
        ),
    )
    registry = RegisteredSessions(tmp_path, {"future": host})
    fields = {"session_id": "future-slot"}
    payload = {**fields, "request": {"mode": "automatic_if_qualified"}}
    with pytest.raises(PermissionError):
        registry.request("start", "future", payload, role="mutate")
    first = registry.request("start", "future", payload, role="apply")
    assert first["data"]["status"] == "running"
    paused = registry.request("pause", "future", fields, role="mutate")["data"]
    assert paused["status"] == "paused" and "explicit approval" in paused["summary"]
    approval = {**fields, "approval_id": "ok", "checkpoint": paused["checkpoint"], "amount": 10}
    with pytest.raises(PermissionError):
        registry.request("resume", "future", approval, role="mutate")
    for bad_amount in (True, "10", None, -10, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            registry.request("resume", "future", {**approval, "amount": bad_amount}, role="apply")
    with pytest.raises(RSICapabilityError):
        registry.request("resume", "future", {**approval, "checkpoint": "stale"}, role="apply")
    result = registry.request("resume", "future", approval, role="apply")
    assert result["data"]["status"] == "running" and result["data"]["spent"]["dollars"] == 0
    assert result == registry.request("resume", "future", approval, role="apply")
    assert (
        registry.request("cancel", "future", fields, role="mutate")["data"]["status"] == "cancelled"
    )


def test_unregistered_service_and_unsupported_inputs_fail_closed(tmp_path: Path) -> None:
    with LibRSIService.local(tmp_path) as service:
        assert (
            not service.sessions_enabled and "session_hosts" not in service.capabilities()["data"]
        )
        with pytest.raises(RSICapabilityError):
            service.session("plan", "unknown", {"request": {}})
        with pytest.raises(TypeError):
            LibRSIService(service.controller, sessions={})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        RegisteredSessions(tmp_path, {})
    registry = RegisteredSessions(tmp_path, {"one": session_host()})
    with pytest.raises(ValueError):
        registry.request("export", "one", {})
    with pytest.raises(ValueError):
        registry.request("plan", "../other", {})
    for kind in ("absolute", "level"):
        req = Request(
            Goal(
                (Criterion(ACCURACY, kind=kind, target=0.1), Criterion(LATENCY, role="constraint"))
            )
        )
        resolved = registry.request("plan", "one", {"request": req.to_dict()})["data"]
        assert "Protect p95 latency" in resolved["summary"]
    partial = registry.request("plan", "one", {"request": {"objective": "Improve clarity"}})["data"]
    assert partial["status"] == "needs-information" and "clarity" in partial["summary"]


def test_paused_report_and_explicit_decline_keep_the_qualified_result(tmp_path: Path) -> None:
    from examples.session_support import ACCURACY as accuracy_goal
    from examples.session_support import registration

    registry = RegisteredSessions(tmp_path, {"demo": registration(accuracy=True)})
    fields = {"session_id": "plateau"}
    result = registry.request(
        "start", "demo", {**fields, "request": {"objective": accuracy_goal}}, role="mutate"
    )["data"]
    assert result["status"] == "paused" and result["reason"] == "diminishing_returns"
    summary = result["summary"]
    assert "Forecast gain" in summary and "predicted upper gain" in summary
    assert "$10 option is funded. This would cost $13 including $3" in summary
    assert "$25 option is unfunded. This would cost $28 including $3" in summary
    assert "Authorize $28" not in summary
    assert "target remains unconfirmed" not in summary
    assert "physical limit" in summary and "No reliable ceiling estimate" in summary
    status = registry.request("report", "demo", fields, role="read")["data"]
    assert "checkpoint" not in status and result["checkpoint"] not in status["summary"]
    assert status["spent"] == result["spent"]
    declined = registry.request(
        "resume",
        "demo",
        {**fields, "approval_id": "decline", "checkpoint": result["checkpoint"], "amount": 0},
        role="mutate",
    )["data"]
    assert declined["status"] == "cancelled"
    assert declined["spent"] == result["spent"] and declined["recommended"] == result["recommended"]


def test_resume_compute_only_session_with_an_explicit_allowance(tmp_path: Path) -> None:
    """The public continuation path must work even when the host has no dollar grant."""
    host = replace(
        session_host(),
        caps={"evaluations": 8, "model_calls": 0},
        costs={
            stage: {"evaluations": 1}
            for stage in ("search", "confirmation", "verification", "audit")
        },
        schedule=Schedule(
            cadence=10,
            period_seconds=60,
            period_caps={"evaluations": 8},
            expires_at=4102444800,
        ),
    )
    registry = RegisteredSessions(tmp_path, {"scale": host})
    fields = {"session_id": "compute"}
    registry.request("start", "scale", {**fields, "request": {}}, role="mutate")
    paused = registry.request("pause", "scale", fields, role="mutate")["data"]
    decision = {**fields, "approval_id": "four", "checkpoint": paused["checkpoint"]}

    def resume(amount):
        return registry.request("resume", "scale", {**decision, "amount": amount}, role="mutate")

    for invalid in ({}, {"evaluations": 0}, {"evaluations": True}, {"evaluations": 0.5}):
        with pytest.raises(ValueError):
            resume(invalid)
    for denied in (
        {"evaluations": 4},
        {"evaluations": 3, "model_calls": 0},
        {"evaluations": 9, "model_calls": 0},
        {"evaluations": 4, "model_calls": 1},
        {"evaluations": 4, "model_calls": 0, "dollars": 1},
    ):
        with pytest.raises(RSICapabilityError):
            resume(denied)
    amount = {"evaluations": 4, "model_calls": 0}
    result = resume(amount)
    assert result["data"]["status"] == "running"
    assert result == resume(dict(reversed(amount.items())))
    with pytest.raises(RSICapabilityError):
        resume({**amount, "evaluations": 5})
    with Sessions(tmp_path / digest("scale"), host) as sessions:
        assert sessions.store.load("compute")["allowance"] == amount
        report = sessions.run_due("compute", worker="reviewed", ttl=60)
        assert report["spent"]["evaluations"] == 3
        assert report["recommended"] == {"depth": 1}
        assert report["available"]["evaluations"] == 0
        sessions.trigger("compute", "finish")
        audited = sessions.run_due("compute", worker="reviewed", ttl=60)
        assert audited["audit"]["qualified"]
        assert audited["spent"]["evaluations"] == 4


def test_unmet_target_is_distinct_from_search_exhaustion(tmp_path: Path) -> None:
    registry = RegisteredSessions(tmp_path, {"router": session_host()})
    request = Request(Goal((Criterion(ACCURACY, kind="level", target=0.95),)))
    data = registry.request(
        "start",
        "router",
        {"session_id": "miss", "request": request.to_dict()},
        role="mutate",
    )["data"]
    assert data["target_met"] is False
    assert "target remains unconfirmed" in data["summary"]
    assert "search exhausted" in data["summary"]
    assert "passed both independent checks" in data["summary"]


def _cli_session(
    directory: Path,
    output: pytest.CaptureFixture[str],
    operation: str,
    payload: dict[str, Any],
    *,
    factory: str = f"{__name__}:trusted_factory",
) -> dict[str, Any]:
    source = directory.parent / "session-command.json"
    source.write_text(json.dumps(payload), encoding="utf-8")
    assert (
        main(
            [
                "--data-dir",
                str(directory),
                "session",
                operation,
                "routing",
                "--factory",
                factory,
                "--input",
                str(source),
            ]
        )
        == 0
    )
    return json.loads(output.readouterr().out)["data"]


def test_independent_transport_runs_share_the_mixed_contract(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # No transport can obtain its answer by replaying another's SQLite file.
    request = Request(
        "Increase accuracy by 10% relative",
        criteria=(Criterion(LATENCY, role="constraint"),),
    )
    start = {"session_id": "independent", "request": request.to_dict()}
    with Sessions(tmp_path / "python", session_host()) as sessions:
        direct = sessions.start("independent", request)
    cli = _cli_session(tmp_path / "cli", capsys, "start", start)
    policy = HTTPTokenPolicy.from_tokens(read_token="read", mutate_token="write")
    with (
        trusted_factory(data_directory=str(tmp_path / "http"), limits=ServiceLimits()) as service,
        TestClient(create_http_app(service, token_policy=policy, close_service=False)) as client,
    ):
        reply = client.post(
            "/v1/sessions/routing/start", json=start, headers={"authorization": "Bearer write"}
        )
        assert reply.status_code == 200
        http = reply.json()["data"]

    async def invoke() -> dict[str, Any]:
        with trusted_factory(
            data_directory=str(tmp_path / "mcp"), limits=ServiceLimits()
        ) as service:
            async with Client(create_mcp_server(service)) as client:
                response = await client.call_tool(
                    "librsi_session", {"name": "routing", "operation": "start", "payload": start}
                )
                assert response.structured_content and not response.is_error
                return response.structured_content["data"]

    mcp = asyncio.run(invoke())
    for data in (cli, http, mcp):
        for key in (
            "goal_root",
            "policy_root",
            "plan_root",
            "outcome_root",
            "active_version",
            "recommended_version",
            "baseline_version",
            "spent",
            "first_hit_usage",
            "audit_supported",
        ):
            assert data[key] == direct[key]
        assert data["best"]["metrics"]["latency"]["metric"] == LATENCY.root
        assert data["best"]["metrics"]["accuracy"]["metric"] == ACCURACY.root
        assert "The protection for latency passed" in data["summary"]
        assert SECRET not in json.dumps(data)


def test_ext_028_resume(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The user can review and approve in different clients without buying twice."""
    from examples.session_support import ACCURACY as goal
    from examples.session_support import registration, service_factory

    fields = {"session_id": "decision"}
    profile = tmp_path / "session-control"
    startup = {"request": {"objective": goal}, **fields}
    paused = _cli_session(
        profile, capsys, "start", startup, factory="examples.session_support:service_factory"
    )
    assert paused["reason"] == "diminishing_returns" and paused["status"] == "paused"
    inspection = _cli_session(
        profile, capsys, "pause", fields, factory="examples.session_support:service_factory"
    )
    assert inspection["checkpoint"] == paused["checkpoint"]
    request = {
        **fields,
        "checkpoint": paused["checkpoint"],
        "approval_id": "approved",
        "amount": 13,
    }
    directory = profile / "sessions" / digest("routing")
    host = registration(accuracy=True)
    with (
        Sessions(directory, replace(host, evaluator_id="updated")) as bound,
        pytest.raises(ValueError, match="changed"),
    ):
        bound.resume("decision", paused["checkpoint"], "approved", 13)

    policy = HTTPTokenPolicy.from_tokens(read_token="read", mutate_token="write")
    read, write = {"authorization": "Bearer read"}, {"authorization": "Bearer write"}
    route = "/v1/sessions/routing/"
    with service_factory(data_directory=str(profile), limits=ServiceLimits()) as service:
        with TestClient(
            create_http_app(service, token_policy=policy, close_service=False)
        ) as client:
            for action in ("status", "report"):
                seen = client.post(route + action, json=fields, headers=read).json()["data"]
                assert seen["spent"] == paused["spent"]
                assert "checkpoint" not in seen and paused["checkpoint"] not in seen["summary"]
            assert client.post(route + "resume", json=request, headers=read).status_code == 403
            assert (
                client.post(
                    route + "resume", json={**request, "checkpoint": "old"}, headers=write
                ).status_code
                == 409
            )
            assert (
                client.post(route + "start", json=startup, headers=write).json()["data"] == paused
            )
            reply = client.post(route + "resume", json=request, headers=write)
            assert reply.status_code == 200
            continued = reply.json()["data"]
            assert continued["spent"]["dollars"] == paused["spent"]["dollars"] + 13
            assert continued["round_count"] == paused["round_count"] + 1
            assert continued["recommended_version"] == paused["recommended_version"]
            assert continued["audit"]["seal"] != paused["audit"]["seal"]
            assert (
                client.post(
                    route + "resume", json={**request, "amount": 14}, headers=write
                ).status_code
                == 409
            )

        async def replay() -> None:
            async with Client(create_mcp_server(service)) as client:
                for action, payload in (
                    ("resume", request),
                    ("report", fields),
                    ("cancel", fields),
                ):
                    reply = await client.call_tool(
                        "librsi_session",
                        {"name": "routing", "operation": action, "payload": payload},
                    )
                    assert reply.structured_content and not reply.is_error
                    data = reply.structured_content["data"]
                    assert data["spent"] == continued["spent"]
                    assert data["receipts"] == continued["receipts"]
                    assert data["recommended_version"] == continued["recommended_version"]
                    if action == "cancel":
                        assert data["status"] == "cancelled"
                    else:
                        assert data["outcome_root"] == continued["outcome_root"]

        asyncio.run(replay())
    with Sessions(directory, host) as controller:
        final = controller.start("decision", Request(goal))
        assert final["status"] == "cancelled" and final["spent"] == continued["spent"]
