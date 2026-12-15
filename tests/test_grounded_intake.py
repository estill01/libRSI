"""Use ordinary goals and fresh host measurements through the native protocol."""

from __future__ import annotations

from dataclasses import replace

import pytest

from librsi import (
    Action,
    CapabilityBinding,
    Constraint,
    EvaluationContract,
    Guardrail,
    ImprovementBudget,
    ImprovementRequest,
    ImprovementResult,
    InvestigationRequest,
    LearningCase,
    Metric,
    ReasoningResult,
    RiskPolicy,
    TargetRef,
    TargetSnapshot,
    cycle_request_from_action,
    record_from_dict,
)
from librsi.comparison import PairedDesign
from librsi.intake import (
    GroundedIntake,
    IntakeAdapter,
    IntakeAgent,
    IntakeComparison,
    IntakeContext,
    IntakeMetric,
    IntakeRequest,
    SQLiteIntakeStore,
)
from librsi.service import LibRSIService


def _record[T](document, kind: type[T]) -> T:
    record = record_from_dict(document)
    assert isinstance(record, kind)
    return record


def _metric(key, description, *, unit="fraction", baseline=0.0, floor=0.1, direction="increase"):
    metric = Metric(metric_id=key, direction=direction, role="objective", unit=unit)
    return IntakeMetric(metric, baseline, floor, description)


def _observations(*metrics, domain="help-desk"):
    snapshot = TargetSnapshot(
        target=TargetRef(target_id=domain, kind="procedure"),
        revision="v1",
        state={"mode": "baseline"},
    )
    return IntakeContext(
        snapshot,
        metrics or (_metric("resolved", "Share of useful answers with a correct next step"),),
        alternatives={
            "Use the matching record": {"mode": "match"},
            "Use the first record": {"mode": "first"},
        },
    )


def _adapter(context, name="desk-v1", description="Visitor support prompts for the help desk"):
    return IntakeAdapter(
        name,
        description,
        lambda _: context,
        (
            CapabilityBinding(
                action_kind="improvement-cycle", family="reasoner", posture="external"
            ),
            CapabilityBinding(
                action_kind="investigation-reason", family="reasoner", posture="external"
            ),
            CapabilityBinding(
                action_kind="investigation-experiment", family="experimenter", posture="external"
            ),
        ),
        budget=ImprovementBudget(
            max_iterations=1, max_experiments=3, max_retries=0, max_resource_units=20
        ),
        risk_policy=RiskPolicy(policy_id="independent-pairs-v1", paired=PairedDesign()),
    )


def _workshop():
    context = _observations(
        _metric(
            "service_time",
            "Order wait before packing",
            unit="ms",
            baseline=8.0,
            floor=2,
            direction="decrease",
        ),
        domain="bakery",
    )
    return _adapter(context, "workshop-v2", "Bakery order dispatch and packing")


def _prepare(request, adapters):
    agent = IntakeAgent(GroundedIntake(), adapters, SQLiteIntakeStore())
    try:
        return agent.prepare(request)
    finally:
        agent.close()


def _request(goal, **inputs):
    return IntakeRequest("open", goal, context=inputs)


def test_catalog_routing_interprets_new_language_and_preserves_units_and_floors():
    workshop = _workshop()
    catalog = (workshop, _adapter(_observations()))
    request = _request("Reduce bakery order wait by at least 0.003 seconds")
    prepared = _prepare(request, catalog)
    assert prepared["adapter_id"] == workshop.adapter_id
    assert _prepare(request, tuple(reversed(catalog)))["prepared"] == prepared["prepared"]
    workflow = _record(prepared["prepared"]["request"], ImprovementRequest)
    objective = workflow.contract.objectives[0]
    assert objective.metric.metric_id == "service_time"
    assert objective.minimum_effect == 3 and objective.semantics == "minimize"
    assert "target of 5.0 ms" in workflow.question.prompt
    assert workflow.apply is False and workflow.governance_requirement is not None
    assert workflow.budget == workshop.budget and workflow.risk_policy == workshop.risk_policy
    assert {h.causal_model["configuration"]["mode"] for h in workflow.initial_hypotheses} == {
        "match",
        "first",
    }
    assert all(h.predictions[0]["minimum_effect"] == 3 for h in workflow.initial_hypotheses)
    lesser = _prepare(_request("Reduce bakery order wait by 1 ms"), catalog)
    assert _record(lesser["planning"], ReasoningResult).content["minimum_effect"] == 2


