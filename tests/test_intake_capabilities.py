"""Service discovery reports configured intake routes without invoking them."""

import asyncio
from pathlib import Path

import pytest

from librsi.service import LibRSIService

from .test_goal_intake import Proposer, service

_INTAKE = {
    "intake.adapters": "librsi_intake_adapters",
    "intake.submit": "librsi_intake",
    "intake.status": "librsi_intake_status",
}


def test_capabilities_add_only_registered_intake_operations(tmp_path: Path) -> None:
    def forbidden(_request: object) -> None:
        pytest.fail("Capability inspection must not collect host observations")

    backend = Proposer()
    with (
        LibRSIService.local(tmp_path / "plain") as plain,
        service(tmp_path / "goals", backend, forbidden) as configured,
    ):
        base = plain.capabilities()["data"]
        assert base["intake_configured"] is False
        assert not any(op.startswith("intake.") for op in base["operations"])
        assert configured.capabilities()["data"] == {
            **base,
            "intake_configured": True,
            "operations": [*base["operations"], *_INTAKE],
        }
        assert configured.intake_adapters()["operation"] in _INTAKE
        assert backend.calls == []


@pytest.mark.parametrize("enabled", [False, True])
def test_http_discovery_does_not_grant_submission(tmp_path: Path, enabled: bool) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from librsi.http import HTTPTokenPolicy, create_http_app

    engine = service(tmp_path) if enabled else LibRSIService.local(tmp_path)
    policy = HTTPTokenPolicy.from_tokens(read_token="fixture-read", mutate_token="fixture-write")
    read = {"Authorization": "Bearer fixture-read"}
    with TestClient(create_http_app(engine, token_policy=policy)) as client:
        response = client.get("/v1/capabilities", headers=read).json()
        assert response == engine.capabilities()
        assert [name for name in response["data"]["operations"] if name.startswith("intake.")] == (
            list(_INTAKE) if enabled else []
        )
        catalog = client.get("/v1/intake/adapters", headers=read).json()
        assert catalog["data"]["enabled"] is enabled
        body = {"request_id": "example", "goal": "Improve this prompt"}
        assert client.post("/v1/intake", json=body, headers=read).status_code == 403


@pytest.mark.parametrize("enabled", [False, True])
def test_mcp_tools_match_advertised_intake_operations(tmp_path: Path, enabled: bool) -> None:
    pytest.importorskip("mcp")
    from mcp import Client

    from librsi.mcp import create_mcp_server

    async def inspect() -> None:
        with service(tmp_path) if enabled else LibRSIService.local(tmp_path) as engine:
            async with Client(create_mcp_server(engine)) as client:
                tools = {tool.name for tool in (await client.list_tools()).tools}
                result = await client.call_tool("librsi_capabilities", {})
                assert not result.is_error and result.structured_content == engine.capabilities()
                advertised = result.structured_content["data"]["operations"]
                for operation, tool in _INTAKE.items():
                    assert (tool in tools) == (operation in advertised) == enabled

    asyncio.run(inspect())
