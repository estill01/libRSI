from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient

from librsi.exchange import Registry
from librsi.exchange.__main__ import main
from librsi.exchange.api import create_app


def test_operator_initialization_rotation_and_snapshot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "state" / "private.db"

    def invoke(command: str, *args: Any, expected: int = 0) -> Any:
        assert main([command, str(path), *map(str, args)]) == expected
        capture = capsys.readouterr()
        if expected:
            assert capture.err and capture.out == ""
            return None
        assert not capture.err
        return json.loads(capture.out)

    info = invoke("init", "--name", "Test exchange")
    assert info["visibility"] == "private" and info == invoke("info")
    invoke("init", "--name", "Overwrite", "--public-read", expected=1)
    key_path = tmp_path / "member.key"

    def issue(actor: str, expected: int = 0) -> Any:
        return invoke(
            "grant",
            actor,
            "--organization",
            "lab",
            "--role",
            "reader",
            "--days",
            30,
            "--output",
            key_path,
            expected=expected,
        )

    issue("invalid name", expected=1)
    assert not key_path.exists()
    grant = issue("reader")
    assert key_path.stat().st_mode & 0o077 == 0
    token = key_path.read_text().strip()
    issue("other", expected=1)
    assert token not in str(grant) and key_path.read_text().strip() == token
    assert len(invoke("keys")) == 1 and invoke("keys")[0]["key_id"] == grant["key_id"]
    assert invoke("revoke", "reader", "--key-id", grant["key_id"])["revoked"] == 1
    events = invoke("events")
    assert [row["action"] for row in events] == ["create", "grant", "revoke"]
    assert token not in str(events)
    assert invoke("verify-log", "--expected", events[0]["root"]) == {"head": events[-1]["root"]}
    backup = tmp_path / "backups" / "state.db"
    invoke("backup", backup)
    invoke("backup", backup, expected=1)
    assert Registry(backup).events() == events
    invoke("serve", "--host", "0.0.0.0", expected=1)
    invoke("serve", "--port", "90000", expected=1)


def test_server_assets_and_sample_are_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    demo = str(tmp_path / "public.db")
    assert main(["demo", demo]) == 0
    db = Registry(demo)
    page = db.connect().browse()
    assert db.info.sample and db.info.visibility == "public"
    assert all(key["revoked"] for key in db.grants())
    assert page.total == 10 and page.replications == 11
    assert any(item.adverse for item in page.items)
    settings: dict[str, Any] = {}

    def serve(app: Any, **kw: Any) -> None:
        settings.update(kw)
        with TestClient(app) as browser:
            for path, mime, part in (
                ("/", "text/html", "Package registry"),
                ("/app.js", "text/javascript", "Calculate fit"),
                ("/app.css", "text/css", "@media"),
            ):
                response = browser.get(path)
                assert response.headers["content-type"].startswith(mime)
                assert part in response.text
                assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
                assert response.headers["cache-control"] == "no-store"
            assert browser.get("/public.db").status_code == 404

    monkeypatch.setattr(uvicorn, "run", serve)
    assert main(["serve", demo]) == 0
    assert settings["host"] == "127.0.0.1" and not settings["access_log"]
    assert main(["serve", demo, "--host", "0.0.0.0", "--behind-tls-proxy"]) == 0
    assert settings["host"] == "0.0.0.0"
    with TestClient(
        create_app(Registry.create(tmp_path / "private.db", name="Private"))
    ) as browser:
        assert browser.get("/").status_code == 200
        assert browser.get("/v1/registry").status_code == 401


def test_portable_imports_do_not_initialize_optional_http_servers() -> None:
    check = """
import sys
import librsi.exchange as e
assert 'librsi.exchange.client' not in sys.modules and 'librsi.exchange.bridge' not in sys.modules
assert all(getattr(e,name) is not None for name in e.__all__)
assert not hasattr(e,'arbitrary')
assert not {'fastapi','uvicorn','mcp','dspy','openai'} & sys.modules.keys()
"""
    subprocess.run([sys.executable, "-I", "-c", check], check=True)