def test_guardrail_and_explicit_percentage_basis_are_grounded_in_actual_measurements():
    context = _observations(_metric("resolved", "Helpful answers", baseline=0.5, floor=0.01))
    constraint = Constraint(statement="Protect reply latency", target=context.snapshot.target)
    guardrail = Guardrail.create(
        guardrail_id="protect-time",
        metric=Metric(metric_id="reply_latency", unit="ms", role="guardrail", direction="decrease"),
        semantics="no-regression",
        constraint=constraint,
    )
    protected = replace(
        context,
        constraints=(constraint,),
        guardrails=(guardrail,),
        guardrail_measurements={"reply_latency": 16},
    )
    for wording, expected in (("10% relative", 0.05), ("10 percentage points", 0.10)):
        request = _request(
            f"Increase helpful support answers by {wording} without increasing reply latency"
        )
        prepared = _prepare(request, (_adapter(protected),))
        contract = _record(prepared["prepared"]["request"], ImprovementRequest).contract
        assert contract.objectives[0].minimum_effect == expected
        assert contract.guardrails == (guardrail,) and contract.constraints == (constraint,)
        assert contract.baseline.measurements == {"resolved": 0.5, "reply_latency": 16}
    for missing in (
        context,
        replace(protected, guardrails=(replace(guardrail, allowed_regression=0.1),)),
    ):
        failed = _prepare(request, (_adapter(missing),))
        assert "guardrail" in failed["result"]["questions"][0]


def test_unclear_target_or_measurement_stops_before_any_native_run(tmp_path):
    single = _prepare(_request("Improve support answer timeliness"), (_adapter(_observations()),))
    assert single["result"]["run_id"] is None and "metric_id" in single["result"]["questions"][0]
    metric = _metric("resolved", "Useful answer covers the issue", baseline=0.6)
    other = _metric("kindness", "Useful answer is courteous", baseline=0.5)
    desk = _adapter(_observations(metric, other))
    with LibRSIService.local(
        tmp_path, intake_backend=GroundedIntake(), intake_adapters=(desk, _workshop())
    ) as engine:
        for name, (text, term) in enumerate(
            (
                ("Make this better", "adapter_id"),
                ("Improve bakery and support", "adapter_id"),
                ("Make support answers more useful", "metric_id"),
                ("Improve support accessibility", "metric_id"),
                ("Improve support answer timeliness", "metric_id"),
                ("Increase bakery order wait", "direction"),
                ("Reduce bakery order wait by 4 dollars", "unit"),
                ("Increase support kindness by 10%", "relative"),
                ("Increase support kindness by 90 percentage points", "feasible"),
                ("Improve support kindness without reducing safety", "guardrail"),
                ("Improve support kindness and deploy immediately", "authorizing"),
            )
        ):
            request = IntakeRequest(f"unknown-{name}", text)
            result = engine.intake(request)["data"]
            assert result["disposition"] == "needs-information", text
            assert result["run_id"] is None and term in result["questions"][0], text
            assert (
                engine.controller.agent_store.get_admission(f"{request.request_id}:admission")
                is None
            )
        answer = _request("Make support answers more useful", metric_id="kindness")
        conflict = IntakeRequest(
            "conflict", "Increase resolved support answers", context={"metric_id": "kindness"}
        )
        mismatch = engine.intake(conflict)["data"]
        assert mismatch["run_id"] is None and "metric_id" in mismatch["questions"][0]
        clarified = engine.intake(answer)["data"]
        assert (
            _record(clarified["criteria"], EvaluationContract).objectives[0].metric.metric_id
            == "kindness"
        )
        with pytest.raises(ValueError, match="different input"):
            engine.intake(replace(answer, context={"metric_id": "resolved"}))


