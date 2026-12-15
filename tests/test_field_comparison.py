"""Generated common panels exercise accounting, matching and the one-family unit."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, TypedDict

import pytest

from librsi.exchange.conditions import fit
from librsi.exchange.field import (
    Arm,
    Clearance,
    Ledger,
    Observation,
    PairedComparison,
    PairedPanel,
    Registration,
    Screen,
)
from librsi.identity import canonical_json, digest

from .exchange_fixtures import NOW
from .test_exchange_field import DESIGN, _roster, _unexpected
from .test_exchange_field import ledger as ledger
from .test_exchange_field import source as source


class _Timing(TypedDict):
    started_at: int
    measured_at: int
    study_cost: int


FIELD = replace(DESIGN, alternatives=(*DESIGN.alternatives, "backup"))
WHEN = _Timing(started_at=NOW + 10, measured_at=NOW + 10, study_cost=1)


def _panel(source: dict[str, Any], i: int = 0) -> PairedPanel:
    return PairedPanel(
        groups=(digest(["group", i, 1]), digest(["group", i, 0])),
        workload=source["release"].package.workload,
        valuation=source["plan"].valuation,
        value_per_unit=100,
        horizon=FIELD.horizon,
        basis="generated",
    )


def _register(ledger: Ledger, source: dict[str, Any], *panels: PairedPanel) -> Registration:
    roster = [
        replace(f, panel=p.cohort, lineage=(*f.lineage, p.root))
        for f, p in zip(_roster(len(panels)), panels, strict=True)
    ]
    return ledger.register(FIELD, roster, **source)


def _arms(panel: PairedPanel) -> tuple[Arm, ...]:
    a, b = panel.groups
    return (
        Arm(method="current", pairs=((b, 0.2), (a, 0.1)), cost=3),
        Arm(method="reuse", pairs=((a, 0.8), (b, 0.4)), cost=2),
        Arm(method="prior", pairs=((b, 0.3), (a, 0.3)), cost=4),
        Arm(method="backup", pairs=((a, 0.5), (b, 0.11)), cost=6),
    )


def test_each_family_contributes_once_against_the_best_measured_control(
    ledger: Ledger, source: dict[str, Any], tmp_path: Path
) -> None:
    panels = [_panel(source, i) for i in range(200)]
    study = _register(ledger, source, *panels)
    by_key = {p.cohort: p for p in panels}
    comparison = PairedComparison(study, panels[::-1])
    pin = study.root
    approval = Clearance(
        registration=pin, authorization=digest("generated"), expires_at=FIELD.cutoff + 10
    )

    def observe(_: Registration, row: Screen) -> Observation:
        return comparison.reduce(row, _arms(by_key[row.family.panel]), **WHEN)

    report = ledger.run_each(pin, authorize=lambda _: approval, observe=observe, settle=_unexpected)
    assert report.decision == "hold" and report.reasons == ("unreviewed", "non_field")
    assert report.charge == 200 * (2 + 1 + 1)
    group = report.groups[0]
    assert group.capacity.families == 200 and group.held == group.missed == 100
    assert group.vs_local and group.vs_local.total == 100 * 62 - 200 * 2
    assert group.vs_blanket and group.vs_blanket.total == -100 * 62 - 200 * 2
    case = report.cases[0]
    outcome = case.observation.outcome
    # Gross transfer = 100 * (1.2 - .3) plus 3 avoided incumbent units.
    assert (outcome.benefit, outcome.cost, outcome.increment) == (93, 2, 62)
    assert {o.method: o.net for o in outcome.alternatives} == {
        "prior": 29,
        "backup": 28,
        "remote": None,
    }
    assert case.best_methods == ("prior",)
    assert (
        outcome.lineage == case.screen.family.lineage and outcome.facts == case.screen.family.facts
    )
    assert panels[0].groups[0] not in canonical_json(report.to_dict())
    assert Ledger(tmp_path / "private.sqlite").replay(pin, expected_report=report.root) == report


def test_receipt_fixes_raw_assignments_even_when_the_net_result_is_equal(
    ledger: Ledger, source: dict[str, Any]
) -> None:
    panel = _panel(source)
    assert PairedPanel.from_dict(panel.to_dict()).root == panel.root
    assert replace(panel, groups=panel.groups[::-1]).root == panel.root
    study = _register(ledger, source, panel)
    row = study.screens[0]
    reducer = PairedComparison(study, [panel])
    arms = _arms(panel)
    original = reducer.reduce(row, arms, **WHEN)
    reversed_order = [replace(Arm.from_dict(a.to_dict()), pairs=a.pairs[::-1]) for a in arms[::-1]]
    assert reducer.reduce(row, reversed_order, **WHEN) == original
    (a, x), (b, y) = arms[1].pairs
    swapped = replace(arms[1], pairs=((b, x), (a, y)))
    changed = reducer.reduce(row, (arms[0], swapped, *arms[2:]), **WHEN)
    assert changed.outcome == original.outcome and changed.receipt != original.receipt
    delayed = reducer.reduce(
        row, arms, started_at=NOW + 11, measured_at=FIELD.cutoff + 1, study_cost=9
    )
    assert delayed.study_cost == 9 and delayed.receipt != original.receipt


@pytest.mark.parametrize(("rate", "expected"), [(100, -4), (0, 1)])
def test_convert_once_over_the_measured_horizon_or_compare_costs_alone(
    ledger: Ledger, source: dict[str, Any], rate: int, expected: int
) -> None:
    panel = replace(_panel(source), value_per_unit=rate)
    study = _register(ledger, source, panel)
    comparison = PairedComparison(study, [panel])
    base, transfer, prior, backup = _arms(panel)
    a, b = panel.groups
    transfer = replace(transfer, pairs=((a, 0.125), (b, 0.125)))
    result = comparison.reduce(study.screens[0], (base, transfer, prior, backup), **WHEN)
    # Two half-credit contributions cancel exactly. The incumbent costs 3
    # and the transfer costs 2, so avoided operating expense is one unit.
    assert result.outcome.benefit is not None
    assert result.outcome.benefit - result.outcome.cost == expected
    assert result.outcome.increment == (-33 if rate else 1)


def test_failures_keep_full_charges_partial_results_and_unique_group_counts(
    ledger: Ledger, source: dict[str, Any]
) -> None:
    panel = _panel(source)
    study = _register(ledger, source, panel)
    reducer = PairedComparison(study, [panel])
    screen = study.screens[0]
    a, b = panel.groups
    base, transfer, prior, backup = _arms(panel)
    prior = replace(prior, pairs=((a, None), (b, 0.3)), breaches=(a,))
    partial = reducer.reduce(screen, (base, transfer, prior, backup), **WHEN)
    assert partial.outcome.increment is None and partial.outcome.increment_ceiling == 93 - 2 - 28
    transfer = replace(transfer, pairs=((a, None), (b, 0.4)), breaches=(a, b))
    result = reducer.reduce(screen, (base, transfer, prior, backup), censor="interrupted", **WHEN)
    outcome = result.outcome
    assert result.censor == "interrupted" and result.study_cost == 1
    assert outcome.cost == 2 and outcome.failures == 1 and outcome.breaches == 2
    assert outcome.increment is outcome.benefit is outcome.best_local is None
    assert {o.method: o.net for o in outcome.alternatives}["backup"] == 28
    base = replace(base, pairs=((a, 0.1), (b, None)))
    bad = reducer.reduce(screen, (base, transfer, prior, backup), **WHEN)
    assert bad.outcome.failures == 2 and all(o.net is None for o in bad.outcome.alternatives)


def test_different_units_missing_or_overlapping_panels_and_changed_lineage_are_rejected(
    ledger: Ledger, source: dict[str, Any]
) -> None:
    first = _panel(source)
    other = replace(_panel(source, 1), groups=(first.groups[0], digest("other")))
    overlap = _register(ledger, source, first, other)
    with pytest.raises(ValueError, match="overlapping"):
        PairedComparison(overlap, [first, other])
    with pytest.raises(ValueError, match="every registered"):
        PairedComparison(overlap, [first])
    for panel in (
        replace(first, workload=replace(first.workload, unit="percent")),
        replace(first, workload=replace(first.workload, features={"batch": 1})),
        replace(first, valuation=replace(first.valuation, definition="Revenue")),
        replace(first, horizon="Next quarter"),
    ):
        with pytest.raises(ValueError, match="workload, valuation or horizon"):
            PairedComparison(overlap, [panel, other])
    for panel in (replace(first, value_per_unit=99), replace(first, basis="simulated")):
        assert panel.cohort == first.cohort and panel.root != first.root
        with pytest.raises(ValueError, match="lineage"):
            PairedComparison(overlap, [panel, other])
    with pytest.raises(ValueError, match="repeated group"):
        replace(first, groups=first.groups * 2)
    with pytest.raises(ValueError, match="integer valuation"):
        replace(first, valuation=replace(first.valuation, type="bool", unit="bool"))
    with pytest.raises(ValueError, match="exact release"):
        PairedComparison(
            replace(overlap, plan=replace(overlap.plan, package=digest("other"))), [first, other]
        )


def test_only_exactly_matched_whole_panels_can_be_reduced(
    ledger: Ledger, source: dict[str, Any]
) -> None:
    panel = _panel(source)
    study = _register(ledger, source, panel)
    comparison = PairedComparison(study, [panel])
    row = study.screens[0]
    base, transfer, prior, backup = _arms(panel)
    a, b = panel.groups
    for last in (
        (),
        (transfer,),
        (replace(backup, method="remote"),),
        (replace(backup, pairs=((a, 0.2),)),),
        (replace(backup, pairs=((a, 0.2), ("wrong", 0.4))),),
        (replace(backup, pairs=((a, 1.1), (b, 0.1))),),
        (replace(backup, pairs=((a, 0.111), (b, 0.1))),),
    ):
        with pytest.raises(ValueError):
            comparison.reduce(row, (base, transfer, prior, *last), **WHEN)
    with pytest.raises(ValueError, match="repeated group"):
        replace(base, pairs=((a, 0.2), (a, 0.1)))
    with pytest.raises(ValueError, match="unknown group"):
        replace(base, breaches=("missing",))
    with pytest.raises(ValueError, match="exact registered"):
        comparison.reduce(replace(row, verdict="stale"), _arms(panel), **WHEN)
    with pytest.raises(ValueError, match="freezing"):
        comparison.reduce(row, _arms(panel), started_at=NOW, measured_at=NOW + 11, study_cost=1)


def test_minimization_has_the_opposite_sign_and_unchanged_is_always_available(
    ledger: Ledger, source: dict[str, Any]
) -> None:
    old = source["release"]
    package = replace(old.package, workload=replace(old.package.workload, direction="minimize"))
    release = replace(old, package=package, root=package.root(old.publisher))
    plan = replace(source["plan"], package=release.root)
    pin = plan.root
    training = [replace(r, plan=pin) for r in source["training"]]
    validation = [replace(r, plan=pin) for r in source["validation"]]
    result = fit(plan, training).validate(validation)
    inputs = dict(
        release=release,
        plan=plan,
        training=training,
        validation=validation,
        expected_report=result.root,
        expected_graph=result.compile().root,
    )
    panel = _panel(inputs)
    study = _register(ledger, inputs, panel)
    comparison = PairedComparison(study, [panel])
    adverse = comparison.reduce(study.screens[0], _arms(panel), **WHEN)
    assert adverse.outcome.best_local == 0 and adverse.outcome.increment == -89
