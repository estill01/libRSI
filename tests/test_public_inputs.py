"""Preserve intent and typed evidence at the public application interfaces."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from librsi import Evidence, serialize_record
from librsi.cli import main
from librsi.cli.main import _record
from librsi.http import create_http_app
from librsi.mcp import create_mcp_server
from librsi.service import LibRSIService, canonical_record_from_dict
from tests.block20_support import target_admission


def test_input_cannot_change_one_number_type_while_retaining_the_root(tmp_path: Path) -> None:
    record = Evidence(evidence_type="reference", data={"n": 1}, weight=1.0)
    path = tmp_path / "evidence.json"
    payload = record.to_dict()
    path.write_text(json.dumps(payload, indent=1))
    assert _record(str(path)) == record
    assert canonical_record_from_dict(payload, label="evidence") == record
    payload["data"]["weight"] = 1
    assert payload == record.to_dict()
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="canonical record"):
        canonical_record_from_dict(payload, label="evidence")
    with pytest.raises(ValueError, match="canonical record"):
        _record(str(path))


def multiple_members() -> str:
    admission = serialize_record(target_admission())
    altered = admission.replace(
        '"admission_id":', '"admission\\u005fid":"private-value","admission_id":', 1
    )
    assert altered != admission and json.loads(altered) == json.loads(admission)
    return altered


def test_cli_requires_a_single_unambiguous_document_before_admission(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "duplicate.json"
    path.write_text(multiple_members())
    command = ["--data-dir", str(tmp_path / "state"), "target", "submit", "--input", str(path)]
    assert main(command) == 2
    output = capsys.readouterr()
    assert "private-value" not in output.err and not output.out
    assert "duplicate" in json.loads(output.err)["message"]
    path.write_text(serialize_record(target_admission()))
    assert main(command) == 0


def test_http_json_is_checked_before_dispatch_even_if_the_final_value_would_pass(
    tmp_path: Path,
) -> None:
    with (
        LibRSIService.local(tmp_path) as service,
        TestClient(create_http_app(service, close_service=False)) as http,
    ):
        headers = {"content-type": "application/json"}
        admission = target_admission()
        body = '{"record":' + multiple_members() + "}"
        bad = http.post("/v1/targets", content=body, headers=headers)
        assert bad.status_code == 422 and "private-value" not in bad.text
        assert service.controller.agent_store.get_admission(admission.admission_id) is None
        assert http.post("/v1/targets", json={"record": admission.to_dict()}).status_code == 200


def test_http_action_limits_and_permissions_do_not_coerce_json_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    observed = []
    with LibRSIService.local(tmp_path) as service:

        def seen(name: str, bounds: Any) -> None:
            observed.append((name, bounds.max_actions, bounds.allow_application))
            raise ValueError("dispatched")

        monkeypatch.setattr(service, "run_managed", seen)
        with TestClient(create_http_app(service, close_service=False)) as http:
            path = "/v1/runs/r/managed"
            for body in (
                '{"max_actions":true}',
                '{"max_actions":1.0}',
                '{"max_actions":"1"}',
                '{"max_actions":1,"allow_application":"yes"}',
                '{"max_actions":1,"allow_application":1}',
                '{"max_actions":2,"max_actions":1}',
                '{"max_actions":1,"allow_application":false,"allow_application":true}',
            ):
                assert (
                    http.post(
                        path, content=body, headers={"content-type": "application/json"}
                    ).status_code
                    == 422
                )
            assert observed == []
            assert http.post(path, json={"max_actions": 1}).status_code == 400
            assert observed == [("r", 1, False)]


def test_mcp_rechecks_a_typed_count_before_looking_up_a_run(tmp_path: Path) -> None:
    async def exercise() -> None:
        with LibRSIService.local(tmp_path) as service:
            async with Client(create_mcp_server(service)) as client:
                for value in (True, "1", 1.0, 1):
                    result = await client.call_tool(
                        "librsi_run_managed", {"run_id": "missing", "max_actions": value}
                    )
                    assert result.is_error
                    content = getattr(result.content[0], "text", "")
                    assert ("unknown external run id" in content) == (type(value) is int), content

    asyncio.run(exercise())


def test_numbers_must_be_finite_before_a_request_reaches_the_host(tmp_path: Path) -> None:
    from librsi import deserialize_record

    original = serialize_record(Evidence(evidence_type="measurement", data={"loss": 3}))
    assert '"loss":3' in original
    with (
        LibRSIService.local(tmp_path) as service,
        TestClient(create_http_app(service, close_service=False)) as http,
    ):
        for literal in ("NaN", "Infinity", "-Infinity", "1e9999"):
            with pytest.raises(ValueError, match="finite"):
                deserialize_record(original.replace('"loss":3', '"loss":' + literal))
            data = '{"query":{"limit":' + literal + "}}"
            response = http.post(
                "/v1/knowledge/query", content=data, headers={"content-type": "application/json"}
            )
            assert (
                response.status_code == 422
                and response.json()["message"] == "request validation failed"
            )
