"""Local applicability studies retain adverse evidence and reserve independent families."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from examples.learn_transfer_conditions import EPOCH, context, experiment, source_release
from examples.portable_knowledge import observations, screen
from librsi.exchange.conditions import (
    Branch,
    Feature,
    Local,
    Outcome,
    Plan,
    fit,
    from_decision,
    inspect_condition,
    replay_study,
)
from librsi.exchange.portable import Fact, Input, Knowledge, evaluate, replay
from librsi.exchange.recipient import Alternative, Candidate, Policy, compare
from librsi.identity import digest

from .exchange_fixtures import DESTINATION, NOW, evidence, profile, release

ACTIVE = Input(type="bool", unit="bool", definition="Complete audit available before selection")
SIZE = Input(type="int", unit="job", definition="Jobs in the batch")


def _plan(**kwargs: Any) -> Plan:
    return replace(
        Plan(
            package=release().root,
            features=(
                Feature(name="active", contract=ACTIVE, values=(False, True)),
                Feature(name="size", contract=SIZE, values=(1, 32), cut=32),
            ),
            valuation=Input(
                type="int", unit="ms", definition="Elapsed time avoided over one batch"
            ),
            training=tuple(digest(["first", i]) for i in range(160)),
            validation=tuple(digest(["last", i]) for i in range(160)),
            bound=100,
            min_families=12,
            max_shift_ppm=100_000,
        ),
        **kwargs,
    )


def _facts(active: bool, size: int) -> dict[str, Fact]:
    return {
        "active": Fact(
            value=active,
            unit="bool",
            definition=ACTIVE.definition,
            status="observed",
            revision="v1",
        ),
        "size": Fact(
            value=size, unit="job", definition=SIZE.definition, status="observed", revision="v1"
        ),
    }


def _rows(plan: Plan, *, holdout: bool = False) -> list[Outcome]:
    pin = plan.root
    roster = plan.validation if holdout else plan.training
    return [
        Outcome(
            plan=pin,
            family=family,
            lineage=(digest(["ancestor", family]),),
            facts=_facts(i % 2 == 0, 1 if i % 4 < 2 else 32),
            started_at=NOW,
            measured_at=NOW + 10,
            benefit=110 if i % 2 == 0 else -70,
            cost=8,
            alternatives=(
                Local(method="allowed", feasible=True, net=12),
                Local(method="costly", feasible=False, net=1000),
                Local(method="worse", feasible=True, net=-10),
            ),
        )
        for i, family in enumerate(roster)
    ]


def test_controlled_measurement_learns_the_crossover_and_abstains_between_observations() -> None:
    parent = source_release()
    report = experiment(parent)
    assert report.qualified and report.shift_ppm == 0
    split = report.validation.splits[0]
    assert split.upper and split.feature == "queries"
    assert split.inside.families == split.outside.families == 64
    assert split.inside.lower > 0 and split.outside.upper < 0
    assert split.outside.negative == 64
    graph = report.compile(version=2)
    assert graph.package == parent.root and graph.version == 2
    assert inspect_condition(report.fit.plan, graph, version=2) == Branch("queries", True)
    with pytest.raises(ValueError, match="exact"):
        inspect_condition(report.fit.plan, graph)
    for n, expected in ((32, "clear"), (1, "violated"), (16, "inapplicable")):
        facts = context(n)
        receipt = evaluate(graph, facts, release=parent, now=EPOCH + 10)
        assert receipt.verdict == expected
        assert replay(graph, facts, receipt, release=parent, now=EPOCH + 10)


def test_selection_accounts_for_cost_and_local_competition_and_is_reproducible() -> None:
    plan = _plan()
    first, last = _rows(plan), _rows(plan, holdout=True)
    assert Plan.from_dict(plan.to_dict()).root == plan.root
    assert Outcome.from_dict(first[0].to_dict()) == first[0]
    trained = fit(plan, first)
    choice = trained.selected
    assert choice and choice.feature == "active" and choice.upper
    assert choice.inside.mean == 90 and choice.outside.mean == -90
    assert choice.inside.best_local == 12 * 80 and choice.inside.cost == 8 * 80
    assert choice.inside.lower > 0 > choice.outside.upper
    assert len(trained.training.splits) == 4
    report = trained.validate(last)
    assert report.qualified and len(report.validation.splits) == 1
    assert fit(plan, first[::-1]).validate(last[::-1]).root == report.root
    assert report.to_dict()["validation"]["overall"]["negative"] == 80
    graph = report.compile()
    assert plan.training[0].encode() not in graph.to_bytes()
    assert plan.validation[0].encode() not in graph.to_bytes()
    assert b"best_local" not in graph.to_bytes()
    assert b"ms" in graph.to_bytes()
    assert evaluate(graph, _facts(True, 1), release=release(), now=NOW).verdict == "clear"
    assert evaluate(graph, _facts(False, 1), release=release(), now=NOW).verdict == "violated"
    assert evaluate(graph, _facts(True, 16), release=release(), now=NOW).verdict == "inapplicable"
    assert evaluate(graph, {}, release=release(), now=NOW).verdict == "unresolved"
    wrong = _facts(True, 32)
    wrong["size"] = replace(wrong["size"], definition="Jobs that completed")
    assert evaluate(graph, wrong, release=release(), now=NOW).verdict == "inapplicable"
    # Ignoring prospective costs would qualify this arm.
    expensive = [replace(row, cost=98) if i % 2 == 0 else row for i, row in enumerate(first)]
    assert fit(plan, expensive).selected is None


def test_no_search_on_holdout_even_when_another_feature_would_fit() -> None:
    plan = _plan()
    trained = fit(plan, _rows(plan))
    changed = [
        replace(r, benefit=110 if i % 4 < 2 else -70)
        for i, r in enumerate(_rows(plan, holdout=True))
    ]
    report = trained.validate(changed)
    assert not report.qualified and "uncertain_contrast" in report.reasons
    assert not replay_study(plan, _rows(plan), changed, expected_root=report.root).qualified
    assert [s.feature for s in report.validation.splits] == ["active"]
    with pytest.raises(PermissionError, match="independent"):
        report.compile()
    # A uniform positive effect alone gives no evidence for a context split.
    uniform = fit(plan, [replace(row, benefit=110) for row in _rows(plan)])
    assert uniform.selected is None
    with pytest.raises(ValueError, match="preserve"):
        uniform.validate(changed)


def test_lineage_prespecified_rosters_and_outcome_bounds() -> None:
    plan = _plan()
    training, holdout = _rows(plan), _rows(plan, holdout=True)
    trained = fit(plan, training)
    with pytest.raises(ValueError, match="disjoint"):
        replace(plan, validation=(plan.training[0],))
    with pytest.raises(ValueError, match="every prespecified"):
        fit(plan, training[:-1])
    with pytest.raises(ValueError, match="roster"):
        trained.validate(training)
    with pytest.raises(ValueError, match="lineage"):
        trained.validate([replace(holdout[0], lineage=training[0].lineage), *holdout[1:]])
    with pytest.raises(ValueError, match="lineage"):
        fit(plan, [replace(training[0], lineage=(training[1].family,)), *training[1:]])
    with pytest.raises(ValueError, match="another plan"):
        trained.validate([replace(holdout[0], plan=digest("other")), *holdout[1:]])
    with pytest.raises(ValueError, match="exceeds"):
        fit(plan, [replace(training[0], benefit=121), *training[1:]])
    with pytest.raises(ValueError, match="undeclared"):
        fit(plan, [replace(training[0], facts={"label": _facts(True, 1)["size"]}), *training[1:]])


def test_sparse_unsupported_or_shifted_contexts_do_not_transfer() -> None:
    plan = _plan()
    trained = fit(plan, _rows(plan))
    holdout = _rows(plan, holdout=True)
    changed = [
        replace(r, facts=_facts(i % 2 == 0, 32)) if i % 8 in (0, 1) else r
        for i, r in enumerate(holdout)
    ]
    report = trained.validate(changed)
    assert report.reasons == ("context_shift",) and report.shift_ppm == 250_000
    sparse = [
        replace(r, facts=_facts(i % 2 == 0, 32)) if i % 4 < 2 else r for i, r in enumerate(holdout)
    ]
    assert "sparse" in trained.validate(sparse).reasons
    with pytest.raises(PermissionError):
        report.compile()


def test_unknown_contexts_remain_visible_including_adverse_results() -> None:
    plan = _plan(max_unmapped=4)
    rows = _rows(plan)
    facts = _facts(True, 1)
    rows[0] = replace(rows[0], facts={})
    rows[2] = replace(rows[2], facts={**facts, "size": replace(facts["size"], expires_at=NOW)})
    rows[4] = replace(rows[4], facts={**facts, "size": replace(facts["size"], status="forecast")})
    rows[6] = replace(rows[6], facts=_facts(True, 30))
    trained = fit(plan, rows)
    assert trained.selected is not None
    assert trained.training.unmapped.families == 4 and trained.training.overall.families == 160
    assert trained.training.issues == {
        "missing": 2,
        "expired": 1,
        "forecast": 1,
        "outside_domain": 1,
    }
    rows[0] = replace(rows[0], breaches=1)
    unsafe = fit(plan, rows)
    assert unsafe.selected is None and unsafe.training.unmapped.breaches == 1
    assert all("unmapped_adverse" in s.reasons for s in unsafe.training.splits)
    rows[8] = replace(rows[8], facts={**facts, "size": replace(facts["size"], value=True)})
    assert all("unmapped" in s.reasons for s in fit(plan, rows).training.splits)


def test_missing_comparators_and_failures_cannot_be_dropped_or_count_as_wins() -> None:
    plan = _plan()
    trained = fit(plan, _rows(plan))
    rows = _rows(plan, holdout=True)
    rows[0] = replace(rows[0], failures=1)
    rows[2] = replace(rows[2], benefit=None)
    rows[4] = replace(rows[4], breaches=1)
    rows[6] = replace(rows[6], alternatives=(Local(method="pending", feasible=True, net=None),))
    report = trained.validate(rows)
    assert set(report.reasons) >= {"failures", "breaches", "unmeasured"}
    assert report.validation.splits[0].inside.unmeasured == 3
    assert report.validation.splits[0].inside.mean is None
    assert report.validation.splits[0].inside.cost == 8 * 80
    assert rows[6].increment is None
    with pytest.raises(PermissionError):
        report.compile()


def test_prespecified_types_and_domain_limits() -> None:
    plan = _plan()
    with pytest.raises(ValueError):
        Feature(name="flag", contract=ACTIVE, values=(0, 1))
    with pytest.raises(ValueError):
        Feature(name="size", contract=SIZE, values=(True, 2), cut=2)
    with pytest.raises(ValueError, match="separate"):
        Feature(name="size", contract=SIZE, values=(2, 4), cut=2)
    with pytest.raises(ValueError, match="repeated feature"):
        replace(plan, features=(plan.features[0],) * 2)
    with pytest.raises(ValueError, match="eight"):
        replace(
            plan,
            features=(*plan.features, Feature(name="days", contract=SIZE, values=(1, 2, 3), cut=2)),
        )


def test_recipient_binding_requires_observed_net_values_on_a_common_panel() -> None:
    parent = release()
    facts = observations(jobs=1000, avoided=600, full=50, scan=8, setup=2000)
    graph = screen(parent.root)
    candidate = Candidate(
        knowledge=graph,
        expected_root=graph.root,
        facts=facts,
        success_probability=0.8,
    )
    settings = profile(methods=("reuse", "other"))
    decision = compare(
        settings,
        releases=[parent],
        candidates=[candidate],
        policy=Policy(destination=DESTINATION, expires_at=NOW + 60, max_cost_usd=100),
        alternatives=(
            Alternative(method="other", workload=settings.workload, evidence=evidence("local")),
        ),
        now=NOW,
    )
    plan = _plan(
        base_root=graph.root,
        features=(
            Feature(
                name="jobs",
                contract=Input.from_dict(graph.inputs["jobs"]),
                values=(10, 1000),
                cut=1000,
            ),
        ),
    )
    actual: dict[str, Any] = dict(
        family=plan.training[0],
        lineage=(digest("panel"),),
        measured_at=NOW + 100,
        benefit=42,
        cost=5,
        local_net={"other": 20},
    )
    row = from_decision(plan, decision, candidate, **actual)
    assert row.increment == 17 and row.best_local == 20
    assert row.facts == {"jobs": candidate.facts["jobs"]}
    assert row.started_at == decision.screened_at and decision.root in row.lineage
    assert from_decision(plan, decision, candidate, **{**actual, "local_net": {}}).increment is None
    with pytest.raises(ValueError, match="candidate"):
        from_decision(replace(plan, base_root=None), decision, candidate, **actual)
    with pytest.raises(ValueError, match="candidate"):
        from_decision(plan, decision, replace(candidate, setup_usd=1), **actual)
    with pytest.raises(ValueError, match="feasible"):
        from_decision(plan, decision, candidate, **{**actual, "local_net": {"absent": 12}})

    # A low projection cannot screen the strongest measured control out of a study.
    uncertain = compare(
        settings,
        releases=[parent],
        candidates=[candidate],
        policy=Policy(destination=DESTINATION, expires_at=NOW + 60, max_cost_usd=100),
        alternatives=(
            Alternative(
                method="other",
                workload=settings.workload,
                evidence=evidence("local", gain=0.001, extra_cost=0),
            ),
        ),
        now=NOW,
    )
    method = next(o for o in uncertain.options if o.kind == "local")
    assert method.feasible_local and method.net_usd is None and "gain_bound" in method.reasons
    for controls, expected in (({}, None), ({"other": 60}, -23)):
        observed = from_decision(plan, uncertain, candidate, **{**actual, "local_net": controls})
        assert observed.increment == expected
    old = replace(
        uncertain,
        options=tuple(
            replace(o, reasons=("already_tested",)) if o.kind == "local" else o
            for o in uncertain.options
        ),
    )
    with pytest.raises(ValueError, match="historical"):
        from_decision(plan, old, candidate, **{**actual, "local_net": {}})


def test_compilation_cannot_erase_preexisting_gates_or_change_contracts() -> None:
    parent = release()
    base = Knowledge.from_dict(
        {
            "schema": 1,
            "version": 3,
            "package": parent.root,
            "inputs": {"size": SIZE.to_dict()},
            "nodes": {"condition0": ["eq", "size", 32]},
            "claims": [
                dict(
                    id="applicability",
                    kind="requirement",
                    node="condition0",
                    statement="Full batch",
                )
            ],
        }
    )
    plan = _plan(base_root=base.root)
    report = fit(plan, _rows(plan)).validate(_rows(plan, holdout=True))
    with pytest.raises(ValueError, match="pinned"):
        report.compile()
    with pytest.raises(ValueError, match="pinned"):
        report.compile(base=replace(base, version=4))
    with pytest.raises(ValueError, match="newer"):
        report.compile(base=base, version=3)
    graph = report.compile(base=base)
    assert graph.version == 4 and graph.claims[:1] == base.claims
    assert graph.nodes["condition0"] == base.nodes["condition0"]
    assert graph.claims[-1].id == "applicability.1"
    assert inspect_condition(plan, graph, base=base) == Branch("active", True)
    with pytest.raises(ValueError, match="pinned"):
        inspect_condition(plan, graph)
    # All edits below remain valid portable programs. Each changes the contract.
    for edited in (
        replace(graph, version=5),
        replace(graph, claims=(replace(graph.claims[0], statement="Changed"), *graph.claims[1:])),
        replace(graph, nodes={**graph.nodes, "condition0": ("eq", "size", 1)}),
        replace(graph, inputs={**graph.inputs, "size": replace(SIZE, unit="kg").to_dict()}),
    ):
        with pytest.raises(ValueError, match="exact"):
            inspect_condition(plan, edited, base=base)
    for active, size, status in (
        (True, 32, "clear"),
        (True, 1, "violated"),
        (False, 32, "violated"),
    ):
        assert evaluate(graph, _facts(active, size), release=parent, now=NOW).verdict == status
    incompatible = replace(base, inputs={"size": replace(SIZE, unit="kg").to_dict()})
    plan = _plan(base_root=incompatible.root)
    report = fit(plan, _rows(plan)).validate(_rows(plan, holdout=True))
    with pytest.raises(ValueError, match="conflicts"):
        report.compile(base=incompatible)


def test_policy_comparison_charges_every_screen_and_declines_profitable_blanket_use() -> None:
    plan = _plan(screen_cost=5)
    trained = fit(plan, _rows(plan))
    assert trained.selected and trained.selected.vs_local.mean == 40
    assert trained.selected.vs_blanket.mean == 40
    assert trained.selected.vs_local.lower_total > 0
    assert trained.selected.vs_blanket.lower_total > 0
    validation = _rows(plan, holdout=True)
    # The chosen arm still benefits, but the other arm now benefits as well.
    blanket = [replace(row, benefit=60) if i % 2 else row for i, row in enumerate(validation)]
    report = trained.validate(blanket)
    assert report.validation.splits[0].vs_blanket.mean == -25
    assert "uncertain_blanket" in report.reasons
    costly = replace(plan, screen_cost=28)
    refused = fit(costly, _rows(costly))
    assert refused.selected is None
    assert any("uncertain_local" in s.reasons for s in refused.training.splits)


def test_checked_shape_cannot_substitute_for_independent_study_replay() -> None:
    plan = _plan()
    training, validation = _rows(plan), _rows(plan, holdout=True)
    original = fit(plan, training).validate(validation)
    graph = original.compile()
    key = graph.claims[-1].node
    opposite = replace(graph, nodes={**graph.nodes, key: ("eq", "active", False)})
    assert inspect_condition(plan, opposite) == Branch("active", False)
    checked = replay_study(plan, training[::-1], validation[::-1], expected_root=original.root)
    assert checked.compile().root == graph.root != opposite.root
    changed = [replace(validation[0], cost=9), *validation[1:]]
    with pytest.raises(ValueError, match="reproduce"):
        replay_study(plan, training, changed, expected_root=original.root)
    with pytest.raises(ValueError, match="prespecified"):
        replay_study(plan, training, validation[1:], expected_root=original.root)
    with pytest.raises(ValueError, match="fingerprint"):
        replay_study(plan, training, validation, expected_root="invalid")
    # A valid integer-sided program must use the original directional cut.
    lower = replace(graph, nodes={**graph.nodes, key: ("lt", "size", 32)})
    assert inspect_condition(plan, lower) == Branch("size", False)
    stale = replace(graph, nodes={**graph.nodes, key: ("lt", "size", 31)})
    with pytest.raises(ValueError, match="exact"):
        inspect_condition(plan, stale)
