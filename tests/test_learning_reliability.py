"""Regressions for timing, holdout leakage, and interrupted verification."""

from dataclasses import replace

import pytest

from librsi import LocalConcurrentLearningStore, LocalLearningStore, record_from_dict
from librsi.application import ROLLBACK_APPLICATION_ACTION_KIND, VERIFY_APPLICATION_ACTION_KIND
from librsi.facade.learning_host import LearningHost
from librsi.facade.learning_inputs import prepare
from librsi.investigation import InvestigationPolicy, InvestigationRequest
from librsi.records import Evidence, Hypothesis, Question

from .test_adaptive_loop import SHADOW, TRAIN, Ideas, case, loop
from .test_concurrent_adaptive_loop import loop as concurrent_loop


def test_preflight_counts_before_truncation_and_group_protection(tmp_path):
    with LocalLearningStore(
        tmp_path, profile_id="distinct", initial_configuration={"offsets": [1]}
    ) as store:
        engine = loop(store, max_feedback=2)
        for row in (*TRAIN, case("three", 12, 20), case("four", 12, 20)):
            engine.run_task(row)
        plan = engine.preflight(activate=True)
        assert (plan.unused, plan.duplicates, plan.eligible, plan.selected) == (4, 1, 3, 2)
        assert plan.due and plan.adapter_calls == 18 and plan.cost_usd is None
        assert store.pass_ids == ()
        with pytest.raises(ValueError, match="held-out"):
            engine.learn(
                "overlap", shadow_cases=SHADOW, verification_cases=(SHADOW[1], case("new", 41, 42))
            )
        grouped = loop(store, group_key="base")
        with pytest.raises(ValueError, match="held-out"):
            grouped.learn(
                "related",
                shadow_cases=SHADOW,
                verification_cases=(case("c", 20, 99), case("d", 100, 108)),
            )
        assert not engine.proposer.calls and not grouped.proposer.calls
        frozen = prepare(
            store,
            policy=engine.policy,
            adapter_id=engine.adapter.adapter_id,
            proposer_id=engine.proposer_id,
            reviewer_id=engine.reviewer_id,
            pass_id="chosen",
            shadow=SHADOW,
            verification=SHADOW,
            repeat_verification=True,
            activate=False,
            follow_up_to=None,
        )
        assert [
            record_from_dict(row.to_dict()).value["task_id"] for row in frozen.value["feedback"]
        ] == [
            "task-b",
            "four",
        ]


def test_telemetry_changes_only_metadata_and_legacy_is_preserved(tmp_path, monkeypatch):
    rows = []
    for name, version, ms in (("a", 3, 1), ("b", 3, 5), ("legacy", 2, 1)):
        with LocalLearningStore(
            tmp_path / name, profile_id="clock", initial_configuration={"offsets": [1]}
        ) as store:
            engine = loop(store)
            for row in TRAIN:
                engine.run_task(row)
            frozen = prepare(
                store,
                policy=engine.policy,
                adapter_id=engine.adapter.adapter_id,
                proposer_id=engine.proposer_id,
                reviewer_id=engine.reviewer_id,
                pass_id="clock",
                shadow=SHADOW,
                verification=SHADOW,
                repeat_verification=True,
                activate=False,
                follow_up_to=None,
            )
            inputs = replace(frozen, value={**frozen.value, "learning_version": version})
            host = LearningHost(store, inputs, engine.policy, engine.adapter)
            monkeypatch.setattr(
                "librsi.facade.learning_host.elapsed", lambda start, *, scope, ms=ms: {"ms": ms}
            )
            rows.append(host.measure(store.active, TRAIN[0], "training"))
    assert rows[0].root == rows[1].root and rows[0].metadata != rows[1].metadata
    assert "operation" not in rows[0].value and rows[2].value["operation"]["ms"] == 1


def test_unordered_investigation_is_stable_across_hash_order():
    request = InvestigationRequest.for_question(
        question=Question(prompt="Why?"), investigation_id="batch"
    )
    legacy = replace(request, aggregation="ordered-v1")
    assert "aggregation" not in legacy.to_dict()["data"]
    assert record_from_dict(legacy.to_dict()) == legacy
    subject = Hypothesis(statement="Observe outcomes")

    def calculate(n, count):
        evidence = [
            Evidence(
                evidence_type="support" if i < count else "counterexample",
                weight=1,
                subject_refs=(subject.ref,),
                source_refs=(request.question.ref,),
                data={"label": f"{n}-{i}"},
            )
            for i in range(6)
        ]
        return InvestigationPolicy().belief(request, subject, tuple(reversed(evidence)))

    for n in range(16):
        result = calculate(n, 4)
        assert result.confidence == pytest.approx(0.9) and result.status == "supported"
    assert calculate(2, 2).status == "rejected"


@pytest.mark.slow
@pytest.mark.parametrize(
    "factory,make", [(LocalLearningStore, loop), (LocalConcurrentLearningStore, concurrent_loop)]
)
def test_verifier_timeout_is_durable_and_restores_authority(tmp_path, factory, make):
    class Timeout(Ideas):
        failures = 0

        def evaluate(self, configuration, case):
            if case.case_id.startswith("verification"):
                self.failures += 1
                raise TimeoutError("measurement timed out")
            return super().evaluate(configuration, case)

    adapter = Timeout()
    verify = (case("verification-1", 40, 44), case("verification-2", 50, 53))
    with factory(tmp_path, profile_id="rollback", initial_configuration={"offsets": [1]}) as store:
        engine = make(store, adapter=adapter)
        for row in TRAIN:
            engine.run_task(row)
        initial = store.active
        remember = store.remember

        def interrupt(pass_id, key, record):
            remember(pass_id, key, record)
            if (
                getattr(getattr(record, "action", None), "kind", None)
                == VERIFY_APPLICATION_ACTION_KIND
            ):
                raise KeyboardInterrupt()

        store.remember = interrupt
        with pytest.raises(KeyboardInterrupt):
            engine.learn("timeout", shadow_cases=SHADOW, verification_cases=verify, activate=True)
        assert store.pending_pass == "timeout" and store.active != initial
    with factory(tmp_path, profile_id="rollback") as store:
        engine = make(store, adapter=adapter)
        result = engine.learn(
            "timeout", shadow_cases=SHADOW, verification_cases=verify, activate=True
        )
        assert result.disposition == "rolled-back" and store.pending_pass is None
        assert store.active == initial and adapter.failures == 1
        attempt = engine.history()[0]
        report = attempt.report()
        assert report["verification"] == "unavailable" and report["rolled_back"]
        assert report["reason"] == "measurement timed out"
        assert (
            sum(r.action.kind == ROLLBACK_APPLICATION_ACTION_KIND for r in attempt.operations) == 1
        )
        assert engine.run_task(case("next", 70, 71)).value["value"] == 0
