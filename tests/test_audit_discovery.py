"""Focused checks for discovery journal integrity during replay."""

from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.journal import invoice
from librsi.sessions.store import SessionStore


def test_open_receipts_reconcile_count_and_concurrent_holds(tmp_path: Path) -> None:
    with SessionStore(tmp_path / "journal.sqlite") as store:
        store.create(
            "run", target="t", binding="plan", state={}, caps={"dollars": 1, "memory_mb": 8}
        )
        store.reserve("run", "free", {}, stage="probe")
        for name, price in (("a", 0.1), ("b", 0.2)):
            store.reserve("run", name, {"dollars": price, "memory_mb": 4}, stage="acquisition")
        assert store.dispatch("run", "b")
        store._dispute("run", "b", {"dollars": 0.3})
    with SessionStore(tmp_path / "journal.sqlite") as store:
        token, receipts = store.snapshot("run")
        bill = invoice(token, (*receipts, *receipts))
        assert not bill["complete"] and bill["unknown"] == ["a", "b", "free"]
        assert bill["reserved"] == {"dollars": 0.3, "memory_mb": 8}
        free, a, b = receipts
        with pytest.raises(ValueError, match="reservation"):
            invoice(token, (a, b))
        with pytest.raises(ValueError, match="reservation"):
            invoice(token, (free, a, {**b, "maximum": {"dollars": 0.2, "memory_mb": 3}}))
        with pytest.raises(ValueError, match="status"):
            invoice(token, (free, a, {**b, "status": "unknown"}))
        store.release("run", "a")
        store.release("run", "free")
        store.settle("run", "b", {"dollars": 0.2}, failed=True)
        terminal = invoice(*store.snapshot("run"))
        assert terminal["complete"] and terminal["spent"] == {"dollars": 0.2}


def test_replay_rejects_replaced_settlement_payload(tmp_path: Path) -> None:
    with SessionStore(tmp_path / "journal.sqlite") as store:
        store.create("run", target="t", binding="plan", state={}, caps={"dollars": 2})
        store.reserve("run", "a", {"dollars": 1}, stage="search")
        assert store.dispatch("run", "a")
        store.settle("run", "a", {"dollars": 1}, result={"quality": 0.1})
        token, (receipt,) = store.snapshot("run")
        for change in (
            {"result": {"quality": 1}},
            {"status": "failed"},
            {"status": "failed", "overrun": True},
            {"invoice": "forged"},
        ):
            with pytest.raises(ValueError, match="settlement"):
                invoice(token, [{**receipt, **change}])


def test_authoritative_overrun_preserves_original_invoice(tmp_path: Path) -> None:
    with SessionStore(tmp_path / "journal.sqlite") as store:
        store.create("run", target="t", binding="plan", state={}, caps={"dollars": 2})
        store.reserve("run", "a", {"dollars": 1}, stage="search")
        assert store.dispatch("run", "a")
        store.settle("run", "a", {"dollars": 2}, result={"quality": 0.3})
        token, (receipt,) = store.snapshot("run")
        assert receipt["status"] == "failed" and receipt["overrun"]
        assert invoice(token, [receipt])["spent"] == {"dollars": 2}
        with pytest.raises(ValueError, match="settlement"):
            invoice(token, [{**receipt, "status": "settled"}])


def test_common_checkpoints_bill_setup_and_timeouts() -> None:
    from benchmarks.discovery.evidence import record
    from benchmarks.discovery.protocol import DOMAINS
    from benchmarks.discovery.results import _panel

    actors = {}
    for name, seconds, score in (("incumbent", 1, 0.4), ("expert", 2, 0.6), ("discovery", 3, 0.9)):
        rows = [
            record(name, "setup", "fit", seconds * 10**9),
            record(
                name,
                "qualification",
                name,
                10**9,
                entity="A",
                score=score,
                details={"objective": 10, "relative_gap": 0, "solution_ns": 10**9},
            ),
            record(name, "qualification", name, 10**9, entity="B", status="timeout"),
        ]
        actors[name] = {"attempts": rows, "ns": sum(row["ns"] for row in rows)}
    table = _panel(DOMAINS["operations"], actors, "qualification", ["A", "B"])["arms"]
    for name, seconds, score in (("incumbent", 3, 0.2), ("expert", 4, 0.3), ("discovery", 5, 0.45)):
        assert table[name]["checkpoints"] == {
            "entry": {"quality": 0.2, "additional_investigation_seconds": 0},
            "cap": {"quality": score, "actual_seconds": pytest.approx(seconds)},
        }
        assert table[name]["failed"] == table[name]["measures"]["timeouts"] == 1


