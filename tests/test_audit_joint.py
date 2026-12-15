"""Use only measured, revision-bound evidence to simplify or suspend an adoption."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from librsi import LocalLearningStore
from librsi.identity import FrozenMap, digest
from librsi.lifecycle import Lifecycle, RequalificationRequired
from librsi.longitudinal import EffectivenessPolicy, Observation
from librsi.resources import Budget, BudgetExceeded, Ledger
from tests.test_adaptive_loop import case, loop

PASSES = {"left": "improve-left", "right": "improve-right"}
BASELINE = {"offsets": [1]}
CASES = ({"offset": 20}, {"offset": 30})
POLICY = EffectivenessPolicy(max_age=10)


@pytest.fixture(scope="module")
def adopted_pair(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Independently learn two verified changes on disjoint local tasks."""
    directory = tmp_path_factory.mktemp("independent")
    path = directory / "registry.sqlite"
    with Lifecycle(path, compress=True) as live:
        for index, (name, key) in enumerate(PASSES.items()):
            start = 100 * index
            with LocalLearningStore(
                directory / name, profile_id=name, initial_configuration=BASELINE
            ) as store:
                engine = loop(store)
                tasks = [
                    case(f"{name}-{i}", start + 10 * i, start + 11 * i + 3 + index)
                    for i in range(4)
                ]
                for item in tasks[:2]:
                    engine.run_task(item)
                result = engine.learn(key, shadow_cases=tasks[2:], activate=True)
                assert result and result.adopted
                live.initialize(name, BASELINE)
                live.adopt(
                    name,
                    expected=BASELINE,
                    configuration=result.strategy_after.state,
                    result=result,
                    authorized=True,
                    now=1,
                )
    return path


def _measure(pair: FrozenMap, sample: FrozenMap) -> tuple[float, bool]:
    left = pair["left"]["offsets"] != (1,)
    right = pair["right"]["offsets"] != (1,)
    gain = 2 * left + 3 * right - 7 * (left and right)
    return sample["offset"] + gain, not (left and right and sample == CASES[0])


def _study(live: Lifecycle, **changes: Any) -> FrozenMap:
    inputs = dict(
        adoptions=PASSES,
        study_id="combined",
        evaluator_revision="combined-quality-v1",
        cases=CASES,
        evaluate=_measure,
        ledger=Ledger(Budget(evaluations=8)),
        now=2,
    )
    return live.investigate_adoptions(**{**inputs, **changes})


@pytest.mark.slow
def test_measured_joint_failure_ties_rollback_and_recovery_to_two_verified_passes(
    adopted_pair: Path, tmp_path: Path
) -> None:
    path = shutil.copyfile(adopted_pair, tmp_path / "live.sqlite")
    bill = Ledger(Budget(evaluations=8))
    with Lifecycle(path) as live:
        original = {name: live.history(name)[-1] for name in PASSES}
        observed = []

        def evaluate(pair: FrozenMap, sample: FrozenMap) -> tuple[float, bool]:
            observed.append((pair, sample))
            return _measure(pair, sample)

        study = _study(live, evaluate=evaluate, ledger=bill)
        assert len(observed) == len(study["trials"]) == bill.usage["evaluations"] == 8
        for (pair, sample), row in zip(observed, study["trials"], strict=True):
            assert row["sample_id"] == digest(sample)
            for name, adoption in original.items():
                expected = adoption["state"]["tracked"] if name in row["enabled"] else BASELINE
                assert digest(pair[name]) == digest(expected)
        for name, activation in original.items():
            pin = study["bindings"][name]
            assert pin["adoption"] == activation["root"]
            assert pin["native_root"] == activation["native_root"]
            assert pin["subject"] == live.subject(name)
            assert pin["baseline_root"] != pin["subject"]
            assert pin["configuration"] == live.active(name)
            assert live.history(name)[-1]["study"] == study
        assert study["protected_failures"] == (digest(CASES[0]),)
        (effect,) = study["analysis"]["overall"]["interactions"]
        assert effect["components"] == ("left", "right") and effect["effect"] == -7
        assert not effect["all_admissible"]

    with Lifecycle(path) as live:
        assert _study(live, ledger=bill, evaluate=lambda *_: pytest.fail("repeated")) == study
        args: dict[str, Any] = dict(now=3, policy=POLICY, interaction_id="combined")
        with pytest.raises(PermissionError):
            live.monitor("left", **args)
        decision = live.monitor("left", authorized=True, **args)
        assert decision.action == "deactivate" and decision.reason == "protected_failure"
        assert decision.failure_ids == (study["root"],)
        assert live.active("left") == FrozenMap(BASELINE)
        assert live.active("right") == study["bindings"]["right"]["configuration"]
        with pytest.raises(ValueError, match="superseded"):
            live.monitor("right", authorized=True, **args)

    with Lifecycle(path) as live:
        assert live.interaction_result("right", study_id="combined") == study
        assert live.active("left") == FrozenMap(BASELINE)
        approval = Observation(
            "fresh-review", live.subject("left"), "default", 4, "accepted", independent_review=True
        )
        decision = live.monitor(
            "left", observations=[approval], now=4, policy=POLICY, authorized=True
        )
        assert decision.action == "reactivate" and decision.confirmation_ids == ("fresh-review",)
        assert live.active("left") == study["bindings"]["left"]["configuration"]
        with pytest.raises(ValueError, match="superseded"):
            live.monitor("left", interaction_id="combined", policy=POLICY, now=5, authorized=True)


