"""Focused end-to-end checks for evidence custody, scope and shared research spending."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from benchmarks.discovery import archive
from benchmarks.discovery.evidence import manifest
from librsi.discovery.contracts import Action, Development, DiscoverySpec, Proposal
from librsi.discovery.invention import ChangeSpace, recommend_space
from librsi.discovery.learning import Episode, ResearchMemory, ResearchPolicy, ResearchTask
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.sessions import Case, Cohort, Cohorts, Request, Route, Sessions
from tests.test_dsc_controller import _scoped
from tests.test_session_routes import _host


def _public_archive(path: Path, patch: pytest.MonkeyPatch) -> Path:
    # Avoid fitting or evaluating any benchmark. Unavailable loaders use the
    # frozen public design, so prepare still takes its real export path.
    def unavailable() -> None:
        raise FileNotFoundError

    origin = path / "origin"
    shutil.copytree(archive.ARCHIVE / "inputs", origin / "inputs")
    patch.setattr(archive, "ARCHIVE", origin)
    patch.setattr(archive, "LOADERS", dict.fromkeys(archive.DOMAINS, unavailable))
    return origin / "inputs"


def test_export_never_copies_unregistered_private_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _public_archive(tmp_path, monkeypatch)
    private = tmp_path / "private"
    private.write_bytes(b"withheld labels and client details")
    (source / "unexpected.json").write_bytes(private.read_bytes())
    (source / "linked.txt").symlink_to(private)
    (source / "heldout").mkdir()
    (source / "heldout" / "cases").write_bytes(private.read_bytes())

    target = tmp_path / "bundle"
    archive.prepare(target)
    assert set(manifest(target / "inputs")) == {
        "LICENSE.md",
        "README.md",
        "names.json",
        "jobshop.json.gz",
    }
    assert all(private.read_bytes() not in f.read_bytes() for f in target.rglob("*") if f.is_file())
    # A nested manifest must not disappear under the root manifest exclusion.
    (target / "inputs" / "manifest.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="inventory"):
        archive.run(target)
    assert not (target / "manifest.json").exists()


@pytest.mark.parametrize("replacement", ["file", "symlink"])
def test_export_rejects_substituted_public_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement: str
) -> None:
    source = _public_archive(tmp_path, monkeypatch)
    target = tmp_path / "bundle"
    raw = tmp_path / "private"
    raw.write_bytes(b"never publish")
    expected = source / "names.json"
    if replacement == "symlink":
        expected.unlink()
        expected.symlink_to(raw)
    else:
        expected.write_bytes(raw.read_bytes())
    with pytest.raises(ValueError, match="public input"):
        archive.prepare(target)
    assert not target.exists()


def test_private_reference_requires_host_permission_and_unchanged_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    import secrets

    from benchmarks.discovery.evidence import RestrictedInput, verify

    origin = _public_archive(tmp_path, monkeypatch)
    private = origin / "withheld-answers.txt"
    original = b"customer-49381 confidence=0.82"
    private.write_bytes(original)
    key = secrets.token_bytes(32)
    permitted = False
    reads = 0

    def load() -> bytes:
        nonlocal reads
        reads += 1
        return private.read_bytes()

    target = tmp_path / "bundle"
    binding = RestrictedInput(key, lambda: permitted, load)
    with pytest.raises(PermissionError):
        archive.prepare(target, restricted=(binding,))
    assert not reads and not target.exists()
    permitted = True
    release = archive.prepare(target, restricted=(binding,))
    retained = release["root"]
    permitted = False
    # Exercise the complete exporter without running a study or simulation.
    monkeypatch.setattr(archive, "adverse", lambda: {})
    summary = archive.run(target)
    assert not summary["complete"] and archive.check(target) == summary
    assert all(domain["attempts"] == 0 for domain in summary["domains"].values())
    frozen = json.loads((target / "frozen.json").read_bytes())
    assert frozen["restricted_inputs"].keys() == {binding.identifier}
    assert reads == 1
    verify(target)
    # A new host process would bind its own secret, principal and loader.
    reopened = RestrictedInput(key, lambda: permitted, load)
    with pytest.raises(PermissionError, match="denied"):
        archive.resolve_input(target, reopened, expected_root=retained)
    permitted = True
    other = RestrictedInput(secrets.token_bytes(32), lambda: True, load)
    with pytest.raises(PermissionError, match="unregistered"):
        archive.resolve_input(target, other, expected_root=retained)
    with pytest.raises(ValueError, match="mismatch"):
        archive.resolve_input(target, reopened, expected_root="0" * 64)
    assert reads == 1
    assert archive.resolve_input(target, reopened, expected_root=retained) == original
    assert reads == 2
    permitted = False
    with pytest.raises(PermissionError):
        archive.resolve_input(target, reopened, expected_root=retained)
    assert reads == 2
    permitted = True
    private.write_bytes(b"replacement")
    with pytest.raises(ValueError, match="input changed"):
        archive.resolve_input(target, reopened, expected_root=retained)
    for file in target.rglob("*"):
        if file.is_file():
            body = file.read_bytes()
            for withheld in (
                original,
                key,
                key.hex().encode(),
                private.name.encode(),
                str(private).encode(),
            ):
                assert withheld not in body
    (target / "hidden").symlink_to(private)
    with pytest.raises(ValueError, match="links"):
        verify(target)


_LEVELS = ("parameter", "implementation", "architecture", "reformulation")


@pytest.mark.parametrize("route", ["narrow", "stepwise", "skip"])
def test_plateau_through_controller_keeps_goal_and_prior_results(
    tmp_path: Path, route: str
) -> None:
    """Use the measured development plateau to propose authorized methods one at a time."""
    permitted = _LEVELS[:1] if route == "narrow" else _LEVELS
    spaces = tuple(
        ChangeSpace(level, size=1, entry=0.1 if route == "skip" and level == "architecture" else i)
        for i, level in enumerate(_LEVELS)
    )

    def propose(view: Development) -> list[Proposal]:
        if not view.history:
            return []
        rows = [dict(step, level=step["method"]) for step in view.history]
        last = rows[-1]
        advice = recommend_space(
            spaces,
            permitted=permitted,
            history=rows,
            current=last["method"],
            plateau=last["gain"] == 0,
        )
        choice = advice["choice"]
        if choice is None:
            return []
        return [Proposal({"variant": _LEVELS.index(choice) + 1}, Route(choice, expected_gain=0.15))]

    actions = {
        name: Action(
            "search",
            level=name,
            review_risks=("latency",) if name != "parameter" else (),
            review_checks=("direct comparison",) if name != "parameter" else (),
        )
        for name in permitted
    }
    host = replace(
        _host((0.80, 0.80, 0.80, 0.95 if route == "skip" else 0.80, 0.95)),
        discovery=DiscoverySpec("local", "owner", actions=actions, propose=propose),
        candidates=({"variant": 1},),
        routes=(Route("parameter", expected_gain=0.1),),
        max_rounds=2 if route == "skip" else 4,
    )
    assert host.goal is not None
    goal = host.goal.root
    with Sessions(tmp_path, host) as session:
        report = session.start("study", Request())
    expected = ("parameter", "architecture") if route == "skip" else permitted
    assert report["goal_root"] == goal and report["rounds"][0]["gain"] == 0
    for index, name in enumerate(expected[1:], 1):
        assert report["reason"] == "scope_review"
        proposal = report["discovery"]["scope_review"]
        assert proposal["space"]["level"] == name
        assert report["spent"]["dollars"] == index * 8
        assert [step["method"] for step in report["rounds"]] == list(expected[:index])
        # Cross a closed checkpoint at each change. Earlier measurements stay intact.
        with Sessions(tmp_path, host) as session:
            prior = report
            report = session.review_scope(
                "study",
                checkpoint=prior["checkpoint"],
                plan=proposal["plan"],
                approval_id=f"approve-{name}",
                accept=True,
            )
            assert report["rounds"][:index] == prior["rounds"]
            assert report["receipts"][: len(prior["receipts"])] == prior["receipts"]
            assert report["goal_root"] == goal
            assert report["plan_root"] == prior["plan_root"]
            assert report["rounds"][index]["method"] == name
            assert report["rounds"][index]["search"]["contract"] == goal
    assert [step["method"] for step in report["rounds"]] == list(expected)
    assert [d["level"] for d in report["discovery"]["scope_decisions"]] == list(expected[1:])
    if route == "narrow":
        assert report["spent"] == {"dollars": 8}
        assert report["recommended"] is None and report["active"] == report["baseline"]
    else:
        assert report["recommended"] == {"variant": 3 if route == "skip" else 4}
        assert report["audit_supported"] and report["audit"]["contract"] == goal
        assert report["spent"]["dollars"] == 8 * len(expected) + 3


def _decision(row: dict[str, Any], decision: str) -> dict[str, Any]:
    return dict(
        checkpoint=row["checkpoint"],
        plan=row["discovery"]["scope_review"]["plan"],
        accept=True,
        approval_id=decision,
    )


@pytest.mark.parametrize("change", ["objective", "evaluator"])
def test_changed_contract_requires_a_separate_qualified_comparison(
    tmp_path: Path, change: str
) -> None:
    host = _scoped()
    with Sessions(tmp_path, host) as session:
        first = session.start("original", Request())
        stale = _decision(first, "first-consent")
        original = session.review_scope("original", **stale)
        assert original["audit_supported"]
        assert original == session.review_scope("original", **stale)
        assert original["spent"] == {"dollars": 21}

    def fresh(name: str) -> Cohort:
        key = f"independent-{name}"
        return Cohort(key, (Case(key, {"workload": key}),))

    updated = host
    if change == "objective":
        updated = replace(
            host, goal=replace(host.goal, criteria=(replace(host.goal.criteria[0], target=0.11),))
        )
    else:
        updated = replace(host, evaluator_id="v2", evaluate=_host((0.8, 0.89, 0.97)).evaluate)
    # Check the drift alone before substituting new panels.
    with Sessions(tmp_path, updated) as session, pytest.raises(ValueError, match="changed"):
        session.review_scope("original", **stale)
    revised = replace(
        updated,
        cases_id="independent",
        cohorts=Cohorts(
            fresh("development"),
            tuple(fresh(f"confirm-{i}") for i in range(3)),
            tuple(fresh(f"verify-{i}") for i in range(3)),
            (fresh("audit"),),
        ),
    )
    with Sessions(tmp_path, revised) as session:
        pending = session.start("replacement", Request())
        approval = _decision(pending, "new-consent")
        assert pending["plan_root"] != original["plan_root"]
        assert approval["plan"] != stale["plan"]
        assert pending["spent"] == {"dollars": 10}
        with pytest.raises(ValueError, match="scope"):
            session.review_scope("replacement", **stale)
        with pytest.raises(ValueError, match="scope"):
            session.review_scope("replacement", **{**approval, "plan": stale["plan"]})
        assert session.report("replacement") == pending
        report = session.review_scope("replacement", **approval)
        assert report == session.review_scope("replacement", **approval)
        assert report["audit_supported"] and report["recommended"] == {"variant": 2}
        assert report["spent"] == original["spent"]
        assert report["audit"]["candidate"] == (0.97 if change == "evaluator" else 0.94)
        assert report["audit"]["metrics"]["quality"]["target"] == (
            0.11 if change == "objective" else 0.10
        )
        prior = original["rounds"][-1]
        replacement = report["rounds"][-1]
        for before, after in (
            (prior["confirmation"], replacement["confirmation"]),
            (prior["verification"], replacement["verification"]),
            (original["audit"], report["audit"]),
        ):
            assert after["contract"] == revised.goal.root
            assert after["cohort"] != before["cohort"]
            assert after["exposure"] != before["exposure"]
            assert after["seal"] != before["seal"] and after["qualified"]
        assert session.replay("replacement")["invoice"]["complete"]
    with Sessions(tmp_path, host) as session:
        assert session.report("original") == original
        assert session.replay("original")["invoice"]["complete"]


@pytest.mark.parametrize("horizon", [1, 10])
def test_low_reuse_returns_shared_capacity_to_direct_work(horizon: int) -> None:
    """Hold the account and controls fixed. Vary only the number of future uses."""
    costs = {"direct": 1, "switch": 1, "reuse": 5}
    rewards = {"direct": 0.2, "reuse": 0.6}
    state = {"state": "stable"}
    rows = [
        Episode(
            f"training-{choice}-{i}",
            0,
            "training",
            "persistence",
            state,
            costs,
            choice,
            gain,
            costs[choice],
        )
        for choice, gain in rewards.items()
        for i in range(3)
    ]
    policy = ResearchPolicy.fit(
        rows, scope="local", dependencies={"evaluator": "direct-v1"}, price=0.15
    )
    task = ResearchTask(
        "held-out",
        "fresh",
        "persistence",
        state,
        costs,
        "direct",
        "switch",
        "reuse",
        5,
        horizon=horizon,
    )
    # The account can pay for all controls and the most expensive candidate.
    shared = Ledger(Budget(evaluations=8, compute_units=12))
    calls: list[str] = []

    def evaluate(problem: ResearchTask, method: str, account: Ledger) -> float:
        account.charge(compute_units=problem.alternatives[method])
        calls.append(method)
        return rewards.get(method, 0)

    with ResearchMemory(profile="owner") as memory:
        for row in rows:
            memory.record(row)

        def compare() -> dict[str, Any]:
            return memory.qualify(
                policy,
                [task],
                evaluation_id="test",
                evaluate=evaluate,
                ledger=shared,
                horizon=horizon,
            )

        report = compare()
        selected = "direct" if horizon == 1 else "reuse"
        assert report["choices"][0]["candidate"] == selected
        assert report["quotes"][0]["candidate"] == costs[selected]
        assert report["cost"] == 7 + costs[selected] == shared.usage["compute_units"]
        assert calls == ["direct", "switch", "reuse", selected]
        assert shared.remaining_compute_units == (4 if horizon == 1 else 0)
        # Pending reservations cannot be checkpointed.
        restored = Ledger.resume(shared.checkpoint())
        assert restored.remaining_compute_units == shared.remaining_compute_units

        direct = shared.child("direct")
        if horizon == 1:
            for _ in range(4):
                direct.charge(evaluations=1)
                assert evaluate(task, "direct", direct) == 0.2
            assert direct.usage["compute_units"] == 4
            assert shared.remaining_evaluations == 0
        with pytest.raises(BudgetExceeded):
            direct.charge(compute_units=1)
        assert shared.remaining_compute_units == 0
        assert shared.usage["compute_units"] == 12
        assert compare() == report
        assert len(calls) == (8 if horizon == 1 else 4)
