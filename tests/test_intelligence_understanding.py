"""Pinned local computational checks, scope and loss-aware revision lineage."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from librsi.exchange import RegistryInfo, Replication
from librsi.exchange.portable import (
    Claim,
    Fact,
    Input,
    Knowledge,
    Publication,
    Receipt,
    counterexample,
    scoped,
)
from librsi.identity import canonical_json, digest
from librsi.intelligence.understanding import Projection, review
from librsi.records import Hypothesis, Question
from librsi.resources import Budget, BudgetExceeded, Ledger

from .exchange_fixtures import NOW, evidence, release
from .test_exchange_scoped import thermal_claim, thermal_mapping


def _model() -> Knowledge:
    return Knowledge(
        schema=1,
        version=1,
        package=None,
        inputs={
            "count": Input(type="int", unit="job", definition="Jobs per batch"),
            "price": Input(type="int", unit="cent", definition="Cost per job"),
            "allowed": Input(type="bool", unit="bool", definition="Supports batch mode"),
        },
        nodes={"large": ("ge", "count", 10), "cheap": ("lt", "price", 100)},
        claims=(
            Claim(id="mode", kind="assumption", node="allowed", statement="Batching available"),
            Claim(id="size", kind="requirement", node="large", statement="At least ten jobs"),
            Claim(id="price", kind="requirement", node="cheap", statement="Costs under one dollar"),
        ),
    )


def _facts() -> dict[str, Fact]:
    values = {"count": 14, "price": 23, "allowed": True}
    return {
        key: Fact(
            value=values[key],
            definition=row["definition"],
            unit=row["unit"],
            revision="reading-1",
            status="observed",
        )
        for key, row in _model().inputs.items()
    }


def test_only_relevant_conclusions_change_and_a_fresh_read_reproduces_the_decision() -> None:
    graph, facts = _model(), _facts()
    subject = Hypothesis(statement="Batching helps.").ref
    pins = {"service": "v1"}
    old = review(
        graph, facts, expected_root=graph.root, now=NOW, dependencies=pins, subject=subject
    )
    assert old.kind == "portable" and old.verdict == "supported"
    assert old.previous is None and not old.changed and not old.counterexamples
    assert old.conclusions[1].inputs == ("allowed", "count")
    facts["count"] = replace(facts["count"], value=3, revision="reading-2")
    updated = review(
        graph,
        facts,
        expected_root=graph.root,
        now=NOW + 1,
        dependencies=pins,
        previous=old,
        subject=subject,
    )
    assert updated.verdict == "refuted" and updated.previous == old.root
    assert updated.changed == ("size",) == updated.counterexamples
    assert updated.excludes("size") and not updated.excludes("price")
    with pytest.raises(ValueError, match="required constraint"):
        updated.excludes("mode")

    assert isinstance(updated.receipt, Receipt)
    assert counterexample(graph, facts, updated.receipt, claim="size", now=NOW + 1) == {
        "allowed": facts["allowed"],
        "count": facts["count"],
    }
    saved = canonical_json(updated.to_dict()).encode()
    assert saved == updated.to_bytes()
    assert b"reading-2" not in saved and b"Jobs per batch" not in saved
    fresh = review(
        graph,
        facts,
        expected_root=graph.root,
        now=NOW + 1,
        dependencies=pins,
        previous=old,
        subject=subject,
    )
    assert fresh.matches(saved) and fresh.root == digest(updated.to_dict())
    assert not fresh.matches(saved.replace(b'"refuted"', b'"supported"'))
    assert not fresh.matches(saved.replace(b'"now":', b'"now":1,"now":'))
    assert not fresh.matches(b"null") and not old.matches(saved)
    facts["count"] = replace(facts["count"], revision="reading-3")
    same = review(
        graph,
        facts,
        expected_root=graph.root,
        now=NOW + 2,
        dependencies=pins,
        previous=updated,
        subject=subject,
    )
    assert same.changed == ("size",) and same.verdict == updated.verdict
    pins["service"] = "v2"
    new = review(
        graph,
        facts,
        expected_root=graph.root,
        now=NOW + 3,
        dependencies=pins,
        previous=same,
        subject=subject,
    )
    assert same.dependencies == {"service": "v1"}
    assert new.changed == ("mode", "price", "size")
    with pytest.raises(ValueError, match="preceding"):
        review(graph, facts, expected_root=graph.root, now=NOW + 3, subject=subject, previous=new)
    with pytest.raises(ValueError, match="preceding"):
        review(
            graph,
            facts,
            expected_root=graph.root,
            now=NOW,
            subject=subject,
            dependencies=pins,
            previous=new,
        )


@pytest.mark.parametrize(
    ("change", "verdict"),
    [
        (dict(status="forecast"), "forecast"),
        (dict(status="disputed"), "unresolved"),
        (dict(status="unknown", value=None), "unresolved"),
        (dict(unit="ms"), "unresolved"),
        (dict(definition="Cost per month"), "unresolved"),
        (dict(expires_at=NOW), "stale"),
    ],
)
def test_unreliable_observations_prevent_trimming_the_menu(
    change: dict[str, Any], verdict: str
) -> None:
    graph, facts = _model(), _facts()
    facts["price"] = replace(facts["price"], value=123)
    facts["price"] = replace(facts["price"], **change)
    result = review(graph, facts, expected_root=graph.root, now=NOW)
    assert result.verdict == verdict and not result.excludes("price")
    assert not result.counterexamples


def test_missing_and_out_of_scope_are_distinct_from_a_refutation() -> None:
    graph, facts = _model(), _facts()
    facts["count"] = replace(facts["count"], value=0)
    missing = review(
        graph, {k: v for k, v in facts.items() if k != "price"}, expected_root=graph.root, now=NOW
    )
    empty = review(graph, {}, expected_root=graph.root, now=NOW)
    assert list(empty.questions()) == ["allowed", "count", "price"]
    assert empty.questions()["allowed"] == ("mode", "size", "price")
    assert missing.missing == ("price",) and missing.verdict == "unresolved"
    assert missing.counterexamples == ("size",) and not missing.excludes("size")
    facts["allowed"] = replace(facts["allowed"], value=False)
    blocked = review(graph, facts, expected_root=graph.root, now=NOW, previous=missing)
    assert blocked.verdict == "out_of_scope" and blocked.counterexamples == ("mode",)
    assert blocked.changed == ("mode", "price", "size") and not blocked.excludes("size")


def test_projection_records_the_external_boundary_and_cannot_silently_disappear() -> None:
    graph, facts = _model(), _facts()
    facts["count"] = replace(facts["count"], value=0)
    link = Projection(
        schema="example.v2",
        source=digest("foreign"),
        mapping=digest("mapping"),
        document=graph.root,
        omissions=("rare-events",),
    )
    owner = Ledger(Budget(evaluations=1))
    screen = review(graph, facts, projection=link, ledger=owner, expected_root=graph.root, now=NOW)
    assert owner.usage["evaluations"] == 1
    assert screen.verdict == "unresolved" and not screen.excludes("size")
    assert screen.to_dict()["projection"] == link.to_dict()
    with pytest.raises(BudgetExceeded):
        review(graph, facts, projection=link, ledger=owner, expected_root=graph.root, now=NOW)
    with pytest.raises(ValueError, match="preceding"):
        review(graph, facts, previous=screen, expected_root=graph.root, now=NOW)
    with pytest.raises(ValueError, match="mapping"):
        review(
            graph,
            facts,
            projection=replace(link, document=digest("wrong")),
            expected_root=graph.root,
            now=NOW,
        )
    with pytest.raises(ValueError, match="pin"):
        review(graph, facts, expected_root=digest("wrong"), now=NOW)
    with pytest.raises(ValueError, match="hypothesis"):
        review(graph, facts, expected_root=graph.root, now=NOW, subject=Question(prompt="Why?").ref)
    with pytest.raises(ValueError, match="invalid fields"):
        Projection.from_dict({**link.to_dict(), "authorized": True})
    revised = review(
        graph,
        facts,
        previous=screen,
        projection=replace(link, mapping=digest("full"), omissions=()),
        expected_root=graph.root,
        now=NOW,
    )
    assert revised.changed == ("mode", "price", "size")
    assert revised.excludes("size")


def test_scoped_conditions_conflicting_sources_and_failures_keep_their_roles() -> None:
    document = scoped.Claim.from_dict(thermal_claim())
    raw = thermal_mapping(document)
    observations = scoped.Mapping.from_dict(raw)
    initial = review(document, observations, expected_root=document.id, now=NOW)
    assert initial.kind == "scoped" and initial.verdict == "supported" and not initial.omissions
    assert isinstance(initial.receipt, scoped.Evaluation)
    assert not initial.receipt.authorized and initial.receipt.benefit == "unmeasured"
    wrong = replace(observations, claim=digest("different"))
    with pytest.raises(ValueError, match="claim_pin"):
        review(document, wrong, expected_root=document.id, now=NOW)
    with pytest.raises(ValueError, match="scoped mapping"):
        review(document, observations, expected_root=document.id, now=NOW, release=release())
    raw["observations"][-1]["value"] = True
    failed = review(
        document,
        scoped.Mapping.from_dict(raw),
        expected_root=document.id,
        now=NOW,
        previous=initial,
    )
    assert failed.verdict == "refuted" and failed.excludes("conclusion")
    assert failed.counterexamples == ("failure:seal", "conclusion")
    assert failed.changed == ("conclusion", "failure:seal")
    del raw["observations"][-1]
    missing = review(document, scoped.Mapping.from_dict(raw), expected_root=document.id, now=NOW)
    assert missing.missing == ("damaged",) and missing.verdict == "unresolved"
    raw["observations"].append({**raw["observations"][0], "value": 20, "evidence": digest("extra")})
    conflict = review(document, scoped.Mapping.from_dict(raw), expected_root=document.id, now=NOW)
    assert conflict.questions() == {
        "initial": ("conclusion",),
        "damaged": ("failure:seal", "conclusion"),
    }
    assert conflict.verdict == "conflict" and conflict.conflicts == ("initial",)
    assert not conflict.excludes("conclusion") and conflict.missing == ("damaged",)
    raw = thermal_mapping(document)
    raw["observations"][-2]["value"] = True
    blocked = review(document, scoped.Mapping.from_dict(raw), expected_root=document.id, now=NOW)
    assert blocked.verdict == "out_of_scope" and blocked.counterexamples == ("exception:manual",)
    assert not blocked.excludes("conclusion")


def test_attached_graph_does_not_silently_upgrade_to_publication_or_ignore_new_evidence() -> None:
    parent = release()
    facts = _facts()
    graph = replace(_model(), package=parent.root)
    info = RegistryInfo(id="a" * 64, name="Example", visibility="private")
    publication = Publication(
        registry=info, release=parent, knowledge=graph, state="published", submitted_at=NOW
    )
    with pytest.raises(ValueError, match="exact release"):
        review(graph, facts, expected_root=graph.root, now=NOW)
    with pytest.raises(ValueError, match="published"):
        review(
            graph,
            facts,
            expected_root=graph.root,
            now=NOW,
            release=parent,
            publication=replace(publication, state="pending"),
        )
    local = review(graph, facts, release=parent, expected_root=graph.root, now=NOW)
    assert local.kind == "attached"
    checked = review(
        graph, facts, release=parent, expected_root=graph.root, now=NOW, publication=publication
    )
    assert checked.kind == "published" and checked.verdict == "supported"
    assert local.root != checked.root
    expired = review(
        graph,
        facts,
        release=parent,
        expected_root=graph.root,
        now=parent.package.expires_at,
        publication=publication,
        previous=checked,
    )
    assert expired.verdict == "stale" and expired.changed == ("mode", "price", "size")
    with pytest.raises(ValueError, match="preceding"):
        review(
            graph, facts, expected_root=graph.root, now=NOW + 2, release=parent, previous=checked
        )
    replication = Replication(
        actor="south",
        organization="valley",
        evidence=evidence("peer", gain=-0.1),
        submitted_at=NOW + 1,
    )
    revised = replace(parent, replications=(replication,))
    with pytest.raises(ValueError, match="published"):
        review(
            graph,
            facts,
            expected_root=graph.root,
            now=NOW + 1,
            release=revised,
            publication=publication,
        )
    adverse = review(
        graph,
        facts,
        expected_root=graph.root,
        now=NOW + 1,
        release=revised,
        publication=replace(publication, release=revised),
        previous=checked,
    )
    assert adverse.verdict == "unresolved" and adverse.changed == ("mode", "price", "size")
    assert not adverse.excludes("size")
