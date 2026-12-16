"""A generated service studies its own matching and storage implementations."""

from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import Literal

from librsi.autonomous import Budget, ImpactPolicy, Objective
from librsi.discovery.diagnosis import Observation
from librsi.identity import FrozenMap, digest
from librsi.intelligence.demand import (
    Alternative,
    Outcome,
    Target,
    Window,
    compare,
    derive,
    followup,
)
from librsi.intelligence.selection import Offer
from librsi.tuning import Case, prepare, verify_followup

IMPLEMENTATION = sha256(Path(__file__).read_bytes()).hexdigest()


def matching(key: int, *, rule: Literal["arrival", "topic", "format"] = "arrival"):
    # Two of four readers can preserve this customer's fields. Topic labels
    # are reliable for the common format but misleading for an older one.
    fields = {"key", "time"}
    rare = key % 10 == 9
    rows = [
        (key, not rare, {"key", "time", "cost"}),
        (key + 1, rare, {"time"}),
        (key + 2, not rare, {"time", "key"}),
        (key + 3, rare, {"key"}),
    ]
    if rule == "topic":
        rows.sort(key=lambda c: not c[1])
    elif rule == "format":
        rows.sort(key=lambda c: not fields.issubset(c[2]))
    return tuple(candidate for candidate, _, _ in rows[:2])


def quality(answer, case):
    key = case.value
    # Independent reference for this generated population. The first reader
    # is the only one that can also preserve an older optional cost column.
    return dict(
        misses=len({key, key + 2} - set(answer)), protected=int(key % 10 != 9 or key in answer)
    )


def reader():
    units = 0

    def fetch(key: int, *, page: Literal[1, 4, 8, "adaptive"] = 1):
        # Count rows transferred plus three units per storage call. A partial
        # last page is charged in full. Materialize a real prefix for comparison.
        nonlocal units
        wanted = 1 if key % 10 == 9 else 32
        width = min(8, wanted) if page == "adaptive" else page
        source = list(range(key, key + 48))
        rows = []
        work = 0
        for start in range(0, len(source), width):
            chunk = source[start : start + width]
            rows.extend(chunk)
            work += 3 + len(chunk)
            if len(rows) >= wanted:
                break
        units = work
        return rows[:wanted]

    def storage(answer, case):
        key = case.value
        reference = list(range(key, key + (1 if key % 10 == 9 else 32)))
        return dict(work=units, correct=int(answer == reference))

    return fetch, storage


def panel(base, rare=False):
    return [Case(base + 10 * i + (9 if rare else 0)) for i in range(8)]


def observe(target, cases, operation, measure, setting):
    return derive(
        target,
        [
            Observation(str(c.value), str(c.value), measure(operation(c.value, **setting), c))
            for c in cases
        ],
    )


def mixture(base):
    return panel(base) + panel(base, True)


def cycle(
    name,
    base,
    implementation,
    measure,
    objective,
    target,
    space,
    verification,
    controls,
    prior=None,
    sampling=panel,
):
    # All four cohorts are registered before opening any held-out result.
    dev = sampling(base + 100)
    check = sampling(base + 200)
    baseline = observe(target, sampling(base), implementation, measure, {})
    assert baseline.status == "shortfall" and objective == target.objective
    model = ImpactPolicy(
        uses=target.horizon,
        value_per_unit=1,
        compute_unit_cost=0.01,
        setup_cost=2,
        max_case_loss=0,
        controls=controls,
    )
    trial = prepare(
        implementation,
        dev,
        qualification=check,
        verification=verification,
        name=name,
        space=space,
        impact=model,
        objective=objective,
        measure=measure,
    )
    assert trial.plan["ready"]
    expected_cost = round(2 + trial.plan["maximum_calls"] * 0.01, 2)
    route = Alternative(
        demand=baseline.root,
        expires_at=120,
        offer=Offer(
            "study",
            "experiment",
            (digest([target.revision, name, space, prior]),),
            benefit=20,
            cost=expected_cost,
        ),
    )
    decision = compare(baseline, [route], now=10, available=4)
    assert decision.choice == "study"
    assert compare(baseline, [route], now=10, available=1).choice is None
    registered = digest(
        dict(
            implementation=IMPLEMENTATION,
            development=[c.value for c in dev],
            model=model.to_dict(),
            target=target.root,
            study=decision.root,
            prior=prior,
            space=space,
            qualification=[c.value for c in check],
            verification={k: [c.value for c in v] for k, v in verification.items()},
        )
    )
    result = trial.run()
    impact = result.impact
    assert impact is not None and not result.result.adopted
    assert impact["total_cost"] <= expected_cost
    summary = dict(
        study=name,
        registration=registered,
        prior=prior,
        observed=baseline.observed,
        gap=baseline.gap,
        maximum_calls=trial.plan["maximum_calls"],
        calls=result.result.resource_usage["compute_units"],
        review_cost=impact["total_cost"],
        impact_accepted=impact["accepted"],
        holds=[dict(row) for row in impact["reasons"]],
        panels={
            group: {
                name: dict(row["comparison"]["metrics"][objective.priorities[0]])
                for name, row in entries.items()
            }
            for group, entries in impact["panels"].items()
        },
        qualified=dict(result.config) if result.config else None,
        active=dict(result.fallback),
    )
    return summary, trial, result, baseline


