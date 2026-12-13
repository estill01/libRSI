"""Opt-in autonomous projections exercise the same operator-owned profile."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from librsi.autonomous import Budget, MaintenancePolicy
from librsi.cli import main
from librsi.cli.autonomous import offline_binding
from librsi.errors import RSICapabilityError
from librsi.http import HTTPTokenPolicy, create_http_app
from librsi.mcp import create_mcp_server
from librsi.recursion import RecursionPolicy
from librsi.service import LibRSIService, RegisteredImprovements


def trusted_factory(*, data_directory, limits):
    return LibRSIService.local(
        data_directory,
        limits=limits,
        improvement_bindings=(replace(offline_binding(), name="local", allow_adoption=False),),
    )


def test_local_cli_defaults_are_offline_and_exact_results_survive_restart(tmp_path, capsys):
    def call(*options):
        assert main(["--data-dir", str(tmp_path), "autonomous", *options]) == 0
        return json.loads(capsys.readouterr().out)

    assert call("history")["data"] == {"items": [], "total": 0}
    plan = call("plan", "offline", "--adopt")
    assert plan["operation"] == "autonomous.plan" and plan["data"]["budget"]["model_calls"] == 0
    assert plan["data"]["verification"] == "independent"
    run = call("improve", "--run-id", "estimate")
    assert run["data"]["best_candidate"] == {"offset": 2}
    assert run["data"]["active"] == {"offset": 0}
    assert run["run_id"] == "estimate"
    assert call("improve", "--run-id", "estimate") == run
    assert call("history")["data"] == {"items": [run["data"]], "total": 1}
    assert call("maintain")["data"]["active"] == {"offset": 0}
    assert (
        call("history", "local", "--factory", f"{__name__}:trusted_factory")["data"]["total"] == 0
    )


def test_registration_is_opt_in_scoped_and_checked_before_executor_use(tmp_path):
    binding = offline_binding()
    with LibRSIService.local(tmp_path) as service:
        assert not service.autonomous_enabled
        with pytest.raises(RSICapabilityError):
            service.autonomous("plan", "offline")
        with pytest.raises(TypeError):
            LibRSIService(service.controller, improvements={})
        with TestClient(create_http_app(service, close_service=False)) as client:
            assert client.post("/v1/autonomous/offline/plan", json={}).status_code == 404
    for parameters in (
        {"name": "../elsewhere"},
        {"search": ""},
        {"group_key": "/bad"},
        {"seed": False},
        {"recursive": 1},
        {"qualification_cases": "text"},
        {"target": object()},
        {"maintenance": object()},
        {"allow_adoption": False, "maintenance": replace(binding.maintenance, authorized=True)},
    ):
        with pytest.raises((TypeError, ValueError)):
            replace(binding, **parameters)
    for duplicate in ([], [binding, binding], [object()]):
        with pytest.raises((TypeError, ValueError)):
            RegisteredImprovements(tmp_path, duplicate)

    registry = RegisteredImprovements(tmp_path, [replace(binding, maintenance=None)])
    for operation, arguments, error in [
        ("unsupported", {}, ValueError),
        ("plan", {"run_id": "x"}, ValueError),
        ("improve", {}, ValueError),
        ("improve", {"run_id": "bad/run"}, ValueError),
        ("maintain", {}, PermissionError),
        ("history", {"adopt": True}, ValueError),
        ("history", {"limit": 0}, ValueError),
        ("plan", {"adopt": "true"}, TypeError),
        ("improve", {"run_id": "one", "adopt": True}, PermissionError),
    ]:
        with pytest.raises(error):
            registry.request(operation, "offline", **arguments)
    with pytest.raises(KeyError):
        registry.request("history", "unknown")
    with pytest.raises(PermissionError):
        RegisteredImprovements(
            tmp_path, [replace(binding, maintenance=replace(binding.maintenance, authorized=True))]
        ).request("maintain", "offline")


def test_mcp_and_http_use_the_same_registration_but_separate_authority(tmp_path):
    read = {"authorization": "Bearer read"}
    mutate = {"authorization": "Bearer mutate"}
    apply = {"authorization": "Bearer apply"}
    tokens = HTTPTokenPolicy.from_tokens(
        read_token="read", mutate_token="mutate", apply_token="apply"
    )
    binding = replace(offline_binding(), allow_adoption=False, recursion_policy=RecursionPolicy())
    prefix = "/v1/autonomous/offline"
    with LibRSIService.local(tmp_path, improvement_bindings=(binding,)) as service:
        with TestClient(
            create_http_app(service, token_policy=tokens, close_service=False)
        ) as client:
            assert client.get(prefix + "/history").status_code == 403
            caps = client.get("/v1/capabilities", headers=read).json()["data"]
            assert caps["improvement_bindings"] == ["offline"]
            assert "autonomous.improve" in caps["operations"]
            plan = client.post(prefix + "/plan", headers=read, json={}).json()
            assert plan["data"]["ready"]
            assert (
                client.post(prefix + "/plan", headers=read, json={"budget": 100}).status_code == 422
            )
            assert (
                client.post(prefix + "/plan", headers=read, json={"adopt": "true"}).status_code
                == 422
            )
            body = {"run_id": "registered"}
            assert client.post(prefix + "/improve", headers=read, json=body).status_code == 403
            for auth in (mutate, apply):
                assert (
                    client.post(
                        prefix + "/improve", headers=auth, json={**body, "adopt": True}
                    ).status_code
                    == 403
                )
            result = client.post(prefix + "/improve", headers=mutate, json=body).json()
            assert result["data"]["disposition"] == "qualified"
            assert client.get(prefix + "/history", headers=read).json()["data"]["total"] == 1
            assert client.post(prefix + "/maintain", headers=read, json={}).status_code == 403

        async def exercise():
            async with Client(create_mcp_server(service)) as client:
                manifest = {tool.name: tool for tool in (await client.list_tools()).tools}
                assert set(manifest["librsi_autonomous_improve"].input_schema["properties"]) == {
                    "name",
                    "run_id",
                }

                async def request(operation, **kwargs):
                    answer = await client.call_tool(
                        "librsi_autonomous_" + operation, {"name": "offline", **kwargs}
                    )
                    assert not answer.is_error
                    return answer.structured_content

                assert await request("plan") == plan
                assert await request("improve", run_id="registered") == result
                assert (await request("history"))["data"]["items"] == [result["data"]]
                assert (await request("maintain"))["data"]["active"] == {"offset": 0}

        asyncio.run(exercise())


def test_protected_http_maintenance_is_bound_and_host_errors_are_masked(tmp_path):
    def fail(*_):
        raise ValueError("private reference or provider details")

    before = offline_binding()
    config = replace(
        before,
        maintenance=MaintenancePolicy(
            qualification_cases=(100, 101), now=1, authorized=True, budget=Budget(evaluations=2)
        ),
    )
    token_policy = HTTPTokenPolicy.from_tokens(apply_token="apply")
    with LibRSIService.local(
        tmp_path, improvement_bindings=(config, replace(before, name="bad", evaluator=fail))
    ) as service:
        with TestClient(create_http_app(service, close_service=False)) as public:
            assert (
                public.post("/v1/autonomous/offline/maintain", json={"adopt": True}).status_code
                == 403
            )
        with TestClient(
            create_http_app(service, token_policy=token_policy, close_service=False)
        ) as client:
            client.headers.update({"authorization": "Bearer apply"})
            monitored = client.post("/v1/autonomous/offline/maintain", json={"adopt": True})
            assert monitored.status_code == 200 and "decision" in monitored.json()["data"]
            failure = client.post("/v1/autonomous/bad/improve", json={"run_id": "unknown"})
            assert failure.status_code == 409 and "private" not in failure.text


def test_binding_freezes_inputs_and_enforces_response_bounds(tmp_path):
    initial = offline_binding()
    data = [{"group": "first"}, {"group": "second"}]
    binding = replace(
        initial,
        group_key="group",
        development_cases=data,
        qualification_cases=[{"group": "third"}, {"group": "fourth"}],
        verification_cases=(),
    )
    data[0]["group"] = "second"
    registry = RegisteredImprovements(tmp_path, [binding])
    assert registry.request("plan", "offline")["data"]["ready"]
    assert registry.names == ("offline",)
