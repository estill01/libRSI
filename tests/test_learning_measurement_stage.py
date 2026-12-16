"""A second call on the same case needs a second, stage-specific receipt."""

import json
from dataclasses import replace

import pytest

from librsi import LocalLearningStore
from librsi.facade.learning_host import LearningHost
from librsi.facade.learning_inputs import prepare
from librsi.observatory.native import Native

from .test_adaptive_loop import SHADOW, TRAIN, loop
from .test_observe_adaptive import _keys, _public


def _pending(store, engine):
    for item in TRAIN:
        engine.run_task(item)
    return prepare(
        store,
        policy=engine.policy,
        adapter_id=engine.adapter.adapter_id,
        proposer_id=engine.proposer_id,
        reviewer_id=engine.reviewer_id,
        pass_id="trial",
        shadow=SHADOW,
        verification=SHADOW,
        repeat_verification=True,
        activate=True,
        follow_up_to=None,
    )


def test_same_case_cannot_authorize_a_cached_measurement_from_another_stage(tmp_path):
    with LocalLearningStore(
        tmp_path, profile_id="host", initial_configuration={"offsets": [1]}
    ) as store:
        engine = loop(store)
        inputs = _pending(store, engine)
        host = LearningHost(store, inputs, engine.policy, engine.adapter)
        target = host.baseline
        before = len(engine.adapter.calls)
        shadow = host.measure(target, SHADOW[0], "forward-shadow")
        assert host.measure(target, SHADOW[0], "forward-shadow") == shadow
        verification = host.measure(target, SHADOW[0], "verification")
        assert shadow.source_refs == verification.source_refs
        assert shadow.value["value"] == verification.value["value"]
        assert shadow.root != verification.root
        assert len(engine.adapter.calls) == before + 2
        row = host.measure(target, TRAIN[0], "historical")
        store.remember("trial", f"measure:training:{target.root}:{TRAIN[0].record.root}", row)
        with pytest.raises(ValueError, match="cached measurement"):
            host.measure(target, TRAIN[0], "training")
        with pytest.raises(ValueError, match="historical measurement"):
            engine.history()
        with pytest.raises(ValueError, match="unknown learning measurement stage"):
            host.measure(target, TRAIN[0], "other")
        assert len(engine.adapter.calls) == before + 3


@pytest.mark.slow
def test_repeated_panel_assignment_and_migration(tmp_path, monkeypatch):
    # Freeze both formats before measurement and reopen both pending passes.
    original = LocalLearningStore.begin_pass

    def old_start(self, inputs):
        values = dict(inputs.value)
        del values["measurement_binding"]
        original(self, replace(inputs, value=values))

    for legacy in (True, False):
        path = tmp_path / ("legacy" if legacy else "fresh")
        with LocalLearningStore(
            path, profile_id="host", initial_configuration={"offsets": [1]}
        ) as store:
            with monkeypatch.context() as patch:
                if legacy:
                    patch.setattr(LocalLearningStore, "begin_pass", old_start)
                _pending(store, loop(store))
            frozen = store.pass_input("trial")
        with LocalLearningStore(path, profile_id="host") as store:
            engine = loop(store)
            result = engine.learn("trial", shadow_cases=SHADOW, activate=True)
            assert result.adopted and len(engine.adapter.calls) == 18
            assert engine.learn("trial", shadow_cases=SHADOW, activate=True) == result
            assert len(engine.adapter.calls) == 18 and store.pass_input("trial") == frozen
            (attempt,) = engine.history()
            expected = "legacy" if legacy else "stage-v1"
            assert attempt.report()["measurement_binding"] == expected
            key = f"measure:verification:{frozen.target_snapshot.root}:{SHADOW[0].record.root}"
            source = key.replace("verification", "forward-shadow")
            verification = store.cached("trial", key)
            shadow = store.cached("trial", source)
            assert (verification.root == shadow.root) == legacy
            assert verification.value.get("stage") == (None if legacy else "verification")
        viewer = Native(path)
        (public,) = _keys(viewer)
        record = viewer.read(public)
        assert record["events"][0]["evidence"]["measurement_binding"] == expected
        assert ("Legacy measurements" in _public(record)) == legacy
        assert record["usage"] == {"adapter_calls": 18}
        if legacy:
            continue
        profile = path / "profile.json"
        payload = json.loads(profile.read_bytes())
        bindings = payload["passes"]["trial"]["records"]
        bindings[key] = bindings[source]
        profile.write_text(json.dumps(payload))
        with pytest.raises(ValueError, match="unavailable"):
            viewer.read(public)
        with LocalLearningStore(path, profile_id="host") as store:
            engine = loop(store)
            host = LearningHost(store, frozen, engine.policy, engine.adapter)
            with pytest.raises(ValueError, match="cached measurement"):
                host.measure(host.baseline, SHADOW[0], "verification")
            assert not engine.adapter.calls
