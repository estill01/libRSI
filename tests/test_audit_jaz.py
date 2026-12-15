"""Keep generated procedures behind their independent review at native adoption."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import pytest

from librsi import LocalLearningStore
from librsi.facade.learning_host import LearningHost
from librsi.identity import FrozenMap, canonical_json
from librsi.reasoning import ReasoningResult
from librsi.reasoning.inference import Model, Reply
from librsi.reasoning.jaz import Discovery, Explorer
from librsi.representations import Procedure, ProcedureAdapter
from librsi.resources import Budget, Ledger

from .test_adaptive_loop import Reviewer, case, loop


def _owned(expression="base"):
    return Procedure(
        "shift",
        "algorithm",
        "expression",
        {"base": "number"},
        {"value": "number"},
        config={"expressions": {"value": expression}},
    )


def _discover(ledger, *, session_id="formula", expression="base + 3"):
    commands = iter(
        [
            {
                "op": "define",
                "name": "shift",
                "kind": "algorithm",
                "inputs": ["base"],
                "expressions": {"value": expression},
            },
            {"op": "finish", "name": "shift", "proposal": {"offset": 3}},
        ]
    )
    model = Model("generator", lambda _: Reply(canonical_json(next(commands))))
    return Explorer(model).explore(session_id, "derive a shift", ledger=ledger)


def _review(discovery, ledger):
    return discovery.validate(
        reviewer_id="reserved-v1",
        evaluate=lambda p, b: p.run({"base": -3}, ledger=b)["value"] == 0,
        ledger=ledger,
    )


def _score(outputs, task):
    return abs(task.payload["target"] - outputs["value"])


def _adapter(ledger, discovery, receipt):
    return ProcedureAdapter(
        "numeric-v1",
        (_owned(), _owned("base - 1")),
        _score,
        ledger,
        discoveries=((discovery, receipt),),
    )


def test_generated_versions_cannot_bypass_review_by_registration_or_composition():
    ledger = Ledger(Budget())
    discovery = _discover(ledger)
    program = discovery.candidate
    assert program is not None
    for attempted in (
        program,
        Procedure.from_dict(program.to_dict()),
        Procedure.from_dict(program.snapshot.state),
        Procedure.from_dict(discovery.turns[0]["observation"]["procedure"]),
        replace(program, config={"expressions": {"value": "base + 300"}}),
        _owned().substitute(program),
        Procedure(
            "combined", "workflow", "pipeline", program.inputs, program.outputs, stages=(program,)
        ),
    ):
        with pytest.raises(ValueError, match="review"):
            ProcedureAdapter("raw", (attempted,), _score, ledger)
    owned = _owned()
    assert "jaz_origin" not in owned.to_dict()
    host = ProcedureAdapter("host", (Procedure.from_dict(owned.to_dict()),), _score, ledger)
    assert host.adapter_id == "host"
    host.validate_configuration(owned.to_dict())


def test_review_is_live_bound_to_the_final_proposal_and_revoked_by_rejection():
    ledger = Ledger(Budget())
    discovery = _discover(ledger)
    approved = _review(discovery, ledger)
    final = discovery.candidate
    assert final is not None
    adapter = _adapter(ledger, discovery, approved)
    adapter.validate_configuration(final.to_dict())
    assert approved.target_snapshot == final.snapshot
    wrong = _discover(ledger, session_id="other")
    changed = replace(final, config={"expressions": {"value": "base + 99"}})
    stripped = final.to_dict()
    stripped.pop("jaz_origin")
    for configuration in (changed.to_dict(), stripped, wrong.candidate.to_dict()):
        with pytest.raises(ValueError, match="unregistered"):
            adapter.validate_configuration(configuration)
    for source, receipt in (
        (wrong, approved),
        (discovery, replace(approved)),
        (discovery, replace(approved, target_snapshot=changed.snapshot)),
    ):
        with pytest.raises(ValueError, match="review"):
            _adapter(ledger, source, receipt)
    last = discovery.turns[-1]
    edited = FrozenMap({**last, "observation": {**last["observation"], "proposal": {"offset": 99}}})
    modified = replace(discovery, turns=(*discovery.turns[:-1], edited))
    with pytest.raises(ValueError, match="discovery"):
        _review(modified, ledger)
    with pytest.raises(ValueError, match="review|discovery"):
        _adapter(ledger, modified, approved)
    rejected = discovery.validate(
        reviewer_id="reserved-v1", evaluate=lambda p, b: False, ledger=ledger
    )
    forged = replace(rejected, value={**rejected.value, "passed": True})
    for failure in (rejected, forged, approved):
        with pytest.raises(ValueError, match="review"):
            _adapter(ledger, discovery, failure)
    with pytest.raises(ValueError, match="review"):
        adapter.validate_configuration(final.to_dict())
    assert ledger.usage["evaluations"] == 2


def test_failed_review_or_edited_evidence_withdraws_registration():
    ledger = Ledger(Budget())
    discovery = _discover(ledger)
    receipt = _review(discovery, ledger)
    adapter = _adapter(ledger, discovery, receipt)
    document = discovery.candidate.to_dict()
    object.__setattr__(receipt, "value", FrozenMap({**receipt.value, "reviewer_id": "changed"}))
    with pytest.raises(ValueError, match="review"):
        adapter.validate_configuration(document)
    refreshed = _adapter(ledger, discovery, _review(discovery, ledger))

    def edit_program(program, account):
        object.__setattr__(program, "config", _owned("base + 97").config)
        return True

    with pytest.raises(ValueError, match="modify"):
        discovery.validate(reviewer_id="reserved-v1", evaluate=edit_program, ledger=ledger)
    with pytest.raises(ValueError, match="review"):
        refreshed.validate_configuration(document)
    alternative = discovery.validate(reviewer_id="other", evaluate=lambda p, b: True, ledger=ledger)
    reviewed_elsewhere = _adapter(ledger, discovery, alternative)
    assert reviewed_elsewhere.adapter_id != refreshed.adapter_id
    with pytest.raises(ValueError, match="identity"):
        ProcedureAdapter("", (_owned(),), _score, ledger, discoveries=((discovery, alternative),))


def test_historical_jaz_outputs_remain_development_data_and_keep_their_examples():
    old = _owned("base + 3")
    records = (
        FrozenMap({"observation": {"procedure": old.to_dict(), "root": old.root}}),
        FrozenMap(
            {
                "command": '{"op":"try","inputs":{"base":4}}',
                "observation": {"outputs": {"value": 7}, "root": old.root},
            }
        ),
        FrozenMap({"observation": {"name": "shift", "proposal": {}}}),
    )
    history = Discovery("old", "generator", records, "historical")
    assert history.candidate is not None and history.candidate.jaz_origin
    predictor = history.distill("produce the numerical result")
    assert predictor.config["demos"] == ({"task": '{"base":4}', "result": '{"value":7}'},)
    for generated in (history.candidate, predictor):
        with pytest.raises(ValueError, match="review"):
            ProcedureAdapter("legacy", (generated,), _score, Ledger(Budget()))


def test_late_passing_reviewer_cannot_override_a_newer_rejection():
    ledger = Ledger(Budget())
    discovery = _discover(ledger)
    started, complete = Event(), Event()

    def slow(program, account):
        started.set()
        assert complete.wait(5)
        return True

    with ThreadPoolExecutor(max_workers=1) as pool:
        delayed = pool.submit(
            discovery.validate, reviewer_id="earlier", evaluate=slow, ledger=ledger
        )
        try:
            assert started.wait(5)
            rejection = discovery.validate(
                reviewer_id="newer", evaluate=lambda p, b: False, ledger=ledger
            )
        finally:
            complete.set()
        assert not rejection.value["passed"]
        with pytest.raises(ValueError, match="superseded"):
            delayed.result(timeout=5)
    assert ledger.usage["evaluations"] == 2
    with pytest.raises(ValueError, match="review"):
        _adapter(ledger, discovery, rejection)


def test_applying_a_review_excludes_replacement_and_releases_after_interruption():
    ledger = Ledger(Budget())
    discovery = _discover(ledger)
    adapter = _adapter(ledger, discovery, _review(discovery, ledger))
    document = discovery.candidate.to_dict()
    started, complete = Event(), Event()

    def interrupted_effect():
        with adapter._application_guard(document):
            adapter.validate_configuration(document)
            started.set()
            assert complete.wait(5)
            raise KeyboardInterrupt

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(interrupted_effect)
        try:
            assert started.wait(5)
            with pytest.raises(RuntimeError, match="application"):
                _review(discovery, ledger)
            assert ledger.usage["evaluations"] == 1
        finally:
            complete.set()
        with pytest.raises(KeyboardInterrupt):
            pending.result(timeout=5)
    rejected = discovery.validate(reviewer_id="newer", evaluate=lambda p, b: False, ledger=ledger)
    assert not rejected.value["passed"]
    with pytest.raises(ValueError, match="review"), adapter._application_guard(document):
        pytest.fail("a rejected revision cannot start a new store effect")


class _Proposer:
    def __init__(self, program):
        self.program = program
        self.calls = 0

    def respond(self, request):
        self.calls += 1
        return ReasoningResult.propose(
            request=request,
            content={
                "hypotheses": [
                    {
                        "statement": f"Measure {p.root}",
                        "causal_model": {"configuration": p.to_dict()},
                        "predictions": [{"loss": "decrease"}],
                        "confidence": 0.6,
                    }
                    for p in (self.program, _owned("base - 1"))
                ]
            },
        )


@pytest.mark.slow
def test_native_adoption_rechecks_the_exact_review_before_the_store_effect(tmp_path, monkeypatch):
    ledger = Ledger(Budget(evaluations=32, model_calls=4))
    discovery = _discover(ledger)
    approved = _review(discovery, ledger)
    program = discovery.candidate
    proposer, reviewer = _Proposer(program), Reviewer()
    adapter = _adapter(ledger, discovery, approved)
    stale = _discover(ledger)
    withdrawn = _adapter(ledger, stale, _review(stale, ledger))
    assert adapter.adapter_id == withdrawn.adapter_id
    shadow = [case("s1", 10, 13), case("s2", 20, 23)]
    verification = [case("v1", 30, 33), case("v2", 40, 43)]
    params = dict(shadow_cases=shadow, verification_cases=verification, activate=True)
    with LocalLearningStore(
        tmp_path, profile_id="shift", initial_configuration=_owned().to_dict()
    ) as store:
        workflow = loop(store, adapter=adapter, proposer=proposer, reviewer=reviewer, paired=True)
        for index in (1, 2):
            workflow.run_task(case(f"t{index}", index, index + 3))
        before = store.active
        real_apply = LearningHost.apply
        write = store.apply_snapshot
        attempts = []

        def write_with_review_claim(**kwargs):
            with pytest.raises(RuntimeError, match="application"):
                _review(discovery, ledger)
            return write(**kwargs)

        def apply_with_withdrawn_replay(host, action):
            # The same fully approved native action reaches two host registrations.
            # One has lost the discovery review since its proposals were admitted.
            replay = LearningHost(store, host.inputs, host.policy, withdrawn)
            stale.validate(reviewer_id="reserved-v1", evaluate=lambda p, b: False, ledger=ledger)
            with pytest.raises(ValueError, match="review"):
                real_apply(replay, action)
            attempts.append(action.root)
            assert store.active == before
            return real_apply(host, action)

        monkeypatch.setattr(LearningHost, "apply", apply_with_withdrawn_replay)
        monkeypatch.setattr(store, "apply_snapshot", write_with_review_claim)
        outcome = workflow.learn("pass", **params)
        assert len(attempts) == 1
        assert outcome.disposition == "verified" and outcome.adopted
        assert Procedure.from_dict(store.active.state).root == program.root
        assert proposer.calls == len(reviewer.calls) == 1
    with LocalLearningStore(tmp_path, profile_id="shift") as reopened:
        serving = loop(reopened, adapter=adapter, proposer=proposer)
        assert serving.run_task(case("next", 100, 103)).value["value"] == 0
