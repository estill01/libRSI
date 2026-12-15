"""Use only measured, revision-bound evidence to simplify or suspend an adoption."""

from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi import LocalLearningStore
from librsi.autonomous import RSI, Result, Target
from librsi.discovery import DiscoveryLibrary
from librsi.identity import FrozenMap, canonical_json, digest
from librsi.lifecycle import Lifecycle, RequalificationRequired
from librsi.longitudinal import EffectivenessPolicy, Observation
from librsi.resources import Budget, BudgetExceeded, Ledger
from tests.test_adaptive_loop import case, loop
from tests.test_autonomous import parameters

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


def _run(path: Path, name: str, start: int, *, loss: bool = False, **changes: Any) -> Result:
    inputs = parameters()
    if loss:
        # Development always prefers delta 2. Only the held-out panel loses.
        def evaluate(config: FrozenMap, sample: int) -> dict[str, int]:
            delta = config["delta"]
            value = delta if sample >= start + 2 else abs(delta - 2)
            return {"loss": value, "memory": 1}

        inputs["evaluator"] = evaluate
    inputs.update(
        target=replace(inputs["target"], name=name),
        run_id=f"{name}-{start}",
        development_cases=(start, start + 1),
        qualification_cases=(start + 2, start + 3),
        transfer=name != "donor",
    )
    return RSI.open(path).improve(**{**inputs, **changes})


def test_automatic_consolidation_keeps_one_proposal_and_preserves_earlier_losses(
    tmp_path: Path,
) -> None:
    failed = _run(tmp_path, "donor", 10, loss=True)
    first = _run(tmp_path, "donor", 20)
    latest = _run(tmp_path, "donor", 30)
    assert (
        failed.disposition == "rejected" and first.disposition == latest.disposition == "qualified"
    )
    assert failed.best_candidate == first.best_candidate == latest.best_candidate == {"delta": 2}
    destination = replace(parameters()["target"], name="new", family="new-family")
    with DiscoveryLibrary(tmp_path / "knowledge.sqlite", context="profile") as library:
        recent = library.get(latest.discoveries[0])
        (eligible,) = library.recommend(
            kind="configuration", family="new-family", dependencies=recent.dependencies
        )
        assert eligible == recent
        rejected = _run(tmp_path, "new", 40, target=destination)
        assert "transfer" not in rejected.search_strategies
        assert any("consolidated" in message for message in rejected.remaining_uncertainties)
        assert rejected.active == destination.initial
        adverse = library.get(failed.discoveries[0])
        library.invalidate(adverse, reason="test instrument was misconfigured")
        assert adverse in library.history(include_invalid=True)
        assert adverse not in library.history()
    resumed = _run(tmp_path, "recipient", 50)
    transfers = [trial for trial in resumed.experiments if trial["strategy"] == "transfer"]
    (proposal,) = transfers
    assert proposal["config"] == latest.best_candidate and resumed.active == {"delta": 0}
    assert proposal["forecast"]["source"] == latest.discoveries[0]
    assert proposal["forecast"]["consolidation"] == {
        "records": 2,
        "commitment": digest((first.discoveries[0], latest.discoveries[0])),
    }
    assert _run(tmp_path, "recipient", 50) == resumed


@pytest.mark.parametrize("trigger", [(0, 20), (2, 21), (2, 23)])
def test_new_adverse_donor_evidence_blocks_a_frozen_transfer_until_review(
    tmp_path: Path, trigger: tuple[int, int]
) -> None:
    donor = _run(tmp_path, "donor", 10)
    calls: list[int] = []
    disputed: list[Result] = []

    def evaluate(config: FrozenMap, sample: int) -> dict[str, int]:
        if (config["delta"], sample) == trigger:
            disputed.append(_run(tmp_path, "donor", 30, loss=True))
        calls.append(config["delta"])
        return parameters()["evaluator"](config, sample)

    with pytest.raises(RequalificationRequired, match="transfer"):
        _run(tmp_path, "recipient", 20, evaluator=evaluate)
    target = replace(parameters()["target"], name="recipient")
    assert len(disputed) == 1 and not RSI.open(tmp_path).history(target)
    if trigger == (0, 20):
        assert calls == [0, 0]
    elif trigger == (2, 21):
        assert calls == [0, 0, 2, 2]
    with DiscoveryLibrary(tmp_path / "knowledge.sqlite", context="profile") as library:
        assert all(row.run_id != "recipient-20" for row in library.history())
    with pytest.raises(RequalificationRequired, match="transfer"):
        _run(tmp_path, "recipient", 20, evaluator=lambda *_: pytest.fail("reused the donor"))
    with DiscoveryLibrary(tmp_path / "knowledge.sqlite", context="profile") as library:
        bad = library.get(disputed[0].discoveries[0])
        library.invalidate(bad, reason="discard invalid measurement")
    resumed = _run(tmp_path, "recipient", 20, evaluator=evaluate)
    assert resumed.experiments[0]["forecast"]["source"] == donor.discoveries[0]
    assert len(calls) == resumed.resource_usage["compute_units"]


