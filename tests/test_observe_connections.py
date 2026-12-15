"""Exercise named, host-bound connections. No real credentials or external calls."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from typing import Any

import pytest

from librsi.providers import _model_sources as sources
from librsi.providers.connections import Completion, Connections, Provider, load_providers
from librsi.resources import Budget, Ledger


def _change(book: Connections, action: str, name: str) -> dict[str, Any]:
    return book.update({"action": action, "revision": book.view()["revision"], "provider": name})


def test_catalog_never_discovers_or_calls_models_during_reads_and_no_raw_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    key = "fixture-vendor-secret"
    monkeypatch.setenv("OPENAI_API_KEY", key)

    def fetch(url: str, headers: dict[str, str], timeout: float, **rest: Any) -> dict[str, Any]:
        calls.append((url, headers.get("Authorization") == f"Bearer {key}", rest["body"]))
        return {"data": [{"id": "a"}, {"id": "a"}, {"id": "b"}]}

    monkeypatch.setattr(sources, "_fetch", fetch)
    path = tmp_path / "new" / "models.db"
    book = Connections(path)
    initial = book.view()
    assert not path.parent.exists() and initial["policy"]["mode"] == "off"
    settings = _change(book, "add", "openai")
    assert settings == Connections(path).view()
    assert settings["connections"][0]["health"] == "unchecked"
    assert calls == []
    for field in ("credential", "base_url", "api_key", "path", "models"):
        with pytest.raises(ValueError, match="unexpected connection fields"):
            book.update(
                dict(
                    revision=settings["revision"],
                    action="check",
                    provider="openai",
                    **{field: "arbitrary"},
                )
            )
    assert not calls
    latest = _change(book, "check", "openai")
    assert calls == [("https://api.openai.com/v1/models", True, None)]
    assert latest["connections"][0]["models"] == ["a", "b"]
    assert latest["connections"][0]["health"] == "available"
    assert key not in json.dumps(book.view()) and key.encode() not in path.read_bytes()
    assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(PermissionError, match="changed"):
        book.update(dict(revision=settings["revision"], action="remove", provider="openai"))
    _change(book, "disable", "openai")
    with pytest.raises(ValueError, match="invalid action"):
        _change(book, "check", "openai")
    assert len(calls) == 1
    _change(book, "enable", "openai")
    _change(book, "remove", "openai")
    assert Connections(path).view()["connections"] == []


def test_catalog_failure_does_not_persist_credentials_or_arbitrary_exception_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "key-hidden-by-host"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    calls = []

    def fetch(url: str, headers: dict[str, str], timeout: float, **rest: Any) -> dict[str, Any]:
        calls.append((url, headers["x-api-key"] == secret))
        if len(calls) == 1:
            raise RuntimeError("diagnostics include " + secret)
        return {"data": [{"id": secret}]}

    monkeypatch.setattr(sources, "_fetch", fetch)
    book = Connections(tmp_path / "db")
    _change(book, "add", "anthropic")
    for _ in range(2):
        value = _change(book, "check", "anthropic")
        assert value["connections"][0]["health"] == "unavailable"
        assert not value["connections"][0]["models"]
        assert secret not in json.dumps(value)
        assert secret.encode() not in book.path.read_bytes()
    assert calls == [("https://api.anthropic.com/v1/models", True)] * 2
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    _change(Connections(book.path), "check", "anthropic")
    assert len(calls) == 2


def test_discovery_cannot_undo_concurrent_revocation(tmp_path: Path) -> None:
    started, finish = Event(), Event()

    def catalog() -> list[str]:
        started.set()
        assert finish.wait(3)
        return ["must-not-appear"]

    p = Provider("fx", "Test", lambda _: Completion("x"), catalog)
    a = Connections(tmp_path / "store", providers={"fx": p})
    b = Connections(a.path, providers={"fx": p})
    _change(a, "add", "fx")
    with ThreadPoolExecutor(1) as pool:
        work = pool.submit(_change, a, "check", "fx")
        try:
            assert started.wait(3)
            _change(b, "disable", "fx")
        finally:
            finish.set()
        with pytest.raises(PermissionError, match="changed"):
            work.result(timeout=5)
    row = Connections(a.path, providers={"fx": p}).view()["connections"][0]
    assert not row["enabled"] and not row["models"] and not row["checked"]


def test_portable_registry_requires_host_ownership_and_accepts_no_inline_credentials(
    tmp_path: Path,
) -> None:
    path = tmp_path / "registry.json"
    item = dict(
        id="provider",
        label="Provider",
        revision="v1",
        base_url="https://example.invalid/v1",
        credential="PROVIDER_API_KEY",
    )

    def write(**changes: Any) -> None:
        path.write_text(
            json.dumps({"schema": "librsi.providers/v1", "providers": [item | changes]})
        )

    for changes in (
        dict(credential=None),
        dict(credential="arbitrary"),
        dict(secret="arbitrary"),
        dict(base_url="http://example.invalid"),
        dict(base_url="https://wrong@example.invalid"),
        dict(base_url="https://example.invalid?key=invalid"),
    ):
        write(**changes)
        with pytest.raises(ValueError):
            load_providers(path)
    write()
    assert list(load_providers(path)) == ["provider"]
    path.chmod(0o666)
    with pytest.raises(ValueError, match="operator"):
        load_providers(path)
    link = tmp_path / "alias"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="operator"):
        load_providers(link)


def test_unavailable_provider_host_and_invalid_policy_edits_do_not_displace_current_settings(
    tmp_path: Path,
) -> None:
    def factory(revision: str) -> Connections:
        host = Provider("manual", "Custom", lambda _: Completion("none"), revision=revision)
        return Connections(tmp_path / "db", providers={host.id: host})

    book = factory("a")
    _change(book, "add", "manual")
    state = _change(book, "check", "manual")
    assert state["connections"][0]["health"] == "manual"
    base = {"provider": "manual", "model": "custom"}
    policy: dict[str, Any] = {"mode": "manual", "models": [base]}
    for changes in (
        dict(calls=True),
        dict(max_usd=float("nan")),
        dict(tokens=0),
        dict(output_tokens=0),
        dict(models=[base, base]),
        dict(roles={"reflection": True}),
        dict(roles={"reflection": 1}),
        dict(models=[base | {"provider": "not-registered"}]),
        dict(models=[base | {"effort": "high"}]),
        dict(models=[base | {"secret": "not-allowed"}]),
        dict(models=[base | {"model": "sk-not-accepted"}]),
        dict(mode="invented"),
        dict(preference="invented"),
        dict(minimum_quality=2),
    ):
        with pytest.raises(ValueError):
            book.update(
                dict(action="configure", policy=policy | changes, revision=state["revision"])
            )
    assert state == book.view()
    saved = book.update(dict(action="configure", policy=policy, revision=state["revision"]))
    changed = factory("b")
    assert changed.view()["connections"][0]["health"] == "changed"
    with pytest.raises(PermissionError):
        changed.session(
            Ledger(Budget()), roles=("reflection",), disclosure=True, revision=saved["revision"]
        )
    with pytest.raises(ValueError, match="matching"):
        _change(changed, "enable", "manual")
    disabled = changed.update(dict(action="off", revision=changed.view()["revision"]))
    assert disabled["policy"] == {**saved["policy"], "mode": "off"}
    with pytest.raises(ValueError, match="unregistered"):
        changed.update(
            dict(action="configure", policy=saved["policy"], revision=disabled["revision"])
        )
    with pytest.raises(PermissionError, match="off"):
        changed.session(
            Ledger(Budget()), roles=("reflection",), disclosure=True, revision=disabled["revision"]
        )
    removed = _change(changed, "remove", "manual")
    assert removed["policy"]["mode"] == "off" and not removed["policy"]["models"]
    with sqlite3.connect(book.path) as db:
        db.execute("UPDATE model_catalog SET settings='{}'")
    with pytest.raises(ValueError, match="unreadable"):
        changed.view()


def test_local_openai_compatible_endpoint_and_redirect_refusal(tmp_path: Path) -> None:
    seen: list[Any] = []

    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def do_GET(self) -> None:
            seen.append(self.path)
            if len(seen) > 1:
                self.send_response(307)
                self.send_header("Location", "/unexpected")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"data":[{"id":"local-model"}]}')

        def do_POST(self) -> None:
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, data["messages"], data["max_tokens"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                b'{"model":"local-model","choices":[{"finish_reason":"stop","message":{"content":"ok"}}],"usage":{"prompt_tokens":8,"completion_tokens":2}}'
            )

    with ThreadingHTTPServer(("127.0.0.1", 0), Endpoint) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        try:
            path = tmp_path / "providers.json"
            value = dict(
                id="desk",
                label="Local",
                revision="v1",
                base_url=f"http://127.0.0.1:{server.server_port}/v1",
            )
            path.write_text(json.dumps(dict(schema="librsi.providers/v1", providers=[value])))
            settings = Connections(tmp_path / "db", providers=load_providers(path))
            _change(settings, "add", "desk")
            state = _change(settings, "check", "desk")
            assert state["connections"][0]["models"] == ["local-model"]
            state = settings.update(
                dict(
                    revision=state["revision"],
                    action="configure",
                    policy=dict(
                        mode="manual", models=[{"provider": "desk", "model": "local-model"}]
                    ),
                )
            )
            session = settings.session(
                Ledger(Budget()), revision=state["revision"], disclosure=True, roles=("planning",)
            )
            assert session.complete("planning", "Hello", validate=lambda s: s == "ok") == "ok"
            assert session.receipts[0]["usage"]["tokens"] == 10
            assert _change(settings, "check", "desk")["connections"][0]["health"] == "unavailable"
            assert seen == [
                "/v1/models",
                ("/v1/chat/completions", [{"role": "user", "content": "Hello"}], 512),
                "/v1/models",
            ]
        finally:
            server.shutdown()
            worker.join(2)
        assert not worker.is_alive()
