"""An observed fallback failure remains binding across calls and process restarts."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from librsi.autonomous import RSI, Budget, MaintenancePolicy, Objective, Target
from librsi.autonomous.monitoring_journal import MonitoringJournal
from librsi.identity import FrozenMap, digest
from librsi.lifecycle import Lifecycle, RequalificationRequired
from librsi.longitudinal import EffectivenessPolicy, Observation

pytestmark = pytest.mark.slow


def _process(config: Mapping[str, int], size: int) -> int:
    return config["workers"] * size


TARGET = Target("capacity", {"workers": 1}, {"workers": [1, 2, 3]}, implementation=_process)
GOAL = Objective(maximize="speed", constraints=["memory <= 10"])
POLICY = EffectivenessPolicy(max_age=5)


def _measure(result: int, size: int) -> dict[str, int]:
    workers = result // size
    # The 100s overload both revisions, 200s only the new one, 300s only the old one.
    over = size // 100 in (1, 2 if workers > 1 else 3)
    return {"speed": workers, "memory": 11 if over else 5}


def _unused(*_: Any) -> dict[str, int]:
    pytest.fail("a committed paired check was repeated")


@pytest.fixture(scope="module")
def adopted(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("verified")
    result = RSI.open(path).improve(
        target=TARGET,
        objective=GOAL,
        evaluator=_measure,
        development_cases=[1, 2],
        qualification_cases=[3, 4],
        verification_cases=[5, 6],
        search="grid",
        budget=Budget(evaluations=12),
        adoption="automatic_if_qualified",
    )
    assert result.adopted and result.active == {"workers": 3}
    return path


@pytest.fixture
def path(adopted: Path, tmp_path: Path) -> Path:
    return shutil.copytree(adopted, tmp_path / "app")


def _tick(
    path: Path,
    now: int,
    cohort: int,
    *,
    authorized: bool = False,
    measure: Callable[..., Any] = _measure,
) -> dict[str, Any]:
    return RSI.open(path).maintain(
        target=TARGET,
        objective=GOAL,
        evaluator=measure,
        policy=MaintenancePolicy(
            (cohort, cohort + 1),
            now=now,
            authorized=authorized,
            budget=Budget(evaluations=2, compute_units=4),
        ),
    )


def _head(path: Path) -> FrozenMap:
    with Lifecycle(path / "lifecycle.sqlite") as registry:
        return registry.history(TARGET.name)[-1]


def _authorize(path: Path, now: int) -> str:
    head = _head(path)
    with Lifecycle(path / "lifecycle.sqlite") as registry:
        return registry.monitor(
            TARGET.name, now=now, policy=POLICY, authorized=True, expected_head=head["root"]
        ).action


def test_enforce_after_restart_never_dispatches_to_the_failed_fallback(path: Path) -> None:
    proposal = _tick(path, 1, 100)
    assert proposal["decision"]["action"] == "deactivate"
    assert proposal["fallback_review"] == {
        "configuration": digest(TARGET.initial),
        "violations": ["memory"],
        "withdrawn": False,
    }
    review = _head(path)
    assert RSI.open(path).execute(TARGET, 7) == 21
    assert _authorize(path, 1) == "deactivate"
    last = _head(path)
    assert last["fallback_review_source"] == review["root"]
    assert last["fallback_review"] == {**review["fallback_review"], "withdrawn": True}
    assert last["state"]["withdrawn_fallback"] == TARGET.initial
    assert last["state"]["fallback"] is None
    with pytest.raises(RequalificationRequired):
        RSI.open(path).execute(TARGET, 7)
    assert _tick(path, 1, 100, measure=_unused) == proposal
    assert _head(path) == last
    restored = _tick(path, 2, 10, authorized=True)
    assert restored["comparison"]["reference_role"] == "withdrawn_fallback"
    assert restored["decision"]["action"] == "reactivate"
    assert RSI.open(path).execute(TARGET, 7) == 21
    assert _tick(path, 3, 200, authorized=True)["active"] is None


def test_authorized_retain_withdraws_a_serving_fallback_and_suspends_dependents(path: Path) -> None:
    assert _tick(path, 1, 200, authorized=True)["active"] == TARGET.initial
    dependent = Target(
        "consumer",
        {"mode": 1},
        {"mode": [1, 2]},
        dependencies={TARGET.name: digest(TARGET.initial)},
    )
    assert RSI.open(path).active(dependent) == dependent.initial
    _tick(path, 2, 100)
    assert RSI.open(path).execute(TARGET, 7) == 7
    assert _authorize(path, 2) == "retain"
    for target in (TARGET, dependent):
        with pytest.raises(RequalificationRequired):
            RSI.open(path).execute(target, 7)


def test_a_healthy_tracked_revision_keeps_serving_without_the_bad_fallback(path: Path) -> None:
    _tick(path, 1, 300)
    assert _authorize(path, 1) == "retain"
    assert _head(path)["state"]["fallback"] is None
    assert RSI.open(path).execute(TARGET, 7) == 21
    assert _tick(path, 2, 200, authorized=True)["active"] is None


@pytest.mark.parametrize("immediate", [False, True])
def test_fresh_later_paired_check_can_clear_a_pending_review(path: Path, immediate: bool) -> None:
    _tick(path, 1, 100)
    review = _head(path)
    checked = _tick(path, 2, 200, authorized=immediate)
    assert checked["comparison"]["fallback_violations"] == []
    pair = _head(path)["fallback_check"]
    if not immediate:
        assert RSI.open(path).execute(TARGET, 7) == 21
        assert _authorize(path, 2) == "deactivate"
    assert _head(path)["fallback_clearance"] == {
        "configuration": digest(TARGET.initial),
        "review": review["root"],
        "evidence_id": pair["evidence_id"],
    }
    assert RSI.open(path).execute(TARGET, 7) == 7
    assert _authorize(path, 3) == "retain"
    assert RSI.open(path).execute(TARGET, 7) == 7


def test_silence_elapsed_time_and_expired_clearance_cannot_reopen_a_fallback(path: Path) -> None:
    _tick(path, 1, 100)
    review = _head(path)
    _tick(path, 2, 200)
    with Lifecycle(path / "lifecycle.sqlite") as registry:
        registry.monitor(TARGET.name, now=3, policy=POLICY)
        decision = registry.monitor(TARGET.name, now=7, authorized=True, policy=POLICY)
    assert decision.reason == "evidence_expired"
    assert _head(path)["fallback_review_source"] == review["root"]
    with pytest.raises(RequalificationRequired):
        RSI.open(path).execute(TARGET, 7)


def test_paired_claim_rejects_an_unbound_stale_or_repeated_observation(path: Path) -> None:
    _tick(path, 1, 100)
    review = _head(path)
    measured = Observation(**review["observations"][0])
    fresh = Observation("fresh", measured.subject, "default", 2, "rejected", protected_failure=True)
    with Lifecycle(path / "lifecycle.sqlite") as registry:
        options: dict[str, Any] = dict(
            now=2,
            policy=POLICY,
            authorized=True,
            fallback_checked=True,
            expected_head=review["root"],
            observations=[fresh],
        )
        for change in (
            {"expected_head": None},
            {"expected_head": review["previous"]},
            {"observations": ()},
            {"observations": (measured,), "now": 1},
            {"observations": (fresh,), "now": 3},
            {"observations": (fresh,), "context": "shift"},
        ):
            with pytest.raises(ValueError):
                registry.monitor(TARGET.name, **{**options, **change})
        with pytest.raises(TypeError):
            registry.monitor(TARGET.name, **{**options, "fallback_checked": 1})
        assert registry.history(TARGET.name)[-1] == review
        # New evidence about the tracked subject alone does not clear the fallback.
        registry.monitor(
            TARGET.name, **{**options, "fallback_checked": False, "fallback_violations": ()}
        )
    assert _head(path)["fallback_review_source"] == review["root"]
    with pytest.raises(RequalificationRequired):
        RSI.open(path).execute(TARGET, 7)


def test_restart_after_same_tick_check_recovers_measurement_and_distinct_withdrawal(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tick(path, 1, 100)
    review = _head(path)
    monitor = Lifecycle.monitor

    def interrupt(registry: Lifecycle, *args: Any, **kwargs: Any) -> None:
        monitor(registry, *args, **kwargs)
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(Lifecycle, "monitor", interrupt)
        with pytest.raises(TimeoutError):
            _tick(path, 1, 200, authorized=True)
    head = _head(path)
    assert head["fallback_review_source"] == review["root"]
    assert head["fallback_check"]["violations"] == ()
    recovered = _tick(path, 1, 200, authorized=True, measure=_unused)
    assert recovered["active"] is None
    assert recovered["comparison"]["fallback_violations"] == []
    assert recovered["fallback_review"] == {
        **review["fallback_review"].to_dict(),
        "withdrawn": True,
    }
    assert recovered["resource_usage"]["compute_units"] == 4
    assert _head(path) == head
    with pytest.raises(RequalificationRequired):
        RSI.open(path).execute(TARGET, 7)


def test_restart_cannot_substitute_a_tracked_only_decision_for_a_paired_check(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monitor = Lifecycle.monitor

    def intervene(registry: Lifecycle, *args: Any, **kwargs: Any) -> None:
        monitor(registry, *args, **{**kwargs, "fallback_checked": False})
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(Lifecycle, "monitor", intervene)
        with pytest.raises(TimeoutError):
            _tick(path, 1, 200)
    with pytest.raises(ValueError, match="superseded"):
        _tick(path, 1, 200, measure=_unused)
    assert RSI.open(path).execute(TARGET, 7) == 21


def test_upgrade_inflight_pair_uses_only_paid_samples_and_the_original_head(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tick(path, 1, 100)
    review = _head(path)
    save = MonitoringJournal.save

    def old_checkpoint(tick: MonitoringJournal, *args: Any, **kwargs: Any) -> None:
        if tick.state.pop("fallback_check", None):
            save(tick, *args, **kwargs)
            raise TimeoutError
        save(tick, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(MonitoringJournal, "save", old_checkpoint)
        with pytest.raises(TimeoutError):
            _tick(path, 1, 200, authorized=True)
    assert _head(path) == review
    result = _tick(path, 1, 200, authorized=True, measure=_unused)
    assert result["resource_usage"]["compute_units"] == 4
    assert result["resource_usage"]["evaluations"] == 2
    assert result["active"] is None and result["fallback_review"]["withdrawn"]
    assert _head(path)["fallback_review_source"] == review["root"]
