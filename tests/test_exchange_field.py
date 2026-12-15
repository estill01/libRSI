"""Local protocol checks. Even the recorded fixtures here are simulated hosts."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from examples.learn_transfer_conditions import (
    AXIS,
    EPOCH,
    context,
    experiment,
    family,
    measure,
    source_release,
)
from librsi.exchange.conditions import Feature, Local, Outcome, Plan, fit
from librsi.exchange.field import (
    Clearance,
    Design,
    Family,
    Ledger,
    Observation,
    Registration,
    capacity,
    project,
)
from librsi.exchange.portable import Input
from librsi.identity import digest

from .exchange_fixtures import NOW, release


def _roster(n: int = 200) -> list[Family]:
    return [
        Family(
            family=family(i),
            host="recipient",
            panel=digest(["panel", i]),
            lineage=(digest(["ancestor", i]),),
            consent=digest(["consent", i]),
            holdout=digest(["holdout", i]),
            population="pilot",
            stratum="small",
            facts=context(32 if i % 2 else 1),
            infeasible={"remote": "offline recipients"},
        )
        for i in range(3000, 3000 + n)
    ]


DESIGN = Design(
    populations=("pilot",),
    strata=("small",),
    alternatives=("prior", "remote"),
    horizon="One batch including setup, measurement and fallback",
    cutoff=NOW + 100,
    effect=48,
    per_family=5,
    budget=1000,
    max_censored=1,
)


@pytest.fixture(scope="module")
def source() -> dict[str, Any]:
    parent = release()
    plan = Plan(
        package=parent.root,
        features=(Feature(name="queries", contract=AXIS, values=(1, 32), cut=32),),
        valuation=Input(type="int", unit="credit", definition="Value per batch"),
        training=tuple(family(i) for i in range(80)),
        validation=tuple(family(i) for i in range(80, 160)),
        bound=100,
        screen_cost=1,
    )
    pin = plan.root
    rows = [
        Outcome(
            plan=pin,
            family=family(i),
            lineage=(digest(["ancestor", i]),),
            facts=context(32 if i % 2 else 1),
            started_at=NOW,
            measured_at=NOW + 1,
            benefit=90 if i % 2 else -90,
            cost=0,
            alternatives=(),
        )
        for i in range(160)
    ]
    report = fit(plan, rows[:80]).validate(rows[80:])
    return dict(
        release=parent,
        plan=plan,
        training=rows[:80],
        validation=rows[80:],
        expected_report=report.root,
        expected_graph=report.compile().root,
    )


@pytest.fixture
def ledger(tmp_path: Path) -> Ledger:
    return Ledger.create(tmp_path / "private.sqlite", clock=lambda: NOW + 10)


def _approve(study: Registration) -> Clearance:
    return Clearance(
        registration=study.root,
        authorization=digest(["authority", study.root]),
        expires_at=study.design.cutoff + 100,
        reviewer="outside",
        compatibility=digest(["review", study.root]),
    )


def _observe(study: Registration) -> list[Observation]:
    pin, plan = study.root, study.plan.root
    return [
        Observation(
            registration=pin,
            panel=screen.family.panel,
            receipt=digest(["measurement", screen.family.family]),
            basis="recorded",
            study_cost=1,
            outcome=Outcome(
                plan=plan,
                family=screen.family.family,
                lineage=screen.family.lineage,
                facts=screen.family.facts,
                started_at=NOW + 10,
                measured_at=NOW + 10,
                benefit=100 if screen.selected else -85,
                cost=2,
                alternatives=(
                    Local(method="prior", feasible=True, net=12),
                    Local(method="remote", feasible=False, net=1000),
                ),
            ),
        )
        for screen in study.screens
    ]


def _unexpected(*args: Any) -> Any:
    pytest.fail("unexpected access")


def test_registration_replays_source_and_rejects_cross_role_reuse(ledger, source):
    first, second = _roster(2)
    for pin in ({"expected_graph": digest(0)}, {"expected_report": digest(0)}):
        with pytest.raises(ValueError):
            ledger.register(DESIGN, [first], **(source | pin))
    change: dict[str, Any]
    for change in (
        {"panel": source["release"].package.evidence.cohort},
        {"family": source["training"][0].family},
        {"lineage": source["validation"][0].lineage},
        {"consent": first.consent},
        {"panel": first.holdout},
        {"lineage": (first.family,)},
    ):
        with pytest.raises(ValueError, match="reused"):
            ledger.register(DESIGN, [first, replace(second, **change)], **source)
    study = ledger.register(DESIGN, [first], **source)
    assert ledger.read(study.root) == study
    with pytest.raises(ValueError, match="already reserved"):
        ledger.register(replace(DESIGN, budget=900), [replace(second, panel=first.panel)], **source)


def test_empty_protected_cell_underpower_and_budget_stop_before_access(ledger, source):
    roster = _roster(10)
    design = replace(DESIGN, strata=("small", "absent"), budget=49)
    study = ledger.register(design, roster, **source)
    whole, absent, small = capacity(study)
    assert not absent.families and "support" in absent.reasons and "mix" in absent.reasons
    assert whole.required_effect == small.required_effect > design.effect
    assert {"budget", "power"} <= set(whole.reasons)
    with pytest.raises(PermissionError, match="infeasible"):
        ledger.run(study.root, authorize=_unexpected, observe=_unexpected)


def test_authorization_and_reviewer_are_bound_before_opening(ledger, source):
    study = ledger.register(DESIGN, _roster(), **source)
    approval = _approve(study)
    for change in (
        {"registration": digest(0)},
        {"expires_at": DESIGN.cutoff},
        {"reviewer": "recipient"},
        {"reviewer": study.release.organization},
    ):
        refused = replace(approval, **change)
        with pytest.raises(PermissionError):
            ledger.run(study.root, authorize=lambda _, r=refused: r, observe=_unexpected)
    with pytest.raises(PermissionError):
        ledger.run(study.root, authorize=lambda _: True, observe=_unexpected)
    report = ledger.run(
        study.root,
        authorize=lambda _: replace(approval, compatibility=None, reviewer=None),
        observe=_observe,
    )
    assert report.decision == "hold" and not report.scope and report.reasons == ("unreviewed",)


def test_sealed_panel_uses_strongest_feasible_local_and_replays_after_restart(
    ledger, source, tmp_path
):
    study = ledger.register(DESIGN, _roster(), **source)
    overall, protected = capacity(study)
    assert project(study.plan, DESIGN, {("pilot", "small"): (200, 100)}) == (overall, protected)
    # For K=4 and n=200 the simultaneous radius is 24 and power margin
    # is 18. One lost outcome can cost one more unit in the mean.
    assert overall.radius == 24
    assert overall.required_effect == protected.required_effect == 24 + 18 + 1 + 1
    assert not overall.reasons and overall.best_possible == 49
    report = ledger.run(study.root, authorize=_approve, observe=_observe)
    group = report.groups[0]
    assert report.decision == "narrow" and report.scope == ("pilot",)
    assert group.vs_local.total == 100 * (86 - 2) - 100 * 2
    assert group.vs_blanket.total == 100 * (99 - 2) - 100 * 2
    assert group.vs_local.lower == 41 - overall.radius
    assert group.vs_blanket.upper == 48 + overall.radius
    assert all(c.best_methods == ("prior",) for c in report.cases)
    assert report.charge == group.charge == 800
    assert group.losses == group.held == group.net_losses == 100
    assert group.missed == group.selected_losses == 0
    path = tmp_path / "private.sqlite"
    reopened = Ledger(path, clock=lambda: NOW + 11)
    assert reopened.replay(study.root, expected_report=report.root) == report
    with pytest.raises(PermissionError, match="opened"):
        reopened.run(study.root, authorize=_unexpected, observe=_unexpected)
    with sqlite3.connect(path) as db:
        db.execute(
            """UPDATE studies SET evidence=replace(evidence,'"study_cost":1','"study_cost":0')"""
        )
    with pytest.raises(ValueError, match="changed field evidence"):
        reopened.replay(study.root, expected_report=report.root)


def test_interrupted_access_is_spent_before_the_callback(ledger, source, tmp_path):
    study = ledger.register(DESIGN, _roster(), **source)
    reopened = Ledger(tmp_path / "private.sqlite", clock=lambda: NOW + 11)

    def interrupt(locked):
        assert reopened.read(study.root) == locked
        with pytest.raises(PermissionError, match="opened"):
            reopened.run(study.root, authorize=_unexpected, observe=_unexpected)
        raise RuntimeError("host interruption")

    with pytest.raises(RuntimeError, match="interruption"):
        ledger.run(study.root, authorize=_approve, observe=interrupt)
    with pytest.raises(PermissionError, match="opened"):
        reopened.run(study.root, authorize=_unexpected, observe=_unexpected)


def test_protected_loss_cannot_be_pooled_away(ledger, source):
    design = replace(
        DESIGN, populations=("pilot", "other"), strata=("small", "rare"), budget=5 * 4 * 250
    )
    roster = [
        replace(
            f,
            population="pilot" if i < 500 else "other",
            stratum="rare" if i % 500 < 250 else "small",
        )
        for i, f in enumerate(_roster(1000))
    ]
    study = ledger.register(design, roster, **source)

    def observe(locked):
        rows = _observe(locked)
        for i, screen in enumerate(locked.screens):
            if screen.family.population == "other" and screen.family.stratum == "rare":
                rows[i] = replace(
                    rows[i],
                    outcome=replace(rows[i].outcome, benefit=-85 if screen.selected else 100),
                )
        return rows

    report = ledger.run(study.root, authorize=_approve, observe=observe)
    assert report.decision == "narrow" and report.scope == ("pilot",)
    rare = next(
        g
        for g in report.groups
        if g.capacity.population == "other" and g.capacity.stratum == "rare"
    )
    assert rare.decision == "retire"
    assert rare.missed == rare.selected_losses == 125
    assert sum(c.missed for c in report.cases) == 125


@pytest.mark.parametrize(
    "alter",
    [
        lambda rows: rows[1:],
        lambda rows: [replace(rows[0], receipt=rows[1].receipt), *rows[1:]],
        lambda rows: [replace(rows[0], panel=rows[1].panel), *rows[1:]],
        lambda rows: [
            replace(rows[0], outcome=replace(rows[0].outcome, alternatives=())),
            *rows[1:],
        ],
        lambda rows: [
            replace(rows[0], outcome=replace(rows[0].outcome, started_at=NOW)),
            *rows[1:],
        ],
    ],
)
def test_missing_swapped_or_preopened_measurements_are_rejected(ledger, source, alter: Callable):
    study = ledger.register(DESIGN, _roster(), **source)
    with pytest.raises(ValueError):
        ledger.run(study.root, authorize=_approve, observe=lambda s: alter(_observe(s)))
    with pytest.raises(PermissionError, match="opened"):
        ledger.run(study.root, authorize=_approve, observe=_unexpected)


def test_late_failure_and_unknown_local_keep_adverse_endpoints_and_costs(tmp_path, source):
    ticks = iter((NOW + 2, NOW + 10, DESIGN.cutoff + 1))
    ledger = Ledger.create(tmp_path / "study.db", clock=lambda: next(ticks))
    roster = _roster()
    roster[1] = replace(
        roster[1], facts={"queries": replace(context(32)["queries"], status="forecast")}
    )
    study = ledger.register(DESIGN, roster, **source)
    assert len([s for s in study.screens if s.verdict == "forecast" and not s.selected]) == 1

    def observe(locked):
        rows = _observe(locked)
        selected = [i for i, s in enumerate(locked.screens) if s.selected]
        i, j, k = selected[:3]
        missing = replace(rows[i].outcome.alternatives[0], net=None)
        rows[i] = replace(
            rows[i],
            outcome=replace(
                rows[i].outcome, alternatives=(missing, rows[i].outcome.alternatives[1])
            ),
        )
        rows[j] = replace(
            rows[j], outcome=replace(rows[j].outcome, measured_at=DESIGN.cutoff + 1, benefit=-85)
        )
        rows[k] = replace(
            rows[k], outcome=replace(rows[k].outcome, failures=1), censor="host stopped"
        )
        return rows

    report = ledger.run(study.root, authorize=_approve, observe=observe)
    group = report.groups[0]
    assert report.decision == "hold" and group.reasons == ("excess_censoring", "failure")
    assert group.censored == 3 and group.failures == 1 and group.held == 101
    assert group.selected_losses == 1 and group.losses == 102
    assert group.vs_local is not None and group.vs_blanket is not None
    assert group.vs_local.total is None and group.vs_blanket.total is not None
    observed = 96 * 86 - 2 * 200
    assert group.vs_local.lower == (observed - 300) // 200 - group.capacity.radius
    assert group.vs_local.upper == -((-observed - 300) // 200) + group.capacity.radius
    assert report.charge == 800
    unknown = [c for c in report.cases if c.increment is None]
    assert [c.issues for c in unknown] == [("incomplete",), ("late",), ("censored", "failure")]
    assert unknown[0].best_methods == ()


@pytest.mark.parametrize(
    ("attribute", "expected"), [("breaches", "retire"), ("benefit", "hold"), ("cost", "hold")]
)
def test_unsafe_overrun_and_out_of_range_values_stay_visible(ledger, source, attribute, expected):
    study = ledger.register(DESIGN, _roster(), **source)

    def observe(locked):
        rows = _observe(locked)
        change = {"breaches": 1, "benefit": 116, "cost": 10}
        edit: dict[str, Any] = {attribute: change[attribute]}
        rows[0] = replace(rows[0], outcome=replace(rows[0].outcome, **edit))
        return rows

    report = ledger.run(study.root, authorize=_approve, observe=observe)
    assert report.decision == expected and not report.scope
    if attribute == "breaches":
        assert report.groups[0].breaches == 1 and "breach" in report.groups[0].reasons
    else:
        assert report.groups[0].vs_local is None
        if attribute == "cost":
            assert report.charge == 808 and "cost_overrun" in report.reasons
        else:
            assert report.cases[0].increment == 102 and "outside_bound" in report.reasons


def test_uncertain_contrast_holds_despite_positive_point_estimate(ledger, source):
    study = ledger.register(DESIGN, _roster(), **source)

    def observe(locked):
        return [
            replace(row, outcome=replace(row.outcome, benefit=24)) if s.selected else row
            for row, s in zip(_observe(locked), locked.screens, strict=True)
        ]

    report = ledger.run(study.root, authorize=_approve, observe=observe)
    group = report.groups[0]
    assert report.decision == "hold" and group.reasons == ("uncertain_benefit",)
    assert group.vs_local.total == 600 and group.vs_local.lower < 0 < group.vs_local.upper


def test_worked_generated_lookup_study_cannot_grant_scope(tmp_path):
    """Reproduce the original example, then open previously unmeasured seed commitments."""
    parent = source_release()
    original = experiment(parent)
    plan = original.fit.plan
    plan_root = plan.root

    def outcome(seed, started, lineage):
        n = 32 if seed % 2 else 1
        counts = measure(seed, n)
        return Outcome(
            plan=plan_root,
            family=family(seed),
            lineage=lineage or (counts.panel,),
            facts=context(n),
            started_at=started,
            measured_at=started + 1,
            benefit=counts.linear - counts.lookups,
            cost=counts.build + counts.verification,
            alternatives=(
                Local(method="binary", feasible=True, net=counts.linear - counts.binary),
            ),
        )

    design = replace(
        DESIGN,
        alternatives=("binary",),
        cutoff=EPOCH + 100,
        per_family=66,
        budget=320 * 66,
        effect=55,
        max_censored=0,
    )
    ticks = iter((EPOCH + 5, EPOCH + 6, EPOCH + 7))
    ledger = Ledger.create(tmp_path / "generated.sqlite", clock=lambda: next(ticks))
    roster = [replace(f, infeasible={}) for f in _roster(320)]
    seeds = {item.family: i for i, item in enumerate(roster, 3000)}
    study = ledger.register(
        design,
        roster,
        release=parent,
        plan=plan,
        training=[outcome(i, EPOCH + 1, None) for i in range(1000, 1128)],
        validation=[outcome(i, EPOCH + 3, None) for i in range(2000, 2128)],
        expected_report=original.root,
        expected_graph=original.compile().root,
    )

    def observe(locked):
        pin = locked.root
        return [
            Observation(
                registration=pin,
                panel=s.family.panel,
                receipt=digest(["receipt", s.family.panel]),
                basis="generated",
                study_cost=0,
                outcome=outcome(seeds[s.family.family], EPOCH + 6, s.family.lineage),
            )
            for s in locked.screens
        ]

    report = ledger.run(study.root, authorize=_approve, observe=observe)
    group = report.groups[0]
    assert group.vs_local is not None and group.vs_blanket is not None
    assert group.vs_local.lower > 0 and group.vs_blanket.lower > 0
    assert group.held == group.losses == 160 and report.charge == 21120
    assert report.decision == "hold" and report.scope == () and report.reasons == ("non_field",)


def test_measurement_receipts_cannot_become_new_holdouts_or_new_observations(ledger, source):
    roster = _roster(400)
    first = ledger.register(DESIGN, roster[:200], **source)
    receipt = (
        ledger.run(first.root, authorize=_approve, observe=_observe).cases[0].observation.receipt
    )
    with pytest.raises(ValueError, match="already reserved"):
        ledger.register(DESIGN, [replace(roster[200], holdout=receipt)], **source)
    second = ledger.register(DESIGN, roster[200:], **source)

    def reuse(study):
        rows = _observe(study)
        return [replace(rows[0], receipt=receipt), *rows[1:]]

    with pytest.raises(ValueError, match="measurement receipt already reserved"):
        ledger.run(second.root, authorize=_approve, observe=reuse)


def test_frozen_registration_rejects_receipt_aliases_and_changed_local_document(
    ledger, source, tmp_path
):
    roster = _roster()
    with pytest.raises(ValueError, match="source and replication hosts"):
        ledger.register(DESIGN, [replace(roster[0], host=source["release"].organization)], **source)
    study = ledger.register(DESIGN, roster, **source)
    with pytest.raises(PermissionError, match="separate from enrollment"):
        ledger.run(
            study.root,
            authorize=lambda s: replace(_approve(s), authorization=roster[0].consent),
            observe=_unexpected,
        )
    with sqlite3.connect(tmp_path / "private.sqlite") as db:
        db.execute(
            """UPDATE studies SET registration=replace(registration,'"effect":48','"effect":49')"""
        )
    with pytest.raises(ValueError, match="changed registration"):
        ledger.run(study.root, authorize=_unexpected, observe=_unexpected)


def test_pre_enrollment_projection_exposes_infeasible_mix_and_exact_power_threshold(source):
    plan = source["plan"]
    cell = ("pilot", "small")
    for counts in [(0, 1), (True, 1), (200, 201), (4097, 0)]:
        with pytest.raises(ValueError):
            project(plan, DESIGN, {cell: counts})
    with pytest.raises(ValueError, match="declared"):
        project(plan, DESIGN, {("unknown", "small"): (200, 100)})
    assert project(plan, DESIGN, {cell: (200, 200)})[0].reasons == ("mix",)
    low = project(plan, replace(DESIGN, effect=43), {cell: (200, 100)})
    enough = project(plan, replace(DESIGN, effect=44), {cell: (200, 100)})
    assert all(group.reasons == ("power",) for group in low)
    assert all(group.reasons == () for group in enough)


def test_one_simulated_observation_blocks_scope_even_with_a_recorded_source(ledger, source):
    study = ledger.register(DESIGN, _roster(), **source)

    def mixed(locked):
        rows = _observe(locked)
        index = next(i for i, s in enumerate(locked.screens) if not s.selected)
        original = rows[index].outcome
        prior, remote = original.alternatives
        tied = replace(original, alternatives=(replace(prior, net=0), remote))
        rows[index] = replace(rows[index], basis="simulated", outcome=tied)
        return rows

    report = ledger.run(study.root, authorize=_approve, observe=mixed)
    simulated = next(c for c in report.cases if c.observation.basis == "simulated")
    assert simulated.best_methods == ("current", "prior")
    assert simulated.increment == -87
    assert all(g.decision == "clears_thresholds" for g in report.groups)
    assert report.decision == "hold" and not report.scope and report.reasons == ("non_field",)
