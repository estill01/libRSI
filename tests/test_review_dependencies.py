"""Requalification reviews belong to the parent versions actually measured."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.autonomous import RSI, Budget, MaintenancePolicy, Objective, Target
from librsi.identity import FrozenMap, digest
from librsi.lifecycle import Lifecycle, RequalificationRequired
from librsi.longitudinal import EffectivenessPolicy, Observation

pytestmark = pytest.mark.slow

PARENT = Target("parser", {"batch": 1}, {"batch": [1, 2, 3]})
GOAL = Objective(minimize="load", constraints=["load <= 3"])
POLICY = EffectivenessPolicy(max_age=5)


def _delivery(batch: int) -> Target:
    # A revision of the parser processes a different number of records per call.
    return Target(
        "delivery",
        {"partition": 2},
        {"partition": [1, 2, 3]},
        implementation=lambda cfg, size: cfg["partition"] * batch * size,
        dependencies={PARENT.name: digest({"batch": batch})},
    )


OLD = _delivery(1)
CURRENT = _delivery(3)


@pytest.fixture(scope="module")
def changed(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("parser")
    profile = RSI.open(root)
    profile.active(PARENT)
    assert profile.execute(OLD, 1) == 2
    result = profile.improve(
        target=PARENT,
        objective=Objective(maximize="speed"),
        evaluator=lambda cfg, _: {"speed": cfg["batch"]},
        development_cases=[1, 2],
        qualification_cases=[3, 4],
        verification_cases=[5, 6],
        search="grid",
        budget=Budget(evaluations=12),
        adoption="automatic_if_qualified",
    )
    assert result.adopted and result.active == {"batch": 3}
    with pytest.raises(RequalificationRequired):
        profile.execute(CURRENT, 1)
    return root


@pytest.fixture
def path(changed: Path, tmp_path: Path) -> Path:
    return shutil.copytree(changed, tmp_path / "app")


def _head(path: Path) -> FrozenMap:
    with Lifecycle(path / "lifecycle.sqlite") as registry:
        return registry.history(CURRENT.name)[-1]


def _tick(
    path: Path,
    target: Target,
    score: Callable[..., Any],
    *,
    authorized: bool = False,
) -> dict[str, Any]:
    return RSI.open(path).maintain(
        target=target,
        objective=GOAL,
        evaluator=score,
        policy=MaintenancePolicy(
            (1, 2),
            now=2,
            authorized=authorized,
            budget=Budget(
                evaluations=1,
                compute_units=3,
            ),
        ),
    )


@pytest.mark.parametrize("authorized", [False, True])
def test_wrong_parent_rejected_before_spending_or_reserving(path: Path, authorized: bool) -> None:
    before = _head(path)
    calls = []

    def score(load: int, size: int) -> dict[str, int]:
        calls.append((size, load))
        return {"load": load}

    with pytest.raises(RequalificationRequired, match="dependency"):
        _tick(path, OLD, score, authorized=authorized)
    assert not calls and _head(path) == before
    measured = _tick(path, CURRENT, score, authorized=authorized)
    assert calls == [(1, 6), (2, 12)]
    assert measured["decision"]["reason"] == "protected_failure"
    assert measured["active"] is None
    with pytest.raises(RequalificationRequired):
        RSI.open(path).execute(CURRENT, 1)


def test_resumed_advice_binds_current_pins_for_later_authorization(path: Path) -> None:
    calls = []

    def score(load: int, size: int) -> dict[str, float]:
        calls.append((size, load))
        if len(calls) == 2:
            raise TimeoutError
        # Report per-item peak load rather than aggregate work.
        return {"load": load / (3 * size)}

    with pytest.raises(TimeoutError):
        _tick(path, CURRENT, score)
    before = _head(path)
    with pytest.raises(RequalificationRequired):
        _tick(path, OLD, score)
    assert _head(path) == before
    result = _tick(path, CURRENT, score)
    assert calls == [(1, 6), (2, 12), (2, 12)]
    assert result["decision"]["action"] == "reactivate"
    assert result["resource_usage"]["compute_units"] == 3
    review = _head(path)
    assert review["review_dependencies"] == CURRENT.dependencies
    assert result["active"] is None
    with Lifecycle(path / "lifecycle.sqlite") as registry:
        decision = registry.monitor(
            CURRENT.name,
            policy=POLICY,
            now=3,
            authorized=True,
            dependencies=CURRENT.dependencies,
            expected_head=review["root"],
        )
    assert decision.action == "reactivate"
    assert decision.confirmation_ids == tuple(result["decision"]["confirmation_ids"])
    assert RSI.open(path).execute(CURRENT, 1) == 6
    assert _tick(path, CURRENT, score) == result
    assert len(calls) == 3


def test_replaying_an_unbound_review_cannot_relabel_its_dependency(path: Path) -> None:
    with Lifecycle(path / "lifecycle.sqlite") as registry:
        observation = Observation(
            "old-sample",
            registry.subject(CURRENT.name),
            "default",
            2,
            "accepted",
            independent_review=True,
        )
        registry.monitor(CURRENT.name, policy=POLICY, now=2, observations=[observation])
    head = _head(path)
    assert head["observations"][0]["independent_review"]
    with Lifecycle(path / "lifecycle.sqlite") as registry:
        decision = registry.monitor(
            CURRENT.name,
            policy=POLICY,
            now=3,
            authorized=True,
            dependencies=CURRENT.dependencies,
            expected_head=head["root"],
            observations=[observation],
        )
        assert decision.status == "inactive" and not decision.confirmation_ids
        with pytest.raises(RequalificationRequired):
            registry.active(CURRENT.name)
        with pytest.raises(RequalificationRequired):
            registry.monitor(
                CURRENT.name,
                policy=POLICY,
                now=4,
                dependencies=OLD.dependencies,
                observations=[replace(observation, evidence_id="wrong", observed_at=4)],
            )
        held = registry.monitor(
            CURRENT.name,
            policy=POLICY,
            now=4,
            authorized=True,
            dependencies=CURRENT.dependencies,
            observations=[
                replace(observation, evidence_id="bad", observed_at=4, protected_failure=True)
            ],
        )
        assert held.reason == "protected_failure"


def _suspend_parent(path: Path) -> None:
    with Lifecycle(path / "lifecycle.sqlite") as registry:
        incident = Observation(
            "regression",
            registry.subject(PARENT.name),
            "default",
            3,
            "rejected",
            protected_failure=True,
        )
        assert (
            registry.monitor(
                PARENT.name, policy=POLICY, now=3, authorized=True, observations=[incident]
            ).action
            == "deactivate"
        )


@pytest.mark.parametrize("boundary", ["target", "evaluator", "restart"])
def test_parent_change_stops_further_work_and_reuse(path: Path, boundary: str) -> None:
    seen = []

    def run(config: Any, size: int) -> int:
        seen.append(("target", size))
        if size == 1 and boundary == "target":
            _suspend_parent(path)
        return config["partition"] * 3 * size

    def score(value: int, size: int) -> dict[str, int]:
        seen.append(("score", size))
        if size == 1:
            if boundary == "evaluator":
                _suspend_parent(path)
            if boundary == "restart":
                raise TimeoutError
        return {"load": value}

    target = replace(CURRENT, implementation=run)
    if boundary == "restart":
        with pytest.raises(TimeoutError):
            _tick(path, target, score)
        _suspend_parent(path)
    with pytest.raises(ValueError, match="superseded"):
        _tick(path, target, score)
    assert seen == ([("target", 1)] if boundary == "target" else [("target", 1), ("score", 1)])
    assert _head(path)["kind"] == "dependency-changed"
    with pytest.raises(RequalificationRequired):
        RSI.open(path).active(OLD)


def test_legacy_interrupted_review_rechecks_parent_before_another_sample(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def interrupted(load: int, size: int) -> dict[str, int]:
        calls.append((size, load))
        if size == 2:
            raise TimeoutError
        return {"load": load}

    # Simulate a pre-upgrade writer that ran the old dependency while the
    # subject was suspended. Its first receipt and second attempt are durable.
    with monkeypatch.context() as patch:
        patch.setattr(Lifecycle, "review_guard", lambda *args, **kwargs: lambda: None)
        with pytest.raises(TimeoutError):
            _tick(path, OLD, interrupted)
    prior = _head(path)
    with pytest.raises(RequalificationRequired, match="dependency"):
        _tick(path, OLD, interrupted)
    assert calls == [(1, 2), (2, 4)] and _head(path) == prior
    with pytest.raises(ValueError, match="already used"):
        _tick(path, CURRENT, interrupted)
    assert len(calls) == 2


def test_first_registration_refuses_an_unavailable_parent_without_sampling(path: Path) -> None:
    fresh = replace(OLD, name="shipping")
    with pytest.raises(RequalificationRequired, match="dependenc"):
        _tick(path, fresh, lambda *_: pytest.fail("unexpected callback"))
    live = replace(CURRENT, name="shipping")
    assert (
        _tick(path, live, lambda value, _: {"load": value})["decision"]["reason"]
        == "protected_failure"
    )


def test_independent_head_change_stops_an_unrelated_next_case(tmp_path: Path) -> None:
    calls = []
    target = Target("delivery", {"batch": 1}, {"batch": [1, 2]})

    def review(config: Any, case: int) -> dict[str, int]:
        calls.append(case)
        if case == 1:
            with Lifecycle(tmp_path / "lifecycle.sqlite") as registry:
                registry.monitor(target.name, policy=POLICY, now=3, context="new")
        return {"load": config["batch"]}

    with pytest.raises(ValueError, match="superseded"):
        _tick(tmp_path, target, review)
    assert calls == [1]


def test_change_after_durable_issuance_stops_target_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from librsi.autonomous.monitoring_journal import MonitoringJournal

    original = MonitoringJournal.save
    calls = []

    def shift(tick: MonitoringJournal, *args: Any, **kwargs: Any) -> None:
        original(tick, *args, **kwargs)
        if kwargs.get("issued") is not None:
            with Lifecycle(tmp_path / "lifecycle.sqlite") as registry:
                registry.monitor("delivery", policy=POLICY, now=3, context="new")

    def apply(config: Any, size: int) -> int:
        calls.append(size)
        return config["batch"]

    monkeypatch.setattr(MonitoringJournal, "save", shift)
    target = Target("delivery", {"batch": 1}, {"batch": [1, 2]}, implementation=apply)
    with pytest.raises(ValueError, match="superseded"):
        _tick(tmp_path, target, lambda value, _: {"load": value})
    assert not calls