def test_alternatives_are_host_observations_and_rechecked_before_admission():
    context = _observations()
    request = _request(
        "Improve useful support answers", alternatives={"override": {"unsafe": True}}
    )
    absent = _prepare(request, (_adapter(replace(context, alternatives={})),))
    assert "alternatives" in absent["result"]["questions"][0]
    agent = IntakeAgent(GroundedIntake(), (_adapter(context),), SQLiteIntakeStore())
    try:
        prepared = agent.prepare(request)
        assert "unsafe" not in str(_record(prepared["hypotheses"], ReasoningResult).content)
        for changed in (
            replace(context, alternatives={**context.alternatives, "Another": {"mode": "other"}}),
            replace(
                context, metrics=(replace(context.metrics[0], description="Another definition"),)
            ),
        ):
            agent.adapters["desk-v1"] = _adapter(changed)
            with pytest.raises(ValueError, match="criteria changed"):
                agent.require_current(request, prepared)
    finally:
        agent.close()


def test_diagnostics_request_an_investigation_with_no_change_authority():
    receipt = _prepare(
        _request("Why are the support answers no longer useful?"), (_adapter(_observations()),)
    )
    workflow = _record(receipt["prepared"]["request"], InvestigationRequest)
    assert workflow.record_type == "investigation_request"
    assert workflow.target_snapshot == _observations().snapshot
    assert len(workflow.initial_hypotheses) == 2


def _tickets(prefix, topics, *, stale=False):
    return tuple(
        LearningCase(
            f"{prefix}-{i}",
            {
                "family": name,
                "query": f"How do I handle {name}?",
                "articles": {"0-general": "Ask a specialist", name: answer},
                "expected": "Changed local rule" if stale else answer,
            },
        )
        for i, (name, answer) in enumerate(topics.items())
    )


def _cases(*, stale=False):
    development = _tickets("train", {"billing": "Review invoices", "color": "Select a swatch"})
    qualification = _tickets(
        "fresh", {"renewal": "Open subscriptions", "postage": "Get a stamp"}, stale=stale
    )
    return development, qualification


def _answer(config, case):
    ticket = case.payload
    prompt = config["mode"]
    articles = ticket["articles"]
    reply = "Ask a specialist"
    if prompt == "match":
        reply = next(
            (answer for topic, answer in articles.items() if topic in ticket["query"]), reply
        )
    elif prompt == "first":
        reply = next(iter(articles.values()))
    return {"resolved": float(reply == ticket["expected"])}


def _submit(engine, request):
    receipt = engine.intake(request)["data"]
    assert receipt["disposition"] == "started"
    action = _record(engine.next_actions(receipt["run_id"])["data"]["action"], Action)
    workflow = cycle_request_from_action(action).improvement
    assert workflow.apply is False and workflow.question.context["goal"] == request.goal
    return receipt, action, workflow


