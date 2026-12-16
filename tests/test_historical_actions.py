"""Apply actions captured from both source revisions of the architecture program."""

import gzip
import json
from dataclasses import replace
from pathlib import Path

import pytest

from librsi import Observation, application_command_from_action, record_from_dict, serialize_record
from librsi.identity import canonical_json, thaw


def test_legacy_risk_fields_preserve_exact_actions_and_semantic_roots():
    fixture = Path(__file__).parent / "fixtures" / "application_actions.json.gz"
    actions = json.loads(gzip.decompress(fixture.read_bytes()))
    policies = []
    for revision, raw in actions.items():
        action = record_from_dict(raw)
        assert serialize_record(action) == canonical_json(raw)
        command = application_command_from_action(action)
        assert command.to_dict() == thaw(action.payload["command"])
        assert serialize_record(command) == canonical_json(command.to_dict())
        risk = command.risk_policy
        assert risk.paired is None
        assert ("paired" in risk.to_dict()["data"]) == (revision == "cf8dbc3")
        policies.append(risk)
        # Changing a nested envelope changes the outer action even though
        # the omitted and explicit defaults have the same policy identity.
        data = raw["data"]["payload"]["items"]["command"]["items"]["data"]["items"]
        risk_fields = data["risk_policy"]["items"]["data"]["items"]
        if "paired" in risk_fields:
            del risk_fields["paired"]
        else:
            risk_fields["paired"] = None
        with pytest.raises(ValueError, match="root"):
            record_from_dict(raw)

    assert policies[0] == policies[1]
    assert policies[0].root == policies[1].root
    assert policies[0].to_dict() != policies[1].to_dict()


def test_only_known_learning_pass_versions_select_a_verification_contract():
    from librsi.facade.learning_results import verification_version

    legacy = Observation(kind="learning.pass", value={})
    assert verification_version(legacy) == 1
    for version, contract in ((2, 1), (3, 2)):
        assert (
            verification_version(replace(legacy, value={"learning_version": version})) == contract
        )
    for unknown in (True, 2.0, 4):
        with pytest.raises(ValueError, match="pass version"):
            verification_version(replace(legacy, value={"learning_version": unknown}))


def _restore(store, name):
    fixture = Path(__file__).parent / "fixtures" / "learning_v2.json.gz"
    trace = json.loads(gzip.decompress(fixture.read_bytes()))[name]
    inputs = record_from_dict(trace["inputs"])
    for feedback in inputs.value["feedback"]:
        store.record_feedback(record_from_dict(thaw(feedback)))
    store.begin_pass(inputs)
    for key, data in trace["cache"].items():
        store.remember("pass", key, record_from_dict(data))
    return trace["cache"]