def test_label_assisted_probe_cannot_reach_an_independent_gate(tmp_path: Path) -> None:
    from dataclasses import replace

    from librsi.discovery.contracts import Action, DiscoverySpec
    from librsi.discovery.diagnosis import Probe
    from librsi.sessions import Request, Route, Sessions
    from tests.test_goal_contracts import session_host

    probe = Probe("oracle", ("stage",), "alternative", label_assisted=True)
    spec = DiscoverySpec(
        "local",
        "owner",
        actions={"oracle": Action("probe", diagnostic=True)},
        probes={"oracle": probe},
    )
    with pytest.raises(PermissionError, match="deployable"):
        replace(spec, actions={"oracle": Action("probe")})
    host = replace(session_host(), discovery=spec, routes=(Route("oracle"),))
    with Sessions(tmp_path, host) as sessions:
        report = sessions.start("trial", Request())
        assert [row["stage"] for row in report["receipts"]] == ["search"]
        assert report["looks"] == 0 and not report["audit_supported"]
        assert report["active"] == report["baseline"] and report["recommended"] is None


def test_same_policy_routes_support_and_numeric_work() -> None:
    import math

    from librsi.discovery.routing import Expert, Reply, Request, Router, Rule, Runtime
    from librsi.resources import Budget, Ledger

    short, long = Expert("direct"), Expert("lookup")
    policy = Router(
        (short, long), (Rule("size", "le", 4, "direct"),), "lookup", "direct", {"size": 0}
    )
    loaded = Router.from_dict(policy.to_dict())
    support = Runtime(
        Ledger(Budget()),
        {
            short.root: lambda _, p, __: Reply({"help": "How can I help?"}[p["query"]]),
            long.root: lambda _, p, __: Reply({"A17": "shipped"}[p["query"].split()[-1]]),
        },
    )
    numeric = Runtime(
        Ledger(Budget()),
        {
            short.root: lambda _, p, __: Reply(int(math.sqrt(p["number"]))),
            long.root: lambda _, p, __: Reply(math.isqrt(p["number"])),
        },
    )
    for name, query, number, answer, root in (
        ("direct", "help", 4, "How can I help?", 2),
        ("lookup", "order A17", 81, "shipped", 9),
    ):
        support_result = support.run(loaded, Request(query, {"size": len(query)}, {"query": query}))
        numeric_result = numeric.run(
            loaded, Request(str(number), {"size": number}, {"number": number})
        )
        assert support_result.route == numeric_result.route == name
        assert support_result.output == answer and numeric_result.output == root
        assert support_result.served and numeric_result.served


def test_measured_artifact_replays_in_a_clean_copy(tmp_path: Path) -> None:
    from librsi.discovery.invention import Artifact
    from librsi.discovery.isolation import IsolatedPython
    from librsi.identity import digest

    runner = IsolatedPython()
    if not runner.available():
        pytest.skip("requires an available Linux isolation boundary")
    original = {"app.py": "def main(x): return x + 1\n"}
    measured = {"app.py": "def main(x): return x * 2\n"}
    assert runner.run(original["app.py"], 7) == 8
    assert runner.run(measured["app.py"], 7) == 14
    params: dict[str, Any] = {"environment": digest(runner.dependencies), "goal": "double"}
    artifact = Artifact.from_dict(Artifact.create("code", original, measured, **params).to_dict())
    copy = tmp_path / "app.py"
    copy.write_text(original["app.py"])
    candidate = artifact.apply({"app.py": copy.read_text()}, **params)
    assert copy.read_text() == original["app.py"]
    copy.write_text(candidate["app.py"])
    snapshot = {"app.py": copy.read_text()}
    assert digest(snapshot) == digest(measured) == artifact.candidate_root
    assert runner.run(snapshot["app.py"], 7) == 14
    with pytest.raises(ValueError):
        artifact.undo({"app.py": snapshot["app.py"] + "# edited"}, **params)
    copy.write_text(artifact.undo(snapshot, **params)["app.py"])
    assert digest({"app.py": copy.read_text()}) == artifact.baseline_root == digest(original)


def test_open_receipts_can_be_verified_under_low_host_precision(tmp_path: Path) -> None:
    from decimal import localcontext

    with SessionStore(tmp_path / "separate.sqlite") as store:
        store.create("session", target="example", binding="spec", state={}, caps={"dollars": 1})
        for action, price in (("one", 0.14), ("two", 0.17)):
            store.reserve("session", action, {"dollars": price}, stage="search")
        snapshot = store.snapshot("session")
        assert invoice(*snapshot)["reserved"]["dollars"] == 0.31
        with localcontext() as context:
            context.prec = 1
            assert invoice(*snapshot)["reserved"]["dollars"] == 0.31
            assert context.prec == 1
