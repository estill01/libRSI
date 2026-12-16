"""Private appraisals, transported evidence, stopping and commissioning."""

from dataclasses import replace

import pytest

from librsi.identity import canonical_json, digest
from librsi.intelligence.demand import (
    Alternative,
    Assessment,
    Check,
    Evidence,
    Request,
    assess,
    commission,
    compare,
    derive,
    prepare,
    price_limit,
    receive,
)
from librsi.intelligence.opportunities import Grant, Signal, consider
from librsi.intelligence.selection import Offer, Selection
from librsi.intelligence.understanding import review

from .test_intelligence_demand import LEAD, NEED, ROWS, TARGET, allow
from .test_intelligence_opportunities import _EXTRA, _activity, _trial
from .test_intelligence_understanding import _facts, _model

REQUEST = Request(
    request_id=digest("unique-1"),
    destination="reviewer",
    operation="check",
    build=digest("engine"),
    context=digest("opaque-a"),
    inputs=digest("opaque-b"),
    sources=(LEAD.root,),
    issued_at=10,
    expires_at=150,
)
ANSWER = Evidence(
    request=REQUEST.root,
    build=REQUEST.build,
    operation="check",
    receipt=digest("external receipt"),
    assumptions=digest("conditions"),
    uncertainty=digest("range"),
    status="supported",
    verification="conditional",
    gaps=(),
    issued_at=12,
    expires_at=100,
)
LOCAL = Alternative(
    demand=NEED.root,
    offer=Offer("try", "experiment", ("local-v1",), benefit=6, cost=2),
    expires_at=200,
)
BUY = Alternative(
    demand=NEED.root,
    offer=Offer(
        "buy",
        "license",
        (LEAD.root,),
        benefit=16,
        cost=3,
        verification=1,
        implementation=2,
        uncertainty=2,
        delay=2,
    ),
    leads=(LEAD,),
    expires_at=180,
    assessment=Assessment(NEED.root, REQUEST, ANSWER),
    downside=2,
)
LAB = replace(LEAD, intent="commission")
RESEARCH = Alternative(
    demand=NEED.root,
    offer=Offer("lab", "research", (LAB.root,), benefit=10, cost=4),
    leads=(LAB,),
    expires_at=120,
)


def verified(request: Request, evidence: Evidence) -> bool:
    return request == REQUEST and evidence == ANSWER


def test_service_receives_only_exact_projection_and_client_authenticates_reply():
    calls = []

    def exchange(data: bytes) -> bytes:
        calls.append(data)
        assert Request.from_json(data) == REQUEST
        assert all(
            value.encode() not in data
            for value in ("private", TARGET.owner, TARGET.topic, TARGET.baseline, NEED.root)
        )
        return ANSWER.encode()

    result = assess(
        NEED, [LEAD], REQUEST, exchange=exchange, permit=allow, verify=verified, clock=lambda: 20
    )
    assert result == BUY.assessment and calls == [REQUEST.encode()]
    assert (
        receive(
            NEED, [LEAD], REQUEST, ANSWER.encode(), permit=allow, verify=verified, clock=lambda: 21
        )
        == result
    )
    with pytest.raises(PermissionError):
        assess(
            NEED,
            [LEAD],
            REQUEST,
            exchange=exchange,
            permit=lambda c: c.action != "disclose",
            verify=verified,
            clock=lambda: 20,
        )
    assert len(calls) == 1
    with pytest.raises(ValueError, match="exact ordered"):
        prepare(
            NEED, [replace(LEAD, terms=digest("other"))], REQUEST, permit=allow, clock=lambda: 20
        )


def test_changed_grant_in_flight_or_during_verification_and_no_implicit_retry():
    live = True

    def ok(_: Check) -> bool:
        return live

    def revoked(req: Request, reply: Evidence) -> bool:
        nonlocal live
        live = False
        return verified(req, reply)

    with pytest.raises(PermissionError):
        receive(NEED, [LEAD], REQUEST, ANSWER.encode(), permit=ok, verify=revoked, clock=lambda: 20)
    live = True

    def late(_: bytes) -> bytes:
        nonlocal live
        live = False
        return ANSWER.encode()

    with pytest.raises(PermissionError):
        assess(NEED, [LEAD], REQUEST, exchange=late, permit=ok, verify=verified, clock=lambda: 20)
    attempts = []

    def down(body: bytes) -> bytes:
        attempts.append(body)
        raise TimeoutError

    with pytest.raises(TimeoutError):
        assess(
            NEED, [LEAD], REQUEST, exchange=down, permit=allow, verify=verified, clock=lambda: 20
        )
    assert len(attempts) == 1