@pytest.mark.slow
def test_joint_study_refuses_unverified_stale_or_incomplete_inputs(
    adopted_pair: Path, tmp_path: Path
) -> None:
    path = shutil.copyfile(adopted_pair, tmp_path / "live.sqlite")
    ledger = Ledger(Budget(evaluations=8))
    with Lifecycle(path) as live, Lifecycle(path) as peer:
        with pytest.raises(ValueError, match="two distinct"):
            _study(live, ledger=ledger, adoptions={"left": PASSES["left"]})
        with pytest.raises(ValueError, match="distinct cases"):
            _study(live, ledger=ledger, cases=(CASES[0], CASES[0]))
        with pytest.raises(RequalificationRequired):
            _study(live, ledger=ledger, adoptions={**PASSES, "left": "different-pass"})
        with pytest.raises(RequalificationRequired):
            _study(live, ledger=ledger, context="different-context")
        short = Ledger(Budget(evaluations=7))
        with pytest.raises(BudgetExceeded, match="complete paired"):
            _study(live, ledger=short)
        assert ledger.usage["evaluations"] == short.usage["evaluations"] == 0

        def concurrent(pair: FrozenMap, sample: FrozenMap) -> tuple[float, bool]:
            peer.monitor("right", now=2, policy=POLICY)
            return _measure(pair, sample)

        with pytest.raises(ValueError, match="revision changed"):
            _study(live, evaluate=concurrent, ledger=ledger)
        assert ledger.usage["evaluations"] == 1
        assert all(live.history(name)[-1]["kind"] != "interaction" for name in PASSES)
        with pytest.raises(KeyError):
            live.interaction_result("left", study_id="combined")
        assert _study(live)["analysis"]["configurations"] == 4
        with pytest.raises(ValueError, match="another study"):
            _study(live, evaluator_revision="changed")
        with pytest.raises(ValueError, match="fresh joint"):
            live.monitor("left", interaction_id="combined", now=12, policy=POLICY, authorized=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "DELETE FROM lifecycle_proofs WHERE event=?",
                (live.history("right")[1]["root"],),
            )
        with pytest.raises(ValueError, match="proof is missing"):
            live.interaction_result("left", study_id="combined")
        with pytest.raises(ValueError, match="proof is missing"):
            live.monitor("left", interaction_id="combined", now=3, policy=POLICY, authorized=True)
        assert live.active("left") != FrozenMap(BASELINE)


@pytest.mark.slow
@pytest.mark.parametrize("fail_single", [False, True])
def test_negative_contrast_or_unsafe_control_cannot_authorize_joint_rollback(
    adopted_pair: Path, tmp_path: Path, fail_single: bool
) -> None:
    path = shutil.copyfile(adopted_pair, tmp_path / "live.sqlite")

    def evaluate(pair: FrozenMap, sample: FrozenMap) -> tuple[float, bool]:
        # The contrast is negative in both scenarios. Here the left change
        # either passes everywhere or also fails on its own.
        return -_measure(pair, sample)[0], not fail_single or pair["left"]["offsets"] == (1,)

    with Lifecycle(path) as live:
        study = _study(live, evaluate=evaluate, direction="decrease")
        assert study["analysis"]["overall"]["interactions"][0]["effect"] == -7
        assert not study["protected_failures"]
        with pytest.raises(ValueError, match="fresh joint"):
            live.monitor("left", interaction_id="combined", now=3, policy=POLICY, authorized=True)
        assert all(live.active(name) == study["bindings"][name]["configuration"] for name in PASSES)


@pytest.mark.slow
def test_joint_comparison_rejects_a_transitive_dependency_before_spending(
    adopted_pair: Path,
) -> None:
    with Lifecycle(adopted_pair) as original, Lifecycle() as live:
        for name, key in PASSES.items():
            result = original.adoption_result(name, pass_id=key)
            pins = {}
            if name == "right":
                middle = live.initialize(
                    "bridge", {"v": 1}, dependencies={"left": digest(live.active("left"))}
                )
                pins["bridge"] = digest(middle)
            live.initialize(name, BASELINE, dependencies=pins)
            live.adopt(
                name,
                expected=BASELINE,
                configuration=result.strategy_after.state,
                result=result,
                authorized=True,
                now=1,
            )
        ledger = Ledger(Budget(evaluations=8))
        with pytest.raises(ValueError, match="independent"):
            _study(live, ledger=ledger)
        assert ledger.usage["evaluations"] == 0


@pytest.mark.slow
def test_joint_commit_rolls_back_both_histories_on_second_append_failure(
    adopted_pair: Path, tmp_path: Path
) -> None:
    path = shutil.copyfile(adopted_pair, tmp_path / "live.sqlite")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            """CREATE TRIGGER interrupt BEFORE INSERT ON lifecycle_events
            WHEN NEW.name='right' BEGIN SELECT RAISE(ABORT,'second append failed'); END"""
        )
    bill = Ledger(Budget(evaluations=8))
    with Lifecycle(path) as live:
        before = {name: live.history(name) for name in PASSES}
        with pytest.raises(sqlite3.IntegrityError, match="second append failed"):
            _study(live, ledger=bill)
    with Lifecycle(path) as live:
        assert bill.usage["evaluations"] == 8
        assert before == {name: live.history(name) for name in PASSES}
