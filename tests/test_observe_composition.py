"""Review the recipient's actual pack decisions without querying the authorities again."""

import json
from copy import deepcopy
from dataclasses import replace
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog
from librsi.identity import digest
from librsi.intelligence.composition import Grant, Library, Member, Pack, Relation
from librsi.intelligence.production import produce
from librsi.intelligence.understanding import review
from librsi.observatory import (
    Context,
    Investigation,
    Observatory,
    Outcome,
    record_comparison,
    record_composition,
    verify_composition,
)
from librsi.observatory.contracts import canonical
from librsi.observatory.reports import report
from librsi.observatory.service import Service
from librsi.records import Hypothesis

from .exchange_fixtures import NOW
from .test_intelligence_production import _comparison, _explanation, _product
from .test_intelligence_understanding import _facts, _model
from .test_observe_comparisons import _case
from .test_observe_portable import _copy, _every_step

PANEL = "Check batch conditions"
OUTPUT = digest("private-output")


def _allow(request):
    return Grant(request.root, "private-grant", NOW - 1, NOW + 100)


def _checks(path, calls):
    def authorize(request):
        calls.append(request)
        if request.action == "disclose" and request.target != OUTPUT:
            return None
        return _allow(request)

    def open_library():
        return Library(
            path,
            profile="private-recipient",
            owner=_allow,
            sources={"private-origin": authorize, "private-author": authorize},
            clock=lambda: NOW,
        )

    graph = _model()
    members: list[Member] = []
    reviews = {}
    for i in range(3):
        result = review(
            graph,
            _facts(),
            expected_root=graph.root,
            now=NOW,
            subject=Hypothesis(statement=f"private-explanation-{i}").ref,
        )
        member = Member.calculation(
            "private-origin" if not i else "private-author",
            result,
            parents=(members[-1].root,) if members else (),
        )
        reviews[member.root] = result
        members.append(member)
    pack = Pack(members=tuple(members))
    purpose = "private-purpose"
    audience = dict(purpose=purpose, destination="private-peer")
    with open_library() as library:
        library.register(pack, expected_root=pack.root)
        before = library.check(pack.root, action="compose", reviews=reviews, purpose=purpose)
        share = library.check(pack.root, action="disclose", **audience)
        derivative = library.check(pack.root, action="contribute", target=OUTPUT, **audience)
        library.retire(
            members[0].root, reason="corrected", replacement=digest("private-replacement")
        )
    with open_library() as library:
        later = library.check(
            pack.root, action="compose", reviews=reviews, purpose=purpose, previous=before
        )
    return before, share, derivative, later


def _job(checks, visits):
    def run(ctx):
        visits.append(ctx.run_id)
        record_composition(ctx, checks[0], panel=PANEL, usage={"checks": 1})
        goal, base, candidate, terms = _case()
        local = record_comparison(ctx, goal, base, candidate, **terms)
        for i, check in enumerate(checks[1:], 2):
            record_composition(
                ctx,
                check,
                panel=PANEL,
                usage={"checks": i},
                comparison_root=digest(local) if i == 4 else None,
            )
        return Outcome(
            title="Reassess after correction",
            summary="One input changed.",
            decision="held",
            limitation="The original review is historical.",
            next_step="Check the replacement and all dependent claims.",
            usage={"checks": len(checks)},
        )

    return Investigation(
        key="composition",
        title=PANEL,
        summary="Assess three related findings.",
        capability="Discovery",
        objective="Reduce latency",
        method="Compare conditional claims",
        constraints=("Check source permissions",),
        limits={"checks": len(checks)},
        workload="Saved claims",
        run=run,
    )