@pytest.mark.parametrize(
    "invalid",
    [
        replace(ANSWER, build=digest("other")),
        replace(ANSWER, operation="apply"),
        replace(ANSWER, request=digest("old")),
        replace(ANSWER, expires_at=200),
        replace(ANSWER, issued_at=9),
    ],
)
def test_request_binds_engine_operation_and_lifetime(invalid: Evidence):
    with pytest.raises(ValueError, match="does not match"):
        receive(
            NEED,
            [LEAD],
            REQUEST,
            invalid.encode(),
            permit=allow,
            verify=lambda *_: True,
            clock=lambda: 20,
        )


def test_service_rejects_unnamed_assumptions_changed_proof_and_stale_answer():
    with pytest.raises(ValueError):
        replace(ANSWER, assumptions=None)
    with pytest.raises(ValueError):
        replace(ANSWER, gaps=("missing",))
    with pytest.raises(PermissionError, match="unverified"):
        receive(
            NEED,
            [LEAD],
            REQUEST,
            replace(ANSWER, receipt=digest("wrong")).encode(),
            permit=allow,
            verify=verified,
            clock=lambda: 20,
        )
    for instant in [11, 100, 150]:
        with pytest.raises(PermissionError):
            receive(
                NEED,
                [LEAD],
                REQUEST,
                ANSWER.encode(),
                permit=allow,
                verify=verified,
                clock=iter([instant] * 4).__next__,
            )
    with pytest.raises(ValueError):
        Evidence.from_json(ANSWER.encode().replace(b'"request":', b'"cost":0,"request":'))


def test_native_screen_keeps_its_own_receipt_and_conditional_scope():
    graph = _model()
    native = review(
        graph,
        _facts(),
        expected_root=graph.root,
        now=15,
        dependencies={"request": REQUEST.root, "demand": NEED.root},
    )
    check = Assessment.local(NEED, REQUEST, native, uncertainty=digest("bound"))
    assert check.evidence.receipt == native.root and check.evidence.verification == "conditional"
    assert (
        compare(NEED, [replace(BUY, assessment=check)], permit=allow, available=10, now=50).choice
        == "buy"
    )
    with pytest.raises(ValueError):
        Assessment.local(
            derive(replace(TARGET, revision=digest("new")), ROWS), REQUEST, native, uncertainty=None
        )
    revised = review(
        graph,
        {},
        expected_root=graph.root,
        now=16,
        dependencies=native.dependencies,
        previous=native,
    )
    unconfirmed = Assessment.local(NEED, REQUEST, revised, uncertainty=None)
    assert unconfirmed.evidence.gaps
    assert (
        compare(
            NEED, [replace(BUY, assessment=unconfirmed)], permit=allow, available=10, now=50
        ).choice
        is None
    )


def test_actual_native_selection_carries_complete_bills_and_stop():
    options = [BUY, RESEARCH, LOCAL]
    decision = compare(NEED, options, now=20, available=6, delay_price=0.5, permit=allow)
    assert decision.ranking == ("buy", "lab", "try", "stop")
    assert decision.estimates["buy"]["net"] == 7
    assert Selection.verify(decision.to_dict(), expected=decision.root) == decision
    assert (
        compare(NEED, options[::-1], now=20, available=6, delay_price=0.5, permit=allow).root
        == decision.root
    )
    assert compare(NEED, options, now=20, available=6, delay_price=2, permit=allow).choice == "lab"
    assert compare(NEED, options, now=20, available=6).choice == "try"
    assert compare(NEED, options, now=20, available=1, permit=allow).choice is None
    assert compare(NEED, options, now=120, available=6, permit=allow).choice == "try"
    assert (
        compare(
            NEED, [replace(LOCAL, offer=replace(LOCAL.offer, benefit=None))], now=20, available=8
        ).reason
        == "insufficient_information"
    )
    satisfied = derive(replace(TARGET, desired=14), ROWS)
    with pytest.raises(ValueError):
        compare(satisfied, [LOCAL], now=20, available=8)
    assert (
        compare(satisfied, [replace(LOCAL, demand=satisfied.root)], now=20, available=8).choice
        is None
    )
    assert (
        compare(
            NEED, [BUY], now=20, available=12, permit=lambda c: c.action != "use-evidence"
        ).choice
        is None
    )


@pytest.mark.parametrize(
    "result",
    [
        replace(ANSWER, status=status)
        for status in ("hint", "conflict", "unresolved", "unsupported", "inapplicable", "refuted")
    ]
    + [replace(ANSWER, verification=v) for v in ("unsupported", "failed", "unchecked")]
    + [replace(ANSWER, uncertainty=None)],
)
def test_a_lucrative_forecast_cannot_override_evidence(result: Evidence):
    blocked = replace(BUY, assessment=Assessment(NEED.root, REQUEST, result))
    decision = compare(NEED, [blocked, LOCAL], now=20, available=20, permit=allow)
    assert decision.choice == "try" and decision.estimates["buy"]["reasons"]


