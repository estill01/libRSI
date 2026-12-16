"""Check advisory decisions at the boundary between private owners and public histories."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace

import pytest

from librsi.discovery.learning import ResearchMemory
from librsi.exchange.portable import Claim, Fact, Input, Knowledge
from librsi.identity import digest
from librsi.intelligence.dispatch import Consultation, LocalAssessment
from librsi.intelligence.selection import Offer, PolicyBinding, choose
from librsi.intelligence.understanding import review
from librsi.observatory import (
    Context,
    Investigation,
    Observatory,
    Outcome,
    record_comparison,
    record_intelligence,
    verify_intelligence,
)
from librsi.observatory.reports import report
from librsi.observatory.service import Service
from librsi.resources import Budget, Ledger
from tests import test_intelligence_selection as learning
from tests.test_observe_comparisons import _case
from tests.test_observe_portable import _copy, _every_step

TASK = {"group": "private-test"}
PANEL = "Investigate batching"


def _selection():
    return choose(
        [
            Offer("private-manual", "local", ("private-rules",), 2, 1),
            Offer(
                "private-table",
                "knowledge",
                ("private-table-v3",),
                10,
                2,
                verification=1,
                implementation=1,
                delay=2,
                risk=0.1,
                uncertainty=0.125,
            ),
            Offer(
                "private-license", "license", ("private-trial",), None, 80, blocked=("private-no",)
            ),
        ],
        available=5,
        context=TASK,
        delay_price=0.25,
    )


def _checks():
    graph = Knowledge(
        schema=1,
        version=1,
        package=None,
        inputs={"jobs": Input(type="int", unit="job", definition="private-jobs")},
        nodes={"enough": ("ge", "jobs", 10)},
        claims=(
            Claim(
                id="private-count", kind="requirement", node="enough", statement="At least ten jobs"
            ),
        ),
    )
    count = Fact(
        value=12, unit="job", definition="private-jobs", revision="private-a", status="observed"
    )
    early = review(graph, {"jobs": count}, expected_root=graph.root, now=100)
    later = review(
        graph,
        {"jobs": replace(count, value=3, revision="private-b")},
        expected_root=graph.root,
        now=101,
        previous=early,
    )
    return early, later


def _job(selection, checks, visits):
    def run(context):
        visits.append(1)
        record_intelligence(context, selection, panel=PANEL)
        for i, check in enumerate(checks):
            record_intelligence(
                context, selection, panel=PANEL, review=check, usage={"checks": i + 1}
            )
        return Outcome(
            title="Keep individual requests",
            summary="The latest batch was too small.",
            decision="held",
            limitation="Only one requirement was checked.",
            next_step="Recheck when volume rises.",
            usage={"checks": len(checks)},
        )

    return Investigation(
        key="selection",
        title=PANEL,
        summary="Check a volume requirement.",
        capability="Discovery",
        objective="Reduce reads",
        method="Check current volume",
        constraints=("Minimum batch size",),
        limits={"checks": len(checks)},
        workload="Local counts",
        run=run,
    )


def test_knowledge_change_visible_after_restart_without_names_or_later_evidence(tmp_path):
    selection, checks, visits = _selection(), _checks(), []
    with Observatory(tmp_path) as owner:
        run = owner.submit(_job(selection, checks, visits), submission="private-submission")
        receipt = owner.wait(run, timeout=10)
    assert receipt["state"] == "completed" and receipt["usage"] == {"checks": 2}
    steps = [i for i in receipt["events"] if i["kind"] == "decision"]
    first, early, late = [step["evidence"] for step in steps]
    assert early["review"]["verdict"] == "supported"
    assert late["review"]["verdict"] == "refuted"
    assert late["review"]["changed"] == late["review"]["counterexamples"] == 1
    assert late["review"]["previous"] == checks[0].root
    assert "review" not in first and first["choice"] == 1
    assert first["eligible"] == 2 and first["count"] == 3
    chosen, local, blocked = first["options"]
    assert chosen["kind"] == "knowledge" and chosen["net"] == 4.375
    assert chosen["total"] == 4 and chosen["delay_cost"] == 0.5
    assert local["kind"] == "local" and local["net"] == 1
    assert blocked["rank"] is None and blocked["net"] is None
    assert first["exclusions"] == {"restricted": 1, "cap:dollars": 1, "insufficient_information": 1}
    verify_intelligence(first, selection, panel=PANEL)
    for check, data in zip(checks, (early, late), strict=True):
        verify_intelligence(data, selection, panel=PANEL, review=check)
    with pytest.raises(ValueError, match="differs"):
        verify_intelligence(late, selection, panel=PANEL, review=checks[0])
    altered = deepcopy(late)
    altered["options"][0]["net"] += 1
    with pytest.raises(ValueError, match="differs"):
        verify_intelligence(altered, selection, panel=PANEL, review=checks[1])
    with Observatory(tmp_path, readonly=True) as reader:
        service = Service(reader)
        html = _copy(service, receipt)
        snapshots = _every_step(service, html, run, receipt["seq"])
        old = snapshots[steps[1]["seq"] - 1]
        assert old["usage"] == {"checks": 1} and old["outcome"] is None
        assert checks[1].root not in report(old) and checks[1].root.encode() not in _copy(
            service, old
        )
        assert checks[1].root in report(receipt) and "counterexamples 1" in report(receipt)
        assert b"private-" not in html and "private-" not in report(receipt)
    assert visits == [1]


def test_unranked_restrictions_and_omitted_options_are_bound(tmp_path):
    seen = []
    ctx = Context("choice", tmp_path, seen.append, lambda: None)
    offers = [
        Offer(
            f"private-{i}",
            "research",
            ("private-v1",),
            None,
            2,
            blocked=("cap:delay", "private-consent"),
        )
        for i in range(60)
    ]
    selection = choose(offers, available=9, context=TASK)
    record_intelligence(ctx, selection, panel=PANEL)
    (event,) = seen
    summary = event["evidence"]
    assert event["disposition"] == "stopped"
    assert summary["choice"] is None and summary["stop_rank"] == 1
    assert summary["count"] == 60 and len(summary["options"]) == 8
    assert summary["exclusions"] == {"restricted": 60, "insufficient_information": 60}
    assert "private-" not in json.dumps(event)
    verify_intelligence(summary, selection, panel=PANEL)
    # Even changing the fee on an omitted, blocked offer invalidates the receipt.
    changed = choose([*offers[:-1], replace(offers[-1], cost=1)], available=9, context=TASK)
    with pytest.raises(ValueError, match="differs"):
        verify_intelligence(summary, changed, panel=PANEL)


def test_exact_net_and_delay_terms_survive_browser_precision(tmp_path):
    seen = []
    ctx = Context("choice", tmp_path, seen.append, lambda: None)
    query = Offer("local", "experiment", ("v1",), 10, 1, delay=0.9999999999999999)
    selection = choose([query], available=3, delay_price=1.0, context=TASK)
    record_intelligence(ctx, selection, panel=PANEL)
    summary = seen[0]["evidence"]
    (selected,) = summary["options"]
    assert selected["net"] == 8 and selected["ratios"]["net"] == [
        "80000000000000001",
        "10000000000000000",
    ]
    verify_intelligence(summary, selection, panel=PANEL)
    selected["ratios"]["net"][0] = "80000000000000000"
    with pytest.raises(ValueError, match="differs"):
        verify_intelligence(summary, selection, panel=PANEL)


def _consultation(selection):
    return Consultation(
        selection=selection,
        stage="retrieval",
        status="answered",
        operation=digest("private-op"),
        grant_root=digest("private-permission"),
        request_root=digest("private-question"),
        answer_root=digest("private-answer"),
        maximum={"cost_usd": 2, "compute_units": 10},
        actual={"cost_usd": 1, "compute_units": 5},
        elapsed=2.5,
        dispatched=True,
    )


def test_local_loss_visible_even_with_a_supported_claim_and_a_paid_answer(tmp_path):
    seen = []
    ctx = Context("choice", tmp_path, seen.append, lambda: None)
    selection, (early, late) = _selection(), _checks()
    receipt = _consultation(selection)
    goal, baseline, challenger, terms = _case()
    local = record_comparison(ctx, goal, baseline, challenger, **terms)
    decision = LocalAssessment(
        selection_root=selection.root,
        consultation_root=receipt.root,
        review_root=early.root,
        comparison_root=digest(local),
        disposition="rejected",
        benefit=2,
        cost=3,
        uncertainty=0.5,
        measured=True,
    )
    step = dict(panel=PANEL, receipt=receipt, review=early, outcome=decision)
    record_intelligence(ctx, selection, **step)
    comparison, event = seen
    data = event["evidence"]
    assert event["disposition"] == "rejected"
    assert data["consultation"]["actual"] == {"cost_usd": 1, "compute_units": 5}
    assert data["consultation"]["maximum"] == {"cost_usd": 2, "compute_units": 10}
    assert data["consultation"]["used"] and data["consultation"]["dispatched"]
    assert data["assessment"]["net"] == -1 and data["assessment"]["measured"]
    assert data["assessment"]["comparison_root"] == comparison["evidence"]["assessment"]
    assert data["review"]["verdict"] == "supported" and data["options"][0]["net"] > 0
    assert "private" not in json.dumps(seen)
    verify_intelligence(data, selection, **step)
    for change in (
        dict(review=late),
        dict(receipt=replace(receipt, answer_root=digest("other"))),
        dict(outcome=replace(decision, cost=0)),
        dict(receipt=None),
    ):
        with pytest.raises(ValueError):
            record_intelligence(ctx, selection, **{**step, **change})
    assert len(seen) == 2


def test_missing_charge_is_unknown_and_not_an_unsent_request(tmp_path):
    seen = []
    ctx = Context("choice", tmp_path, seen.append, lambda: None)
    selection = _selection()
    receipt = replace(_consultation(selection), actual=None, answer_root=None, status="uncertain")
    decision = LocalAssessment(
        selection_root=selection.root,
        consultation_root=receipt.root,
        disposition="held",
        benefit=None,
        cost=None,
        uncertainty=None,
        measured=False,
    )
    step = dict(panel=PANEL, receipt=receipt, outcome=decision)
    record_intelligence(ctx, selection, **step)
    data = seen[0]["evidence"]
    attempt = data["consultation"]
    assert attempt["actual"] is None and attempt["maximum"]["cost_usd"] == 2
    assert not attempt["used"] and attempt["dispatched"]
    assert data["assessment"]["net"] is None
    verify_intelligence(data, selection, **step)
    with pytest.raises(ValueError):
        record_intelligence(
            ctx, selection, panel=PANEL, receipt=receipt, outcome=replace(decision, cost=0)
        )
    other = choose([Offer("run", "local", ("v1",), 3, 1)], context=TASK, available=4)
    with pytest.raises(ValueError, match="another selection"):
        record_intelligence(ctx, other, panel=PANEL, receipt=receipt)
    assert len(seen) == 1
    denied = replace(
        receipt,
        status="denied",
        dispatched=False,
        actual={"cost_usd": 0, "compute_units": 0},
        grant_root=None,
        request_root=None,
    )
    record_intelligence(ctx, selection, panel=PANEL, receipt=denied)
    unsent = seen[-1]["evidence"]["consultation"]
    assert not unsent["dispatched"] and unsent["actual"]["cost_usd"] == 0


def test_policy_counterfactual_and_support_survive_closing_memory(tmp_path):
    ledger = Ledger(Budget(evaluations=48, compute_units=76))
    with ResearchMemory(
        tmp_path / "research.sqlite", profile=learning.SCOPE, clock=lambda: 1
    ) as memory:
        policy = learning._train(memory, ledger)
        assert learning._qualify(memory, policy, ledger, "long", 64)["qualified"]
        memory.approve("long", approval_id="approved", expires_at=100)
        selection = learning._select(
            policy=PolicyBinding(memory, learning.SCOPE, learning.PINS, policy.root)
        )
    seen = []
    ctx = Context("choice", tmp_path, seen.append, lambda: None)
    record_intelligence(ctx, selection, panel=PANEL)
    data = seen[0]["evidence"]
    assert data["choice"] == 1 and data["default"] == 2 and data["policy"]["changed"]
    assert data["options"][0]["kind"] == "combined" and data["options"][1]["kind"] == "local"
    history = data["options"][0]["history"]
    assert history["support"] == 3 and history["attempts"] == 4
    assert history["failures"] == history["missing"] == 1
    assert history["score"] == 15 - 11 / 3 and "model-1" not in json.dumps(seen)
    verify_intelligence(data, selection, panel=PANEL)
    with pytest.raises(ValueError):
        record_intelligence(ctx, replace(selection, choice="local"), panel=PANEL)
    assert len(seen) == 1