def test_corrected_ancestor_reopens_descendants_without_changing_previous_view(tmp_path):
    calls: list[Any] = []
    visits: list[Any] = []
    checks = _checks(tmp_path / "owner.sqlite", calls)
    original_count = len(calls)
    with Observatory(tmp_path / "history") as owner:
        key = owner.submit(_job(checks, visits), submission="private-submission")
        view = owner.wait(key, timeout=10)
    assert view["state"] == "completed" and view["usage"] == {"checks": 4}
    events = [e for e in view["events"] if e["kind"] == "decision"]
    old, blocked, allowed, later = [e["evidence"] for e in events]
    assert old["state"] == "ready_to_test" and old["support"] == old["minimum"] == 0
    assert old["sources"] == 2 and len(old["members"]) == 3
    assert (
        blocked["action"] == "disclose" and blocked["state"] == "denied" and blocked["blocked"] == 3
    )
    assert allowed["state"] == "permitted" and allowed["target"] == OUTPUT
    assert allowed["action"] == "contribute" and allowed["blocked"] == 0
    assert later["state"] == "stale" and later["previous"] == old["root"] and later["blocked"] == 3
    assert set(later["reasons"]) == {"corrected", "not_current", "overlap"}
    assert later["overlaps"] == 2 and later["groups"] == 0
    for i, m in enumerate(later["members"]):
        assert m["root"] == old["members"][i]["root"] and m["group"] == 0
        if m["access"] == "not_current":
            (index,) = m["parents"]
            assert later["members"][index - 1]["access"] == "corrected"
    comparison = next(
        e["evidence"]["assessment"] for e in view["events"] if e["kind"] == "experiment"
    )
    assert comparison == later["comparison_root"]
    verify_composition(later, checks[-1], panel=PANEL, comparison_root=comparison)
    with pytest.raises(ValueError, match="differs"):
        verify_composition(later, checks[-1], panel=PANEL)
    with Observatory(tmp_path / "history", readonly=True) as reader:
        service = Service(reader)
        html = _copy(service, view)
        snapshots = _every_step(service, html, key, view["seq"])
        early = snapshots[events[0]["seq"] - 1]
        assert early["usage"] == {"checks": 1} and early["outcome"] is None
        assert OUTPUT not in report(early) and later["root"].encode() not in _copy(service, early)
        assert "private-" not in report(view) and b"private-" not in html
        assert comparison in report(view) and "Depends on members" in report(view)
        assert "verify_composition" in report(view) and "corrected" in report(view)
    assert visits == [key] and len(calls) == original_count > 0


def test_related_positive_findings_and_conflicting_premises(tmp_path):
    first, second = _product(), _product(_comparison(method="variant"))
    a, b = Member.product("local", first), Member.product("local", second)
    equivalent = Relation(
        left=a.root, right=b.root, kind="equivalent", basis=digest("private-basis")
    )
    pack = Pack(members=(a, b), relations=(equivalent,))
    facts = _facts()
    facts["count"] = replace(facts["count"], value=3, revision="private-update")
    changed = review(
        _model(),
        facts,
        expected_root=_model().root,
        now=NOW,
        dependencies=second.workload.dependencies,
    )
    with Library(
        profile="local", owner=_allow, sources={"local": _allow}, clock=lambda: NOW
    ) as library:
        library.register(
            pack, expected_root=pack.root, products={first.root: first, second.root: second}
        )

        def check(r):
            assert first.report is not None
            return library.check(
                pack.root,
                action="evaluate",
                purpose="test",
                minimum=2,
                reviews={a.root: first.report, b.root: r},
            )

        limited = check(second.report)
        conflict = check(changed)
    seen: list[dict[str, Any]] = []
    ctx = Context("checks", tmp_path, seen.append, lambda: None)
    record_composition(ctx, limited, panel=PANEL)
    record_composition(ctx, conflict, panel=PANEL)
    old, current = [r["evidence"] for r in seen]
    assert old["state"] == "incomplete"
    assert old["sources"] == old["overlaps"] == old["groups"] == old["support"] == 1
    assert [m["group"] for m in old["members"]] == [1, 1]
    assert all(m["measured"] == "positive" and m["basis"] == "simulated" for m in old["members"])
    assert current["contradictions"] == 1 and current["state"] == "conflict"
    assert "counterexample" in current["reasons"] and "private" not in json.dumps(seen)
    verify_composition(current, conflict, panel=PANEL)
    forged = deepcopy(old)
    forged["members"][0]["group"] = 2
    with pytest.raises(ValueError, match="differs"):
        verify_composition(forged, limited, panel=PANEL)
    with pytest.raises(ValueError):
        record_composition(ctx, limited, panel=PANEL, comparison_root="private-artifact")
    assert len(seen) == 2