def test_withdrawing_an_earlier_supporting_record_changes_the_frozen_group(
    tmp_path: Path,
) -> None:
    earlier = _run(tmp_path, "donor", 10)
    latest = _run(tmp_path, "donor", 20)
    with DiscoveryLibrary(tmp_path / "knowledge.sqlite", context="profile") as library:

        def evaluate(config: FrozenMap, sample: int) -> dict[str, int]:
            if sample == 30:
                library.invalidate(library.get(earlier.discoveries[0]), reason="bad case")
            return parameters()["evaluator"](config, sample)

        with pytest.raises(RequalificationRequired, match="transfer"):
            _run(tmp_path, "recipient", 30, evaluator=evaluate)
        assert library.get(latest.discoveries[0]).promising
    with pytest.raises(RequalificationRequired, match="transfer"):
        _run(tmp_path, "recipient", 30, evaluator=lambda *_: pytest.fail("stale forecast"))
    fresh = _run(tmp_path, "recipient", 40)
    assert fresh.experiments[0]["forecast"]["consolidation"] == {
        "records": 1,
        "commitment": digest((latest.discoveries[0],)),
    }


def test_relabeling_a_donor_run_cannot_hide_an_earlier_loss(tmp_path: Path) -> None:
    failed = _run(tmp_path, "donor", 10, loss=True)
    _run(tmp_path, "donor", 20)
    other = replace(parameters()["target"], name="other")
    RSI.open(tmp_path).active(other)
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        db.execute("UPDATE runs SET name='other' WHERE id=?", (failed.run_id,))
    with pytest.raises(ValueError, match="lifecycle"):
        _run(tmp_path, "recipient", 30, evaluator=lambda *_: pytest.fail("wrong owner"))


@pytest.mark.slow
def test_a_preexisting_pass_with_the_same_id_cannot_skip_transfer_revalidation(
    adopted_pair: Path, tmp_path: Path
) -> None:
    # A direct adoption need not have a corresponding autonomous run.
    path = shutil.copyfile(adopted_pair, tmp_path / "lifecycle.sqlite")
    with Lifecycle(path) as live:
        before = live.active("left")
    donor = Target("donor", BASELINE, {"offsets": [[1], [2], before["offsets"]]})
    recipient = replace(donor, name="left")

    def evaluate(config: FrozenMap, sample: int) -> dict[str, int]:
        return {"loss": int(config["offsets"] != (2,)), "memory": 1}

    prior = _run(tmp_path, "donor", 10, evaluator=evaluate, target=donor)
    with DiscoveryLibrary(tmp_path / "knowledge.sqlite", context="profile") as library:

        def withdraw(config: FrozenMap, sample: int) -> dict[str, int]:
            if config == before and sample == 20:
                library.invalidate(library.get(prior.discoveries[0]), reason="bad reading")
            return evaluate(config, sample)

        with pytest.raises(RequalificationRequired, match="invalidated"):
            _run(tmp_path, "left", 20, target=recipient, run_id=PASSES["left"], evaluator=withdraw)
    assert RSI.open(tmp_path).active(recipient) == before


def test_concurrent_recipient_review_stops_a_pending_transfer(tmp_path: Path) -> None:
    _run(tmp_path, "donor", 10)
    with Lifecycle(tmp_path / "lifecycle.sqlite") as live:

        def review(config: FrozenMap, sample: int) -> dict[str, int]:
            if sample == 20:
                live.monitor("recipient", policy=POLICY, now=1, context="revised")
            return parameters()["evaluator"](config, sample)

        with pytest.raises(RequalificationRequired, match="target changed"):
            _run(tmp_path, "recipient", 20, evaluator=review)
        assert live.active("recipient") == {"delta": 0}


@pytest.mark.slow
def test_withdrawal_during_native_verification_prevents_publication(tmp_path: Path) -> None:
    donor = _run(tmp_path, "donor", 10)
    target = replace(parameters()["target"], name="recipient")
    with DiscoveryLibrary(tmp_path / "knowledge.sqlite", context="profile") as library:
        prior = library.get(donor.discoveries[0])

        def evaluate(config: FrozenMap, sample: int) -> dict[str, int]:
            if sample == 25 and config["delta"] == 2:
                library.invalidate(prior, reason="invalidated during verification")
            return parameters()["evaluator"](config, sample)

        options: dict[str, Any] = dict(
            adoption="automatic_if_qualified", verification_cases=(24, 25)
        )
        with pytest.raises(RequalificationRequired, match="invalidated"):
            _run(tmp_path, "recipient", 20, evaluator=evaluate, **options)
        assert prior not in library.history()
        with pytest.raises(RequalificationRequired, match="invalidated"):
            _run(tmp_path, "recipient", 20, evaluator=lambda *_: pytest.fail("repeat"), **options)
    assert not RSI.open(tmp_path).history(target)
    with Lifecycle(tmp_path / "lifecycle.sqlite") as live:
        assert live.active("recipient") == target.initial and len(live.history("recipient")) == 1


