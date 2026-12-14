"""Acceptance checks for the discovery investigation contracts."""

from __future__ import annotations

import json
import runpy
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.discovery.contracts import Action, DiscoverySpec
from librsi.discovery.journal import invoice, replay
from librsi.identity import digest
from librsi.resources import BudgetExceeded
from librsi.sessions import Batch, Case, Cohort, Request, Sessions
from librsi.sessions.planning import admit, plan
from librsi.sessions.store import SessionStore
from tests.test_goal_contracts import session_host


def test_dsc_001_register():
    root = Path(__file__).resolve().parents[1]
    directory = root / "docs/implementation"
    script = directory / "render.py"
    subprocess.run([sys.executable, str(script), "--check"], check=True, cwd=root)
    validate = runpy.run_path(str(script))["validate_register"]
    data = json.loads((directory / "program.json").read_bytes())
    waves = validate(data)
    assert len(waves) == 27 and set(waves[-1]) == {"B50"}
    assert sum(len(b["depends_on"]) for b in data["blocks"].values()) == 127
    tasks = data["tasks"]
    assert [t["id"] for t in tasks[272:]] == [f"DSC-{i:03d}" for i in range(1, 91)]
    dashboard = (directory / "program.html").read_text(encoding="utf-8")
    assert all(dashboard.count(f'id="{t["id"]}"') == 1 for t in tasks)
    assert dashboard.count("data-source=") == 127
    for tampered in (tasks[1:], [*tasks, tasks[-1]], [*tasks[:-2], tasks[-1], tasks[-2]]):
        with pytest.raises(ValueError):
            validate({**data, "tasks": tampered})
    for field in ("acceptance", "objective", "limitations", "verify", "integration_references"):
        changed = deepcopy(data)
        changed["tasks"][272][field] = "amended"
        with pytest.raises(ValueError, match="DSC-001"):
            validate(changed)
    changed = deepcopy(data)
    changed["tasks"][271]["evidence"] = []
    with pytest.raises(ValueError, match="historical"):
        validate(changed)
    changed = deepcopy(data)
    changed["blocks"]["B34"]["depends_on"] = ["B50"]
    with pytest.raises(ValueError):
        validate(changed)
    changed = deepcopy(data)
    task = changed["tasks"][272]
    task.update(
        status="verified", evidence=["tests/test_dsc_contracts.py"], verified_inputs_sha256="0" * 64
    )
    with pytest.raises(ValueError, match="DSC-001"):
        validate(changed)


def test_dsc_002_contract(tmp_path):
    legacy = session_host()
    # Canonical plan captured from the pre-discovery checkout, 2eaa70c.
    assert (
        digest(plan(legacy, Request()).to_dict())
        == "f8e3c90be5dab07a80c905637dce495670e27655dc4912fb375c179ca571978a"
    )
    spec = DiscoverySpec("env-1", "owner", sources={"docs": "snapshot-v1"})
    host = replace(legacy, discovery=spec, expires_at=1000)
    for adapter in (legacy, host):
        preview = plan(adapter, Request())
        serialized = json.loads(json.dumps(preview.to_dict()))
        assert ("discovery" in serialized) == (adapter is host)
        approval = Request.from_dict(
            json.loads(json.dumps(Request(expected_plan=preview.root).to_dict()))
        )
        assert admit(adapter, approval).to_dict() == serialized
    assert serialized["discovery"]["roles"]["audit"][0]["root"] == host.cohorts.audits[0].root
    assert serialized["discovery"]["expires_at"] == 1000
    for changed in (
        replace(host, discovery=replace(spec, environment="env-2")),
        replace(host, discovery=replace(spec, actor="other")),
        replace(host, discovery=replace(spec, sources={"docs": "snapshot-v2"})),
        replace(host, evaluator_id="other"),
        replace(host, cases_id="other"),
        replace(host, allow_adoption=True),
        replace(host, expires_at=1001),
    ):
        with pytest.raises(ValueError, match="bindings"):
            admit(changed, approval)
    with pytest.raises(ValueError, match="bindings"):
        admit(
            host,
            replace(
                approval,
                objective="Increase accuracy by at least 10% relative to the current system.",
            ),
        )
    with pytest.raises(PermissionError):
        replace(spec, actions={"load": Action("acquire", source="private")})
    with pytest.raises(ValueError, match="circular"):
        replace(spec, actions={"a": Action("probe", requires=("a",))})
    with pytest.raises(ValueError, match="private"):
        replace(spec, features={"heldout_score": 0.9})
    with Sessions(tmp_path, host, clock=lambda: 1000) as sessions, pytest.raises(BudgetExceeded):
        sessions.start("expired", approval)


