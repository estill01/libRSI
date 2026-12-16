"""Durable measurements preceding a failed or interrupted AdaptiveLoop assessment."""

import json
from dataclasses import replace

import pytest

from librsi import LocalConcurrentLearningStore, LocalLearningStore
from librsi.observatory.native import Native

from .test_adaptive_loop import SHADOW, TRAIN, Ideas, loop
from .test_concurrent_adaptive_loop import loop as concurrent_loop
from .test_observe_adaptive import _PRIVATE, _decision, _keys, _public
from .test_observe_native import _files


class _Timeout(Ideas):
    def __init__(self, phase, ordinal):
        super().__init__()
        self.phase = phase
        self.ordinal = ordinal
        self.attempted = []

    def evaluate_stage(self, configuration, case, *, stage):
        self.attempted.append(stage)
        if stage == self.phase and self.attempted.count(stage) == self.ordinal:
            raise TimeoutError(_PRIVATE)
        return self.evaluate(configuration, case)


def _gate(view, phase):
    (event,) = (e for e in view["events"] if e["evidence"].get("phase") == phase)
    assert event["evidence"]["stage"] == "incomplete-comparison"
    assert event["sample"] is None
    return event


@pytest.mark.slow
@pytest.mark.parametrize(
    "factory,make,stop,matched",
    [(LocalLearningStore, loop, 2, 0), (LocalConcurrentLearningStore, concurrent_loop, 4, 1)],
)
def test_interrupted_verification_recovers_the_same_saved_calls(
    tmp_path, factory, make, stop, matched
):
    adapter = _Timeout("verification", stop)
    with factory(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}, compress=True
    ) as owner:
        engine = make(owner, adapter=adapter)
        for item in TRAIN:
            engine.run_task(item)
        original = owner.remember

        def interrupt(key, name, record):
            original(key, name, record)
            if name.startswith("measure:verification:") and record.kind.endswith("-failure"):
                raise KeyboardInterrupt

        owner.remember = interrupt
        with pytest.raises(KeyboardInterrupt):
            engine.learn(_PRIVATE, shadow_cases=SHADOW, activate=True)

    native = Native(tmp_path)
    (key,) = _keys(native)
    before = _files(tmp_path)
    pending = native.read(key)
    observed = _decision(pending)
    assert observed["pending"] and observed["verification"] is None
    # The baseline runs on both cases first. Only a successful candidate call
    # on that same case can complete a pair.
    assert observed["planned_repeated_cases"] == 2 and observed["repeated_cases"] == matched
    assert pending["usage"] == {"adapter_calls": 14 + stop}
    assert pending["usage"]["adapter_calls"] == len(adapter.attempted)
    calls = _gate(pending, "verification")["evidence"]
    assert calls == dict(
        stage="incomplete-comparison",
        phase="verification",
        successful=stop - 1,
        failed=1,
        expected=4,
    )
    assert _files(tmp_path) == before
    _public(pending)

    with factory(tmp_path, profile_id=_PRIVATE) as owner:
        engine = make(owner, adapter=adapter)
        result = engine.learn(_PRIVATE, shadow_cases=SHADOW, activate=True)
        attempt = engine.history()[0]
        assert (
            result.disposition == "rolled-back"
            and attempt.report()["verification"] == "unavailable"
        )
        assert attempt.report()["repeated_cases"] == attempt.report()["planned_repeated_cases"] == 2
        assert owner.active == attempt.inputs.target_snapshot
    before = _files(tmp_path)
    completed = native.read(key)
    _public(completed)
    assert pending["revision"] != completed["revision"]
    assert completed["usage"] == pending["usage"] and len(adapter.attempted) == 14 + stop
    evidence = _decision(completed)
    assert evidence["verification"] == "unavailable" and evidence["rolled_back"]
    assert evidence["planned_repeated_cases"] == 2 and evidence["repeated_cases"] == matched
    assert evidence["adapter_failures"] == 1 and evidence["training_failures"] == 0
    event = _gate(completed, "verification")
    assert event["evidence"] == calls and event["usage"] == completed["usage"]
    earlier = native.read(key, through=event["seq"] - 1)
    assert earlier["usage"] == {"adapter_calls": 14}
    assert "incomplete-comparison" not in _public(earlier)
    assert "adapter_failures" not in _public(earlier) and "unavailable" not in _public(earlier)
    assert _files(tmp_path) == before


@pytest.mark.slow
@pytest.mark.parametrize(
    "phase,previous", [("historical", 6), ("forward-shadow", 10), ("verification", 14)]
)
def test_first_failed_gate_call_is_counted_without_a_criterion(tmp_path, phase, previous):
    adapter = _Timeout(phase, 1)
    with LocalLearningStore(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as store:
        engine = loop(store, adapter=adapter)
        for item in TRAIN:
            engine.run_task(item)
        engine.learn(_PRIVATE, shadow_cases=SHADOW, activate=True)
    native = Native(tmp_path)
    view = native.read(_keys(native)[0])
    _public(view)
    event = _gate(view, phase)
    assert event["evidence"]["failed"] == 1 and event["evidence"]["successful"] == 0
    assert len(adapter.attempted) == previous + 1 == event["usage"]["adapter_calls"]
    assert view["usage"] == event["usage"]
    assert not any(e["evidence"].get("stage") == phase for e in view["events"])
    assert _decision(view)["repeated_cases"] == 0
    assert _decision(view)["adapter_failures"] == 1
    if phase != "verification":
        assert _decision(view)["reason"] == "governance-failed" and not view["approved"]
        assert not _decision(view)["rolled_back"]


@pytest.mark.slow
def test_partial_measurements_need_their_exact_pass_case_stage_adapter_and_failure(tmp_path):
    adapter = _Timeout("verification", 2)
    profile = tmp_path / "profile.json"
    with LocalLearningStore(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as store:
        engine = loop(store, adapter=adapter)
        for item in TRAIN:
            engine.run_task(item)
        engine.learn(_PRIVATE, shadow_cases=SHADOW, activate=True)
        # Each replacement below is an individually valid immutable artifact.
        (attempt,) = engine.history()
        prefix = f"measure:verification:{attempt.inputs.target_snapshot.root}:"
        first, second = (prefix + item.record.root for item in SHADOW)
        row = store.cached(_PRIVATE, second)
        wrong = [
            store._save(replace(row, value={**row.value, "adapter_id": "other"})),
            store._save(replace(row, value={**row.value, "message": "other"})),
            store._save(replace(row, source_refs=(SHADOW[0].record.ref, *row.source_refs[1:]))),
        ]
    native = Native(tmp_path)
    (key,) = _keys(native)
    assert _decision(native.read(key))["adapter_failures"] == 1
    pristine = json.loads(profile.read_bytes())
    records = pristine["passes"][_PRIVATE]["records"]
    for changed in [
        *({**records, second: bad} for bad in wrong),
        {**records, second: records[first]},
        {k: v for k, v in records.items() if k not in {first, second}},
        {k: v for k, v in records.items() if k != first},
        {**records, second.replace("verification", "historical"): records[second]},
    ]:
        pristine["passes"][_PRIVATE]["records"] = changed
        profile.write_text(json.dumps(pristine))
        with pytest.raises(ValueError, match="unavailable") as error:
            native.read(key)
        assert _PRIVATE not in str(error.value)