@pytest.mark.parametrize("stale", [False, True])
def test_unfamiliar_support_goal_reaches_independent_native_outcome(tmp_path, stale):
    request = _request("Make these support prompts give visitors more useful answers")
    context = _observations()
    adapters = (_workshop(), _adapter(context))
    development, qualification = _cases(stale=stale)
    calls = []

    def measure(config, case):
        calls.append((case.case_id, config["mode"]))
        return _answer(config, case)

    with LibRSIService.local(
        tmp_path, intake_backend=GroundedIntake(), intake_adapters=adapters
    ) as engine:
        receipt, action, workflow = _submit(engine, request)
        assert receipt["adapter_id"] == "desk-v1" and not calls
        assert "renewal" not in str(receipt) and "postage" not in str(action.to_dict())
        comparison = IntakeComparison(
            request=workflow,
            context=context,
            development_cases=development,
            qualification_cases=qualification,
            measure=measure,
            scorer_id="support-resolution-v1",
            group_key="family",
        )
        assert comparison.resource_claim(action) == 10 and not calls
        measured = comparison.improve_cycle(action)
        assert measured.resource_usage == {"units": 10}
        assert len(calls) == 10
        assert all(case.startswith("train") for case, mode in calls[:6])
        assert calls[6:] == [
            ("fresh-0", "baseline"),
            ("fresh-0", "match"),
            ("fresh-1", "baseline"),
            ("fresh-1", "match"),
        ]
        assert "qualification" in comparison.evidence["seals"]
        assert [e["purpose"] for e in comparison.evidence["exposures"]] == [
            "development",
            "assessment",
        ]
        assert "Get a stamp" not in str(measured.to_dict())
        with pytest.raises(RuntimeError, match="already started"):
            comparison.improve_cycle(action)
        run_id = receipt["run_id"]
        engine.submit_result(run_id, measured, authority="external")
        assert engine.get_status(run_id)["data"]["terminal"]
        raw = engine.get_outcome(run_id)["data"]["projection"]["result"]
        outcome = _record(raw, ImprovementResult)
        assert outcome.disposition == ("no-useful-improvement" if stale else "improved")
        assert (outcome.handoff is None) == stale
        assert not outcome.request.apply
        batch = outcome.iterations[0].proposal.batches[0]
        assert batch.candidate.snapshot.state == {"mode": "match"}
        assert len(batch.results) == 4
        assert batch.contract == workflow.contract
    with LibRSIService.local(
        tmp_path, intake_backend=GroundedIntake(), intake_adapters=adapters
    ) as reopened:
        assert reopened.intake(request)["data"] == receipt
        assert reopened.get_outcome(run_id)["data"]["projection"]["result_root"] == outcome.root
        assert len(calls) == 10


def test_queue_dispatch_uses_the_same_planner_and_real_paired_guardrail(tmp_path):
    request = _request("Reduce bakery order wait by 3 ms without increasing packing mistakes")
    original = _workshop()
    base = original.collect(request)
    constraint = Constraint(statement="Keep packing mistakes stable", target=base.snapshot.target)
    guard = Guardrail.create(
        guardrail_id="packed-correctly",
        metric=Metric(
            metric_id="packing_mistakes", unit="orders", direction="decrease", role="guardrail"
        ),
        constraint=constraint,
        semantics="no-regression",
    )
    context = replace(
        base,
        constraints=(constraint,),
        guardrails=(guard,),
        guardrail_measurements={"packing_mistakes": 0},
        alternatives={
            "Route to the first station": {"mode": "first"},
            "Route to the matching station": {"mode": "match"},
        },
    )
    adapter = replace(original, collect=lambda _: context)

    def order(key, kind, delay):
        return LearningCase(
            key,
            {
                "kind": kind,
                "queues": {"first": [delay, 2], "general": [delay - 2, 2], kind: [delay - 4]},
            },
        )

    def measure(config, case):
        queues = case.payload["queues"]
        station = {"baseline": "general", "match": case.payload["kind"], "first": "first"}[
            config["mode"]
        ]
        return {"service_time": sum(queues[station]), "packing_mistakes": int(station == "first")}

    with LibRSIService.local(
        tmp_path,
        intake_backend=GroundedIntake(),
        intake_adapters=(_adapter(_observations()), adapter),
    ) as engine:
        receipt, action, workflow = _submit(engine, request)
        assert receipt["adapter_id"] == "workshop-v2"
        comparison = IntakeComparison(
            request=workflow,
            context=context,
            measure=measure,
            development_cases=(order("d1", "cakes", 7), order("d2", "breads", 9)),
            qualification_cases=(order("q1", "tarts", 12), order("q2", "pastry", 15)),
            scorer_id="queue-clock-v1",
        )
        run_id = receipt["run_id"]
        engine.submit_result(run_id, comparison.improve_cycle(action), authority="external")
        outcome = _record(
            engine.get_outcome(run_id)["data"]["projection"]["result"], ImprovementResult
        )
        assert outcome.disposition == "improved" and outcome.handoff is not None
        batch = outcome.iterations[0].proposal.batches[0]
        assert batch.contract.guardrails == (guard,) and not outcome.handoff.apply
        criteria = outcome.iterations[0].selection.assessments[0].criteria
        results = {item.metric_id: item for item in criteria}
        effect = results["service_time"].favorable_effect
        assert effect is not None and effect.lower == 4
        assert results["packing_mistakes"].disposition == "passed"