def test_dense_pack_retains_all_links_and_counts_an_absent_parent(tmp_path):
    members: list[Member] = []
    for i in range(32):
        members.append(
            Member.external(
                "sender",
                root=digest(i),
                contract=digest("opaque"),
                terms=digest("owner"),
                parents=tuple(m.root for m in members) or (digest("private-parent"),),
            )
        )
    pack = Pack(members=tuple(members))
    with Library(
        profile="recipient", owner=_allow, sources={"sender": _allow}, clock=lambda: NOW
    ) as lib:
        lib.register(pack, expected_root=pack.root)
        incomplete = lib.check(pack.root, action="evaluate", purpose="trial")
    seen: list[dict[str, Any]] = []
    record_composition(
        Context("dense", tmp_path, seen.append, lambda: None), incomplete, panel=PANEL
    )
    view = seen[0]["evidence"]
    assert len(canonical(view)) <= 16384 and digest("private-parent") not in json.dumps(view)
    assert view["missing"] == 33 and "opaque" in view["reasons"] and view["state"] == "incomplete"
    assert len(view["members"]) == 32 and sum(m["outside"] for m in view["members"]) == 1
    assert sum(len(m["parents"]) for m in view["members"]) == 496
    verify_composition(view, incomplete, panel=PANEL)


def test_measured_outcome_has_no_computational_claim_and_access_can_lapse(tmp_path):
    comparison = _comparison()
    with Catalog(profile="local", clock=lambda: NOW) as owner:
        finding = comparison.capture(owner, run_id="private-run", operations=("batch",))
        product = produce(finding, comparison=comparison, explanation=_explanation())
    m = Member.product("local", product)
    pack = Pack(members=(m,))
    grants = {}

    def issuer(request):
        grants[request.action] = _allow(request)
        return grants[request.action]

    options: dict[str, Any] = dict(
        profile="local", owner=_allow, sources={"local": issuer}, clock=lambda: NOW
    )
    path = tmp_path / "reader.sqlite"
    with Library(path, **options) as lib:
        lib.register(pack, expected_root=pack.root, products={m.root: product})
        old = lib.check(pack.root, action="evaluate", purpose="trial")
        matched = lib.check(
            pack.root,
            action="evaluate",
            purpose="trial",
            reviews={product.root: product.workload},
            minimum=1,
            retain=True,
        )
        restricted = lib.check(
            pack.root,
            action="evaluate",
            purpose="trial",
            reviews={product.root: product.workload},
            minimum=1,
            bases=("recorded",),
        )
        lib.revoke(grants["evaluate"].root)
    with Library(path, **options) as lib:
        reloaded = lib.recall(matched.root)
        new = lib.check(pack.root, action="evaluate", purpose="trial", previous=old)
    seen: list[dict[str, Any]] = []
    ctx = Context("checks", tmp_path, seen.append, lambda: None)
    record_composition(ctx, old, panel=PANEL)
    record_composition(ctx, new, panel=PANEL)
    record_composition(ctx, reloaded, panel=PANEL)
    record_composition(ctx, restricted, panel=PANEL)
    before, later, same, excluded = [e["evidence"] for e in seen]
    assert same["state"] == "ready_to_test" and same["members"][0]["check"] == "matched"
    assert same["members"][0]["basis"] == "simulated"
    assert "excluded_basis" in excluded["reasons"] and excluded["state"] == "incomplete"
    verify_composition(same, matched, panel=PANEL)
    false_source = deepcopy(same)
    false_source["members"][0]["basis"] = "recorded"
    with pytest.raises(ValueError, match="differs"):
        verify_composition(false_source, matched, panel=PANEL)
    (member,) = before["members"]
    assert member["kind"] == "observation" and member["check"] == "missing"
    assert member["measured"] == "positive" and member["access"] == "permitted"
    assert before["state"] == "incomplete" and before["groups"] == 1 and before["support"] == 0
    assert later["state"] == "denied" and later["members"][0]["access"] == "no_permission"
    assert later["previous"] == before["root"] and "private-run" not in json.dumps(seen)
    verify_composition(before, old, panel=PANEL)