@pytest.mark.slow
def test_publication_recovery_preserves_a_measured_loss_after_source_withdrawal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    donor = _run(tmp_path, "donor", 10)
    adopt = Lifecycle.adopt

    def interrupt(live: Lifecycle, *args: Any, **kwargs: Any) -> None:
        assert adopt(live, *args, **kwargs) == {"delta": 1}
        raise TimeoutError("lost publication receipt")

    def evaluate(config: FrozenMap, sample: int) -> dict[str, int]:
        return {"loss": [2, 0, 3, 1][config["delta"]], "memory": 1}

    options: dict[str, Any] = dict(adoption="automatic_if_qualified", verification_cases=(24, 25))
    with monkeypatch.context() as changes:
        changes.setattr(Lifecycle, "adopt", interrupt)
        with pytest.raises(TimeoutError, match="publication"):
            _run(tmp_path, "recipient", 20, evaluator=evaluate, **options)
    with Lifecycle(tmp_path / "lifecycle.sqlite") as live:
        committed = live.history("recipient")
        assert committed[-1]["state"]["active"] == {"delta": 1}
    # A different native result cannot claim this pass's recovery exception.
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        (raw, root) = db.execute("SELECT body,root FROM runs WHERE id='recipient-20'").fetchone()
        state = json.loads(raw)
        assert state["consolidation_v1"]["native_root"] == committed[-1]["native_root"]
        state["consolidation_v1"]["native_root"] = digest("different result")
        db.execute(
            "UPDATE runs SET body=?,root=? WHERE id='recipient-20'",
            (canonical_json(state), digest(state)),
        )
    with pytest.raises(RequalificationRequired, match="target changed"):
        _run(tmp_path, "recipient", 20, evaluator=lambda *_: pytest.fail("repeat"), **options)
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        db.execute("UPDATE runs SET body=?,root=? WHERE id='recipient-20'", (raw, root))
    with DiscoveryLibrary(tmp_path / "knowledge.sqlite", context="profile") as library:
        prior = library.get(donor.discoveries[0])
        library.invalidate(prior, reason="withdrawn after publication")
        replay = _run(
            tmp_path, "recipient", 20, evaluator=lambda *_: pytest.fail("repeat"), **options
        )
        assert replay.native_root == committed[-1]["native_root"]
        assert replay.active == {"delta": 1} and replay.adopted
        loss = library.get(replay.discoveries[-1])
        assert loss.parent == prior.record.ref and loss.gain is not None and loss.gain < 0
        assert prior not in library.history()
    with Lifecycle(tmp_path / "lifecycle.sqlite") as live:
        assert committed == live.history("recipient")


@pytest.mark.parametrize("affected", [True, False])
def test_donor_success_cannot_hide_the_recipients_own_contrary_result(
    tmp_path: Path, affected: bool
) -> None:
    older = _run(tmp_path, "recipient" if affected else "other", 10, loss=True, transfer=False)
    donor = _run(tmp_path, "donor", 20)
    assert older.disposition == "rejected" and older.best_candidate == donor.best_candidate
    result = _run(tmp_path, "recipient", 30)
    if affected:
        assert "transfer" not in result.search_strategies
        assert any("consolidated" in reason for reason in result.remaining_uncertainties)
    else:
        forecast = result.experiments[0]["forecast"]
        assert forecast["source"] == donor.discoveries[0]
        assert forecast["consolidation"]["records"] == 1


def test_pending_transfer_from_an_earlier_writer_keeps_its_original_forecast(
    tmp_path: Path,
) -> None:
    source = _run(tmp_path, "donor", 10)

    def stop(*args: Any) -> None:
        raise TimeoutError

    with pytest.raises(TimeoutError):
        _run(tmp_path, "recipient", 20, evaluator=stop)
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        (raw,) = db.execute("SELECT body FROM runs WHERE id='recipient-20'").fetchone()
        state = json.loads(raw)
        state.pop("consolidation_v1")
        state["source"].pop("consolidation")
        db.execute(
            "UPDATE runs SET body=?,root=? WHERE id='recipient-20'",
            (canonical_json(state), digest(state)),
        )
    resumed = _run(tmp_path, "recipient", 20)
    assert resumed.experiments[0]["forecast"] == {"source": source.discoveries[0]}