@pytest.mark.slow
def test_legacy_timeout_reconciliation_survives_interruptions_and_conflicts(tmp_path, monkeypatch):
    from librsi import LocalLearningStore, verification_from_result
    from librsi.facade.learning_results import learning_result
    from librsi.facade.learning_workflows import recorded_action
    from librsi.observatory.native import Native
    from tests.test_adaptive_loop import SHADOW, loop
    from tests.test_learning_followup import FRESH

    def resume(engine):
        return engine.learn("pass", shadow_cases=SHADOW, verification_cases=FRESH, activate=True)

    def unexpected(action):
        pytest.fail("a cached verifier failure must not be executed twice")

    with LocalLearningStore(
        tmp_path, profile_id="timeout", initial_configuration={"offsets": [1]}
    ) as store:
        cache = _restore(store, "timeout")
        key = next(k for k in cache if k.startswith("action:"))
        failed = store.cached("pass", key)
        recovery = key + ":verification-v2"
        baseline = store.active
        assert failed.disposition == "failed"
        with pytest.raises(ValueError, match="pending pass"):
            recorded_action(store, "pass", failed.action, unexpected)
        remember = store.remember

        def before_write(pass_id, name, record):
            if name == recovery:
                raise KeyboardInterrupt
            remember(pass_id, name, record)

        monkeypatch.setattr(store, "remember", before_write)
        with pytest.raises(KeyboardInterrupt):
            resume(loop(store))
        assert store.active != baseline and store.pending_pass == "pass"
        assert store.cached("pass", recovery) is None

    with LocalLearningStore(tmp_path, profile_id="timeout") as store:
        cached = store.cached
        with monkeypatch.context() as fault:
            fault.setattr(store, "cached", lambda p, k: failed if k == recovery else cached(p, k))
            with pytest.raises(ValueError, match="conflicts"):
                recorded_action(store, "pass", failed.action, unexpected)
        real_write = store.remember

        def after_write(pass_id, name, record):
            real_write(pass_id, name, record)
            raise KeyboardInterrupt

        monkeypatch.setattr(store, "remember", after_write)
        with pytest.raises(KeyboardInterrupt):
            recorded_action(store, "pass", failed.action, unexpected)
        assert store.active != baseline and store.pending_pass == "pass"

    with LocalLearningStore(tmp_path, profile_id="timeout") as store:
        restored = verification_from_result(store.cached("pass", recovery))
        assert restored.disposition == "unavailable"
        assert restored.operational_failure == failed.failure
        assert restored.binding_version == 2
        engine = loop(store)
        result = resume(engine)
        assert result.disposition == "rolled-back"
        assert result.native.request.improvement.request.budget.allocation_version == 1
        assert result.native.request.verification_version == 1
        assert result.native.application.request.verification_version == 1
        assert result.native.application.verification == restored
        saved = store.runtime.resume("pass:activation:application")
        [verified] = [r for r in saved.results if r.action.kind == failed.action.kind]
        assert verified.action == failed.action and verified == store.cached("pass", recovery)
        assert not engine.adapter.calls
        inputs = store.pass_input("pass")
        changed = replace(inputs, value={**inputs.value, "learning_version": 3})
        with pytest.raises(ValueError, match="another learning pass"):
            learning_result(store, changed, result.native)
        assert store.active == baseline and store.pending_pass is None
        assert serialize_record(store.cached("pass", key)) == canonical_json(cache[key])
        assert resume(engine) == result and not engine.adapter.calls

    watcher = Native(tmp_path)
    [journal] = [item["id"] for item in watcher.view()["journals"] if item["kind"] == "learning"]
    view = watcher.read(journal)
    assert view["usage"] == {"adapter_calls": 15}
    [check] = [e for e in view["events"] if e["evidence"].get("phase") == "verification"]
    assert check["evidence"]["failed"] == 1 and check["evidence"]["reconciled"] is True
    assert "original action" in check["detail"]
    decision = view["events"][-1]["evidence"]["decision"]
    assert decision["rolled_back"] and decision["verification"] == "unavailable"
    assert "old adapter timeout" not in json.dumps(view)
    assert "automatic capability raised an exception" not in json.dumps(view)
    profile = tmp_path / "profile.json"
    for missing in (key, recovery):
        contents = profile.read_bytes()
        damaged = json.loads(contents)
        del damaged["passes"]["pass"]["records"][missing]
        profile.write_text(json.dumps(damaged))
        with pytest.raises(ValueError, match="unavailable"):
            watcher.read(journal)
        profile.write_bytes(contents)


@pytest.mark.slow
def test_legacy_screening_only_reuses_the_exact_strict_risk(tmp_path, monkeypatch):
    from librsi import LocalLearningStore
    from tests.test_learning_objectives import POLICY, SHADOW, VERIFY, engine

    with LocalLearningStore(
        tmp_path, profile_id="vector", initial_configuration={"offsets": [1]}
    ) as store:
        _restore(store, "screening")
        adaptive = engine(store, replace(POLICY, objective_priorities=("quality", "cost")))

        def resume():
            return adaptive.learn(
                "pass", shadow_cases=SHADOW, verification_cases=VERIFY, activate=True
            )

        cached = store.cached
        saved = cached("pass", "screening")
        assert saved.risk_policy.to_dict()["data"]["paired"] is None
        changed = replace(
            saved, risk_policy=replace(saved.risk_policy, metadata={"untrusted": "value"})
        )
        with monkeypatch.context() as fault:
            fault.setattr(
                store, "cached", lambda p, k: changed if k == "screening" else cached(p, k)
            )
            with pytest.raises(ValueError, match="required risk policy"):
                resume()
        assert not adaptive.reviewer.calls
        assert resume().disposition == "verified"
        assert store.pending_pass is None
