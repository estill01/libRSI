"""Regression coverage for sparse gains and order-independent facade evidence."""

from collections import Counter
from dataclasses import replace

import pytest

from librsi import LearningCase, LocalLearningStore, TaskMeasurement
from librsi.facade import learning_inputs
from librsi.investigation import (
    INVESTIGATION_EXPERIMENT_ACTION_KIND,
    InvestigationPolicy,
    InvestigationResult,
    investigation_batch_from_action_result,
)

from .test_adaptive_loop import Ideas, loop


class Sparse(Ideas):
    def evaluate(self, configuration, case):
        self.calls.append(case.case_id)
        revised = configuration["offsets"] != (1,)
        value = case.payload["effect"] if revised else 0
        return TaskMeasurement({}, -value)


def cases(stage, effects):
    return tuple(
        LearningCase(
            f"{stage}-{i}",
            {"base": i, "target": i + 3 + i % 2, "effect": value, "stage": stage},
        )
        for i, value in enumerate(effects)
    )


def batches(engine):
    return tuple(
        investigation_batch_from_action_result(operation)
        for operation in engine.history(limit=1)[0].operations
        if operation.action.kind == INVESTIGATION_EXPERIMENT_ACTION_KIND
    )


@pytest.mark.parametrize("version", [2, 3])
@pytest.mark.slow
def test_sparse_gain_and_frozen_v2_resume(tmp_path, monkeypatch, version):
    original_begin = LocalLearningStore.begin_pass

    def begin(store, inputs):
        if version == 2:
            # V2 predates the verification-mode declaration. Freeze its
            # original wire shape before persisting the pending pass.
            value = inputs.value.to_dict()
            value["learning_version"] = 2
            del value["configuration"]["verification_mode"]
            inputs = replace(inputs, value=value)
        return original_begin(store, inputs)

    effects = (100, 1, 0, 0, 0, 0, 0, 0)
    shadow, verification = cases("shadow", effects), cases("verify", effects)
    monkeypatch.setattr(LocalLearningStore, "begin_pass", begin)
    with LocalLearningStore(
        tmp_path, profile_id="sparse", initial_configuration={"offsets": [1]}
    ) as store:
        engine = loop(store, adapter=Sparse(), max_cases=8, max_feedback=8, minimum_effect=0.01)
        for case in cases("train", effects):
            engine.run_task(case)
        # Freeze a pending pass before constructing any experiment evidence.
        learning_inputs.prepare(
            store,
            policy=engine.policy,
            adapter_id=engine.adapter.adapter_id,
            proposer_id=engine.proposer_id,
            reviewer_id=engine.reviewer_id,
            pass_id="sparse",
            shadow=shadow,
            verification=verification,
            activate=True,
            follow_up_to=None,
        )
        frozen = store.pass_input("sparse")
        assert frozen is not None and frozen.value["learning_version"] == version
        baseline = store.active.root

    with LocalLearningStore(tmp_path, profile_id="sparse") as store:
        engine = loop(store, adapter=Sparse(), max_cases=8, max_feedback=8, minimum_effect=0.01)
        result = engine.learn(
            "sparse", shadow_cases=shadow, verification_cases=verification, activate=True
        )
        assert result is not None and result.adopted is (version == 3)
        recorded = batches(engine)
        assert len(recorded) == 2
        for batch in recorded:
            request = batch.request.investigation
            assert request.aggregation == ("batch-v2" if version == 3 else "ordered-v1")
            ties = [e for e in batch.evidence if e.data["baseline"] == e.data["candidate"]]
            assert len(ties) == 6
            expected = ("null", 0) if version == 3 else ("counterexample", 1)
            assert all((e.evidence_type, e.weight) == expected for e in ties)
            gains = [e for e in batch.evidence if e.data["baseline"] > e.data["candidate"]]
            assert len(gains) == 2 and all(
                (e.evidence_type, e.weight) == ("support", 1) for e in gains
            )
        root = store.active.root
        assert (root == baseline) is (version == 2)

    with LocalLearningStore(tmp_path, profile_id="sparse") as store:
        adapter = Sparse()
        engine = loop(store, adapter=adapter, max_cases=8, max_feedback=8, minimum_effect=0.01)
        assert (
            engine.learn(
                "sparse", shadow_cases=shadow, verification_cases=verification, activate=True
            )
            == result
        )
        restored = store.pass_input("sparse")
        assert restored is not None and restored.root == frozen.root
        assert [b.root for b in batches(engine)] == [b.root for b in recorded]
        assert not adapter.calls and not engine.proposer.calls
        assert store.active.root == root


def test_mixed_effects_do_not_clip_or_depend_on_evidence_order(tmp_path):
    effects = (1, 1, 1, -0.1, -0.1, 0)
    with LocalLearningStore(
        tmp_path, profile_id="mixed", initial_configuration={"offsets": [1]}
    ) as store:
        engine = loop(store, adapter=Sparse())
        for case in cases("train", effects):
            engine.run_task(case)
        result = engine.learn("mixed", shadow_cases=cases("shadow", effects))
        assert result is not None and result.disposition == "no-supported-revision"
        assert isinstance(result.native, InvestigationResult)
        request = result.native.investigation
        assert request.aggregation == "batch-v2"
        assert len(result.native.branches) == 2
        for branch in result.native.branches:
            assert Counter((e.evidence_type, e.weight) for e in branch.evidence) == {
                ("support", 1): 3,
                ("counterexample", 1): 2,
                ("null", 0): 1,
            }
            # Three wins followed by two losses would clip to .6 with
            # sequential updates. The batch has a single net win of .2.
            assert branch.belief.confidence == pytest.approx(0.7)
            policy = InvestigationPolicy()
            for reverse in (False, True):
                ordered = sorted(branch.evidence, key=lambda e: e.evidence_type, reverse=reverse)
                assert policy.belief(request, branch.hypothesis, ordered) == branch.belief
