"""Exercise the installed network scenario and compare its claims with native records."""

from __future__ import annotations

import json
import socket
import threading
from http.client import HTTPConnection
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog
from librsi.exchange import Registry
from librsi.exchange.recipient import Agent
from librsi.observatory._network_demo import DEMO
from librsi.observatory.contracts import Context
from librsi.observatory.native import Native

pytest.importorskip("fastapi")
pytest.importorskip("uvicorn")


def test_real_http_transfer_matches_private_journals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[dict[str, Any]] = []
    requests: list[tuple[str, str, bytes]] = []
    ports: set[int] = set()
    send = HTTPConnection.request

    def record(
        connection: HTTPConnection, method: str, url: str, body: bytes | None = None, **kwargs: Any
    ) -> None:
        assert connection.host == "127.0.0.1"
        ports.add(connection.port)
        requests.append((method, url, body or b""))
        send(connection, method, url, body=body, **kwargs)

    monkeypatch.setattr(HTTPConnection, "request", record)
    outcome = DEMO.run(Context("network-check", tmp_path, events.append, lambda: None)).to_dict()
    assert outcome["decision"] == "withdrawn"
    assert DEMO.describe()["limits"] == {
        "evaluations": 3392,
        "scenario_usd": 16.96,
        "model_calls": 0,
        "cost_usd": 0,
    }
    assert outcome["usage"] == {
        "evaluations": 3308,
        "scenario_usd": 16.54,
        "model_calls": 0,
        "cost_usd": 0,
    }
    evidence = outcome["evidence"]
    assert evidence["internal_reports"] == 1 and evidence["external_reports"] == 0
    assert evidence["watch_changes"] == ["new", "evidence", "eligibility", "withdrawn"]
    assert not evidence["deployed"]
    assert outcome["active"] == "Original rule unchanged"
    a = evidence["publisher"]
    b = evidence["recipient_local_trial"]
    (adverse,) = evidence["reported"]
    assert len({v["cohort"] for v in (a, b, adverse)}) == 3
    assert a["gain"] == pytest.approx(0.24839816)
    assert b["gain"] == pytest.approx(0.24097206)
    assert adverse["gain"] == pytest.approx(-0.91580841)
    assert [r["disposition"] for r in events if r["kind"] == "finding"] == [
        "verified",
        "eligible",
        "withdraw",
    ]
    assert [r["sample"]["phase"] for r in events if r["sample"]] == [
        "candidate",
        "qualification",
        "qualification",
        "monitor",
    ]
    (screen,) = [r for r in events if r["source"] == "Agent.screen"]
    assert screen["evidence"]["rule_verdict"] == "clear"
    assert screen["evidence"]["forecast_net_scenario_usd"] > 0
    [binding] = [r["evidence"] for r in events if r["source"] == "Knowledge · evaluate · replay"]
    assert binding == {
        "changed_definition": "inapplicable",
        "registered_definition": "clear",
        "replayed": True,
    }
    choices = [r["evidence"] for r in events if r["source"] == "Sessions.replay · Discovery"]
    assert [c["phase"] for c in choices] == ["control", "advised", "fallback"]
    assert [c["method"] for c in choices] == ["value", "density", "value"]
    assert [c["reason"] for c in choices] == ["target_reached", "target_reached", "infeasible"]
    assert [c["charges"]["evaluations"] for c in choices] == [96, 96, 12]
    for choice in choices:
        phase = choice["phase"]
        reader = Native(tmp_path / "dispatch" / phase)
        [item] = reader.view()["journals"]
        # The same projection and accounting are available to an ordinary connected host.
        decision = reader.read(item["id"])["events"][-1]["evidence"]["decision"]
        assert decision == choice["decision"]
        assert decision["invoice"]["spent"] == evidence["local_investigations"][phase]["charges"]
        assert decision["advice_counts"] == ({"exchange": 1} if phase == "advised" else {})
        assert decision["selected"]["advice"] == decision["history"][0]["advice"]
        assert choice["exchange_advice"] == (phase == "advised")
        assert decision["audit_supported"] == (phase != "fallback")
        assert decision["saved_active"] == "baseline"
    for name in ("trial", "monitor"):
        updates = [
            e["evidence"]
            for e in events
            if e["source"] == "MeasurementProgress" and e["evidence"]["window"] == name
        ]
        assert [u["entered"] for u in updates] == [0, 256, 512, 768, 1024]
        assert all(u["withdrawn"] is None and u["stage"] == "admitted" for u in updates[:-1])
        settled = evidence["measurement_windows"][name]
        assert {"window": name, **settled} == updates[-1]
        assert settled["stage"] == "settled" and settled["withdrawn"] is False
        assert settled["prepaid_scenario_usd"] == 5.12
        assert settled["prepaid_evaluations"] == settled["returned"] == 1024
        assert settled["suppressed"] == settled["failed"] == settled["outstanding"] == 0
    [drift] = [r["evidence"] for r in events if r["source"] == "Agent.monitor · Agent.audit"]
    assert drift["renewal_denied"] and drift["revoked"] and not drift["advice_permitted"]
    assert drift["possible_displacement"] == {"trial": 20, "monitor": 512}
    with Agent(tmp_path / "dispatch" / "study.db", profile="north") as agent:
        audit = agent.audit("packing")
    assert audit["impact"]["observed"] == b
    assert audit["monitors"][0]["impact"]["observed"] == adverse
    assert "adverse_drift" in audit["monitors"][0]["impact"]["reasons"]
    assert audit["approvals"] and audit["revocation"]
    assert audit["scenario"]["trial_cost"] == 5.12
    assert audit["trial"]["evaluations"] == 1024
    with Catalog(tmp_path / "lab" / "catalog.db", profile="origin") as catalog:
        assert len(catalog.history(historical=True)) == 512
    registry = Registry(tmp_path / "registry.db")
    assert registry.verify_log()
    assert registry.info.visibility == "private"
    assert len(ports) == 1
    with socket.socket() as sock:
        sock.settimeout(1)
        assert sock.connect_ex(("127.0.0.1", ports.pop())) != 0
    # Inspect actual HTTP traffic. No local case row or recipient trial
    # crosses the wire. The adverse summary alone becomes a report.
    assert any(method == "GET" and path.startswith("/v1/evidence?") for method, path, _ in requests)
    posts = {path: json.loads(body) for method, path, body in requests if method == "POST"}
    package = "/v1/packages/" + evidence["package"]
    assert posts["/v1/packages"]["package"]["evidence"] == a
    assert posts[package + "/knowledge"]["disclose"] is True
    assert posts[package + "/replications"] == {"disclose": True, "evidence": adverse}
    assert package + "/withdraw" in posts
    assert b["cohort"] not in json.dumps(posts)
    for private in (
        "north-trial-",
        "north-shift-",
        "origin-0",
        "Bearer ",
        "north-audit-",
        "control-verification-",
        "fallback-development-",
    ):
        assert private not in json.dumps(posts)
        assert private not in json.dumps(events)


def test_cancelling_mid_panel_shuts_down_server(tmp_path: Path) -> None:
    class Stop(BaseException):
        pass

    events: list[dict[str, Any]] = []
    calls = 0

    def cancel() -> None:
        nonlocal calls
        calls += 1
        if calls == 80:
            raise Stop

    with pytest.raises(Stop):
        DEMO.run(Context("network-stop", tmp_path, events.append, cancel))
    assert events[-1]["usage"]["evaluations"] == 1056
    assert not any(event["kind"] == "network" for event in events)
    assert not any(t.name == "librsi-exchange-demo" for t in threading.enumerate())
    with Catalog(tmp_path / "lab" / "catalog.db", profile="origin") as catalog:
        assert 0 < len(catalog.history()) < 512
    assert not (tmp_path / "dispatch" / "study.db").exists()
