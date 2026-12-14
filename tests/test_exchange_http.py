"""Exercise the wire contract with isolated registries and only loopback traffic."""

from __future__ import annotations

import json
import math
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from librsi.exchange.api import MAX_REQUEST, create_app
from librsi.exchange.client import Client, Unavailable
from librsi.exchange.contracts import Row
from librsi.exchange.registry import ExchangeError
from librsi.exchange.scoring import assess

from .exchange_fixtures import DESTINATION, Network, evidence, profile


@contextmanager
def _serve(app: FastAPI) -> Iterator[str]:
    """Keep the kernel-assigned port bound through startup. Stop even after a failed check."""
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=0,
        log_config=None,
        access_log=False,
        ws="none",
        lifespan="off",
        loop="asyncio",
        http="h11",
    )
    server = uvicorn.Server(config)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        worker = threading.Thread(target=server.run, args=([listener],), daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                assert worker.is_alive() and time.monotonic() < deadline
                time.sleep(0.005)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            worker.join(timeout=5)
            assert not worker.is_alive()


@contextmanager
def _denied(status: int) -> Iterator[None]:
    with pytest.raises(ExchangeError) as exc:
        yield
    assert exc.value.status == status


def test_client_pins_private_audience_for_review_and_version_changes(tmp_path: Path) -> None:
    net = Network(tmp_path)
    with _serve(create_app(net.db)) as origin:
        author = Client(origin, token=net.publisher)
        editor = Client(origin, token=net.curator)
        reader = Client(origin, token=net.reader, destination=net.db.info.destination)
        assert author.identity() == net.author.identity()
        assert author.destination == net.db.info.destination
        with _denied(401):
            Client(origin).identity()
        wrong = Client(origin, token=net.publisher, destination=DESTINATION)
        with _denied(409):
            wrong.identity()
        with _denied(409):
            wrong.browse()
        with _denied(403):
            reader.submit(net.item, disclose=True)
        with pytest.raises(ValueError, match="destination"):
            author.submit(replace(net.item, destination=DESTINATION), disclose=True)
        with pytest.raises(ValueError, match="rights"):
            author.submit(net.item, disclose=False)
        assert author.browse(view="mine").total == 0

        submitted = author.submit(net.item, disclose=True)
        assert submitted.state == "pending" and submitted.root == net.root
        assert editor.browse(view="pending").items == author.browse(view="mine").items
        with _denied(404):
            reader.get(net.root)
        with _denied(403):
            author.review(net.root, approve=True, reason="Own submission")
        assert editor.review(net.root, approve=True, reason="Reviewed").state == "published"
        assert reader.get(net.root) == net.other.get(net.root)

        rejected = author.submit(replace(net.item, version=2), disclose=True)
        third = replace(net.item, version=3)
        with _denied(409):
            author.submit(third, disclose=True)
        assert editor.review(rejected.root, approve=False, reason="Duplicate").state == "rejected"
        current = author.submit(third, disclose=True)
        editor.review(current.root, approve=True, reason="Revised")
        assert reader.get(net.root).state == "superseded"
        assert reader.versions("north", "shortlist", limit=1)[0]["root"] == current.root
        assert [v["version"] for v in reader.versions("north", "shortlist", before=3)] == [1]
        assert [v["version"] for v in author.versions("north", "shortlist")] == [3, 2, 1]

        second = net.publish(replace(net.item, name="related"))
        page = reader.browse(q="strongest options", family="routing", publisher="north", limit=1)
        assert page.items[0].root == second and page.before is not None
        assert reader.browse(before=page.before).items[0].root == current.root
        with _denied(403):
            reader.withdraw(current.root, reason="Outdated")
        assert author.withdraw(current.root, reason="Outdated").state == "withdrawn"
        with _denied(410):
            reader.get(current.root)
        assert [v.root for v in reader.browse().items] == [second]
        net.db.revoke("reviewer")
        with _denied(401):
            reader.browse()


def test_public_read_and_explicit_assessment_track_all_replications(tmp_path: Path) -> None:
    net = Network(tmp_path, public=True)
    net.author.submit(net.item, disclose=True)
    third = net.db.grant("west", organization="coast", role="contributor")
    app = create_app(net.db)
    with _serve(app) as origin, TestClient(app) as http:
        guest = Client(origin)
        peer = Client(origin, token=net.peer)
        assert guest.identity().member is None
        assert guest.browse().items == () and guest.versions("north", "shortlist") == []
        with _denied(403):
            guest.browse(view="pending")
        with _denied(404):
            guest.get(net.root)
        net.editor.review(net.root, approve=True, reason="Open terms")
        assert guest.get(net.root).package == net.item
        with _denied(403):
            guest.submit(net.item, disclose=True)
        good = evidence("south", gain=0.1)
        with pytest.raises(ValueError, match="rights"):
            peer.replicate(net.root, good, disclose=False)
        assert not guest.get(net.root).replications
        assert peer.replicate(net.root, good, disclose=True).state == "replicated"
        assert guest.browse().replications == 1

        def scenario(**changes: object) -> Row:
            requested = profile(**changes)
            before = net.db.verify_log()
            response = http.post(
                f"/v1/packages/{net.root}/assess", json={"profile": requested.to_dict()}
            )
            assert response.status_code == 200 and net.db.verify_log() == before
            expected = assess(guest.get(net.root), requested, now=net.now)
            assert response.json() == expected.to_dict()
            return expected.to_dict()

        estimate = scenario(min_replications=1)
        assert estimate["decision"] == "trial"
        lower = 0.1 - math.sqrt(2 * math.log(80) / 4096)
        assert estimate["lower"] == pytest.approx(lower)
        assert estimate["conservative_net"] == pytest.approx((lower * 2 + 0.01) * 10_000 - 20)
        assert estimate["break_even_uses"] == math.ceil(20 / (lower * 2 + 0.01))
        assert scenario(uses=1)["reasons"] == ["net_value"]
        assert scenario(methods=())["decision"] == "incompatible"

        negative = evidence("west", gain=-0.02, failures=1)
        west = Client(origin, token=third)
        assert west.replicate(net.root, negative, disclose=True).state == "replicated"
        entry = guest.browse().items[0]
        assert (entry.reports, entry.adverse) == (2, 1)
        blocked = scenario()
        assert blocked["decision"] == "hold" and "nonpositive_gain" in blocked["reasons"]
        assert [r["source"] for r in blocked["estimates"]] == ["north", "south", "west"]
        with _denied(403):
            peer.retract(net.root, actor="west", reason="Wrong study")
        assert west.retract(net.root, actor="west", reason="Wrong study").state == "retracted"
        assert guest.get(net.root).retracted == 1
        assert scenario()["reasons"] == ["retracted_report"]
        net.now = net.item.expires_at
        assert not guest.browse().items
        with _denied(410):
            guest.get(net.root)


def test_request_boundaries_return_only_safe_explanations(tmp_path: Path) -> None:
    net = Network(tmp_path)
    path = "/v1/packages"
    grant = f"Bearer {net.publisher}"
    marker = "private-aggregate-row"
    package = {**net.item.to_dict(), "summary": marker}
    payload = {"package": package, "disclose": True}
    with TestClient(create_app(net.db)) as http:
        assert http.get("/health").json() == http.get("/ready").json() == {"ok": True}

        def refusal(response: Any, code: int) -> None:
            assert response.status_code == code
            assert set(response.json()) == {"error"} and response.json()["error"]
            for private in (net.publisher, net.reader, net.item.evidence.cohort, marker):
                assert private not in response.text and private not in str(response.headers)
            assert response.headers["cache-control"] == "no-store"
            assert response.headers["referrer-policy"] == "no-referrer"
            assert response.headers["x-content-type-options"] == "nosniff"
            if code == 401:
                assert response.headers["www-authenticate"] == "Bearer"

        refusal(http.get(path), 401)
        refusal(http.get(path, headers={"Authorization": marker}), 401)
        repeated = [("Authorization", grant), ("Authorization", f"Bearer {net.reader}")]
        refusal(http.get(path, headers=repeated), 401)
        reader = {"Authorization": f"Bearer {net.reader}"}
        refusal(http.post(path, headers=reader, json=payload), 403)
        http.headers["Authorization"] = grant
        refusal(http.get(path, params={"limit": marker}), 422)
        refusal(http.get(path, params=[("q", marker), ("q", "more")]), 422)
        refusal(http.get(path, headers={"X-LibRSI-Destination": DESTINATION}), 409)
        refusal(http.post(path, json={**payload, "disclose": 1}), 422)
        refusal(http.post(path, json={**payload, "rows": [marker]}), 422)
        refusal(http.post(path, json={"package": {**package, "schema": 2}, "disclose": True}), 422)
        refusal(http.post(path, content=marker), 415)
        refusal(http.post(path, json=payload, headers={"Content-Encoding": "gzip"}), 415)
        http.headers["Content-Type"] = "application/json; charset=utf-8"
        refusal(http.post(path, content=b'{"disclose":true,"disclose":false}'), 422)
        refusal(http.post(path, content=b" " * (MAX_REQUEST + 1)), 413)
        chunks = iter((b" " * MAX_REQUEST, b"\n"))
        refusal(http.post(path, content=chunks), 413)
        assert not net.editor.browse(view="pending").items
        raw = json.dumps(payload).encode().ljust(MAX_REQUEST)
        exact = http.post(path, content=raw)
        assert exact.status_code == 200 and exact.json()["state"] == "pending"
        assert net.publisher not in exact.text and marker not in exact.text


@pytest.mark.parametrize("public", [True, False])
def test_openapi_documents_visibility_and_typed_contracts(tmp_path: Path, public: bool) -> None:
    net = Network(tmp_path, public=public)
    with TestClient(create_app(net.db)) as http:
        spec = http.get("/openapi.json").json()
    paths, components = spec["paths"], spec["components"]
    assert components["securitySchemes"]["bearer"] == {"type": "http", "scheme": "bearer"}
    packages = paths["/v1/packages"]
    assert not any(key in path for key in ("grant", "revoke", "backup") for path in paths)
    assert ({} in packages["get"]["security"]) is public
    assert packages["post"]["security"] == [{"bearer": []}]
    for path, methods in paths.items():
        for verb, operation in methods.items():
            responses = operation["responses"]
            error = responses["422"]["content"]["application/json"]["schema"]
            assert error == {"$ref": "#/components/schemas/ExchangeError"}
            if verb == "post":
                body = operation["requestBody"]["content"]["application/json"]["schema"]
                assert body["additionalProperties"] is False
                assert set(body["required"]) == set(body["properties"])
                assert ({} in operation["security"]) is (path.endswith("/assess") and public)
    for endpoint, field, kind in (
        ("/v1/packages", "package", "Package"),
        ("/v1/packages/{root}/replications", "evidence", "Evidence"),
        ("/v1/packages/{root}/assess", "profile", "Profile"),
    ):
        request = paths[endpoint]["post"]["requestBody"]
        schema = request["content"]["application/json"]["schema"]
        assert schema["properties"][field]["$ref"] == f"#/components/schemas/{kind}"
        assert components["schemas"][kind]["type"] == "object"
    versions = paths["/v1/versions/{publisher}/{name}"]["get"]["responses"]["200"]
    assert (
        versions["content"]["application/json"]["schema"]["$ref"] == "#/components/schemas/Versions"
    )
    assert components["schemas"]["Versions"]["properties"]["items"]["type"] == "array"
    assert components["schemas"]["ExchangeError"]["properties"]["error"]["type"] == "string"


def test_client_checks_transport_options_before_connecting() -> None:
    for origin in ("http://example.invalid", "https://example.invalid/nested", "localhost"):
        with pytest.raises(ValueError, match="origin"):
            Client(origin)
    with pytest.raises(ValueError, match="destination"):
        Client("https://example.invalid", destination="unknown")
    with pytest.raises(ValueError, match="credential"):
        Client("https://example.invalid", token="")
    with pytest.raises(ValueError):
        Client("https://example.invalid", timeout=-1)
    assert Client("https://example.invalid", destination=DESTINATION).destination == DESTINATION


def test_client_rejects_inconsistent_or_unusable_replies(tmp_path: Path) -> None:
    net = Network(tmp_path, public=True)
    root = net.publish()
    app = FastAPI()
    reply: Response

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    def serve() -> Response:
        return reply

    with _serve(app) as origin:
        guest = Client(origin, destination=net.db.info.destination)
        for invalid in (
            Response("offline", media_type="text/plain"),
            Response(b"{", media_type="application/json"),
            JSONResponse({"unexpected": True}),
            JSONResponse({"unexpected": True}, status_code=503),
            JSONResponse({"unexpected": True}, status_code=302),
            JSONResponse({"payload": "a" * (2 * 1024 * 1024)}),
        ):
            reply = invalid
            with pytest.raises(Unavailable):
                guest.identity()

        reply = JSONResponse(net.other.identity().to_dict())
        observer = Client(origin)
        assert observer.destination == net.db.info.destination
        other = Network(tmp_path / "other", public=True)
        reply = JSONResponse(other.other.identity().to_dict())
        with _denied(409):
            observer.identity()
        assert observer.destination == net.db.info.destination

        reply = JSONResponse(net.other.browse().to_dict())
        with pytest.raises(Unavailable):
            guest.browse(family="different")
        reply = JSONResponse(net.other.get(root).to_dict())
        with pytest.raises(Unavailable):
            guest.get(evidence().cohort)
        reply = JSONResponse({"root": evidence().cohort, "state": "withdrawn"})
        with pytest.raises(Unavailable):
            guest.withdraw(root, reason="Unrelated reply")
        [version] = net.other.versions("north", "shortlist")
        malformed: tuple[Row, ...] = (
            {},
            {"items": [{}]},
            {"items": [{}, {}]},
            {"items": [{**version, "version": False}]},
            {"items": [{**version, "state": "replicated"}]},
        )
        for body in malformed:
            reply = JSONResponse(body)
            with pytest.raises(Unavailable):
                guest.versions("north", "shortlist", limit=1)


def test_batched_lookup_finds_older_applicable_results_without_sending_the_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from librsi.exchange import shortlist

    from .exchange_fixtures import NOW, profile

    net = Network(tmp_path, public=True)
    root = net.publish()
    net.other.replicate(root, evidence("fresh"), disclose=True)
    for i in range(25):
        net.publish(replace(net.item, name=f"alternative-{i}", method=f"unregistered-{i}"))
    with _serve(create_app(net.db)) as origin:
        client = Client(origin, destination=net.db.info.destination)
        calls = []
        send = client._request

        def record(path: str, *, query: Row | None = None, data: Row | None = None) -> Row:
            assert path == "/v1/evidence" and query and set(query) == {"family", "limit", "before"}
            assert not data
            calls.append(query)
            return send(path, query=query)

        monkeypatch.setattr(client, "_request", record)
        bounded = shortlist(client, profile(), now=NOW, scan_limit=20)
        assert not bounded and bounded.scanned == 20 and bounded.before
        more = shortlist(client, profile(), now=NOW, before=bounded.before)
        assert more[0].root == root and more.before is None
        calls.clear()
        full = shortlist(client, profile(), now=NOW)
        assert full.scanned == 26 and len(full) == 1 and full.items == more.items
        assert len(full[0].estimates) == 2 and len(calls) == 3
        assert full[0].decision == "trial"
        assert client.evidence("unknown").items == ()


def test_schema_accepts_real_wire_inputs_and_documents_restrictions(tmp_path: Path) -> None:
    from jsonschema import Draft202012Validator

    net = Network(tmp_path)
    with TestClient(create_app(net.db)) as client:
        spec = client.get("/openapi.json").json()
    defs = spec["components"]
    path = spec["paths"]
    for endpoint, field, record, invalid in (
        ("/v1/packages", "package", net.item, {"stage": "anything"}),
        ("/v1/packages/{root}/replications", "evidence", evidence("other"), {"basis": "unknown"}),
        ("/v1/packages/{root}/assess", "profile", profile(), {"bases": ["generated", "generated"]}),
    ):
        op = path[endpoint]["post"]
        shape = op["requestBody"]["content"]["application/json"]["schema"]
        schema = {**shape, "components": defs}
        Draft202012Validator.check_schema(schema)
        validate = Draft202012Validator(schema).is_valid
        data = {field: record.to_dict()}
        if field != "profile":
            data["disclose"] = True
            assert not validate({**data, "disclose": False})
        assert validate(data)
        for changes in (invalid, {"unexpected": 1}):
            assert not validate({**data, field: {**record.to_dict(), **changes}})
        assert any(
            p["in"] == "header" and p["name"] == "X-LibRSI-Destination" for p in op["parameters"]
        )
        assert str(MAX_REQUEST) in op["requestBody"]["description"]
    batch = path["/v1/evidence"]["get"]
    assert next(p for p in batch["parameters"] if p["name"] == "limit")["schema"]["maximum"] == 12
