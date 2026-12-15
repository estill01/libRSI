"""Drive registered targets and third-party observations through the public HTTP projection."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from examples.observatory_batch import register
from librsi import Goal, Outcome, Run, RuntimeEngine, SQLiteRuntimeStore
from librsi.observatory import Observatory
from librsi.observatory._packing import _loopback
from librsi.observatory.goals import Goals
from librsi.observatory.native import Native
from librsi.observatory.server import create_app
from librsi.observatory.service import Service
from librsi.providers.connections import Connections, Provider
from tests.test_observe_network import Lab


def _client(service: Service) -> TestClient:
    api = TestClient(create_app(service, port=7331), base_url="http://127.0.0.1:7331")
    key = api.get("/api/status").json()["action_key"]
    if key:
        api.headers["X-Observatory"] = key
    return api


def test_http_preview_is_free_and_retry_never_reopens_used_cases(tmp_path: Path) -> None:
    target = register()
    with Observatory(tmp_path) as owner:
        service = Service(owner, goals=Goals(tmp_path, targets=[target]))
        with _client(service) as api:
            assert api.get("/api/goals").json()["targets"][-1]["mode"] == "live"
            p = "/api/goals/preview"
            goal = {"target": target.id, "goal": target.example}
            assert api.post(p, json={**goal, "factory": "other:run"}).status_code == 400
            small = api.post(p, json={**goal, "max_units": 1}).json()
            assert not small["ready"] and "15" in small["questions"][0]
            preview = api.post(p, json=goal).json()
            assert preview["ready"] and preview["limits"]["model_calls"] == 0
            request = {"submission": "stable", "goal": {**goal, "root": preview["root"]}}
            changed = {**request, "goal": {**goal, "root": "0" * 64}}
            assert api.post("/api/runs", json=changed).status_code == 409
            assert owner.history() == [] and not (tmp_path / "goals").exists()
            rid = api.post("/api/runs", json=request).json()["id"]
            result = owner.wait(rid, timeout=40)
            assert result["outcome"]["decision"] == "qualified"
            assert result["usage"]["evaluations"] == 15 and rid.startswith("live-")
            assert not api.post(p, json=goal).json()["ready"]
            assert api.post("/api/runs", json=changed).status_code == 409
            assert api.post("/api/runs", json={**request, "submission": "other"}).status_code == 409
            assert len(owner.history()) == 1 and not owner.history(mode="demo")
    # Operators may have removed the target in the meantime. Fetching the
    # original receipt does not need a callback, a new preview, or new access.
    with Observatory(tmp_path) as owner, _client(Service(owner)) as api:
        assert api.post("/api/runs", json=request).json() == {"id": rid}
        assert api.get("/api/runs/" + rid).json() == result
        assert len(owner.history()) == 1


def test_existing_runtime_and_redacted_checked_exports(tmp_path: Path) -> None:
    producer = tmp_path / "producer"
    producer.mkdir()
    private = "private-intent"
    with SQLiteRuntimeStore(producer / "runtime.sqlite") as writer:
        source = Run(run_id=private, intent=Goal(statement=private).ref)
        first = RuntimeEngine.start(source)
        assert first.transition
        writer.append(first.transition)
        with (
            Observatory(tmp_path / "other", readonly=True) as owner,
            _client(Service(owner, native=Native(producer))) as api,
        ):
            journal = api.get("/api/native").json()["journals"][0]
            url = "/api/runs/" + journal["id"]
            active = api.get(url).json()
            assert active["mode"] == "native" and active["state"] == "active"
            assert api.post(url + "/control", json={"action": "cancel"}).status_code == 403
            completed = RuntimeEngine.complete(
                first.state, Outcome(intent=source.intent, status="validated")
            )
            assert completed.transition
            writer.append(completed.transition)
            snapshot = api.get(url).json()
            assert snapshot["state"] == "completed" and snapshot["revision"] != active["revision"]
            assert api.get(url, params={"revision": active["revision"]}).status_code == 409
            assert api.get(url, params={"through": 1}).json()["outcome"] is None
            full = api.get(url + "/report", params={"revision": snapshot["revision"]})
            assert full.status_code == 200 and "Run completed" in full.text
            assert private not in full.text + json.dumps(snapshot)
    assert not (tmp_path / "other").exists()


def test_explicit_provider_listing_and_stale_settings(tmp_path: Path) -> None:
    discovery: list[int] = []

    def listing() -> list[str]:
        discovery.append(1)
        return ["item-a", "item-b"]

    def invoke(call):
        raise AssertionError("Unexpected inference")

    book = Connections(
        tmp_path / "connections.sqlite3",
        providers={"lab": Provider("lab", "Lab", invoke, listing, local=True)},
    )
    with Observatory(tmp_path) as owner, _client(Service(owner, connections=book)) as api:
        endpoint = "/api/connections"

        def update(action, previous):
            return api.post(
                endpoint,
                json={"action": action, "revision": previous["revision"], "provider": "lab"},
            )

        initial = api.get(endpoint).json()
        registration = update("add", initial).json()
        assert api.get(endpoint).json() == registration
        assert not discovery
        assert update("check", registration).json()["connections"][0]["models"] == [
            "item-a",
            "item-b",
        ]
        assert api.get(endpoint).status_code == 200 and discovery == [1]
        assert update("check", registration).status_code == 409 and discovery == [1]
        assert not owner.history()


def test_explicit_registry_discovery_charges_once_and_disconnects(tmp_path: Path) -> None:
    lab = Lab(tmp_path)
    lab.publish()
    with _loopback(lab.registry) as origin, Observatory(tmp_path / "owner") as owner:
        lab.origin = origin
        network = lab.network(verification=lab.trial)
        with _client(Service(owner, network=network)) as api:
            endpoint = "/api/network"
            assert not api.get(endpoint).json()["connected"] and lab.requests == 0
            data = api.post(endpoint, json={"action": "connect"}).json()
            assert data["connected"] and data["verification"]["state"] == "available"
            assert lab.key not in json.dumps(data) and lab.requests == 1
            request = {"network": {"action": "verify", "root": lab.root}, "submission": "trial"}
            rid = api.post("/api/runs", json=request).json()["id"]
            end = owner.wait(rid, timeout=15)
            assert end["state"] == "completed" and end["usage"]["evaluations"] == lab.calls == 512
            assert end["usage"]["prepaid_usd"] == 2.56
            assert api.post(endpoint, json={"action": "disconnect"}).json()["connected"] is False
            before = lab.requests
            assert api.post("/api/runs", json=request).json()["id"] == rid
            assert api.get("/api/runs/" + rid).json() == end
            assert lab.requests == before and lab.calls == 512
            assert api.post("/api/runs", json={**request, "submission": "new"}).status_code == 403
        network.close()
