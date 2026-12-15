"""Boundaries at the local HTTP service and terminal entry points."""

import json
import os
import socket
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from librsi.cli.main import main
from librsi.cli.observe import _bind
from librsi.observatory import Observatory
from librsi.observatory.reports import RECORDING, report
from librsi.observatory.server import create_app
from librsi.observatory.service import Service

ORIGIN = "http://127.0.0.1:7331"


def client(station: Observatory) -> TestClient:
    return TestClient(create_app(Service(station), port=7331), base_url=ORIGIN)


def snapshots(path: Path) -> dict[Path, bytes]:
    return {p: p.read_bytes() for p in path.rglob("*") if p.is_file()}


def test_passive_views_and_control_scope(tmp_path: Path) -> None:
    with Observatory(tmp_path) as station, client(station) as api:
        before = snapshots(tmp_path)
        for page in [
            "/",
            "/assets/app.js",
            "/assets/app.css",
            "/api/status",
            "/api/runs",
            f"/api/runs/{RECORDING}",
            f"/api/runs/{RECORDING}/report?through=6",
        ]:
            response = api.get(page)
            assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
            assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        assert "33.3%" not in response.text and "No terminal decision" in response.text
        assert api.get("/assets/server.py").status_code == 404
        assert api.get("/api/status", headers={"host": "other.test"}).status_code == 403
        status = api.get("/api/status").json()
        assert status["demos"] and status["action_key"] and not status["readonly"]
        payload = {"demo": "economics", "submission": "test"}
        headers = {"X-Observatory": status["action_key"], "Origin": ORIGIN}
        for invalid in (
            {},
            {"Origin": ORIGIN},
            {**headers, "Origin": "https://other.test"},
            {**headers, "Sec-Fetch-Site": "cross-site"},
        ):
            assert api.post("/api/runs", json=payload, headers=invalid).status_code == 403
        for invalid_body in (
            b'{"demo":"archive","demo":"network","submission":"oops"}',
            b"null",
            b'{"x":NaN}',
            b"0" * 33000,
        ):
            assert (
                api.post(
                    "/api/runs",
                    content=invalid_body,
                    headers={**headers, "Content-Type": "application/json"},
                ).status_code
                == 400
            )
        for extra in ("root", "path", "factory", "key", "token", "location"):
            bad = api.post("/api/runs", json={**payload, extra: "dontprint"}, headers=headers)
            assert bad.status_code == 400 and "dontprint" not in bad.text
        assert (
            api.post(
                f"/api/runs/{RECORDING}/control", json={"action": "cancel"}, headers=headers
            ).status_code
            == 409
        )
        assert station.history() == [] and snapshots(tmp_path) == before

        rid = api.post("/api/runs", json=payload, headers=headers).json()["id"]
        assert api.post("/api/runs", json=payload, headers=headers).json()["id"] == rid
        assert (
            api.post("/api/runs", json={**payload, "demo": "archive"}, headers=headers).status_code
            == 409
        )
        run = station.wait(rid, timeout=15)
        assert run["state"] == "completed" and run["mode"] == "demo"
        assert len(api.get("/api/runs").json()["runs"]) == 1
        assert station.history(mode="live") == []
        before = snapshots(tmp_path)
        assert api.get("/api/runs/" + rid).json() == run
        early = api.get("/api/runs/" + rid + "/report?through=2&style=json").json()
        assert early == station.read(rid, through=2) and early["outcome"] is None
        text = api.get("/api/runs/" + rid + "/report").text
        assert text == report(run) and run["outcome"]["limitation"] in text
        assert snapshots(tmp_path) == before
    # Closing the owner releases the lease and retires its SQLite rollback journal.
    before = snapshots(tmp_path)
    with Observatory(tmp_path, readonly=True) as station, client(station) as api:
        assert api.get("/api/status").json()["action_key"] is None
        assert api.get("/api/runs/" + rid).json() == run
        assert api.post("/api/runs", json=payload, headers=headers).status_code == 403
    assert snapshots(tmp_path) == before


def test_busy_port_falls_back_to_loopback() -> None:
    with socket.socket() as busy, socket.socket() as service:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        taken = busy.getsockname()[1]
        chosen = _bind(service, taken)
        assert chosen != taken and service.getsockname() == ("127.0.0.1", chosen)


@pytest.mark.skipif(os.name != "posix", reason="POSIX listener restart semantics")
def test_restart_reclaims_its_port_after_a_recent_http_connection() -> None:
    with socket.socket() as listener:
        port = _bind(listener, 0)
        with (
            socket.create_connection(("127.0.0.1", port), timeout=2) as browser,
            listener.accept()[0] as server,
        ):
            server.shutdown(socket.SHUT_WR)
            assert browser.recv(1) == b""
        # An active listener with reuse enabled still owns its port.
        with socket.socket() as other:
            assert _bind(other, port) != port
    with socket.socket() as restarted:
        assert _bind(restarted, port) == port


def test_cli_reports_are_read_only_and_idempotent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = ["demo", "--workspace", str(tmp_path / "data"), "--json"]

    def invoke(*args: str) -> Any:
        assert main([*base, *args]) == 0
        return json.loads(capsys.readouterr().out)

    available = invoke("--list")
    assert available[0]["key"] == "archive" and list(tmp_path.iterdir()) == []
    run = invoke("economics", "--request-id", "repeat")
    assert invoke("--report", run["id"]) == run == invoke("economics", "--request-id", "repeat")
    assert main([*base[:-1], "--report", run["id"]]) == 0
    assert capsys.readouterr().out == report(run)
    assert main(["observe", "--port", "70000"]) == 2