def test_dsc_003_evidence(tmp_path):
    original = session_host()
    traces = []
    for truth in (0, 1):

        def evaluate(point, group, truth=truth):
            if group.name == "dev":
                return original.evaluate(point, group)
            return Batch(
                [{"accuracy": truth if point["depth"] == 1 else 0} for _ in group.cases],
                evidence={"private": f"heldout-{truth}"},
            )

        def propose(view):
            if view.history:
                traces.append(view)
            return ()

        spec = DiscoverySpec("env", "owner", propose=propose)
        host = replace(original, discovery=spec, evaluate=evaluate, evaluator_id=f"eval-{truth}")
        with Sessions(tmp_path / str(truth), host) as session:
            session.start("trial", Request())
            state = session.store.load("trial")["state"]
            view = spec.project(state, profile="default")
            assert "private" not in str(view)
            with pytest.raises(PermissionError):
                spec.project(state, profile="other")
            for name, value in (("method", "private"), ("gain", 100), ("uncertainty", 42)):
                forged = deepcopy(state)
                forged["rounds"][0][name] = value
                with pytest.raises(PermissionError, match="replaced"):
                    spec.project(forged, profile="default")
            for key, altered in (
                ("baseline", {"private": truth}),
                ("diagnosis", {"verification": truth}),
                ("rounds", []),
            ):
                with pytest.raises(PermissionError, match="replaced"):
                    spec.project({**state, key: altered}, profile="default")
            state["rounds"][0]["search"] = {
                **state["rounds"][0]["confirmation"],
                "source": "development",
                "look": None,
            }
            with pytest.raises(PermissionError, match="replaced"):
                spec.project(state, profile="default")
    assert len(traces) == 2 and traces[0] == traces[1]
    # Even the *unexposed* audit in a failed branch is ineligible on restart.
    alias = Case("alias", "translated", ancestors=("audit-0",))
    batches = replace(
        host.cohorts,
        development=Cohort("new-dev", (alias,)),
        audits=(Cohort("new-audit", (Case("new", "fresh"),)),),
    )
    with (
        Sessions(tmp_path / "0", replace(host, cohorts=batches, target_id="fork")) as fork,
        pytest.raises(ValueError, match="lineage"),
    ):
        fork.start("fork", Request())


def test_dsc_004_costs(tmp_path):
    path = tmp_path / "parent.sqlite"
    store = SessionStore(path)
    store.create(
        "s",
        target="t",
        binding="locked",
        state={},
        caps={"dollars": 9, "memory_mb": 8},
        mandatory={"dollars": 2, "memory_mb": 8},
    )
    stages = ("setup", "observe", "propose", "labels", "verification", "meta", "transfer", "failed")

    def reserve(name):
        with SessionStore(path) as worker:
            try:
                worker.reserve("s", name, {"dollars": 3, "memory_mb": 4}, stage=name)
                return name
            except BudgetExceeded:
                return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        admitted = [key for key in pool.map(reserve, stages) if key]
    assert len(admitted) == 2
    left, right = admitted
    for key in admitted:
        assert store.dispatch("s", key)

    def settle():
        return store.settle("s", left, {"dollars": 2, "memory_mb": 4}, failed=True)

    assert settle() == settle()
    with pytest.raises(ValueError, match="conflicting"):
        store.settle("s", left, {"dollars": 1})
    token, receipts = store.snapshot("s")
    bill = invoice(token, (*receipts, *receipts))
    assert bill["spent"] == {"dollars": 2, "memory_mb": 4}
    assert bill["reserved"] == {"dollars": 3, "memory_mb": 4}
    assert bill["unknown"] == [right] and not bill["complete"]
    store.settle("s", right, {"dollars": 3, "memory_mb": 3})
    for stage in set(stages) - set(admitted):
        store.reserve("s", stage, {"dollars": 0.25, "memory_mb": 6}, stage=stage)
        assert store.dispatch("s", stage)
        store.settle("s", stage, {"dollars": 0.25, "memory_mb": 6})
    token, receipts = store.snapshot("s")
    bill = invoice(token, receipts)
    assert bill["complete"] and set(bill["by_stage"]) == set(stages)
    assert bill["spent"] == {"dollars": 6.5, "memory_mb": 6}
    assert bill["protected"] == {"dollars": 2, "memory_mb": 8}
    with pytest.raises(ValueError):
        invoice(token, receipts[1:])


