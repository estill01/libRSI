"""Check the bounded graph, local context binding and invalidation offline."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from examples.portable_knowledge import observations, screen
from librsi.exchange import Replication
from librsi.exchange.portable import (
    Evaluator,
    Fact,
    Knowledge,
    Receipt,
    counterexample,
    evaluate,
    infer_units,
    replay,
)

from .exchange_fixtures import NOW, evidence, release


def _facts() -> dict[str, Fact]:
    return observations(jobs=1000, avoided=600, full=50, scan=8, setup=2000)


def _draft() -> dict[str, Any]:
    return {
        "schema": 1,
        "version": 1,
        "package": None,
        "inputs": {"count": dict(type="int", unit="job", definition="eligible jobs")},
        "nodes": {"ok": ["gt", "count", 0]},
        "claims": [dict(id="valid", node="ok", kind="requirement", statement="Positive count")],
    }


def test_two_domains_share_the_rule_and_produce_different_witnesses() -> None:
    graph = screen()
    facts = _facts()
    approval = evaluate(graph, facts)
    assert approval.verdict == "clear" and approval.has_forecast
    assert approval.findings[-2].unit == "ms"
    assert approval.findings[-2].value == 20_000
    assert approval.findings[-2].assurance == "forecast"
    assert approval.findings[-1].value is True
    assert approval.findings[1].assurance == "computed"
    assert replay(graph, facts, Receipt.from_dict(approval.to_dict()))
    with pytest.raises(ValueError, match="no concrete"):
        counterexample(graph, facts, approval, claim="candidate")

    other = observations(jobs=250, avoided=40, full=70, scan=8, setup=4000)
    failure = evaluate(graph, other)
    assert failure.verdict == "violated" and failure.has_forecast
    assert failure.findings[-2].value == -3200
    assert failure.findings[-1].value is False
    assert counterexample(graph, other, failure.to_dict(), claim="candidate") == other
    assert replay(graph, other, failure)
    assert not replay(graph, other, approval)
    with pytest.raises(ValueError, match="failed replay"):
        counterexample(graph, facts, failure, claim="candidate")

    # With observed inputs the same check is a conditional calculation.
    facts["avoided"] = replace(facts["avoided"], status="observed")
    assert not evaluate(graph, facts).has_forecast
    facts["verified"] = replace(facts["verified"], status="forecast")
    assert evaluate(graph, facts).findings[-1].assurance == "forecast"


def test_immutable_round_trip_and_canonical_replay_resist_edits() -> None:
    data = screen().to_dict()
    graph = Knowledge.from_dict(data)
    data["nodes"]["worth_testing"][0] = "lt"
    data["inputs"]["jobs"]["definition"] = "Unrelated outcome"
    assert screen().root == Knowledge.from_bytes(graph.to_bytes()).root
    assert Knowledge.from_dict(data).root != graph.root
    reverse = graph.to_dict()
    reverse["nodes"] = dict(reversed(reverse["nodes"].items()))
    assert graph.to_bytes() == Knowledge.from_dict(reverse).to_bytes()
    facts = _facts()
    original = evaluate(graph, facts)
    assert original.root == evaluate(Knowledge.from_dict(reverse), facts).root
    forged = original.to_dict()
    forged["findings"][-1]["value"] = 1  # Equality alone treats True as 1.
    assert not replay(graph, facts, forged)
    assert not replay(graph, facts, {**original.to_dict(), "verdict": "violated"})
    assert not replay(graph, facts, {**original.to_dict(), "issues": {"new": "unknown"}})
    assert not replay(graph, facts, {**original.to_dict(), "untrusted": 1})
    assert not replay(replace(graph, version=2), facts, original)
    with pytest.raises(ValueError, match="only declared"):
        evaluate(graph, {**facts, "other": facts["jobs"]})


@pytest.mark.parametrize(
    ("change", "verdict", "issue"),
    [
        ({"status": "disputed"}, "unresolved", "disputed"),
        ({"status": "unknown", "value": None}, "unresolved", "unknown"),
        ({"value": 1}, "inapplicable", "type"),
        ({"unit": "1"}, "inapplicable", "contract"),
        ({"definition": "Ticket marked closed"}, "inapplicable", "contract"),
        ({"expires_at": NOW}, "stale", "expired"),
    ],
)
def test_missing_semantics_do_not_become_favorable_evidence(
    change: dict[str, Any], verdict: str, issue: str
) -> None:
    graph, facts = screen(), _facts()
    facts["verified"] = replace(facts["verified"], **change)
    receipt = evaluate(graph, facts, now=NOW)
    assert receipt.verdict == verdict and receipt.issues == {"verified": issue}
    assert receipt.findings[-2].value is None and receipt.findings[-1].value is None
    with pytest.raises(ValueError, match="no concrete"):
        counterexample(graph, facts, receipt, claim="candidate", now=NOW)


def test_guard_failures_and_exceptions_are_scoped() -> None:
    graph, facts = screen(), _facts()
    facts["protected"] = replace(facts["protected"], value=True)
    warning = evaluate(graph, facts)
    assert warning.verdict == "inapplicable"
    assert warning.findings[-2].value is None
    assert counterexample(graph, facts, warning, claim="sensitive") == {
        "protected": facts["protected"]
    }
    facts.pop("protected")
    missing = evaluate(graph, facts)
    assert missing.verdict == "unresolved" and missing.issues == {"protected": "missing"}
    assert missing.findings[-2].value is None
    facts = _facts()
    facts["avoided"] = replace(facts["avoided"], value=1001)
    assert evaluate(graph, facts).verdict == "inapplicable"


def test_only_changed_dependencies_are_invalidated_and_expiry_is_a_dependency() -> None:
    graph, facts = screen(), _facts()
    task = Evaluator()
    facts["full"] = replace(facts["full"], expires_at=NOW + 1)
    before = task.evaluate(graph, facts, now=NOW)
    assert task.reused == ()
    facts["setup"] = replace(facts["setup"], revision="window-2")
    after = task.evaluate(graph, facts, now=NOW)
    assert after.findings[-2].value == before.findings[-2].value
    assert after.changed(before) == (
        "fixed_cost",
        "net",
        "setup",
        "total",
        "valid_costs",
        "worth_testing",
    )
    assert set(task.reused) == set(graph.nodes) - set(after.changed(before))
    assert after.findings[0].binding == before.findings[0].binding
    assert after.findings[1].binding != before.findings[1].binding
    assert not replay(graph, facts, before, now=NOW)
    assert replay(graph, facts, after, now=NOW)
    expired = task.evaluate(graph, facts, now=NOW + 1)
    assert expired.verdict == "stale"
    assert "saved" not in task.reused and "added" in task.reused
    assert not replay(graph, facts, after, now=NOW + 1)
    assert replay(graph, facts, expired, now=NOW + 1)

    # Editing scope invalidates the scoped findings even with identical arithmetic.
    facts = _facts()
    before = task.evaluate(graph, facts)
    facts["verified"] = replace(facts["verified"], revision="review-2")
    after = task.evaluate(graph, facts)
    assert after.changed(before) == ("verified",)
    assert after.changed_findings(before) == ("candidate", "quality", "savings")
    assert len(task.reused) == len(graph.nodes)
    assert after.findings[-2].binding != before.findings[-2].binding
    assert after.findings[0].binding == before.findings[0].binding


def test_integer_overflow_is_unresolved_even_with_a_warm_cache() -> None:
    task, graph, facts = Evaluator(), screen(), _facts()
    facts["full"] = replace(facts["full"], value=10**15)
    first = task.evaluate(graph, facts)
    assert first.verdict == "unresolved" and first.issues == {"saved": "overflow"}
    assert first.findings[-2].value is None and first.findings[-1].value is None
    second = task.evaluate(graph, facts)
    assert first.root == second.root and "saved" in task.reused
    assert replay(graph, facts, second)
    with pytest.raises(ValueError):
        replace(facts["full"], value=10**15 + 1)


def test_conditional_and_boolean_logic_use_all_declared_dependencies() -> None:
    data = _draft()
    data["inputs"]["audit"] = dict(type="bool", unit="1", definition="audit complete")
    data["nodes"] = {
        "zero": ["eq", "count", 0],
        "nonzero": ["not", "zero"],
        "estimated": ["if", "audit", "count", 0],
        "small": ["lt", "estimated", 10],
        "ok": ["or", "nonzero", "small"],
    }
    graph = Knowledge.from_dict(data)
    units = infer_units(graph.inputs, graph.nodes)
    assert units["estimated"] == "job" and units["zero"] == units["audit"] == "bool"
    facts = {"count": replace(_facts()["jobs"], definition="eligible jobs")}
    assert evaluate(graph, facts).verdict == "unresolved"
    facts["audit"] = replace(_facts()["verified"], definition="audit complete", unit="1")
    assert evaluate(graph, facts).verdict == "clear"
    # Compound units have a unique normalized representation.
    assert (
        infer_units(
            screen().inputs,
            {"ratio": ["mul", "full", "full"], "net": ["mul", "ratio", "jobs"]},
        )["net"]
        == "ms*ms/job"
    )


def test_release_anchor_includes_current_evidence_and_adverse_observations() -> None:
    base, facts = release(), _facts()
    graph = screen(base.root)
    with pytest.raises(ValueError, match="exact release"):
        evaluate(graph, facts)
    with pytest.raises(ValueError, match="exact release"):
        evaluate(screen("a" * 64), facts, release=base)
    with pytest.raises(ValueError, match="exact release"):
        evaluate(screen(), facts, release=base)
    original = evaluate(graph, facts, release=base, now=NOW)
    assert original.verdict == "clear" and original.package == base.root
    assert replay(graph, facts, original, release=base, now=NOW)
    report = Replication(
        actor="south", organization="island", submitted_at=NOW, evidence=evidence("other")
    )
    updated = replace(base, replications=(report,))
    current = evaluate(graph, facts, release=updated, now=NOW)
    assert current.release != original.release and current.changed(original) == ()
    assert (
        current.verdict == "clear" and current.findings[0].binding != original.findings[0].binding
    )
    assert not replay(graph, facts, original, release=updated, now=NOW)
    negative = replace(report, evidence=evidence("other", gain=-0.01))
    result = evaluate(graph, facts, release=replace(base, replications=(negative,)), now=NOW)
    assert result.verdict == "violated" and result.release_issues == ("adverse",)
    for parent, instant, issue in (
        (replace(base, state="superseded"), NOW, "unpublished"),
        (replace(base, retracted=1), NOW, "retracted"),
        (base, NOW - 1, "future"),
        (base, base.package.expires_at, "expired"),
    ):
        blocked = evaluate(graph, facts, release=parent, now=instant)
        assert blocked.verdict == "stale" and blocked.release_issues == (issue,)
        assert all(item.value is None for item in blocked.findings)


@pytest.mark.parametrize(
    "change",
    [
        {"extra": {}},
        {"schema": True},
        {"package": "../data"},
        {"version": 0},
        {"inputs": {}},
        {"inputs": {"count": {"type": "int", "unit": "job/job", "definition": "same"}}},
        {"inputs": {"ok": {"type": "int", "unit": "1", "definition": "collision"}}},
        {"nodes": {"ok": ["execute", "count", "external"]}},
        {"nodes": {"ok": ["gt", "count"]}},
        {"nodes": {"ok": ["gt", "count", 1.5]}},
        {"nodes": {"ok": ["gt", "missing", 0]}},
        {"nodes": {"ok": ["gt", "count", ["nested"]]}},
        {"nodes": {"ok": ["gt", "count", True]}},
        {"nodes": {"ok": ["or", "count", False]}},
        {"nodes": {"ok": ["if", "count", True, False]}},
        {"nodes": {"ok": ["gt", "count", 10**15 + 1]}},
        {"nodes": {"ok": ["gt", "count", 0], "unused": ["eq", "count", 0]}},
        {"nodes": {"ok": ["gt", "a", 0], "a": ["add", "count", "ok"]}},
        {"nodes": {"ok": ["not", "ok"]}},
        {"nodes": {"ok": ["add", "count", 0]}},
        {"claims": []},
        {"claims": _draft()["claims"] * 2},
        {"claims": [dict(id="effect", node="count", kind="effect", statement="No gate")]},
    ],
)
def test_wire_language_rejects_open_ended_or_ill_typed_constructs(change: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        Knowledge.from_dict({**_draft(), **change})


def test_bounds_on_documents_typed_nodes_and_unit_complexity() -> None:
    for raw in (b"x" * 65537, b'{"schema":1,"schema":2}', b'{"n": Infinity}', b"\xff"):
        with pytest.raises(ValueError):
            Knowledge.from_bytes(raw)
    quantity = _draft()["inputs"]["count"]
    inputs = {f"i{i}": quantity for i in range(33)}
    with pytest.raises(ValueError):
        infer_units(inputs, {"ok": ["gt", "i1", 0]})
    with pytest.raises(ValueError, match="matching units"):
        infer_units(screen().inputs, {"ok": ["gt", "jobs", "setup"]})
    with pytest.raises(ValueError, match="compound unit"):
        infer_units(
            _draft()["inputs"],
            {
                "count2": ["mul", "count", "count"],
                "count4": ["mul", "count2", "count2"],
                "count8": ["mul", "count4", "count4"],
                "count16": ["mul", "count8", "count8"],
            },
        )
    # A full-length acyclic chain needs bounded, iterative evaluation.
    data = _draft()
    data["nodes"] = {"n0": ["gt", "count", 0]}
    for i in range(1, 128):
        data["nodes"][f"n{i}"] = ["not", f"n{i - 1}"]
    data["claims"][0]["node"] = "n127"
    graph = Knowledge.from_dict(data)
    facts = {"count": replace(_facts()["jobs"], definition="eligible jobs")}
    assert evaluate(graph, facts).verdict == "violated"
    data["nodes"]["extra"] = ["not", "n127"]
    with pytest.raises(ValueError, match="128"):
        Knowledge.from_dict(data)