def test_independent_cases_budget_and_registered_configurations_checked_before_work(tmp_path):
    context = _observations()
    request = _request("Improve useful support answers")
    adapter = _adapter(context)
    small = replace(adapter, budget=replace(adapter.budget, max_resource_units=9))
    development, qualification = _cases()
    with LibRSIService.local(
        tmp_path, intake_backend=GroundedIntake(), intake_adapters=(small,)
    ) as engine:
        _, action, workflow = _submit(engine, request)

        def compare(**kwargs):
            args = dict(
                request=workflow,
                context=context,
                measure=lambda *_: pytest.fail("unapproved call"),
                development_cases=development,
                qualification_cases=qualification,
                group_key="family",
                scorer_id="protected",
            )
            return IntakeComparison(**{**args, **kwargs})

        for repeated in (
            replace(qualification[0], case_id=development[0].case_id),
            replace(development[0], case_id="renamed"),
            replace(qualification[0], payload={**qualification[0].payload, "family": "billing"}),
        ):
            with pytest.raises(ValueError, match="overlap"):
                compare(qualification_cases=(repeated, qualification[1]))
        with pytest.raises(ValueError, match="alternatives"):
            compare(context=replace(context, alternatives={"unknown": {"program": "execute"}}))
        with pytest.raises(ValueError, match="criteria"):
            compare(
                context=replace(
                    context, metrics=(replace(context.metrics[0], description="changed"),)
                )
            )
        comparison = compare()
        with pytest.raises(ValueError, match="resource"):
            comparison.improve_cycle(action)
        assert not comparison.evidence["exposures"]


def test_a_changed_baseline_or_failed_scorer_stops_without_consuming_fresh_cases(tmp_path):
    context = _observations()
    request = _request("Improve useful support answers")
    development, qualification = _cases()
    with LibRSIService.local(
        tmp_path, intake_backend=GroundedIntake(), intake_adapters=(_adapter(context),)
    ) as engine:
        _, action, workflow = _submit(engine, request)

        def unavailable(configuration, case):
            if configuration["mode"] != "baseline":
                raise RuntimeError("sensitive failure details")
            return {"resolved": 0}

        for scorer, expected_units in (
            (lambda *_: {"resolved": 0.5}, 2),
            (lambda *_: {"resolved": float("nan")}, 1),
            (lambda *_: {"resolved": True}, 1),
            (lambda *_: {"resolved": 2}, 1),
            (unavailable, 3),
        ):
            provider = IntakeComparison(
                request=workflow,
                context=context,
                development_cases=development,
                qualification_cases=qualification,
                measure=scorer,
                scorer_id="current-v1",
            )
            result = provider.improve_cycle(action)
            assert (
                result.disposition == "failed" and result.failure and not result.failure.retryable
            )
            assert "sensitive failure details" not in str(result.to_dict())
            assert result.resource_usage["units"] == expected_units
            assert [e["purpose"] for e in provider.evidence["exposures"]] == ["development"]