def test_joint_value_needs_joint_evidence_and_live_members():
    extra = replace(LEAD, item="layout")
    pins = (LEAD.root, extra.root)
    req = replace(REQUEST, sources=pins)
    receipt = Assessment(NEED.root, req, replace(ANSWER, request=req.root))
    pair = replace(
        BUY,
        offer=Offer("both", "combined", pins, benefit=19, cost=4, uncertainty=3),
        leads=(LEAD, extra),
        assessment=receipt,
    )
    with pytest.raises(ValueError, match="joint assessment"):
        replace(pair, assessment=BUY.assessment)
    assert compare(NEED, [BUY, pair], now=20, permit=allow, available=10).choice == "both"
    threshold = price_limit(
        NEED, [BUY, pair], "buy", now=20, permit=allow, available=10, quantum=0.01
    )
    assert threshold.competitor == "both" and threshold.maximum is None
    assert (
        compare(
            NEED, [BUY, pair], now=20, permit=lambda c: c.subject != extra.root, available=10
        ).choice
        == "buy"
    )
    for change in [
        replace(pair, downside=4),
        replace(pair, downside=None),
        replace(pair, downside=None, assessment=None),
    ]:
        assert compare(NEED, [change], now=20, permit=allow, available=10).choice is None
    with pytest.raises(ValueError):
        replace(pair, leads=(extra, LEAD))
    with pytest.raises(ValueError):
        replace(BUY, leads=(replace(LEAD, terms=digest("substituted")),))


def test_commission_rechecks_exact_brief_price_and_permission_then_worker_decides():
    options = [RESEARCH, LOCAL]
    plan = compare(NEED, options, now=20, available=10, permit=allow)
    public = Signal(
        "buyer-alias", "new-1", "commission", "paging", digest("approved-brief"), 20, 60
    )

    def gate(check: Check) -> bool:
        if check.action == "commission":
            return check == Check(
                NEED.root, "commission", digest([plan.root, public.root]), LAB.issuer
            )
        return True

    message = commission(NEED, options, plan, public, now=21, available=10, permit=gate)
    wire = canonical_json(message.to_dict())
    assert Signal.from_json(wire) == public and NEED.root not in wire
    for edited in [
        replace(public, basis=digest("new")),
        replace(public, expires_at=140),
        replace(public, topic="different"),
    ]:
        with pytest.raises(PermissionError):
            commission(NEED, options, plan, edited, now=21, available=10, permit=gate)
    cheaper = replace(RESEARCH, offer=replace(RESEARCH.offer, cost=3))
    with pytest.raises(PermissionError):
        commission(NEED, [cheaper, LOCAL], plan, public, now=21, available=10, permit=gate)
    for denied in ("commission", "disclose", "inspect", "appraise"):

        def permission(c: Check, action: str = denied) -> bool:
            return c.action != action

        with pytest.raises(PermissionError):
            commission(NEED, options, plan, public, now=21, available=10, permit=permission)
    calls: list[str] = []
    for approve in (False, True):
        trial = _trial(_EXTRA, calls)
        grant = Grant(public.root, trial, "v2", 40, "work")
        result = consider(
            _activity(),
            [],
            signals=[message, public],
            grants=[grant] if approve else [],
            permitted=[_EXTRA] if approve else [],
            verify=lambda s: s == public,
            current_revision=lambda: "v2",
            clock=lambda: 25,
            unit="work",
            available=5,
        )
        assert len(result.receipt["requests"]) == 1
        assert result.receipt["requests"][0]["admission"] == (
            "admitted" if approve else "unapproved"
        )
        assert (result.decision.investigation is not None) == approve
    assert not calls


def test_independent_wire_provider_needs_no_application_or_engine_import(tmp_path):
    import subprocess
    import sys

    # Independent standard-library consumer, no private target, data or SDK.
    source = """
import json, sys, hashlib
body = sys.stdin.buffer.read()
request = json.loads(body)
if request.get("schema") != "librsi.applicability-request/v1":
    sys.exit(1)
canonical = json.dumps(request, sort_keys=True, separators=(",",":")).encode()
response = json.loads(sys.argv[1])
response.update(request=hashlib.sha256(canonical).hexdigest(),
                build=request["build"],operation=request["operation"])
print(json.dumps(response))
"""
    fixture = ANSWER.to_dict()
    for field in ("request", "operation", "build"):
        fixture.pop(field)

    def reply(raw: bytes) -> bytes:
        return subprocess.check_output(
            [sys.executable, "-ISB", "-c", source, canonical_json(fixture)],
            input=raw,
            cwd=tmp_path,
            env={},
            timeout=10,
        )

    assert (
        assess(
            NEED, [LEAD], REQUEST, permit=allow, clock=lambda: 20, verify=verified, exchange=reply
        )
        == BUY.assessment
    )


