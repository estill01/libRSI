"""One independently assessed knowledge combination through correction and withdrawal."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from typing import Any

import pytest

from librsi.discovery import issuer
from librsi.discovery.knowledge import Catalog
from librsi.identity import canonical_json, digest
from librsi.intelligence.composition import Grant, Holder, Library, Member, Pack, Relation
from librsi.intelligence.production import Product, produce
from librsi.intelligence.understanding import Projection, review
from librsi.resources import Budget, Ledger

from .exchange_fixtures import NOW, release
from .test_discovery_issuer import _Link
from .test_intelligence_production import _comparison, _explanation, _pair
from .test_intelligence_understanding import _facts, _model


def _allow(req):
    return Grant(req.root, "v1", NOW - 10, NOW + 200)


def _record(catalog, key, *, audience=(), family=None, parents=(), lineage=(), gain=0.25):
    comparison = _comparison(pairs=(_pair(key, family=family or key, candidate=0.25 + gain),))
    graph = _model()
    facts = _facts()
    check = review(
        graph,
        facts,
        expected_root=graph.root,
        dependencies=comparison.workload.dependencies,
        now=NOW,
    )
    finding = comparison.capture(
        catalog,
        check,
        run_id=key,
        operations=("batch",),
        share_with=audience,
        expires_at=NOW + 100 if audience else None,
        disclose=bool(audience),
        contribute=bool(audience),
        lineage=lineage,
        parents=parents,
    )
    return produce(
        finding,
        check,
        workload=comparison.workload,
        stage=comparison.stage,
        comparison=comparison,
        observations=facts,
        explanation=_explanation(),
        dependencies=parents,
    )


def _library(*issuers, path=":memory:", owner=_allow, catalogs=(), clock=lambda: NOW):
    return Library(
        path,
        profile="recipient",
        sources={n: _allow for n in issuers},
        owner=owner,
        clock=clock,
        catalogs=catalogs,
    )


def _register(library, rows, *, relations=(), extra=(), purpose="trial"):
    pack = Pack(
        members=tuple(Member.product(p.finding.discovery.context, p) for p in rows) + extra,
        relations=relations,
    )
    ledger = Ledger(Budget(evaluations=32))
    assert (
        library.register(
            pack,
            expected_root=pack.root,
            products={p.root: p for p in rows},
            purpose=purpose,
            ledger=ledger,
        )
        == pack.root
    )
    assert ledger.usage["evaluations"] == sum(max(1, len(p.history)) for p in rows)
    return pack


def _decide(library, pack, rows, *, minimum=0, previous=None, age=0):
    return library.check(
        pack.root,
        action="compose",
        purpose="trial",
        reviews={p.root: p.report for p in rows},
        minimum=minimum,
        previous=previous,
        max_age=age,
    )


def _equivalent(a, b):
    return Relation(a.root, b.root, "equivalent", digest("same measured endpoint"))


def test_independence_requires_distinct_ancestry_and_an_explicit_joint_claim():
    catalogs = tuple(Catalog(profile=n, clock=lambda: NOW) for n in ("north", "west", "east"))
    a = _record(catalogs[0], "a", audience=("recipient",))
    b = _record(catalogs[1], "b", audience=("recipient",))
    c = _record(catalogs[2], "c", family="a", audience=("recipient",))
    for rows, links, support, groups in [
        ((a, b), (), 1, 2),
        ((a, b), (_equivalent(a, b),), 2, 2),
        ((a, c), (_equivalent(a, c),), 1, 1),
        ((a, b, c), (_equivalent(a, b), _equivalent(b, c)), 2, 2),
        (
            (a, b, c),
            (
                _equivalent(a, b),
                _equivalent(b, c),
                Relation(b.root, c.root, "overlap", digest("renamed case")),
            ),
            1,
            1,
        ),
    ]:
        with _library("north", "west", "east", catalogs=catalogs) as recipient:
            pack = _register(recipient, rows, relations=links)
            check = _decide(recipient, pack, rows, minimum=2)
            assert check.ready == (support >= 2)
            assert check.summary()["groups"] == groups and check.summary()["support"] == support
            assert ("insufficient_support" in check.reasons) == (support < 2)
            assert ("overlap" in check.reasons) == (groups < len(rows))
            assert str(a.comparison.pairs[0].family) not in json.dumps(check.summary())


def test_counterevidence_and_incompatible_proposals_survive_a_positive_mean():
    north = Catalog(profile="north", clock=lambda: NOW)
    south = Catalog(profile="south", clock=lambda: NOW)
    a = _record(north, "a", audience=("recipient",))
    b = _record(south, "b", gain=-0.25, audience=("recipient",))
    with _library("north", "south", catalogs=(north, south)) as library:
        pack = _register(
            library,
            (a, b),
            relations=(Relation(a.root, b.root, "incompatible", digest("mutually exclusive")),),
        )
        result = _decide(library, pack, (a, b))
        assert result.state == "conflict" and "negative" in result.reasons and not result.ready
        assert result.summary()["contradictions"] == 1
        revised = replace(pack, relations=(_equivalent(a, b),))
        library.register(revised, expected_root=revised.root, products={a.root: a, b.root: b})
        facts = _facts()
        facts["count"] = replace(facts["count"], value=2, revision="later")
        report = review(
            _model(),
            facts,
            expected_root=_model().root,
            now=NOW,
            dependencies=b.workload.dependencies,
        )
        conflict = library.check(
            revised.root,
            action="compose",
            purpose="trial",
            reviews={a.root: a.report, b.root: report},
        )
        assert conflict.state == "conflict" and "counterexample" in conflict.reasons


def test_manifest_is_canonical_and_requires_exact_measured_members():
    a = _record(Catalog(profile="north"), "a")
    b = _record(Catalog(profile="east"), "b")
    m, n = Member.product("north", a), Member.product("east", b)
    pack = Pack(members=(m, n), relations=(_equivalent(a, b),))
    assert Pack.from_bytes(pack.to_bytes(), expected_root=pack.root) == replace(
        pack, members=(n, m)
    )
    assert not set(pack.to_dict()["members"][0]) & {
        "claims",
        "pairs",
        "condition",
        "hypothesis",
        "observations",
    }
    for raw in (
        pack.to_bytes().replace(b"north", b"south"),
        b'{"schema":"bad","schema":"ok"}',
        b"{}",
    ):
        with pytest.raises(ValueError):
            Pack.from_bytes(raw, expected_root=pack.root)
    modified = pack.to_dict() | {"allow": True}
    with pytest.raises(ValueError):
        Pack.from_bytes(canonical_json(modified).encode(), expected_root=digest(modified))
    with pytest.raises(ValueError, match="duplicate"):
        Pack(members=(m, m))
    with pytest.raises(ValueError, match="cyclic"):
        Pack(members=(replace(m, parents=(n.root,)), replace(n, parents=(m.root,))))
    for products in ({a.root: a}, {a.root: b, b.root: a}):
        with pytest.raises(ValueError):
            pack.verify(products)
    with pytest.raises(ValueError):
        replace(pack, members=(replace(m, measured="negative"), n)).verify({a.root: a, b.root: b})
    with _library("north", "east") as lib:
        with pytest.raises(ValueError):
            lib.register(pack, expected_root=digest("different"))
        with pytest.raises(PermissionError, match="live issuer"):
            lib.register(pack, expected_root=pack.root, products={a.root: a, b.root: b})
        forged = Pack(members=(Member.product("east", a),))
        with pytest.raises(ValueError, match="issuer"):
            forged.verify({a.root: a})
        with pytest.raises(ValueError, match="issuer"):
            lib.register(forged, expected_root=forged.root, products={a.root: a})


def test_opaque_lossy_missing_and_stale_sources_never_create_applicability():
    graph = _model()
    facts = _facts()
    pin = digest("source document")
    lossy = Projection(
        schema="external",
        source=pin,
        mapping=digest("loss"),
        document=graph.root,
        omissions=("exceptions",),
    )
    partial = review(graph, facts, expected_root=graph.root, now=NOW, projection=lossy)
    full = review(graph, facts, expected_root=graph.root, now=NOW)
    now = NOW
    with _library("east", clock=lambda: now) as library:
        p = Member.calculation("east", partial)
        f = Member.calculation("east", full)
        unknown = Member.external(
            "east", root=pin, contract=digest("opaque-v3"), terms=digest("access")
        )
        pack = _register(library, (), extra=(p, f, unknown))

        def compute(**kwargs):
            return library.check(pack.root, action="evaluate", purpose="trial", **kwargs)

        with pytest.raises(ValueError, match="representation"):
            compute(reviews={p.root: full})
        with pytest.raises(ValueError, match="representation"):
            compute(reviews={unknown.root: full})
        checked = {p.root: partial, f.root: full}
        incomplete = compute(reviews=checked)
        assert incomplete.state == "incomplete" and set(incomplete.reasons) >= {
            "lossy",
            "opaque",
            "missing_review",
        }
        assert incomplete.summary()["omissions"] == 1
        now = NOW + 3
        assert compute(reviews=checked, max_age=2).state == "stale"
        library.retire(pin, reason="corrected", replacement=digest("source-v2"))
        changed = compute(reviews=checked, max_age=3, previous=incomplete)
        assert changed.summary()["blocked"] == 2 and "corrected" in changed.reasons
        assert (
            next(m for m in changed.summary()["members"] if m["root"] == f.root)["access"]
            == "permitted"
        )


def test_extra_holder_consent_is_per_action_per_purpose_and_cannot_be_embedded(tmp_path):
    g = _model()
    report = review(g, _facts(), expected_root=g.root, now=NOW)
    author = Holder("helper", digest("method"), digest("terms"))
    member = Member.calculation("issuer", report, holders=(author,))
    pack = Pack(members=(member,))
    requests = []

    def holder(req):
        requests.append(req)
        if req.action == "train" or req.purpose == "other":
            return None
        if req.destination == "wrong":
            return _allow(replace(req, destination="approved"))
        return _allow(req)

    path = tmp_path / "authority.sqlite"
    options: dict[str, Any] = dict(
        profile="reader",
        clock=lambda: NOW,
        owner=_allow,
        sources={"issuer": _allow, "helper": holder},
    )
    with Library(path, **options) as lib:
        lib.register(pack, expected_root=pack.root)
        assert lib.check(
            pack.root, purpose="research", action="evaluate", reviews={member.root: report}
        ).ready
        assert lib.check(pack.root, purpose="research", action="train").state == "denied"
        assert lib.check(pack.root, purpose="other", action="evaluate").state == "denied"
        with pytest.raises(PermissionError):
            lib.disclose(pack.root, purpose="research", destination="wrong")
        export = lib.disclose(pack.root, purpose="research", destination="approved")
        assert export == pack.to_bytes() and b"reading-1" not in export
        last = requests[-1]
        assert (
            last.action == "disclose"
            and last.terms == author.terms
            and last.subject == author.subject
        )
        lib.revoke(_allow(last).root)
    with Library(path, **options) as lib:
        with pytest.raises(PermissionError):
            lib.disclose(pack.root, purpose="research", destination="approved")
        assert lib.check(pack.root, purpose="research", action="inspect").state == "permitted"
        with pytest.raises(ValueError, match="conflicting replay"):
            other = Pack(members=(replace(member, holders=()),))
            lib.register(other, expected_root=other.root)
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE discovery_events SET body='{}' WHERE stream='knowledge-grant-revoked/v1'"
        )
    with Library(path, **options) as lib, pytest.raises(ValueError, match="integrity"):
        lib.check(pack.root, purpose="research", action="inspect")


def test_derivative_needs_every_input_grant_fresh_measurements_and_own_catalog_share(tmp_path):
    north, east, host = (
        Catalog(tmp_path / f"{name}.db", profile=name, clock=lambda: NOW)
        for name in ("north", "east", "recipient")
    )
    a = _record(north, "a", audience=("recipient",))
    b = _record(east, "b", audience=("recipient",))
    rows = (a, b)
    parents = (a.root, b.root)
    local = _record(host, "c", audience=("third",), parents=parents, gain=-0.25)
    copy = _record(host, "copy", audience=("third",), parents=parents, family="a")
    private = _record(host, "private", parents=parents)
    path = tmp_path / "packs.db"

    def policy(req):
        if req.action in ("contribute", "disclose") and (
            req.target != local.root or req.destination != "third"
        ):
            return None
        return _allow(req)

    options: dict[str, Any] = dict(
        profile="recipient",
        clock=lambda: NOW,
        owner=policy,
        sources={"north": _allow, "east": policy, "recipient": _allow},
        catalogs=(north, east, host),
    )
    with Library(path, **options) as lib:
        pack = _register(lib, rows)
        chain = _register(lib, (*rows, local))
        args: dict[str, Any] = dict(purpose="trial", catalog=host, destination="third")
        assert _decide(lib, chain, (*rows, local)).ready
        assert (
            lib.check(
                pack.root,
                action="contribute",
                purpose="trial",
                destination="third",
                target=local.root,
            ).state
            == "permitted"
        )
        with pytest.raises(PermissionError):
            lib.disclose(pack.root, purpose="trial", destination="third")
        with pytest.raises(ValueError, match="separate"):
            lib.contribute(pack.root, copy, **args)
        with pytest.raises(PermissionError):
            lib.contribute(pack.root, private, **args)
        with pytest.raises(ValueError):
            lib.contribute(pack.root, a, **args)
        raw = lib.contribute(pack.root, local, **args)
        delivered = Product.from_bytes(raw, expected_root=local.root)
        assert delivered.verdict == "negative" and set(delivered.dependencies) == set(parents)
        assert a.to_bytes() not in raw and b.to_bytes() not in raw
        assert a.finding.root not in raw.decode()
    with Library(path, **(options | {"catalogs": (east, host)})) as lib:
        disconnected = _decide(lib, chain, (*rows, local))
        assert disconnected.state == "stale" and disconnected.summary()["blocked"] == 2
    with Library(path, **options) as lib:
        assert _decide(lib, chain, (*rows, local)).ready
        north.revoke(a.finding.root, destination="recipient")
        assert _decide(lib, chain, (*rows, local)).state == "stale"
        with pytest.raises(PermissionError):
            lib.contribute(pack.root, local, **args)
    with Library(path, **options) as lib:
        stale = _decide(lib, chain, (*rows, local))
        assert stale.state == "stale" and stale.summary()["blocked"] == 2
        active = _register(lib, (b,))
        assert _decide(lib, active, (b,)).ready


def test_measurement_only_reuse_needs_a_matching_workload_and_explicit_evidence_basis():
    comparison = _comparison()
    with (
        Catalog(profile="recipient", clock=lambda: NOW) as owner,
        _library("recipient", catalogs=(owner,)) as lib,
    ):
        finding = comparison.capture(owner, run_id="alpha", operations=("batch",))
        p = produce(finding, comparison=comparison, explanation=_explanation())
        pack = _register(lib, (p,))
        options: dict[str, Any] = dict(purpose="trial", action="compose", minimum=1)
        assert not lib.check(pack.root, **options).ready
        matched = lib.check(pack.root, reviews={p.root: p.workload}, **options)
        assert matched.ready
        row = matched.summary()["members"][0]
        assert (row["check"], row["basis"]) == ("matched", "simulated")
        other = replace(p.workload, baseline="different")
        assert "out_of_scope" in lib.check(pack.root, reviews={p.root: other}, **options).reasons
        held = lib.check(pack.root, reviews={p.root: p.workload}, bases=("recorded",), **options)
        assert (
            not held.ready and held.summary()["support"] == 0 and "excluded_basis" in held.reasons
        )
        with pytest.raises(ValueError, match="distinct"):
            lib.check(pack.root, bases=("simulated", "simulated"), **options)


def test_version_pins_and_conflicting_results_in_one_family_cannot_inflate_support():
    with Catalog(profile="recipient") as owner, _library("recipient") as lib:
        a = _record(owner, "one")
        b = _record(owner, "two", family="one", gain=-0.25)
        pack = _register(lib, (a, b), relations=(_equivalent(a, b),))
        disputed = _decide(lib, pack, (a, b), minimum=1)
        assert disputed.state == "conflict"
        assert disputed.summary()["support"] == 0 and disputed.summary()["contradictions"] == 1
        for deps in ({}, {"ranker": "v2"}):
            different = review(
                _model(), _facts(), expected_root=_model().root, dependencies=deps, now=NOW
            )
            with pytest.raises(ValueError, match="representation"):
                lib.check(pack.root, purpose="trial", action="compose", reviews={a.root: different})
        with pytest.raises(ValueError, match="workload"):
            lib.check(pack.root, purpose="trial", action="compose", reviews={a.root: a.workload})


def test_reuse_window_never_extends_fact_or_release_lifetime_or_ignores_package_withdrawal():
    now = NOW
    g = _model()
    facts = _facts()
    facts["count"] = replace(facts["count"], expires_at=NOW + 1)
    plain = review(g, facts, expected_root=g.root, now=NOW)
    parent = release()
    attached = replace(g, package=parent.root)
    current = review(attached, _facts(), expected_root=attached.root, release=parent, now=NOW)
    assert current.valid_until == min(
        [
            parent.package.expires_at,
            *(r.expires_at for r in parent.replications if r.expires_at is not None),
        ]
    )
    with _library("north", clock=lambda: now) as lib:
        member = Member.calculation("north", plain)
        pinned = Member.calculation("north", current)
        pack = _register(lib, (), extra=(member, pinned))
        options: dict[str, Any] = dict(
            action="compose",
            purpose="trial",
            reviews={member.root: plain, pinned.root: current},
            max_age=10,
        )
        assert lib.check(pack.root, **options).ready
        now = NOW + 1
        old = lib.check(pack.root, **options)
        assert old.state == "stale" and old.summary()["blocked"] == 0
        lib.retire(parent.root, reason="withdrawn")
        withdrawn = lib.check(pack.root, **options)
        assert "withdrawn" in withdrawn.reasons and withdrawn.summary()["blocked"] == 1


@pytest.mark.parametrize("source", ["case", "comparison", "receipt", "finding", "terms"])
def test_reopening_after_correction_invalidates_only_affected_descendants(tmp_path, source):
    owner = Catalog(profile="recipient")
    a = _record(owner, "a")
    b = _record(owner, "b", parents=(a.root,))
    c = _record(owner, "c", parents=(b.root,))
    d = _record(owner, "d")
    product = Member.product("recipient", a)
    pins = {
        "case": a.comparison.pairs[0].case,
        "comparison": a.comparison.root,
        "receipt": product.finding_pin,
        "finding": a.finding.root,
        "terms": product.terms,
    }
    rows = (a, b, c, d)
    path = tmp_path / "orders.sqlite"
    with _library("recipient", path=path) as lib:
        pack = _register(lib, rows)
        initial = _decide(lib, pack, rows)
        assert initial.ready
        lib.retire(pins[source], reason="corrected", replacement=digest("corrected"))
    with _library("recipient", path=path) as lib:
        changed = _decide(lib, pack, rows, previous=initial)
        assert changed.state == "stale" and changed.summary()["blocked"] == 3
        assert changed.summary()["previous"] == initial.root
        unrelated = _register(lib, (d,))
        assert _decide(lib, unrelated, (d,)).ready


def test_recheck_issuer_lifetime_after_other_sources_and_authority_before_returning_bytes():
    now = NOW
    slow = False
    north = Catalog(profile="north", clock=lambda: now)
    east = Catalog(profile="east", clock=lambda: now)
    a = _record(north, "a", audience=("recipient",))
    b = _record(east, "b", audience=("recipient",))
    nlink = _Link(north, a.finding, expires_at=NOW + 2)
    elink = _Link(east, b.finding, expires_at=NOW + 50)

    def delay(data):
        nonlocal now
        if slow:
            now = NOW + 3
        return elink.send(data)

    links = (nlink.live, replace(elink.live, send=delay))
    with _library("north", "east", clock=lambda: now, catalogs=links) as lib:
        pack = _register(lib, (a, b), purpose="comparison")
        slow = True
        check = lib.check(pack.root, action="inspect", purpose="comparison")
        assert (
            check.state == "stale"
            and "expired" in check.reasons
            and check.summary()["blocked"] == 1
        )

    # A later resolver revokes an earlier member before disclosure finishes.
    allowed = True

    def owner(req):
        nonlocal allowed
        if req.action == "disclose":
            if not allowed:
                return None
            if req.member == pack.members[-1].root:
                allowed = False
        return _allow(req)

    with _library("north", "east", owner=owner, catalogs=(north, east)) as lib:
        _register(lib, (a, b))
        with pytest.raises(PermissionError):
            lib.disclose(pack.root, purpose="trial", destination="third")


def test_original_delivery_pinned_retrieval_and_revocation_during_fetch(tmp_path):
    owner = Catalog(tmp_path / "owner.sqlite", profile="north", clock=lambda: NOW)
    a = _record(owner, "a", audience=("recipient",))
    with Library(
        profile="north",
        owner=_allow,
        sources={"north": _allow},
        catalogs=(owner,),
        clock=lambda: NOW,
    ) as source:
        pack = _register(source, (a,))
        data = source.deliver(pack.root, a, catalog=owner, purpose="trial", destination="recipient")
        assert data == a.to_bytes()
        with pytest.raises(PermissionError):
            source.deliver(pack.root, a, catalog=owner, purpose="trial", destination="third")

    visits = []

    def fetch(pin):
        visits.append(pin)
        return data

    def revoke(pin):
        owner.revoke(a.finding.root, destination="recipient")
        return fetch(pin)

    with _library("north", catalogs=(owner,)) as lib:
        _register(lib, (a,))
        assert lib.read(pack.root, a.root, purpose="trial", fetch=fetch).root == a.root
        with pytest.raises(ValueError):
            lib.read(pack.root, a.root, purpose="trial", fetch=lambda _: b"{}")
        with pytest.raises(PermissionError):
            lib.read(pack.root, a.root, purpose="trial", fetch=revoke)
        with pytest.raises(PermissionError):
            lib.read(pack.root, a.root, purpose="trial", fetch=fetch)
        assert visits == [a.root, a.root]


@pytest.mark.parametrize(
    "restriction", ["helper", "withdrawn", "case", "catalog", "grant", "terms"]
)
def test_derivative_release_never_ignores_output_rights_or_source_aliases(tmp_path, restriction):
    north = Catalog(tmp_path / "north.db", profile="north", clock=lambda: NOW)
    host = Catalog(tmp_path / "host.db", profile="recipient", clock=lambda: NOW)
    a = _record(north, "a", audience=("recipient",))
    overlap = (a.comparison.pairs[0].case,) if restriction == "case" else ()
    c = _record(host, "c", audience=("third",), parents=(a.root,), lineage=overlap)
    helper = Holder("helper", digest("additional author"), digest("terms"))
    enabled = True

    def helper_scope(req):
        if not enabled and req.action == "contribute":
            return None
        return _allow(req)

    def recipient_scope(req):
        if req.action == "contribute" and req.member == c.root:
            issued[req.pack] = _allow(req)
        return _allow(req)

    issued: dict[str, Grant] = {}
    options: dict[str, Any] = dict(
        profile="recipient",
        clock=lambda: NOW,
        owner=_allow,
        sources={"north": _allow, "recipient": recipient_scope, "helper": helper_scope},
        catalogs=(north, host),
    )
    path = tmp_path / "authority.db"
    call: dict[str, Any] = dict(catalog=host, purpose="trial", destination="third")
    with Library(path, **options) as lib:
        pack = _register(lib, (a,))
        output = Member.product("recipient", c, holders=(helper,))
        combined = Pack(members=(*pack.members, output))
        lib.register(combined, expected_root=combined.root, products={a.root: a, c.root: c})
        if restriction == "case":
            assert set(c.comparison.evidence_ids).isdisjoint(a.evidence_ids)
            assert not set(c.evidence_ids).isdisjoint(a.evidence_ids)
            with pytest.raises(ValueError, match="separate"):
                lib.contribute(pack.root, c, **call)
            return
        assert lib.contribute(pack.root, c, **call) == c.to_bytes()
        with pytest.raises(ValueError, match="original"):
            lib.deliver(combined.root, c, **call)
        if restriction == "helper":
            enabled = False
        elif restriction == "withdrawn":
            lib.retire(c.root, reason="withdrawn")
        elif restriction == "terms":
            lib.retire(helper.terms, reason="superseded", replacement=digest("new terms"))
        elif restriction == "grant":
            lib.revoke(issued[combined.root].root)
        else:
            archive = Catalog(profile="recipient", clock=lambda: NOW)
            assert _record(archive, "c", audience=("third",), parents=(a.root,)).root == c.root
            host.revoke(c.finding.root, destination="third")
            with pytest.raises(PermissionError, match="configured"):
                lib.contribute(pack.root, c, **(call | dict(catalog=archive)))
    with Library(path, **options) as lib:
        with pytest.raises(PermissionError):
            lib.contribute(pack.root, c, **call)
        assert _decide(lib, pack, (a,)).ready


def test_archived_assessment_finds_affected_outputs_and_requires_new_disclosure_authority(tmp_path):
    path = tmp_path / "retained.sqlite"
    owner = Catalog(profile="recipient")
    a = _record(owner, "one")
    b = _record(owner, "two", parents=(a.root,))
    c = _record(owner, "three")
    rows = (a, b, c)
    count = 0
    grants = {}
    permitted = None

    def resolve(req):
        nonlocal count
        count += 1
        if req.action == "disclose" and (not permitted or req.target != permitted):
            return None
        g = _allow(req)
        grants[(req.member, req.action)] = g
        return g

    with _library("recipient", path=path, owner=resolve) as lib:
        pack = _register(lib, rows)
        original = _decide(lib, pack, rows)
        with pytest.raises(KeyError):
            lib.recall(original.root)
        recorded = lib.check(
            pack.root,
            action="compose",
            purpose="trial",
            reviews={p.root: p.report for p in rows},
            retain=True,
        )
        assert recorded.root == original.root
        grant = grants[(a.root, "compose")]
        size = count
    with _library("recipient", path=path, owner=resolve) as lib:
        recovered = lib.recall(original.root)
        assert recovered.to_dict() == original.to_dict() and recovered.ready
        expected = {pack.root: tuple(sorted([a.root, b.root]))}
        assert (
            lib.affected(a.root)
            == lib.affected(a.comparison.pairs[0].case)
            == lib.affected(grant.root)
            == expected
        )
        assert lib.affected(digest("unknown")) == {}
        assert count == size
        with pytest.raises(PermissionError):
            lib.disclose_review(original.root, purpose="trial", destination="viewer")
        permitted = original.root
        summary = json.loads(
            lib.disclose_review(original.root, purpose="trial", destination="viewer")
        )
        assert summary == original.summary() and "bindings" not in summary
        assert grant.root not in json.dumps(summary)
        with pytest.raises(PermissionError):
            lib.disclose_review(original.root, purpose="other", destination="viewer")
        lib.revoke(grant.root)
        current = _decide(lib, pack, rows, previous=recovered)
        assert not current.ready and current.summary()["blocked"] == 2
        assert lib.recall(original.root).ready
        lib.retire(a.root, reason="withdrawn")
        with pytest.raises(PermissionError):
            lib.disclose_review(original.root, purpose="trial", destination="viewer")


def test_superseded_semantic_mapping_invalidates_joint_interpretation_only():
    owner = Catalog(profile="recipient")
    a = _record(owner, "east")
    b = _record(owner, "west")
    mapping = _equivalent(a, b)
    with _library("recipient") as lib:
        combined = _register(lib, (a, b), relations=(mapping,))
        single = _register(lib, (a,))
        assert _decide(lib, combined, (a, b), minimum=2).ready
        assert lib.affected(mapping.basis) == {combined.root: tuple(sorted([a.root, b.root]))}
        lib.retire(mapping.basis, reason="superseded", replacement=digest("new scope"))
        assert _decide(lib, combined, (a, b)).state == "stale"
        assert _decide(lib, single, (a,)).ready


def test_only_a_fully_authorized_pack_can_issue_a_derivative_across_a_third_boundary(tmp_path):
    first = Catalog(tmp_path / "producer", profile="first", clock=lambda: NOW)
    second = Catalog(tmp_path / "recipient", profile="second", clock=lambda: NOW)
    west = Catalog(tmp_path / "west", profile="west", clock=lambda: NOW)
    a = _record(first, "a", audience=("second", "third"))
    b = _record(west, "b", audience=("second", "third"))
    parents = (a.root, b.root)
    c = _record(second, "c", parents=parents, audience=("third",))
    # Even before pack registration and after a cold reopen, a legacy route
    # lacks authority to release this measurement or its native descendants.
    child = _record(second, "child", lineage=(c.finding.root,), audience=("third",))
    assert c.finding in second.history(historical=True)
    for archive in [second, Catalog(tmp_path / "recipient", profile="second", clock=lambda: NOW)]:
        assert not archive.history()
        for item in (c, child):
            assert not archive.admitted((item.finding.root,), destination="third")
            with pytest.raises(PermissionError):
                archive.export((item.finding.root,), destination="third")
    with pytest.raises(ValueError):
        replace(c, dependencies=())
    with pytest.raises(ValueError):
        replace(c, dependencies=(a.root,))
    link = _Link(second, c.finding, expires_at=NOW + 50)
    link.grant = replace(link.grant, destination="third", purpose="trial")
    link.active = link.grant
    scope = link.grant
    default = issuer.LiveIssuer(scope, send=link.send, verify=link.verify, clock=lambda: NOW)
    assert default.admitted(scope.roots, destination="third") == ()
    with Library(
        profile="second",
        owner=_allow,
        sources={"first": _allow, "west": _allow, "second": _allow},
        catalogs=(first, west, second),
        clock=lambda: NOW,
    ) as intermediary:
        inputs = _register(intermediary, (a, b))
        chain = _register(intermediary, (a, b, c))
        sent = intermediary.contribute(
            inputs.root, c, catalog=second, destination="third", purpose="trial"
        )
        decoded = Product.from_bytes(sent, expected_root=c.root)

        def answer(data):
            return intermediary.respond_derivative(
                inputs.root, c, data, catalog=second, grant=scope, sign=link.sign
            )

        live = replace(default, send=answer)
        assert live.shared(scope.roots, destination="third") == (c.finding,)
        options: dict[str, Any] = dict(
            profile="third",
            owner=_allow,
            sources={"first": _allow, "west": _allow, "second": _allow},
            clock=lambda: NOW,
        )
        with Library(**options, catalogs=(first, live)) as denied, pytest.raises(PermissionError):
            _register(denied, (a, b, decoded))
        path = tmp_path / "third"
        with Library(path, **options, catalogs=(first, west, live)) as reader:
            outer = _register(reader, (a, b, decoded))
            assert outer.root == chain.root
            assert _decide(reader, outer, (a, b, decoded)).ready
            west.revoke(b.finding.root, destination="third")
            assert _decide(reader, outer, (a, b, decoded)).state == "stale"
        # The original producer separately withdraws access from the second
        # installation, leaving the reader's own direct grant intact.
        first.revoke(a.finding.root, destination="second")
        assert first.admitted((a.finding.root,), destination="third")
        with pytest.raises(PermissionError):
            live.shared(scope.roots, destination="third")
        with Library(path, **options, catalogs=(first, west, live)) as reader:
            changed = _decide(reader, outer, (a, b, decoded))
            assert changed.state == "stale" and changed.summary()["blocked"] == 2
    assert c.finding.root in second.change_dependency("ranker", "v2")
    assert second.change_dependency("ranker", "v2") == ()