def test_dsc_005_events(tmp_path, monkeypatch):
    host = replace(session_host(), discovery=DiscoverySpec("abi-v1", "owner"))
    with Sessions(tmp_path, host) as s:
        with monkeypatch.context() as patch:

            def interrupt(*args, **kwargs):
                raise KeyboardInterrupt

            patch.setattr(s.store, "dispatch", interrupt)
            with pytest.raises(KeyboardInterrupt):
                s.start("s", Request())
        pending = s.replay("s")["decisions"][0]
        assert pending["outcome"] == "reserved"
        token = s.store.load("s")
        with monkeypatch.context() as patch:
            patch.setattr(s.store, "settle", interrupt)
            with pytest.raises(KeyboardInterrupt):
                s.start("s", Request())
        assert s.start("s", Request())["reason"] == "pending_receipt"
        assert s.replay("s")["invoice"]["unknown"] == ["search:0"]
    with Sessions(tmp_path, host) as s:
        s.reconcile("s", "search:0", {"dollars": 1})
        s.start("s", Request())
        result = s.replay("s")
        assert result["decisions"][0]["id"] == pending["id"]
        assert result["decisions"][0]["outcome"] == "failed"
        assert result["invoice"]["complete"]
        assert result["invoice"]["spent"] == {"dollars": 1}
        assert s.replay("s") == result
        with pytest.raises(ValueError, match="stale"):
            s.store.cas("s", token["revision"], token["state"])
        latest, receipts = s.store.snapshot("s")
        latest["state"]["rounds"][0]["intent"]["chosen"] = "forged"
        with pytest.raises(ValueError, match="altered"):
            replay(latest, receipts)
    with Sessions(tmp_path / "old", session_host()) as s:
        s.start("legacy", Request())
        assert s.replay("legacy")["source_schema"] == 0


def test_protected_entities_cannot_be_renamed_as_development_ancestors(tmp_path):
    from librsi.discovery.lineage import identifiers, partitions

    base = session_host()
    private = Case("protected-case", "private", entity="protected-entity")
    audit = Cohort("sealed", (private,))
    host = replace(
        base,
        discovery=DiscoverySpec("application", "owner"),
        cohorts=replace(base.cohorts, audits=(audit,)),
    )
    with Sessions(tmp_path, host) as controller:
        controller.start("original", Request())
    for i, alias in enumerate(
        (
            Case("translated", "fresh", ancestors=(private.group,)),
            Case("as-entity", "fresh", entity=private.case_id),
            Case(private.group, "fresh"),
        )
    ):
        development = Cohort("new", (alias,))
        # All legacy reservation namespaces still protect their original uses.
        overlap = identifiers(audit) & identifiers(development)
        assert len(overlap) >= 2
        with pytest.raises(ValueError, match="lineage|evidence overlap"):
            partitions(replace(host.cohorts, development=development))
        other = replace(
            host,
            target_id=f"fork-{i}",
            cohorts=replace(base.cohorts, development=development),
        )
        with Sessions(tmp_path, other) as reopened:
            with pytest.raises(ValueError, match="lineage"):
                reopened.start("fork", Request())
            with pytest.raises(KeyError):
                reopened.store.load("fork")