def exercise():
    assert __debug__
    goal = Objective(minimize="misses", constraints=["protected == 1"])
    ranking = Target(
        owner="reader-service",
        purpose="matching",
        revision=digest("matching-v1"),
        baseline=digest("arrival"),
        objective=goal,
        desired=0,
        unit="missed-items",
        currency="USD",
        horizon=100,
        topic="ranking",
    )
    failed, _, _, _ = cycle(
        "old-format",
        0,
        matching,
        quality,
        goal,
        ranking,
        {"rule": ["arrival", "topic"]},
        {"ordinary": panel(300), "legacy": panel(400, True)},
        {},
    )
    assert failed["qualified"] is None and failed["active"] == {"rule": "arrival"}
    improved, _, _, _ = cycle(
        "preserve-fields",
        1000,
        matching,
        quality,
        goal,
        ranking,
        {"rule": ["arrival", "format"]},
        {"ordinary": panel(1300), "legacy": panel(1400, True)},
        {},
        digest(failed),
    )
    assert improved["qualified"] == {"rule": "format"}
    fetch, storage = reader()
    budget = Objective(minimize="work", constraints=["correct == 1"])
    retrieval = Target(
        owner="reader-service",
        purpose="retrieval",
        revision=digest("reader-v1"),
        baseline=digest("page-1"),
        objective=budget,
        desired=50,
        unit="read-work",
        currency="USD",
        horizon=100,
        topic="paging",
    )
    accepted, trial, result, need = cycle(
        "page-width",
        2000,
        fetch,
        storage,
        budget,
        retrieval,
        {"page": [1, 4, 8]},
        {"ordinary": panel(2300)},
        {"quartet": {"page": 4}},
    )
    assert accepted["qualified"] == {"page": 8}
    future = [Case(c.value, [c.value]) for c in panel(2400, True)]
    check = trial.prepare_followup(
        future,
        mode="fixed",
        budget=Budget(evaluations=3, compute_units=24),
        retain_measurements=True,
    )
    forecast = accepted["panels"]["ordinary"]["baseline"]["candidate"]
    monitoring = Alternative(
        demand=need.root,
        expires_at=200,
        offer=Offer("monitor", "experiment", (digest(accepted),), benefit=2, cost=0.24),
    )
    advisor = compare(need, [monitoring], now=100, available=1)
    window = Window(
        demand=need.root,
        selection=advisor.root,
        intervention=digest([retrieval.revision, accepted["qualified"], [c.value for c in future]]),
        start=110,
        end=150,
        scale=1,
        estimate=int(forecast),
    )
    registered = window.root
    observed = check.run()
    verify_followup(result.result, check.plan, observed, expected_root=observed["root"])
    assert not observed["accepted"] and not observed["deployment_authorized"]
    assert check.fixed_setting() == result.fallback
    metrics = observed["panels"]["all"]["baseline"]["comparison"]["metrics"]["work"]
    assert metrics["losses"] == metrics["n"] and metrics["candidate"].is_integer()
    # The full host receipt also commits to machine timing. Use the
    # reproducible measured contrast here for a portable demonstration.
    contrast = dict(
        before=metrics["baseline"],
        actual=metrics["candidate"],
        losses=metrics["losses"],
        additional_cost=observed["costs"]["additional"],
        calls=observed["resource_usage"]["compute_units"],
        bill=observed["costs"]["total"],
        active=dict(check.fixed_setting()),
    )
    adverse = Outcome(
        window=registered,
        evidence=digest(contrast),
        status="adverse",
        samples=metrics["n"],
        actual=int(metrics["candidate"]),
    )
    feedback = followup(
        need,
        [monitoring],
        advisor,
        window,
        adverse,
        now=150,
        expected_window=registered,
        expected_outcome=adverse.root,
    )
    assert feedback["primary_met"] and feedback["investigate"]
    # Use a new objective revision and disjoint data after the reversal.
    revised = replace(retrieval, revision=digest([retrieval.revision, "mixed", adverse.root]))
    recovery, _, _, _ = cycle(
        "respect-prefix",
        3000,
        fetch,
        storage,
        budget,
        revised,
        {"page": [1, 4, 8, "adaptive"]},
        {"mixed": mixture(3300)},
        {"quartet": {"page": 4}, "eight": {"page": 8}},
        adverse.root,
        mixture,
    )
    assert recovery["qualified"] == {"page": "adaptive"}
    return dict(
        schema="librsi.host-study/v1",
        implementation=IMPLEMENTATION,
        matching=[failed, improved],
        storage=[accepted, recovery],
        monitoring=contrast,
        review=feedback,
        deployed=False,
    )


if __name__ == "__main__":
    print(json.dumps(FrozenMap(exercise()).to_dict(), indent=2, sort_keys=True))
