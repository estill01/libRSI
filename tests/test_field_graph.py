"""Generated controls for a refined graph, its private roster and bounded source."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from examples.learn_transfer_conditions import context
from examples.portable_knowledge import observations, screen
from librsi.exchange.conditions import Feature, Local, Outcome, fit
from librsi.exchange.field import (
    Clearance,
    Family,
    Ledger,
    Observation,
    Registration,
    Screen,
    capacity,
)
from librsi.exchange.field._analysis import _case
from librsi.exchange.portable import Fact, Input, Knowledge, evaluate
from librsi.identity import digest

from .exchange_fixtures import NOW
from .test_exchange_field import DESIGN, _observe, _roster, _unexpected
from .test_exchange_field import source as source


def _refine(source: dict[str, Any], base: Knowledge) -> dict[str, Any]:
    plan = replace(source["plan"], base_root=base.root)
    pin = plan.root
    training = [replace(r, plan=pin) for r in source["training"]]
    validation = [replace(r, plan=pin) for r in source["validation"]]
    report = fit(plan, training).validate(validation)
    return dict(
        release=source["release"],
        plan=plan,
        base=base,
        training=training,
        validation=validation,
        expected_report=report.root,
        expected_graph=report.compile(base=base).root,
    )


def _clearance(study: Registration) -> Clearance:
    return Clearance(
        registration=study.root, authorization=digest("preexisting"), expires_at=DESIGN.cutoff + 100
    )


def _wide_roster() -> list[Family]:
    # Seven independent base inputs. Only the eighth is a learned feature.
    facts = observations(jobs=1000, avoided=600, full=50, scan=8, setup=2000)
    observed = dict(facts, avoided=replace(facts["avoided"], status="observed"))
    roster = [replace(f, facts={**f.facts, **observed}) for f in _roster()]
    # Put some held families on the learned branch. The original constraints
    # must still hold them back, even with a favorable learned feature.
    for index, original in (
        (0, facts),
        (2, dict(observed, protected=replace(observed["protected"], value=True))),
        (4, {name: fact for name, fact in observed.items() if name != "setup"}),
        (6, dict(observed, jobs=replace(observed["jobs"], expires_at=DESIGN.cutoff))),
        (8, dict(observed, scan=replace(observed["scan"], value=100))),
    ):
        roster[index] = replace(roster[index], facts={**context(32), **original})
    roster[10] = replace(roster[10], facts=observed)
    return roster


def _reading(study: Registration, screen: Screen, pin: str, plan_pin: str) -> Observation:
    family = screen.family
    return Observation(
        registration=pin,
        panel=family.panel,
        receipt=digest(["synthetic", family.family]),
        basis="generated",
        study_cost=1,
        outcome=Outcome(
            plan=plan_pin,
            family=family.family,
            lineage=family.lineage,
            facts=family.outcome_facts(study.plan),
            started_at=NOW + 10,
            measured_at=NOW + 10,
            benefit=0,
            cost=0,
            alternatives=(
                Local(method="prior", feasible=True, net=0),
                Local(method="remote", feasible=False, net=None),
            ),
        ),
    )


def test_full_base_screen_frozen_feature_projection_and_replay(
    tmp_path: Path, source: dict[str, Any]
) -> None:
    base = screen(source["release"].root)
    inputs = _refine(source, base)
    roster = _wide_roster()
    path = tmp_path / "graph.sqlite"
    ledger = Ledger.create(path, clock=lambda: NOW + 10)
    study = ledger.register(DESIGN, roster, **inputs)
    pin, plan_pin = study.root, study.plan.root
    assert Ledger(path).read(pin) == study
    assert all(group.selected == 100 and not group.reasons for group in capacity(study))
    by_id = {s.family.family: s for s in study.screens}
    assert [by_id[roster[i].family].verdict for i in range(0, 11, 2)] == [
        "forecast",
        "inapplicable",
        "unresolved",
        "stale",
        "violated",
        "unresolved",
    ]
    approved = by_id[roster[1].family]
    assert approved.selected and len(approved.family.facts) == 8
    assert not by_id[roster[12].family].selected
    assert not roster[10].outcome_facts(study.plan)
    assert approved.family.outcome_facts(study.plan) == roster[2].outcome_facts(study.plan)
    graph = fit(study.plan, inputs["training"]).validate(inputs["validation"]).compile(base=base)
    receipt = evaluate(graph, roster[1].facts, release=study.release, now=DESIGN.cutoff)
    assert receipt.root == approved.receipt
    # Revisions matter even when all values, feature projections and verdicts agree.
    changed = replace(Fact.from_dict(roster[1].facts["full"]), revision="later")
    edited = replace(roster[1], facts={**roster[1].facts, "full": changed})
    assert edited.outcome_facts(study.plan) == roster[1].outcome_facts(study.plan)
    assert (
        evaluate(graph, edited.facts, release=study.release, now=DESIGN.cutoff).root != receipt.root
    )
    screens = tuple(replace(s, family=edited) if s == approved else s for s in study.screens)
    assert replace(study, screens=screens).root != pin
    clearance = _clearance(study)
    report = ledger.run_each(
        pin,
        authorize=lambda _: clearance,
        observe=lambda s, row: _reading(s, row, pin, plan_pin),
        settle=_unexpected,
    )
    assert report.decision == "hold" and report.reasons == ("unreviewed", "non_field")
    assert all(
        c.observation.outcome.facts.keys() == c.screen.family.facts.keys() & {"queries"}
        for c in report.cases
    )
    assert Ledger(path).replay(pin, expected_report=report.root) == report


def test_projected_inputs_cannot_be_rebound_dropped_or_partially_padded(
    tmp_path: Path, source: dict[str, Any]
) -> None:
    inputs = _refine(source, screen(source["release"].root))
    roster = _wide_roster()
    ledger = Ledger.create(tmp_path / "inputs.sqlite", clock=lambda: NOW + 10)
    with pytest.raises(ValueError, match="declared"):
        rogue = replace(roster[0], facts={**roster[0].facts, "unknown": roster[0].facts["full"]})
        ledger.register(DESIGN, [rogue], **inputs)
    study = ledger.register(DESIGN, roster, **inputs)
    pin, plan_pin = study.root, study.plan.root
    rows = [_reading(study, s, pin, plan_pin) for s in study.screens]
    i = next(i for i, s in enumerate(study.screens) if s.selected)
    row, family = rows[i], study.screens[i].family
    with pytest.raises(ValueError, match="prespecified"):
        replace(row.outcome, facts=family.facts)
    for changed in ({}, context(1), {**context(32), "full": family.facts["full"]}):
        altered = replace(row, outcome=replace(row.outcome, facts=changed))
        with pytest.raises(ValueError, match="facts"):
            _case(study, study.screens[i], altered)
    # Revisions alone are enough to reject a returned measurement at collection.
    bad = {"queries": replace(context(32)["queries"], revision="later")}
    rows[i] = replace(row, outcome=replace(row.outcome, facts=bad))
    with pytest.raises(ValueError, match="facts"):
        ledger.run(pin, authorize=_clearance, observe=lambda _: rows)
    with pytest.raises(PermissionError, match="opened"):
        ledger.run(pin, authorize=_unexpected, observe=_unexpected)


def test_portable_input_limit_does_not_expand_the_search_or_outcome(source: dict[str, Any]) -> None:
    flag = Input(type="bool", unit="bool", definition="Applicable")
    fact = Fact(
        unit="bool", definition=flag.definition, value=True, revision="v1", status="observed"
    )
    family = replace(_roster(1)[0], facts={**context(32), **{f"f{i}": fact for i in range(31)}})
    assert len(Family.from_dict(family.to_dict()).facts) == 32
    with pytest.raises(ValueError, match="32"):
        replace(family, facts={**family.facts, "extra": fact})
    features = tuple(Feature(name=f"f{i}", contract=flag, values=(False, True)) for i in range(3))
    original = source["plan"]
    plan = replace(original, features=(*original.features, *features[:2]))
    projection = family.outcome_facts(plan)
    assert projection.keys() == {"queries", "f0", "f1"}
    assert replace(source["training"][0], facts=projection).facts == projection
    with pytest.raises(ValueError, match="three features"):
        replace(original, features=(*original.features, *features))
    with pytest.raises(ValueError, match="prespecified"):
        replace(source["training"][0], facts={**projection, "f2": fact})


def test_legacy_study_with_all_base_facts_in_outcome_keeps_its_pins(
    tmp_path: Path, source: dict[str, Any]
) -> None:
    base = Knowledge.from_dict(
        dict(
            schema=1,
            version=1,
            package=source["release"].root,
            inputs={"current": dict(type="bool", unit="bool", definition="Data up to date")},
            nodes={"allowed": ["eq", "current", True]},
            claims=[
                dict(
                    id="current-check",
                    kind="requirement",
                    node="allowed",
                    statement="Data up to date",
                )
            ],
        )
    )
    current = Fact(
        value=True, unit="bool", definition="Data up to date", status="observed", revision="v1"
    )
    roster = [replace(f, facts={**f.facts, "current": current}) for f in _roster()]
    path = tmp_path / "legacy.sqlite"
    ledger = Ledger.create(path, clock=lambda: NOW + 10)
    study = ledger.register(DESIGN, roster, **_refine(source, base))
    # Fixed against the original v1 implementation before widening the field roster.
    assert study.root == "852dba077bbac60919183e98592d9f4f3b4e6e9bdb8d23eaa07f95e4fbf923f6"
    report = ledger.run(
        study.root,
        authorize=_clearance,
        observe=lambda s: [replace(o, basis="generated") for o in _observe(s)],
    )
    assert report.root == "d73abd0ffc61632bc9abbc3f9a8e34562023d85a085f7a6c1160db7c44823c39"
    assert Ledger(path).replay(study.root, expected_report=report.root) == report
