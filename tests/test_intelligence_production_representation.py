"""A remote interpretation remains attributable, lossy and separately revocable."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from librsi.identity import digest
from librsi.intelligence.contracts import Question, Reply, adapter
from librsi.intelligence.dispatch import Consent
from librsi.intelligence.production import REPRESENTATION, Representation, enrich
from librsi.intelligence.understanding import review

from .exchange_fixtures import NOW
from .test_intelligence_dispatch import CONTEXT, RIGHTS, _advisor, _route
from .test_intelligence_production import _product, _standalone
from .test_intelligence_understanding import _facts, _model

MAPPING = digest("structured-relationships-v3")
SCHEMA = "causal.v2"


def _engine(handle):
    def respond(request: Question) -> Reply:
        assert request.stage == "representation" and request.contract == REPRESENTATION
        return Reply(
            request_root=request.root,
            status="answered",
            content=handle(request),
            actual={"cost_usd": 1.25, "compute_units": 2},
            expires_at=175,
        )

    return replace(
        _route(adapter(respond), stage="representation"),
        fields=("representation",),
        contract=REPRESENTATION,
    )


def _proposal(request: Question) -> dict[str, Any]:
    view = request.fields["representation"]
    return Representation(
        source=view["source"],
        schema=SCHEMA,
        mapping=MAPPING,
        omissions=("nonlinear-effects",),
        data={
            "edges": [["volume", "latency"]],
            "questions": ["Measure peak arrivals?"],
            "calculation": {"marginal": 0.35, "verified": True},
        },
        document=_model().root,
    ).to_dict()


def _ask(p, owner, **kw):
    args: dict[str, Any] = dict(
        required="origin",
        operation_id="supplement",
        context=CONTEXT,
        schema=SCHEMA,
        mapping=MAPPING,
        authorized=lambda item: item.root == p.root,
        include=("method", "document"),
    )
    return enrich(p, owner, **(args | kw))


def test_enrichment_is_reversible_and_the_native_subset_retains_every_loss():
    seen: list[Question] = []
    p = _product()
    before = p.to_bytes()

    def compute(request):
        seen.append(request)
        view = request.fields["representation"]
        assert view["source"] == p.root and view["mapping"] == MAPPING and view["schema"] == SCHEMA
        assert view["fields"].keys() == {"method", "document"}
        assert view["fields"]["method"]["operations"] == ("group", "evaluate")
        assert view["fields"]["document"]["version"] == 1
        assert "withheld.claims" in view["omissions"]
        assert b"reading-1" not in request.encode() and b"trial-1" not in request.encode()
        assert p.comparison.pairs[0].case.encode() not in request.encode()
        assert p.explanation.hypothesis.encode() not in request.encode()
        return _proposal(request)

    owner = _advisor(_engine(compute))
    allowed = True
    result = _ask(p, owner, authorized=lambda item: allowed and item is p)
    assert result.receipt.used and len(seen) == 1
    assert owner.ledger.usage["cost_usd"] == 1.25 and owner.book.remaining_usd == 8.75
    richer = result.read()
    assert richer.source == p.root and richer.data["calculation"]["verified"]
    assert result.original is p and p.to_bytes() == before and p.replay()
    projection = result.projection(_model())
    assert projection.source == richer.root and projection.mapping == MAPPING
    assert {"external-semantics", "nonlinear-effects", "raw-evidence", "withheld.claims"} <= set(
        projection.omissions
    )
    with pytest.raises(ValueError, match="projection"):
        result.projection(replace(_model(), version=2))
    facts = _facts()
    facts["count"] = replace(facts["count"], value=3)
    assessment = review(
        _model(), facts, expected_root=_model().root, now=NOW, projection=projection
    )
    assert assessment.verdict == "unresolved" and not assessment.excludes("size")
    assert assessment.counterexamples == ("size",)
    allowed = False
    with pytest.raises(PermissionError):
        result.read()
    allowed = True
    with pytest.raises(PermissionError):
        result.projection(_model())
    assert p.to_bytes() == before and result.receipt.actual["cost_usd"] == 1.25


def test_record_authorization_is_intersected_with_route_scopes_and_live_budgets():
    seen = []
    p = _product()

    def call(request):
        seen.append(request)
        return _proposal(request)

    route = _engine(call)
    owner = _advisor(route)
    for operation, user_grant in (("denied", False), ("truthy", 1)):
        held = _ask(p, owner, operation_id=operation, authorized=lambda p, grant=user_grant: grant)
        assert held.receipt.status == "held" and not held.receipt.dispatched
    assert not owner.book.history() and owner.ledger.usage["cost_usd"] == 0
    for right in ("consult", "observe", "disclose", "spend"):

        def authorize(r, stage, missing=right):
            return Consent(r.root, "limited", 180, tuple(k for k in RIGHTS if k != missing))

        assert _ask(p, _advisor(route, authorize=authorize)).receipt.status == "held"
    assert _ask(p, _advisor(replace(route, contract="wrong"))).receipt.status == "held"
    assert _ask(p, _advisor(replace(route, fields=()))).receipt.status == "held"
    for include in (("checks",), ("comparison",), ("finding",), ("method", "method"), ("metric",)):
        with pytest.raises(ValueError):
            _ask(p, owner, include=include)
    assert not seen and not owner.book.history()
    answer = _ask(p, owner, include=())
    assert answer.receipt.used and seen[0].fields["representation"]["fields"] == {}
    with pytest.raises(ValueError, match="already admitted"):
        _ask(p, owner, include=())
    assert len(seen) == 1 and owner.ledger.usage["cost_usd"] == 1.25


def test_withdrawal_before_dispatch_during_dispatch_and_on_read():
    p = _product()
    calls = checks = 0

    def revoke(item):
        nonlocal checks
        checks += 1
        return checks == 1

    def answer(request):
        nonlocal calls
        calls += 1
        return _proposal(request)

    owner = _advisor(_engine(answer))
    stopped = _ask(p, owner, authorized=revoke)
    assert stopped.receipt.status == "revoked" and not stopped.receipt.dispatched
    assert not calls and owner.ledger.usage["cost_usd"] == 0
    late = _ask(p, owner, operation_id="late", authorized=lambda item: calls == 0)
    assert calls == 1 and late.receipt.status == "revoked" and late.receipt.dispatched
    assert late.receipt.actual["cost_usd"] == owner.ledger.usage["cost_usd"] == 1.25
    with pytest.raises(PermissionError):
        late.read()
    active = True

    def permit(route, stage):
        return Consent(route.root, "initial", 180, RIGHTS) if active else None

    received = _ask(p, _advisor(_engine(answer), authorize=permit))
    assert received.receipt.used and received.read().source == p.root
    active = False
    with pytest.raises(PermissionError):
        received.read()


@pytest.mark.parametrize(
    "changes",
    [
        {"source": digest("other")},
        {"mapping": digest("unknown")},
        {"schema": "foreign"},
        {"permissions": ["deploy"]},
        {"verified": True},
        {"omissions": None},
        {"data": {}},
    ],
)
def test_incompatible_or_authority_bearing_envelopes_are_charged_but_unusable(changes):
    p = _product()
    owner = _advisor(_engine(lambda q: {**_proposal(q), **changes}))
    result = _ask(p, owner)
    assert result.receipt.status == "invalid" and result.receipt.dispatched
    assert result.receipt.actual["cost_usd"] == 1.25
    assert owner.ledger.usage["compute_units"] == 2 and p.replay()
    with pytest.raises(PermissionError):
        result.read()


def test_unassisted_product_can_be_enriched_by_reference_or_used_when_service_is_down():
    p = _standalone()
    source = p.to_bytes()
    pin = digest("remote-body")

    def external(request):
        view = request.fields["representation"]
        assert view["fields"].keys() == {"claims", "method", "metric"}
        assert view["fields"]["claims"]["implication"] is None
        # An independent implementation can return the opaque handle alone.
        return dict(
            source=view["source"], schema=SCHEMA, mapping=MAPPING, reference=pin, omissions=[]
        )

    route = _engine(external)
    selection = ("claims", "method", "metric")
    answer = _ask(p, _advisor(route), include=selection)
    assert answer.receipt.used and answer.read().reference == pin and not answer.read().data
    assert answer.original.to_bytes() == source
    with pytest.raises(ValueError, match="different source"):
        replace(answer, original=_product()).read()
    with pytest.raises(ValueError, match="projection"):
        answer.projection(_model())
    unavailable = _ask(p, _advisor(replace(route, send=None)), include=selection)
    assert not unavailable.receipt.used and not unavailable.receipt.dispatched
    assert unavailable.original.to_bytes() == source and unavailable.original.replay()
    with pytest.raises(PermissionError):
        unavailable.read()
