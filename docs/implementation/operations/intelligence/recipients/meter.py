"""Two generated owners. Exercise one local window all the way to follow-up."""

from __future__ import annotations

import json
from dataclasses import replace

from librsi.autonomous import Objective
from librsi.identity import digest
from librsi.intelligence.demand import (
    Alternative,
    Check,
    Evidence,
    Lead,
    MeanWindow,
    Outcome,
    Request,
    Target,
    Window,
    compare,
    derive,
    followup,
    prepare,
    receive,
)
from librsi.intelligence.selection import Offer


def refused(error, work):
    try:
        work()
    except error:
        return
    raise AssertionError("Expected refusal")


def exercise(owner, cash, status):
    target = Target(
        owner=owner,
        purpose="reduce-work",
        revision=digest([owner, "indices"]),
        baseline=digest([owner, "plain"]),
        criterion=digest("mean reads per query"),
        objective=Objective(minimize="reads"),
        desired=8,
        unit="reads",
        topic="index",
        horizon=200,
        currency="ticks",
    )
    observed = MeanWindow(
        target=target.root,
        source=digest([owner, "window-1"]),
        metric="reads",
        unit="reads",
        total=240,
        samples=20,
        complete=True,
        failures=0,
    )
    demand = derive(target, mean=observed)
    assert (demand.observed, demand.gap, demand.support) == (12, 4, 1)
    lead = Lead(
        issuer="lab",
        item="tree",
        revision=digest("tree-4"),
        terms=digest("terms"),
        intent="acquire",
        topics=("index",),
        capabilities=(),
        expires_at=80,
    )
    question = Request(
        request_id=digest([owner, "query-1"]),
        destination="service",
        operation="format-check",
        build=digest("checker-3"),
        context=digest([owner, "handle-A"]),
        inputs=digest("public-format"),
        sources=(lead.root,),
        issued_at=10,
        expires_at=55,
    )
    inspection = Check(demand.root, "inspect", lead.root)
    grants = {
        inspection,
        Check(demand.root, "assess", question.root, question.destination),
        Check(demand.root, "disclose", question.root, question.destination),
    }
    permit = grants.__contains__
    raw = prepare(demand, [lead], question, permit=permit, clock=lambda: 11)
    assert all(
        field.encode() not in raw
        for field in (
            owner,
            demand.root,
            target.root,
            target.baseline,
            observed.source,
            observed.root,
        )
    )
    approved = Request.from_json(raw)
    # Fixture supplies the answer in a second step. Only the reader knows its
    # private requirements. A production adapter checks the original proof.
    reply = Evidence(
        request=approved.root,
        operation=approved.operation,
        build=approved.build,
        receipt=digest([approved.root, "format matched"]),
        assumptions=digest("format-v1"),
        uncertainty=digest("cost range"),
        status="supported",
        verification="conditional",
        gaps=(),
        issued_at=13,
        expires_at=50,
    )

    def accept(need=demand, source=lead, answer=reply):
        return receive(
            need,
            [source],
            question,
            answer.encode(),
            permit=permit,
            clock=lambda: 14,
            verify=lambda q, a: q == approved and a == reply,
        )

    newer = derive(target, mean=replace(observed, source=digest([owner, "window-2"])))
    assert newer.observed == demand.observed and newer.root != demand.root
    refused(PermissionError, lambda: accept(newer))
    refused(PermissionError, lambda: accept(answer=replace(reply, receipt=digest("different"))))
    corrected = replace(lead, revision=digest("tree-5"))
    refused(ValueError, lambda: accept(source=corrected))
    assessment = accept()
    remote = Alternative(
        demand=demand.root,
        offer=Offer(
            "tree",
            "license",
            (lead.root,),
            benefit=12,
            cost=5,
            verification=1,
            implementation=2,
            uncertainty=1,
        ),
        leads=(lead,),
        expires_at=75,
        assessment=assessment,
        downside=1,
    )
    direct = Alternative(
        demand=demand.root,
        offer=Offer("test", "experiment", ("local",), benefit=5, cost=3),
        expires_at=75,
    )
    menu = [remote, direct]
    grants.add(Check(demand.root, "appraise", remote.root))

    def select(budget=cash, now=15):
        return compare(demand, menu, now=now, available=budget, permit=permit)

    held = select()
    assert held.choice == "test" and "unconfirmed_premises" in held.estimates["tree"]["reasons"]
    grants.add(Check(demand.root, "use-evidence", assessment.root))
    selection = select()
    assert selection.choice == ("tree" if cash >= 8 else "test")
    assert select(0).choice is None and select(now=50).choice == "test"
    refused(ValueError, lambda: compare(newer, menu, now=15, available=cash, permit=permit))
    # The operator stipulates a separate trial decision in each simulated world.
    # Conditional support is not a claim that the trial will succeed.
    registration = Window(
        demand=demand.root,
        selection=selection.root,
        intervention=digest([owner, "simulated-trial", selection.choice]),
        start=16,
        end=24,
        scale=1,
        estimate=7,
    )
    outcome = Outcome(
        window=registration.root,
        evidence=digest([owner, "separate-review"]),
        status=status,
        actual=8 if status == "adverse" else None,
        samples=16 if status == "adverse" else 0,
    )

    def inspect(report):
        return followup(
            demand,
            menu,
            selection,
            registration,
            report,
            expected_window=registration.root,
            expected_outcome=outcome.root,
            now=25,
        )

    result = inspect(outcome)
    refused(ValueError, lambda: inspect(replace(outcome, evidence=digest("changed-review"))))
    grants.remove(inspection)
    refused(PermissionError, accept)
    assert select(now=26).choice == "test"
    return {
        "owner": owner,
        "cash": cash,
        "support": demand.support,
        "mean": demand.observed,
        "initial": held.choice,
        "choice": selection.choice,
        "after_withdrawal": "test",
        "new_window_denied": True,
        "corrected_source_denied": True,
        "zero_cash": "stop",
        "recommendation": selection.root,
        "outcome": result,
    }


def review():
    return {
        "schema": "librsi.meter-study/v1",
        "basis": "generated",
        "operators": 1,
        "executed": False,
        "payment": False,
        "training": False,
        "field_effect": "unmeasured",
        "rows": [exercise("archive-reader", 8, "adverse"), exercise("queue-reader", 3, "unknown")],
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Keep assertions enabled")
    print(json.dumps(review(), sort_keys=True, indent=2))