def test_permission_to_evaluate_does_not_create_an_acquisition_or_commission():
    from librsi.intelligence.demand import scan

    trial = replace(LEAD, intent="evaluate")
    assert not scan(NEED, [trial], now=20, permit=allow).roots
    assert scan(NEED, [trial], intents=("evaluate",), now=20, permit=allow).roots == (trial.root,)
    req = replace(REQUEST, sources=(trial.root,))
    reply = replace(ANSWER, request=req.root)
    reading = assess(
        NEED,
        [trial],
        req,
        permit=allow,
        clock=lambda: 20,
        exchange=lambda raw: reply.encode(),
        verify=lambda q, e: q == req and e == reply,
    )
    assert reading.evidence.status == "supported"
    for route in (BUY, RESEARCH):
        offer = replace(route.offer, sources=(trial.root,))
        with pytest.raises(ValueError, match="intent"):
            replace(route, offer=offer, leads=(trial,), assessment=reading)
    with pytest.raises(ValueError, match="joint assessment"):
        replace(BUY, assessment=reading)


def test_check_cannot_leave_after_expiry_or_without_assessment_authority():
    calls = []

    def unexpected(raw):
        calls.append(raw)
        return ANSWER.encode()

    with pytest.raises(PermissionError, match="expired before dispatch"):
        assess(
            NEED,
            [LEAD],
            REQUEST,
            permit=allow,
            verify=verified,
            exchange=unexpected,
            clock=iter((20, REQUEST.expires_at)).__next__,
        )
    with pytest.raises(PermissionError, match="request is no longer authorized"):
        assess(
            NEED,
            [LEAD],
            REQUEST,
            permit=lambda c: c.action != "assess",
            verify=verified,
            exchange=unexpected,
            clock=lambda: 20,
        )
    assert not calls
    with pytest.raises(ValueError):
        replace(REQUEST, sources=())
    with pytest.raises(ValueError):
        replace(REQUEST, issued_at=REQUEST.expires_at)
    with pytest.raises(ValueError):
        replace(ANSWER, issued_at=ANSWER.expires_at)
    with pytest.raises(ValueError):
        replace(ANSWER, status="relevant")
    with pytest.raises(ValueError):
        replace(ANSWER, verification="endorsed")


def test_incomplete_need_can_justify_inquiry_without_clearing_a_license():
    need = derive(TARGET, ROWS, minimum_support=2)
    assert need.status == "unresolved"
    approved = Assessment(need.root, REQUEST, ANSWER)
    buy = replace(BUY, demand=need.root, assessment=approved)
    ask = replace(RESEARCH, demand=need.root)
    result = compare(need, [buy, ask], now=20, available=20, permit=allow)
    assert result.choice == "lab"
    assert "incomplete_objective" in result.estimates["buy"]["reasons"]
    with pytest.raises(ValueError, match="duplicate"):
        compare(need, [ask, ask], now=20, available=20, permit=allow)


def test_combination_cannot_alias_an_item_or_a_direct_method():
    renamed = replace(LEAD, revision=digest("another-version"))
    pair = Offer("bundle", "combined", (LEAD.root, renamed.root), 12, 2)
    with pytest.raises(ValueError, match="revisions"):
        Alternative(demand=NEED.root, offer=pair, leads=(LEAD, renamed), expires_at=120)
    with pytest.raises(ValueError, match="combination"):
        replace(BUY, offer=replace(BUY.offer, kind="combined"))
    with pytest.raises(ValueError, match="direct method"):
        replace(LOCAL, leads=(LEAD,))
    with pytest.raises(ValueError, match="evidence"):
        replace(LOCAL, downside=20)


def test_local_computation_cannot_outlive_the_earliest_fact():
    graph = _model()
    facts = _facts()
    facts["count"] = replace(facts["count"], expires_at=23)
    view = review(
        graph,
        facts,
        expected_root=graph.root,
        now=15,
        dependencies={"request": REQUEST.root, "demand": NEED.root},
    )
    assessment = Assessment.local(NEED, REQUEST, view, uncertainty=digest("conditional"))
    assert assessment.evidence.expires_at == 23 < REQUEST.expires_at
    choice = replace(BUY, assessment=assessment)
    assert compare(NEED, [choice], now=22, available=10, permit=allow).choice == "buy"
    assert compare(NEED, [choice], now=23, available=10, permit=allow).choice is None
