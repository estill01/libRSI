"""Keep typed search choices distinct through assessment and serving."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from librsi.autonomous import RSI, Budget, Objective, Result, Target, engine
from librsi.autonomous.journal import Journal
from librsi.autonomous.qualification import Survey
from librsi.autonomous.ranking import Development
from librsi.discovery import DiscoveryLibrary
from librsi.facade.learning_records import LearningCase, TaskMeasurement
from librsi.identity import FrozenMap, digest
from librsi.lifecycle import Lifecycle, RequalificationRequired


def _queue(initial: Any, name: str = "queue") -> Target:
    return Target(name, {"limit": initial}, {"limit": ["auto", 0, False]})


def test_typed_change_between_serving_reads_stops_before_evaluation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize = Lifecycle.initialize

    def stale(self: Lifecycle, name: str, *args: Any, **kwargs: Any) -> FrozenMap:
        active = initialize(self, name, *args, **kwargs)
        # First read saw disabled limits. The next read sees an integer zero.
        return FrozenMap({"limit": False}) if name == "queue" else active

    monkeypatch.setattr(Lifecycle, "initialize", stale)
    with pytest.raises(ValueError, match="lifecycle changed during admission"):
        RSI.open(tmp_path).improve(
            target=_queue(0),
            objective="maximize speed",
            evaluator=lambda *_: pytest.fail("evaluated a superseded baseline"),
            development_cases=[1, 2],
            qualification_cases=[21, 22],
            search="grid",
        )


@pytest.mark.slow
@pytest.mark.parametrize("interrupted", [False, True])
def test_boolean_candidate_cannot_inherit_integer_baselines_guardrail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupted: bool
) -> None:
    target = _queue(0)
    checked: list[int] = []

    def score(config: FrozenMap, case: int) -> dict[str, int]:
        limit = config["limit"]
        # Disabling the limit improves throughput but exceeds memory on
        # the separate post-application cases. The integer baseline is safe.
        violation = limit is False and case >= 30
        if violation:
            checked.append(case)
        return {"speed": {int: 0, bool: 2, str: 1}[type(limit)], "memory": 1 + violation}

    def run() -> Result:
        return RSI.open(tmp_path).improve(
            target=target,
            objective=Objective(maximize="speed", constraints=["memory <= 1"]),
            evaluator=score,
            development_cases=[1, 2],
            qualification_cases=[21, 22],
            verification_cases=[31, 32],
            search="grid",
            budget=Budget(evaluations=18),
            adoption="automatic_if_qualified",
            transfer=False,
        )

    if interrupted:
        evaluate = Survey.evaluate_stage
        govern = engine.govern

        def legacy(
            self: Survey, configuration: FrozenMap, case: LearningCase, *, stage: str
        ) -> TaskMeasurement:
            measurement = evaluate(self, configuration, case, stage=stage)
            if configuration == self.journal.baseline:
                assert isinstance(measurement.value, Mapping)
                return TaskMeasurement(
                    measurement.output, {**measurement.value, "protected:violations": 0}
                )
            return measurement

        def stop_after_verification(*args: Any) -> None:
            native, _ = govern(*args)
            assert native.adopted
            raise InterruptedError

        with monkeypatch.context() as patch:
            patch.setattr(Survey, "evaluate_stage", legacy)
            patch.setattr(engine, "govern", stop_after_verification)
            with pytest.raises(InterruptedError):
                run()
        with pytest.raises(RequalificationRequired, match="saved verification"):
            run()
    else:
        result = run()
        assert result.improvements["qualification"]["accepted"]
        assert result.disposition == "rolled-back" and result.verification["rolled_back"]
        assert type(result.active["limit"]) is int
    assert checked == [31, 32]
    assert type(RSI.open(tmp_path).execute(target, 33)["limit"]) is int


@pytest.mark.slow
def test_validation_of_noisy_integer_winner_does_not_cover_steady_boolean(tmp_path: Path) -> None:
    target = _queue("auto")
    validated: list[type] = []

    def score(config: FrozenMap, case: int) -> int:
        limit = config["limit"]
        if 10 <= case < 20:
            validated.append(type(limit))
        if limit == "auto":
            return 0
        if limit is False:
            return 2 if case < 10 else (-1 if case < 20 else 3)
        # Highest development average, but native screening prefers
        # the consistently improving alternative.
        return {1: 9, 2: 0}.get(case, 4)

    result = RSI.open(tmp_path).improve(
        target=target,
        objective=Objective(maximize="speed"),
        evaluator=score,
        development_cases=[1, 2],
        validation_cases=[11, 12],
        qualification_cases=[21, 22],
        verification_cases=[31, 32],
        search="grid",
        budget=Budget(evaluations=18),
        adoption="automatic_if_qualified",
        transfer=False,
    )
    assert validated == [str, str, int, int]
    assert result.improvements["validation"]["accepted"]
    assert result.best_candidate and result.best_candidate["limit"] is False
    assert result.verification["verification"] == "verified"
    assert result.disposition == "unvalidated-alternate" and not result.adopted
    assert RSI.open(tmp_path).active(target)["limit"] == "auto"


def test_transfer_and_rejection_history_separate_typed_choices(tmp_path: Path) -> None:
    profile = RSI.open(tmp_path)

    def run(target: Target, start: int, scores: dict[type, int]) -> Result:
        return profile.improve(
            target=target,
            objective="maximize speed",
            evaluator=lambda config, case: scores[type(config["limit"])],
            development_cases=[start + 1, start + 2],
            qualification_cases=[start + 3, start + 4],
            search="grid",
        )

    donor = run(_queue("auto"), 0, {int: 1, bool: 2, str: 0})
    assert donor.best_candidate and donor.best_candidate["limit"] is False
    (rejected,) = donor.rejected_candidates
    assert type(rejected["limit"]) is int

    # This recipient already has integer zero. Boolean False is still new.
    recipient = run(_queue(0, "recipient"), 10, {int: 0, bool: 2, str: 1})
    assert recipient.experiments[0]["strategy"] == "transfer"
    assert recipient.experiments[0]["config"]["limit"] is False
    assert recipient.discoveries[1] == donor.discoveries[0]

    # On a third target the transferred option loses to integer zero.
    lost = run(_queue("auto", "batch"), 20, {int: 2, bool: -1, str: 0})
    assert lost.best_candidate and type(lost.best_candidate["limit"]) is int
    assert lost.experiments[0]["strategy"] == "transfer"
    (rejected,) = lost.rejected_candidates
    assert rejected["limit"] is False
    with DiscoveryLibrary(tmp_path / "knowledge.sqlite", context="profile") as library:
        _, source, failing = lost.discoveries
        replica = library.get(failing)
        assert replica.parent == library.get(source).record.ref
        assert replica.procedure["limit"] is False and replica.gain == -1
        assert not replica.promising


@pytest.mark.parametrize("interruption", ["none", "after-search", "after-report"])
@pytest.mark.parametrize("harm", [False, True])
def test_frequency_veto_and_recovery_use_paid_typed_measurements(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interruption: str, harm: bool
) -> None:
    seen: list[tuple[type, int]] = []

    def score(config: FrozenMap, case: int) -> int:
        limit = config["limit"]
        seen.append((type(limit), case))
        if limit is False:
            return 2 if harm and case == 1 else 6
        return 3

    def run() -> Result:
        return RSI.open(tmp_path).improve(
            target=Target("queue", {"limit": 0}, {"limit": [0, False]}),
            objective="maximize speed",
            evaluator=score,
            development_cases=[1, 2],
            qualification_cases=[3, 4],
            frequencies={"development": [5, 1], "qualification": [2, 1]},
            search="grid",
            transfer=False,
        )

    if interruption != "none":
        # Reproduce a previous writer which omitted the traffic comparison
        # when Python considered a distinct choice equal to the baseline.
        original = Development.score
        save = Journal.save
        paused = False

        def legacy_score(
            self: Development, config: FrozenMap, rows: Sequence[FrozenMap]
        ) -> tuple[float, ...]:
            result = original(self, config, rows)
            if config == self.survey.journal.baseline:
                self.mix.pop(digest(config), None)
            return result

        def before_report(*args: object) -> None:
            raise InterruptedError

        def after_report(self: Journal) -> None:
            nonlocal paused
            save(self)
            if not paused and "trials" in self.state:
                paused = True
                assert "request_mix" not in self.state["trials"][0]
                raise InterruptedError

        with monkeypatch.context() as patch:
            patch.setattr(Development, "score", legacy_score)
            if interruption == "after-search":
                patch.setattr(Development, "record", before_report)
            else:
                patch.setattr(Journal, "save", after_report)
            with pytest.raises(InterruptedError):
                run()
        assert len(seen) == 4

    result = run()
    (trial,) = result.experiments
    assert trial["config"]["limit"] is False
    assert trial["request_mix"]["accepted"] is not harm
    if harm:
        assert trial["request_mix"]["metrics"]["speed"]["ratio"] == (-1, 3)
        assert trial["reward"] == 0
        if interruption != "none":
            assert trial["prior_search_reward"] > 0
            assert any("selector update" in note for note in result.remaining_uncertainties)
        assert result.disposition == "no-eligible-proposal"
        assert len(seen) == 4
    else:
        assert result.disposition == "qualified"
        assert len(seen) == 8
    assert len(set(seen)) == len(seen)
    seen.clear()
    assert run() == result and not seen
