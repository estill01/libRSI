"""Publication lifecycle, revocation and consumer pins over embedded and loopback APIs."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from examples.portable_knowledge import screen
from librsi.exchange import Client, ExchangeError, Registry, Unavailable
from librsi.exchange.api import create_app
from librsi.exchange.portable import Knowledge, Publication
from librsi.identity import canonical_json

from .exchange_fixtures import NOW, Network, evidence, package
from .test_exchange_http import _denied, _serve


def _publish(net: Network) -> Publication:
    graph = screen(net.publish())
    pending = net.author.submit_knowledge(graph, disclose=True)
    net.editor.review_knowledge(net.root, pending.root, approve=True, reason="Graph checked")
    return net.other.knowledge(net.root, expected_root=graph.root)


def test_pending_ownership_independent_review_and_visibility(tmp_path: Path) -> None:
    net = Network(tmp_path, public=True)
    graph = screen(net.root)
    anon = net.db.connect()
    owner_reader = net.db.connect(net.db.grant("north", organization="upland", role="reader"))
    owner_curator = net.db.connect(net.db.grant("north", organization="upland", role="curator"))
    colleague = net.db.connect(net.db.grant("near", organization="upland", role="curator"))
    with pytest.raises(ValueError, match="package"):
        net.author.submit_knowledge(screen(), disclose=True)
    with pytest.raises(ValueError, match="rights"):
        net.author.submit_knowledge(graph, disclose=False)
    net.author.submit(net.item, disclose=True)
    with _denied(404):
        net.author.submit_knowledge(graph, disclose=True)
    net.publish()
    before = anon.get(net.root)
    for actor in (net.other, owner_reader, net.editor):
        with _denied(403):
            actor.submit_knowledge(graph, disclose=True)
    with _denied(401):
        anon.submit_knowledge(graph, disclose=True)
    with _denied(404):
        anon.knowledge(net.root)
    with _denied(409):
        net.author.submit_knowledge(replace(graph, version=2), disclose=True)
    # A failed first write leaves a pre-extension schema unchanged.
    with sqlite3.connect(net.db.path) as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='knowledge_v1'").fetchall()
    pending = net.author.submit_knowledge(graph, disclose=True)
    assert pending.state == "pending" and pending.root == graph.root
    assert net.author.submit_knowledge(graph, disclose=True) == pending
    assert net.author.knowledge(net.root, pending=True) == net.editor.knowledge(
        net.root, pending=True
    )
    assert not net.editor.knowledge(net.root, pending=True).matches(before, graph.root)
    with _denied(404):
        net.author.knowledge(net.root)
    for actor in (anon, owner_reader, net.other):
        with _denied(404):
            actor.knowledge(net.root, pending=True)
    for actor in (owner_curator, colleague, net.other):
        with _denied(403):
            actor.review_knowledge(net.root, graph.root, approve=True, reason="Not independent")
    with _denied(404):
        net.editor.review_knowledge(net.root, "a" * 64, approve=True, reason="Wrong root")
    result = net.editor.review_knowledge(net.root, graph.root, approve=True, reason="Checked")
    assert result.state == "published"
    assert net.editor.review_knowledge(net.root, graph.root, approve=True, reason="Retry") == result
    visible = anon.knowledge(net.root)
    assert visible.matches(before, graph.root)
    assert anon.get(net.root) == before == visible.release
    assert visible.knowledge.to_bytes() == graph.to_bytes()
    with _denied(409):
        anon.knowledge(net.root, expected_root="a" * 64)
    with _denied(404):
        net.editor.knowledge(net.root, pending=True)
    with _denied(403):
        net.other.withdraw_knowledge(net.root, graph.root, reason="Wrong owner")
    net.db.revoke("north")
    with _denied(401):
        net.author.withdraw_knowledge(net.root, graph.root, reason="Revoked")
    net.editor.withdraw_knowledge(net.root, graph.root, reason="Withdrawn")
    with _denied(404):
        anon.knowledge(net.root)
    assert anon.get(net.root) == before


def test_immutable_versions_review_rejection_and_backup(tmp_path: Path) -> None:
    net = Network(tmp_path)
    visible = _publish(net)
    rejected = replace(visible.knowledge, version=2)
    next_graph = replace(visible.knowledge, version=3)
    net.author.submit_knowledge(rejected, disclose=True)
    with _denied(409):
        net.author.submit_knowledge(next_graph, disclose=True)
    assert net.other.knowledge(net.root) == visible
    net.editor.review_knowledge(net.root, rejected.root, approve=False, reason="Unclear")
    assert net.author.submit_knowledge(rejected, disclose=True).state == "rejected"
    with _denied(409):
        net.editor.review_knowledge(net.root, rejected.root, approve=True, reason="Late approval")
    with _denied(409):
        net.author.withdraw_knowledge(net.root, rejected.root, reason="Retired")
    net.author.submit_knowledge(next_graph, disclose=True)
    net.editor.review_knowledge(net.root, next_graph.root, approve=True, reason="Clear")
    assert net.author.submit_knowledge(visible.knowledge, disclose=True).state == "superseded"
    with _denied(409):
        net.other.knowledge(net.root, expected_root=visible.root)
    current = net.other.knowledge(net.root, expected_root=next_graph.root)
    assert current.matches(visible.release, next_graph.root)
    assert not current.matches(visible.release, visible.root)
    with _denied(401):
        net.db.connect().knowledge(net.root)
    checkpoint = net.db.verify_log()
    backup = tmp_path / "snapshot.db"
    net.db.backup(backup)
    restored = Registry(backup, clock=lambda: NOW)
    assert restored.verify_log(expected=checkpoint) == checkpoint
    assert restored.connect(net.reader).knowledge(net.root) == current
    withdrawn = net.author.withdraw_knowledge(net.root, next_graph.root, reason="Found defect")
    assert withdrawn.state == "withdrawn"
    assert net.author.withdraw_knowledge(net.root, next_graph.root, reason="Retry") == withdrawn
    assert net.author.submit_knowledge(next_graph, disclose=True) == withdrawn
    with _denied(404):
        net.other.knowledge(net.root)
    assert net.db.verify_log(expected=checkpoint) != checkpoint
    events = [
        event["action"] for event in net.db.events() if event["action"].startswith("knowledge")
    ]
    assert events == [
        "knowledge-submit",
        "knowledge-published",
        "knowledge-submit",
        "knowledge-rejected",
        "knowledge-submit",
        "knowledge-supersede",
        "knowledge-published",
        "knowledge-withdraw",
    ]


@pytest.mark.parametrize("retire", ["supersede", "expire", "withdraw"])
def test_live_parent_is_mandatory_even_after_a_successful_download(
    tmp_path: Path, retire: str
) -> None:
    net = Network(tmp_path)
    net.item = replace(net.item, expires_at=NOW + 120)
    net.root = net.item.root("north")
    snapshot = _publish(net)
    net.other.replicate(net.root, evidence("south", gain=-0.01), disclose=True)
    fresh = net.other.knowledge(net.root, expected_root=snapshot.root)
    assert fresh.release.replications[0].evidence.gain < 0
    assert not fresh.matches(snapshot.release, snapshot.root)
    if retire == "supersede":
        later = net.publish(replace(net.item, version=2))
        with _denied(404):
            net.author.knowledge(later)
    elif retire == "expire":
        net.now = net.item.expires_at
    else:
        net.author.withdraw(net.root, reason="Retire")
    with _denied(410):
        net.other.knowledge(net.root, expected_root=snapshot.root)
    with _denied(410):
        net.author.submit_knowledge(replace(snapshot.knowledge, version=2), disclose=True)
    with _denied(410):
        net.editor.review_knowledge(net.root, snapshot.root, approve=True, reason="Late approval")


def test_sample_registry_and_corrupted_storage_fail_closed(tmp_path: Path) -> None:
    registry = Registry.create(tmp_path / "sample.db", name="Demo", sample=True, clock=lambda: NOW)
    author = registry.connect(registry.grant("north", organization="upland", role="contributor"))
    editor = registry.connect(registry.grant("another", organization="outside", role="curator"))
    submitted = author.submit(package(registry.info.destination), disclose=True)
    editor.review(submitted.root, approve=True, reason="Fixture")
    with _denied(403):
        author.submit_knowledge(screen(submitted.root), disclose=True)
    with _denied(403):
        author.knowledge(submitted.root)
    net = Network(tmp_path)
    published = _publish(net)
    with sqlite3.connect(net.db.path) as db:
        db.execute(
            "UPDATE knowledge_v1 SET document=? WHERE root=?",
            (replace(published.knowledge, version=2).to_bytes().decode(), published.root),
        )
    with pytest.raises(Unavailable):
        net.other.knowledge(net.root)
    with pytest.raises(Unavailable):
        net.author.submit_knowledge(published.knowledge, disclose=True)


def test_real_http_client_and_registry_share_the_same_snapshots(tmp_path: Path) -> None:
    net = Network(tmp_path)
    graph = screen(net.publish())
    with _serve(create_app(net.db)) as origin:
        author = Client(origin, token=net.publisher)
        curator = Client(origin, token=net.curator)
        reader = Client(origin, token=net.reader, destination=net.db.info.destination)
        with pytest.raises(ValueError, match="rights"):
            author.submit_knowledge(graph, disclose=False)
        with _denied(403):
            Client(origin, token=net.peer).submit_knowledge(graph, disclose=True)
        pending = author.submit_knowledge(graph, disclose=True)
        assert pending.root == graph.root and pending.state == "pending"
        assert curator.knowledge(net.root, pending=True).knowledge == graph
        with _denied(404):
            reader.knowledge(net.root, pending=True)
        receipt = curator.review_knowledge(net.root, graph.root, approve=True, reason="Ready")
        assert receipt.root == graph.root and receipt.state == "published"
        with _denied(409):
            reader.knowledge(net.root, expected_root="a" * 64)
        published = reader.knowledge(net.root, expected_root=graph.root)
        assert published == net.other.knowledge(net.root)
        assert published.matches(reader.get(net.root), graph.root)
        assert author.withdraw_knowledge(net.root, graph.root, reason="Recall").state == "withdrawn"
        with _denied(404):
            reader.knowledge(net.root, expected_root=graph.root)


def test_closed_http_and_openapi_boundaries(tmp_path: Path) -> None:
    net = Network(tmp_path, public=True)
    graph = screen(net.publish())
    with TestClient(create_app(net.db)) as http:
        spec = http.get("/openapi.json").json()
        route = spec["paths"]["/v1/packages/{root}/knowledge"]
        body = route["post"]["requestBody"]["content"]["application/json"]["schema"]
        validator = Draft202012Validator({**body, "components": spec["components"]})
        assert route["post"]["security"] == [{"bearer": []}]
        assert {} in route["get"]["security"]
        url = f"/v1/packages/{net.root}/knowledge"
        headers = {"Authorization": f"Bearer {net.publisher}"}
        data = {"knowledge": graph.to_dict(), "disclose": True}
        assert validator.is_valid(data)
        assert http.post(url, json=data).status_code == 401
        changes: tuple[dict[str, Any], ...] = (
            {"facts": {}},
            {"knowledge": {**graph.to_dict(), "package": None}},
            {"knowledge": {**graph.to_dict(), "nodes": {"ok": ["exec", "body", 1]}}},
            {"knowledge": {**graph.to_dict(), "inputs": {"x": {"value": 1}}}},
            {"knowledge": {**graph.to_dict(), "extra": "unsupported"}},
            {"disclose": 1},
        )
        for change in changes:
            altered = {**data, **change}
            assert not validator.is_valid(altered)
            assert http.post(url, json=altered, headers=headers).status_code == 422
        wrong = url.replace(net.root, "a" * 64)
        assert http.post(wrong, json=data, headers=headers).status_code == 422
        assert http.post(url, json=data, headers=headers).status_code == 200
        assert http.get(url, params={"pending": True}).status_code == 404
        net.editor.review_knowledge(net.root, graph.root, approve=True, reason="Checked")
        assert http.get(url, params={"expected_root": "a" * 64}).status_code == 409
        assert http.get(url, params={"expected_root": graph.root}).status_code == 200


def test_client_rejects_inconsistent_responses_before_evaluation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    net = Network(tmp_path)
    item = _publish(net)
    client = Client("https://example.invalid", destination=net.db.info.destination)
    wire = item.to_dict()
    response: dict[str, Any] = {}

    def fake(*args: Any, **kw: Any) -> dict[str, Any]:
        return response

    monkeypatch.setattr(client, "_request", fake)
    for patch in (
        {"state": "pending"},
        {"registry": {**wire["registry"], "sample": True}},
        {"knowledge": {**wire["knowledge"], "package": None}},
        {"release": {**wire["release"], "state": "superseded"}},
        {"submitted_at": NOW - 1},
    ):
        response = {**wire, **patch}
        with pytest.raises(Unavailable):
            client.knowledge(net.root, expected_root=item.root)
    response = wire
    with pytest.raises(Unavailable):
        client.knowledge("a" * 64, expected_root=item.root)
    for answer in (
        {"root": "a" * 64, "state": "published"},
        {"root": item.root, "state": "rejected"},
    ):
        response = answer
        with pytest.raises(Unavailable):
            client.review_knowledge(net.root, item.root, approve=True, reason="Checked")


def test_competing_submissions_and_conflicting_reviews_have_one_winner(tmp_path: Path) -> None:
    net = Network(tmp_path)
    original = screen(net.publish())
    revised = replace(
        original,
        claims=(*original.claims[:-1], replace(original.claims[-1], statement="Revised scope")),
    )

    def submit(item: Knowledge) -> str:
        try:
            return net.author.submit_knowledge(item, disclose=True).state
        except ExchangeError as exc:
            assert exc.status == 409
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(submit, (original, revised))) == ["conflict", "pending"]
    pending = net.editor.knowledge(net.root, pending=True)
    assert pending.root in {original.root, revised.root}

    def review(approve: bool) -> str:
        try:
            return net.editor.review_knowledge(
                net.root, pending.root, approve=approve, reason="Independent review"
            ).state
        except ExchangeError as exc:
            assert exc.status == 409
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as workers:
        states = set(workers.map(review, (True, False)))
    assert states in ({"published", "conflict"}, {"rejected", "conflict"})
    if "published" in states:
        assert net.other.knowledge(net.root).root == pending.root
    else:
        with _denied(404):
            net.other.knowledge(net.root)
    assert len([e for e in net.db.events() if e["action"].startswith("knowledge-")]) == 2
    assert net.db.verify_log()


def test_embedded_admission_preserves_the_http_envelope_limit(tmp_path: Path) -> None:
    net = Network(tmp_path)
    data = screen(net.publish()).to_dict()
    claims = data["claims"]
    for i in range(len(claims), 32):
        claims.append({**claims[-1], "id": f"more{i}"})
    for row in claims:
        row["statement"] = "."
    # Exactly 65,536 UTF-8 bytes of valid offline content. The additional
    # disclosure fields would push a registry write over its wire limit.
    extra = 65_536 - len(canonical_json(data).encode())
    for row in claims:
        count = min(510, extra // 4)
        row["statement"] += "🙂" * count
        extra -= 4 * count
    claims[-1]["statement"] += "." * extra
    exact = Knowledge.from_dict(data)
    assert len(exact.to_bytes()) == 65_536
    with _denied(413):
        net.author.submit_knowledge(exact, disclose=True)
    claims[-1]["statement"] += "."
    with pytest.raises(ValueError, match="size limit"):
        Knowledge.from_dict(data)
