"""Historical findings preserve both the original evidence and its limitations."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog
from librsi.discovery.learning import Episode, ResearchMemory, ResearchPolicy, ResearchTask
from librsi.exchange import RegistryInfo
from librsi.exchange.portable import Publication, scoped
from librsi.identity import canonical_json, digest
from librsi.intelligence.production import (
    Comparison,
    Explanation,
    Pair,
    Prediction,
    Product,
    produce,
)
from librsi.intelligence.understanding import Projection, review
from librsi.records import Hypothesis
from librsi.resources import Budget, BudgetExceeded, Ledger

from .exchange_fixtures import NOW, metric, release, workload
from .test_exchange_scoped import thermal_claim, thermal_mapping
from .test_intelligence_understanding import _facts, _model


def _explanation() -> Explanation:
    return Explanation(
        kind="algorithm",
        hypothesis="Batching helps with at least ten jobs.",
        reasoning=("Larger groups permit more reuse.",),
        assumptions=("Repeated requests are comparable.",),
        preconditions=("Batches available",),
        constraints=("Keep priority ordering.",),
        applicability=("Batch workloads",),
        unknowns=("Does the result hold for updates?",),
        limitations=("Synthetic data",),
        verification=("Repeat on an independent panel.",),
        steps=("Group identical requests.", "Compute once per group."),
        generalization="May transfer to other queues.",
        prediction=Prediction(
            estimate=12.5,
            uncertainty=8,
            unit="USD",
            horizon="Next month",
            assumptions=("Similar volume",),
        ),
        artifact=digest("algorithm-v1"),
    )


def _pair(name: str = "one", *, family: str = "first", **kw: Any) -> Pair:
    args: dict[str, Any] = dict(
        case=digest(name), family=digest(family), baseline=0.25, candidate=0.5
    )
    return Pair(**(args | kw))


def _comparison(**kw: Any) -> Comparison:
    args: dict[str, Any] = dict(
        workload=workload(),
        stage="experiment",
        method="batch",
        pairs=(_pair(),),
        uncertainty=0.0625,
        uncertainty_method="One measured tolerance interval",
        cost=1.25,
        extra_cost=0.01,
        latency_ms=-4.5,
        measured_at=NOW,
        basis="simulated",
        protocol=digest("pairs-v1"),
        control=digest("old"),
        intervention=digest("new"),
    )
    return Comparison(**(args | kw))


def _product(c: Comparison | None = None, **changes: Any) -> Product:
    c = c or _comparison()
    graph, facts = _model(), _facts()
    report = review(
        graph, facts, expected_root=graph.root, dependencies=c.workload.dependencies, now=NOW
    )
    with Catalog(profile="local", clock=lambda: NOW) as catalog:
        finding = c.capture(catalog, report, run_id="trial-1", operations=("group", "evaluate"))
        args: dict[str, Any] = dict(
            finding=finding,
            report=report,
            comparison=c,
            workload=c.workload,
            stage=c.stage,
            observations=facts,
            explanation=_explanation(),
        )
        return produce(**(args | changes))


def test_paired_family_gain_is_reproducible_and_distinct_from_hypothesis_and_return():
    pairs = (_pair(), _pair("two"), _pair("three", family="second", candidate=1.0))
    c = _comparison(pairs=pairs)
    assert c.root == replace(c, pairs=tuple(reversed(pairs))).root
    assert c.evidence is not None
    assert c.evidence.groups == 2 and c.gain == 0.5
    assert c.gain != sum(c.effects.values()) / 3
    p = _product(c, metric=metric(), dependencies=(digest("parent-1"), digest("parent-2")))
    assert p.root == digest(p.to_dict()) and p.replay()
    copy = Product.from_bytes(p.to_bytes(), expected_root=p.root)
    assert copy.to_bytes() == p.to_bytes() and copy.metric == metric()
    assert copy.finding.discovery.procedure["operations"] == ("group", "evaluate")
    assert p.history == (p.report,) and copy.observations == _facts()
    assert {digest("three"), digest("first"), c.root, c.evidence.cohort} <= set(p.evidence_ids)
    assert copy.dependencies == tuple(sorted([digest("parent-1"), digest("parent-2")]))
    assert p.verdict == "positive" and p.claims["implication"]["verdict"] == "supported"
    observation = p.claims["observation"]
    assert observation["unit"] == "fraction" and observation["gain"] == 0.5
    assert observation["study_cost_usd"] == 1.25 and observation["operating_delta_usd"] == 0.01
    assert observation["latency_delta_ms"] == -4.5 and observation["basis"] == "simulated"
    assert p.claims["generalization"]["status"] == "conjecture"
    assert p.claims["prediction"]["estimate"] == 12.5
    assert p.claims["prediction"]["status"] == "forecast"
    assert p.claims["prediction"]["unit"] == "USD"
    assert p.explanation.constraints and p.explanation.unknowns and p.explanation.verification
    assert not p.finding.discovery.share_with
    with pytest.raises(ValueError, match="metric"):
        _product(c, metric=replace(metric(), unit="requests"))


def test_negative_mixed_failed_and_inconclusive_outcomes_survive_replay():
    loss = _pair("adverse", family="other", candidate=0)
    cases = [
        ((_pair(candidate=0.25),), "inconclusive", 0),
        ((_pair(candidate=0.3125),), "inconclusive", 0.0625),
        ((loss,), "negative", -0.25),
        ((_pair(candidate=1.0), loss), "mixed", 0.25),
        ((_pair(candidate=None, failure="timeout"),), "failed", None),
        ((_pair(breach=True),), "failed", None),
        ((_pair(), _pair("b", candidate=None, failure="unavailable")), "mixed", None),
    ]
    for rows, expected, gain in cases:
        p = _product(_comparison(pairs=rows))
        assert p.verdict == expected and p.comparison.gain == gain and p.replay()
        assert p.report is not None
        assert p.finding.discovery.gain == gain and p.report.verdict == "supported"
        assert p.claims["observation"]["verdict"] == expected
        if loss in rows:
            assert p.claims["observation"]["adverse"] == (loss.case,)
        if gain is None:
            assert p.finding.status in ("failed", "invalid") and p.comparison.evidence is None
            assert p.claims["observation"]["failures"] or p.claims["observation"]["breaches"]
            assert p.finding.discovery.uncertainty is None
    minimized = _product(_comparison(workload=workload(direction="minimize")))
    assert minimized.verdict == "negative" and minimized.comparison.gain == -0.25


def test_invalid_control_bounds_and_pseudoreplication_never_reach_capture():
    row = _pair(ancestors=(digest("common"),))
    invalid: list[dict[str, Any]] = [
        dict(pairs=(row, row)),
        dict(pairs=(row, replace(row, case=digest("two"), family=digest("other")))),
        dict(pairs=(_pair(candidate=1.01),)),
        dict(pairs=()),
        dict(cost=float("nan")),
        dict(uncertainty=None),
        dict(uncertainty=-1),
        dict(method="current"),
        dict(control=digest("new")),
        dict(stage="protected"),
        dict(measured_at=False),
    ]
    for kw in invalid:
        with pytest.raises(ValueError):
            _comparison(**kw)
    invalid = [
        dict(case="name"),
        dict(baseline=None),
        dict(candidate=True),
        dict(breach=1),
        dict(failure="timeout"),
        dict(ancestors=("unhashed",)),
    ]
    for kw in invalid:
        with pytest.raises(ValueError):
            _pair(**kw)


def test_data_ancestry_is_bound_to_the_real_protected_panel_in_both_directions(tmp_path: Path):
    path = tmp_path / "catalog.sqlite"
    options = {"direct": 1, "batch": 1}
    episode = Episode("training", 0, "fresh", "experiment", {}, options, "batch", 0.5, 1)
    policy = ResearchPolicy.fit((episode,), scope="local", dependencies=workload().dependencies)
    task = ResearchTask(
        "reserved", "fresh", "experiment", {}, options, "direct", "batch", "direct", 1
    )
    report = review(
        _model(),
        _facts(),
        expected_root=_model().root,
        now=NOW,
        dependencies=workload().dependencies,
    )

    def qualify(memory: ResearchMemory, task: ResearchTask):
        return memory.qualify(
            policy,
            (task,),
            evaluation_id=task.task_id,
            evaluate=lambda *args: 0.5,
            ledger=Ledger(Budget(evaluations=4)),
        )

    with ResearchMemory(path, profile="lab", clock=lambda: NOW) as memory:
        memory.record(episode)
        qualify(memory, task)
    with Catalog(path, profile="lab", clock=lambda: NOW) as catalog:
        for row in (
            _pair("reserved"),
            _pair(family="reserved"),
            _pair(ancestors=(digest("reserved"),)),
        ):
            with pytest.raises(ValueError, match="protected"):
                _comparison(pairs=(row,)).capture(
                    catalog, report, run_id="forbidden", operations=("batch",)
                )
        with pytest.raises(ValueError, match="protected"):
            _comparison().capture(
                catalog, run_id="forbidden", operations=("batch",), lineage=(digest("reserved"),)
            )
        assert not catalog.history()
        _comparison().capture(catalog, report, run_id="test", operations=("batch",))
    with ResearchMemory(path, profile="lab", clock=lambda: NOW) as memory:
        for key in ("one", "first", digest("one")):
            with pytest.raises(ValueError, match="cannot reuse"):
                qualify(memory, replace(task, task_id=key))


def test_cold_replay_refuses_unknown_fields_and_recomputed_but_inconsistent_summaries():
    p = _product()
    with pytest.raises(ValueError):
        Product.from_bytes(p.to_bytes(), expected_root=digest("wrong"))
    with pytest.raises(ValueError):
        Product.from_bytes(
            p.to_bytes().replace(b'"claims":', b'"claims":0,"claims":', 1), expected_root=p.root
        )
    for tamper in (
        lambda data: data.update(authorized=True),
        lambda data: data.update(representation="external"),
        lambda data: data.update(evidence_ids=[]),
        lambda data: data["finding"].update(lineage=[]),
        lambda data: data["comparison"].update(cost=0),
        lambda data: data["comparison"]["pairs"][0].update(candidate=0.125),
        lambda data: data["checks"][0]["observations"]["count"].update(value=3),
        lambda data: data["checks"][0]["report"].update(verdict="refuted"),
        lambda data: data["claims"]["implication"].update(checked=False),
        lambda data: data["claims"]["prediction"].update(status="observed"),
        lambda data: data["claims"]["generalization"].update(status="verified"),
        lambda data: data["claims"]["observation"].update(gain=0.75),
    ):
        forged = p.to_dict()
        tamper(forged)
        with pytest.raises(ValueError, match="unreproducible"):
            Product.from_bytes(canonical_json(forged).encode(), expected_root=digest(forged))
    assert p.replay()


def test_bound_counterexamples_and_full_revision_history_are_rechecked():
    graph, facts, c, explanation = _model(), _facts(), _comparison(), _explanation()
    subject = Hypothesis(statement=explanation.hypothesis, confidence=0.35)
    options: dict[str, Any] = dict(
        expected_root=graph.root, subject=subject.ref, dependencies=c.workload.dependencies
    )
    original = review(graph, facts, now=NOW, **options)
    args: dict[str, Any] = dict(workload=c.workload, stage=c.stage, observations=facts)
    with Catalog(profile="lab") as catalog:
        finding = c.capture(catalog, original, run_id="old", operations=("batch",))
        with pytest.raises(ValueError, match="disagrees"):
            produce(finding, original, comparison=c, explanation=explanation, **args)
        old = produce(
            finding, original, comparison=c, explanation=explanation, subject=subject, **args
        )
        facts["count"] = replace(facts["count"], value=2, revision="second")
        later = review(graph, facts, now=NOW + 1, previous=original, **options)
        changed = _comparison(
            pairs=(_pair("second", family="later", candidate=0),), measured_at=NOW + 1
        )
        finding = changed.capture(catalog, later, run_id="new", operations=("batch",))
        with pytest.raises(ValueError):
            produce(
                finding, later, comparison=changed, explanation=explanation, subject=subject, **args
            )
        revised = produce(
            finding,
            later,
            comparison=changed,
            previous=old,
            explanation=replace(explanation, eliminated_by="size"),
            **args,
        )
        assert revised.follows(old) and not old.follows(revised)
        assert revised.previous == old.root and revised.dependencies == (old.root,)
        assert revised.report is not None and old.report is not None
        assert revised.report.previous == old.report.root and revised.report.changed == ("size",)
        assert revised.claims["implication"]["counterexamples"] == ("size",)
        assert revised.claims["implication"]["eliminated_by"] == "size"
        assert old.observations != facts and revised.verdict == "negative"
        assert revised.report.verdict == "refuted" and len(revised.history) == 2
        ledger = Ledger(Budget(evaluations=2))
        assert revised.replay(ledger=ledger) and not ledger.remaining_evaluations
        with pytest.raises(BudgetExceeded):
            revised.replay(ledger=Ledger(Budget(evaluations=1)))
        with pytest.raises(ValueError, match="elimination"):
            replace(revised, explanation=replace(explanation, eliminated_by="price"))
        with pytest.raises(ValueError, match="preceding"):
            replace(revised, dependencies=())
        with pytest.raises(ValueError):
            replace(revised, finding=old.finding)


def test_partial_projection_keeps_the_adverse_witness_without_promoting_an_implication():
    graph, facts, c = _model(), _facts(), _comparison()
    facts["count"] = replace(facts["count"], value=1)
    link = Projection(
        schema="graph.v2",
        source=digest("source"),
        mapping=digest("mapping"),
        document=graph.root,
        omissions=("tail-cost",),
    )
    report = review(
        graph,
        facts,
        expected_root=graph.root,
        now=NOW,
        projection=link,
        dependencies=c.workload.dependencies,
    )
    with Catalog(profile="lab") as catalog:
        f = c.capture(catalog, report, run_id="case", operations=("batch",))
        p = produce(
            f,
            report,
            comparison=c,
            workload=c.workload,
            stage=c.stage,
            observations=facts,
            explanation=_explanation(),
        )
    assert p.report is not None
    assert p.verdict == "positive" and p.report.verdict == "unresolved"
    assert not p.claims["implication"]["checked"] and p.report.counterexamples == ("size",)
    assert p.claims["implication"]["omissions"] == ("tail-cost",) and p.replay()
    with pytest.raises(ValueError, match="elimination"):
        replace(p, explanation=replace(p.explanation, eliminated_by="size"))


def test_scoped_mappings_keep_their_namespace_and_original_observations():
    ns = "local_lab"
    claim = scoped.Claim.from_dict(thermal_claim(ns), namespace=ns)
    observations = scoped.Mapping.from_dict(thermal_mapping(claim), namespace=ns)
    c = _comparison()
    result = review(
        claim, observations, expected_root=claim.id, now=NOW, dependencies=c.workload.dependencies
    )
    with Catalog(profile="lab") as catalog:
        f = c.capture(catalog, result, run_id="scoped", operations=("check",))
        p = produce(
            f,
            result,
            comparison=c,
            workload=c.workload,
            stage=c.stage,
            observations=observations,
            explanation=_explanation(),
        )
    with pytest.raises(ValueError):
        Product.from_bytes(p.to_bytes(), expected_root=p.root)
    replayed = Product.from_bytes(p.to_bytes(), expected_root=p.root, namespace=ns)
    assert replayed.report is not None
    assert replayed.report.kind == "scoped" and replayed.document == claim
    assert replayed.observations == observations and replayed.replay()
    assert isinstance(replayed.report.receipt, scoped.Evaluation)
    assert replayed.report.verdict == "supported" and not replayed.report.receipt.authorized


def test_attachments_and_publications_remain_distinct_during_replay_and_expiry():
    parent, c = release(), _comparison()
    graph = replace(_model(), package=parent.root)
    publication = Publication(
        registry=RegistryInfo(id="a" * 64, name="Example", visibility="private"),
        release=parent,
        knowledge=graph,
        state="published",
        submitted_at=NOW,
    )
    expected: dict[str, Any] = dict(
        expected_root=graph.root, dependencies=c.workload.dependencies, release=parent
    )
    with Catalog(profile="lab") as catalog:
        for index, (published, now) in enumerate(
            ((None, NOW), (publication, NOW), (publication, parent.package.expires_at))
        ):
            result = review(graph, _facts(), publication=published, now=now, **expected)
            f = c.capture(catalog, result, run_id=f"release-{index}", operations=("batch",))
            p = produce(
                f,
                result,
                workload=c.workload,
                stage=c.stage,
                comparison=c,
                observations=_facts(),
                explanation=_explanation(),
                release=parent,
                publication=published,
            )
            assert p.report is not None
            assert p.report.kind == ("attached" if index == 0 else "published")
            assert p.report.verdict == ("stale" if index == 2 else "supported")
            assert p.replay() and p.report.publication_root == result.publication_root
            if published:
                with pytest.raises(ValueError):
                    produce(
                        f,
                        result,
                        workload=c.workload,
                        stage=c.stage,
                        comparison=c,
                        observations=_facts(),
                        explanation=_explanation(),
                        release=parent,
                    )


def test_decimal_ties_do_not_manufacture_evidence_at_the_uncertainty_margin():
    for low, high in ((0.3, 0.4), (0.4, 0.3), (0.8, 0.7)):
        p = _product(_comparison(pairs=(_pair(baseline=low, candidate=high),), uncertainty=0.1))
        assert abs(p.comparison.gain or 0) == 0.1
        assert p.verdict == "inconclusive" and not p.finding.discovery.promising
        assert p.replay()


def _standalone() -> Product:
    c = _comparison()
    with Catalog(profile="independent", clock=lambda: NOW) as catalog:
        finding = c.capture(catalog, run_id="unassisted", operations=("group", "evaluate"))
        return produce(finding, comparison=c, explanation=_explanation(), metric=metric())


def test_an_ordinary_native_measurement_replays_without_a_graph_provider_or_synthetic_premise():
    product = _standalone()
    assert product.representation == "observation"
    assert (
        product.history == () and product.report is product.document is product.observations is None
    )
    assert product.claims["implication"] is None and product.verdict == "positive"
    assert product.claims["generalization"]["status"] == "conjecture"
    assert product.finding.discovery.procedure["method"] == "batch"
    ledger = Ledger(Budget(evaluations=1))
    restored = Product.from_bytes(product.to_bytes(), expected_root=product.root, ledger=ledger)
    assert restored == product and restored.replay() and ledger.remaining_evaluations == 0
    with pytest.raises(BudgetExceeded):
        restored.replay(ledger=ledger)
    with pytest.raises(ValueError, match="elimination"):
        replace(product, explanation=replace(product.explanation, eliminated_by="missing"))
    checked = _product()
    assert checked.report is not None
    with pytest.raises(ValueError, match="bound"):
        produce(checked.finding, comparison=checked.comparison, explanation=checked.explanation)
    with pytest.raises(ValueError, match="bound"):
        produce(
            product.finding,
            checked.report,
            comparison=product.comparison,
            explanation=product.explanation,
            observations=_facts(),
        )
    with pytest.raises(ValueError, match="assessment"):
        produce(
            product.finding,
            comparison=product.comparison,
            explanation=product.explanation,
            observations=_facts(),
        )
    with Catalog(profile="independent", clock=lambda: NOW) as catalog:
        for disclose, contribute in ((True, False), (False, True)):
            with pytest.raises(PermissionError):
                product.comparison.capture(
                    catalog,
                    run_id="private",
                    operations=("batch",),
                    share_with=("peer",),
                    expires_at=NOW + 10,
                    disclose=disclose,
                    contribute=contribute,
                )
        assert not catalog.history()


def test_later_comparisons_retain_both_label_and_hash_aliases_of_the_same_evidence():
    parent = _standalone()
    changed = _comparison(method="fork", pairs=(_pair("different", family="other"),))
    report = review(
        _model(),
        _facts(),
        expected_root=_model().root,
        now=NOW,
        dependencies=changed.workload.dependencies,
    )
    for assessment in (None, report):
        with Catalog(profile="derivative") as catalog:
            child = changed.capture(
                catalog,
                assessment,
                run_id="fork",
                operations=("reorder",),
                lineage=(parent.comparison.root, "private label"),
            )
            derivative = produce(
                child,
                assessment,
                observations=_facts() if assessment else None,
                comparison=changed,
                explanation=_explanation(),
            )
        assert set(parent.evidence_ids) & set(derivative.evidence_ids) == {parent.comparison.root}
        assert digest("private label") in derivative.evidence_ids
        assert b"private label" not in derivative.to_bytes() and derivative.replay()
