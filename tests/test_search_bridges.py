"""Native candidate proposals reach the same independent adaptive gates."""

from __future__ import annotations

from dataclasses import replace
from statistics import fmean

import pytest

from librsi import LocalLearningStore
from librsi.comparison import CandidateProposer, SearchRequest
from librsi.identity import digest
from librsi.intent import Baseline, EvaluationContract, Objective, StoppingRule
from librsi.interventions import (
    CandidateSnapshot,
    InterventionImplementationRequest,
    InterventionSpec,
)
from librsi.reasoning import ReasoningBackend, ReasoningRequest, ReasoningResult
from librsi.records import Claim, Evidence, Goal
from librsi.resources import Budget, Ledger
from librsi.search import Abstained, ProposalBackend, SearchProposer, Space
from tests.block14_support import candidate_for, comparison_context
from tests.test_adaptive_loop import SHADOW, TRAIN, Ideas, loop


def test_search_output_remains_proposal_only(tmp_path):
    context = comparison_context()
    request = SearchRequest.create(
        request_id="test",
        contract=context.contract,
        maximum_candidates=2,
        search_space=Space({"candidate": ["a", "b", "c"]}).to_dict(),
    )
    proposer = SearchProposer(
        lambda c: (ord(c["candidate"]),),
        lambda _, c: candidate_for(context, c["candidate"]),
        Ledger(Budget(evaluations=3)),
        strategy="exhaustive",
        directory=tmp_path,
    )
    assert isinstance(proposer, CandidateProposer)
    result = proposer.propose(request)
    assert result.authority == "proposal-only"
    assert [c.snapshot.state["candidate"] for c in result.candidates] == ["c", "b"]
    again = proposer.propose(request)
    assert [c.ref for c in result.candidates] == [c.ref for c in again.candidates]
    assert proposer.ledger.usage["evaluations"] == 3
    with pytest.raises(Abstained):
        replace(proposer, directory=None).propose(request)
    with pytest.raises(ValueError, match="changed"):
        replace(proposer, build=lambda *_: candidate_for(context, "bad")).propose(request)


def test_native_proposal_bound_to_reasoning_request():
    context = comparison_context()
    baseline = context.baseline_snapshot
    request = ReasoningRequest(
        request_id="r",
        kind="hypothesis-generation",
        instruction="suggest revisions",
        target_snapshot=baseline,
        input_refs=(baseline.ref,),
        lineage=(baseline.ref,),
    )
    query = SearchRequest.create(
        request_id="s",
        contract=context.contract,
        maximum_candidates=1,
        search_space=Space({"candidate": ["a"]}).to_dict(),
    )
    proposer = SearchProposer(
        lambda c: (1,),
        lambda _, c: candidate_for(context, c["candidate"]),
        Ledger(Budget(evaluations=2)),
        strategy="grid",
    )
    backend = ProposalBackend(proposer, lambda _: query)
    assert isinstance(backend, ReasoningBackend)
    with pytest.raises(Abstained, match="competing"):
        backend.respond(request)
    with pytest.raises(ValueError, match="baseline"):
        backend.respond(replace(request, target_snapshot=None))

    class Stale:
        def propose(self, _):
            return proposer.propose(replace(query, request_id="wrong"))

    with pytest.raises(ValueError, match="different search"):
        replace(backend, proposer=Stale()).respond(request)
    reflection = replace(request, kind="reflection")
    with pytest.raises(ValueError, match="hypothesis generation"):
        backend.respond(reflection)

    class Reflect:
        def respond(self, item):
            return ReasoningResult.propose(
                request=item,
                content={
                    "summary": "Inspect",
                    "observations": ["Prior result"],
                    "open_questions": [],
                },
            )

    assert replace(backend, reflection=Reflect()).respond(reflection).request == reflection


@pytest.mark.slow
def test_adaptive_learning_from_search_is_reviewed_before_application(tmp_path):
    with LocalLearningStore(
        tmp_path, profile_id="search", initial_configuration={"offsets": [1]}
    ) as store:
        ordinary = loop(store)
        observations = tuple(ordinary.run_task(c) for c in TRAIN)
        baseline = store.active
        policy = ordinary.policy
        goal = Goal(statement=policy.objective, target=store.target)
        contract = EvaluationContract.create(
            contract_id="error-v1",
            goal=goal,
            baseline=Baseline.create(
                snapshot=baseline,
                measurements={"loss": fmean(item.value["value"] for item in observations)},
            ),
            objectives=(
                Objective.create(
                    objective_id="loss",
                    metric=policy.metric,
                    semantics="minimize",
                    goal=goal,
                    minimum_effect=policy.minimum_effect,
                ),
            ),
            stopping_rules=(
                StoppingRule(
                    rule_id="improve", kind="criteria-sufficient", condition="Reduce loss"
                ),
            ),
        )

        def query(request):
            assert all(t["task_id"].startswith("task-") for t in request.context["feedback"])
            return SearchRequest.create(
                request_id=request.root,
                contract=contract,
                maximum_candidates=2,
                search_space=Space({"offsets": [[1], [-9], [3, 4], [4]]}).to_dict(),
            )

        def evaluate(config):
            adapter = Ideas()
            return (-fmean(adapter.evaluate(config, c).value for c in TRAIN),)

        def build(request, config):
            claim = Claim(
                statement="Baseline misses the measured targets",
                target=store.target,
                lineage=(baseline.ref,),
            )
            evidence = Evidence(
                evidence_type="support",
                data={"loss": contract.baseline.measurements["loss"]},
                weight=1,
                subject_refs=(claim.ref,),
                source_refs=tuple(o.ref for o in observations),
                target_snapshot=baseline,
            )
            key = digest(config)
            proposal = InterventionSpec.create(
                intervention_id=key,
                baseline=baseline,
                kind="revision",
                specification=config,
                rationale=("Try new offsets",),
                supporting_refs=(claim.ref,),
                evidence=(evidence,),
                expected_effects={"loss": "decrease"},
                risks=("May overfit",),
                constraints=(),
                validation_plan={"fresh": True},
                rollback_expectations={"root": baseline.root},
            )
            return CandidateSnapshot.prepared(
                request=InterventionImplementationRequest.for_intervention(
                    proposal, candidate_id=key
                ),
                snapshot=store.snapshot(config),
            )

        ledger = Ledger(Budget(evaluations=4))
        backend = ProposalBackend(SearchProposer(evaluate, build, ledger, strategy="grid"), query)
        engine = loop(store, proposer=backend)
        result = engine.learn("bounded", shadow_cases=SHADOW, activate=True)
        assert result and result.adopted, result
        assert store.active.state["offsets"] == (3, 4)
        assert ledger.usage["evaluations"] == 3
        assert len(engine.reviewer.calls) == 1
