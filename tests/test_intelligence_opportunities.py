"""A remote ticket can add one independently priced comparison, with no authority."""

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event
from typing import Any, Literal

import pytest

from librsi.autonomous import Objective
from librsi.identity import canonical_json, digest
from librsi.intelligence.opportunities import Grant, Review, Signal, consider
from librsi.observatory import Observatory
from librsi.observatory.opportunities import submit_opportunity
from librsi.resources import AllocationPolicy, Return
from librsi.tuning import Activity, Case, TrialEstimate, prepare, prioritize

_LOCAL, _EXTRA = "private-inventory", "private-comparison"
_S = Signal("private-lab", "ticket-7", "replication", "page-count", digest("observed vote"), 10, 50)


def _activity(extra: int = 200) -> Activity:
    activity = Activity()
    for name, amount in ((_LOCAL, 100), (_EXTRA, extra)):
        activity.record_total(name, calls=8, elapsed_ns=32, work=amount)
    return activity


def _trial(
    name: str, calls: list[str], *, pause: Callable[[], None] | None = None, corrupt: bool = False
) -> TrialEstimate:
    def read(first: int, *, page: Literal[1, 4] = 1) -> tuple[list[int], int]:
        calls.append(name)
        if pause is not None:
            pause()
        result: list[int] = []
        pages = 0
        for i in range(first, first + 32, page):
            pages += 1
            result.extend(range(i, i + page))
        if corrupt and page > 1:
            result.pop()
        return result, pages

    def score(answer: tuple[list[int], int], case: Case) -> dict[str, int]:
        rows, work = answer
        reference = list(range(case.value, case.value + 32))
        return {"correct": int(rows == reference), "work": work}

    trial = prepare(
        read,
        [Case(32 * i) for i in range(8)],
        name=name,
        measure=score,
        objective=Objective(minimize="work", constraints=["correct == 1"]),
    )
    return TrialEstimate(trial, next_cost=2)


def _plan(calls: list[str]) -> dict[str, Any]:
    grant = Grant(_S.root, _trial(_EXTRA, calls), "owner-v1", 40, "work")
    return dict(
        activity=_activity(),
        local=[_trial(_LOCAL, calls)],
        signals=[_S],
        grants=[grant],
        current_revision=lambda: "owner-v1",
        permitted=[_LOCAL, _EXTRA],
        clock=lambda: 20,
        verify=lambda s: s == _S,
        available=3,
        unit="work",
    )


def _status(review: Review) -> str:
    [row] = review.receipt["requests"]
    return str(row["admission"])


def test_signal_is_bounded_versioned_and_cannot_supply_a_price_or_a_command() -> None:
    data = _S.to_dict()
    wire = canonical_json(data)
    assert Signal.from_json(wire) == _S and Signal.from_dict(data).root == digest(data)
    for patch in (
        {"schema": "librsi.research-signal/v2"},
        {"request_id": ""},
        {"kind": "approve"},
        {"topic": "private input"},
        {"issuer": "x" * 129},
        {"basis": "not-an-artifact"},
        {"issued_at": True},
        {"issued_at": -1},
        {"expires_at": 10},
        {"expires_at": 2**53},
        {"price": 0},
        {"deploy": True},
    ):
        with pytest.raises(ValueError):
            Signal.from_dict({**data, **patch})
    for malformed in ("[]", '{"issuer":"lab",' + wire[1:], " " * 4097, "[" * 2000 + "]" * 2000):
        with pytest.raises(ValueError):
            Signal.from_json(malformed)
    with pytest.raises(ValueError):
        Signal.from_dict({k: v for k, v in data.items() if k != "basis"})


def test_authenticated_request_enters_the_live_workspace_and_matches_the_local_receipt(
    tmp_path: Path,
) -> None:
    calls: list[str] = []
    plan = _plan(calls)
    grant = plan["grants"][0]
    review = consider(**plan)
    receipt = review.to_dict()
    assert review.root == digest(receipt)
    assert receipt["selected"] == 1 and receipt["local_alternative"] == 2
    assert receipt["requests"] == [
        {
            "kind": "replication",
            "signal_root": _S.root,
            "grant_root": grant.root,
            "admission": "admitted",
            "decision": "selected",
            "candidate": 1,
        }
    ]
    replay = consider(**{**plan, "signals": [_S, Signal.from_dict(_S.to_dict())]})
    assert replay.root == review.root
    earlier = prioritize(plan["activity"], plan["local"], unit="work", available=3)
    assert earlier.report["selected"] == _LOCAL and not calls
    with pytest.raises(ValueError, match="differs"):
        replace(review, decision=earlier)
    before = review.summary()
    assert before["decision"]["result"] is None
    assert [r["ranking_net"] for r in before["decision"]["candidates"]] == [18, 8]
    with Observatory(tmp_path) as owner:
        rid = submit_opportunity(owner, review.decision, submission="replication-1")
        record = owner.wait(rid, timeout=10)
        assert record["state"] == "completed" and not owner.history(mode="demo")
        assert submit_opportunity(owner, replay.decision, submission="replication-1") == rid
        assert record["outcome"]["decision"] == "recommend"
        assert record["outcome"]["evidence"]["decision"] == {
            "workflow": "opportunity",
            **review.summary()["decision"].to_dict(),
        }
    with Observatory(tmp_path) as owner:
        assert owner.read(rid) == record
    assert review.to_dict() == receipt and before["decision"]["state"] == "selected"
    summary = review.summary().to_dict()
    assert summary.pop("root") == digest(summary) and summary["review_root"] == review.root
    end = summary["decision"]
    assert end["decision_root"] == receipt["decision_root"]
    assert end["selected"] == 1 and summary["selected_kind"] == "replication"
    assert summary["admissions"] == {"admitted": 1}
    result = end["result"]
    assert not end["deployment_authorized"] and result["realized_impact"] is None
    assert result["qualification"]["mean"] == 24 and result["qualification"]["n"] == 2
    assert result["scope"] == "recommendation-only" and result["recommended"]
    assert calls == [_EXTRA] * 16
    assert record["usage"]["compute_units"] == end["application_calls"] == 16
    assert plan["local"][0].trial.available
    for secret in ("private-", "owner-v1", "ticket-7", _S.root, grant.root, _S.basis):
        assert secret not in json.dumps([summary, record])


def test_admitted_demand_cannot_override_host_controls_or_a_better_local_trial() -> None:
    calls: list[str] = []
    plan = _plan(calls)
    request = replace(_S, kind="demand")
    grant = replace(plan["grants"][0], signal_root=request.root)
    plan.update(grants=[grant], signals=[request], verify=lambda s: s == request)
    review = consider(**{**plan, "reference": _activity(extra=40)})
    assert review.receipt["selected_kind"] is None
    assert review.decision.report["selected"] == _LOCAL and _status(review) == "admitted"
    assert review.receipt["requests"][0]["decision"] == "alternative"
    assert review.decision.report["trials"][_EXTRA]["ranking_net"] == 2
    assert review.decision.report["trials"][_EXTRA]["expected_net"] == 18
    plan["activity"].record(_EXTRA, elapsed_ns=1)
    with pytest.raises(ValueError, match="traffic changed"):
        review.decision.run()
    expensive = replace(grant, estimate=replace(grant.estimate, next_cost=4))
    stalled = replace(grant, estimate=replace(grant.estimate, returns=(Return(100, 0, 3, False),)))
    for terms, reason in ((expensive, "unfunded"), (stalled, "stagnation")):
        held = consider(**{**plan, "grants": [terms], "policy": AllocationPolicy(patience=1)})
        assert held.decision.report["selected"] == _LOCAL
        assert held.receipt["requests"][0]["decision"] == reason
    changes: dict[str, Any]
    for changes in ({"permitted": []}, {"available": 1}, {"maximum_calls": 15}):
        empty = consider(**{**plan, **changes})
        assert empty.decision.investigation is None and empty.receipt["selected"] is None
        with pytest.raises(ValueError, match="no trial"):
            empty.decision.run()
    assert not calls
    corrupt = replace(grant, estimate=_trial(_EXTRA, calls, corrupt=True))
    test = consider(**{**plan, "grants": [corrupt]})
    assert test.receipt["selected_kind"] == "demand"
    assert test.decision.run().config is None
    assert set(calls) == {_EXTRA} and plan["local"][0].trial.available


def test_missing_or_denied_authority_preserves_identical_local_dispatch() -> None:
    calls: list[str] = []
    plan = _plan(calls)
    [grant] = plan["grants"]
    local_root = consider(**{**plan, "signals": []}).decision.report["root"]
    checked = []

    def broken(s: Signal) -> bool:
        checked.append(s)
        raise OSError("private authentication details")

    for change, reason in (
        ({"signals": [replace(_S, basis=digest("reworded"))]}, "unapproved"),
        ({"grants": [replace(grant, revision="expired-v0")]}, "stale-grant"),
        ({"grants": [replace(grant, unit="other")]}, "unit-mismatch"),
        ({"permitted": [_LOCAL]}, "not-permitted"),
        ({"clock": lambda: 9}, "premature"),
        ({"clock": lambda: 40}, "expired"),
        ({"clock": lambda: 50, "grants": [replace(grant, expires_at=55)]}, "expired"),
        ({"verify": None}, "unauthenticated"),
        ({"verify": lambda s: 1}, "unauthenticated"),
        ({"verify": lambda s: False}, "unauthenticated"),
        ({}, "unavailable"),
    ):
        screen = consider(**{**plan, "verify": broken, **change})
        assert _status(screen) == reason
        assert screen.decision.report["root"] == local_root
        assert "private authentication" not in json.dumps(screen.to_dict())
    assert checked == [_S] and not calls
    assert screen.decision.run().config == {"page": 4}
    assert set(calls) == {_LOCAL} and grant.estimate.trial.available


def test_untrusted_collision_cannot_hide_verified_evidence_or_replace_local_terms() -> None:
    plan = _plan([])
    [grant] = plan["grants"]
    other = replace(_S, topic="other", kind="advice")
    option = replace(grant, signal_root=other.root, estimate=_trial("alternative", []))
    plan.update(
        signals=[other, _S], grants=[option, grant], permitted=[_LOCAL, _EXTRA, "alternative"]
    )
    verified = consider(**plan)
    assert verified.receipt["selected_kind"] == "replication"
    assert verified.summary()["admissions"] == {"admitted": 1, "unauthenticated": 1}
    plan.update(verify=lambda s: s in (_S, other))
    denied = consider(**plan)
    assert denied.decision.report["selected"] == _LOCAL
    assert denied.summary()["admissions"] == {"conflict": 2}
    assert consider(**{**plan, "signals": [_S, other]}).root == denied.root
    override = replace(grant, estimate=replace(plan["local"][0], next_cost=0))
    original = consider(**{**plan, "permitted": [_LOCAL], "signals": [_S], "grants": [override]})
    assert _status(original) == "already-local"
    assert original.decision.report["trials"][_LOCAL]["next_cost"] == 2
    with pytest.raises(ValueError, match="one grant"):
        consider(**{**plan, "grants": [grant, grant]})


@pytest.mark.parametrize("change", ["authority", "expired", "backward", "authentication"])
def test_revalidate_on_dispatch(change: str) -> None:
    calls: list[str] = []
    policy = ["owner-v1", 20, True]
    plan = _plan(calls)
    plan.update(
        current_revision=lambda: policy[0], clock=lambda: policy[1], verify=lambda s: policy[2]
    )
    review = consider(**plan)
    if change == "authority":
        policy[0] = "withdrawn"
    elif change == "expired":
        policy[1] = 40
    elif change == "backward":
        policy[1] = 19
    else:
        policy[2] = False
    with pytest.raises(ValueError, match="host revision|approval"):
        review.decision.run()
    assert not calls and review.decision.investigation
    assert review.decision.investigation.trial.available
    assert review.summary()["decision"]["state"] == "selected"


def test_revoking_a_commission_preserves_in_flight_work_and_stops_the_next_callback() -> None:
    started, finish = Event(), Event()
    calls: list[str] = []
    active = True

    def pause() -> None:
        started.set()
        assert finish.wait(5)

    plan = _plan(calls)
    request = replace(_S, kind="commission")
    grant = Grant(request.root, _trial(_EXTRA, calls, pause=pause), "owner-v1", 45, "work")
    plan.update(grants=[grant], signals=[request], verify=lambda signal: active)
    screen = consider(**plan)
    assert screen.receipt["selected_kind"] == "commission"
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(screen.decision.run)
        try:
            assert started.wait(5)
            active = False
            assert not job.done()
        finally:
            finish.set()
        with pytest.raises(ValueError, match="approval"):
            job.result(timeout=5)
    assert calls == [_EXTRA] and not grant.estimate.trial.available
    assert screen.summary()["decision"]["state"] == "interrupted"
    assert screen.summary()["decision"]["result"] is None
    assert plan["local"][0].trial.available


def test_expired_advice_permits_a_historical_read_and_no_fresh_choice() -> None:
    plan = _plan([])
    signal = replace(_S, kind="advice")
    grant = replace(plan["grants"][0], signal_root=signal.root)
    proof = {signal.issuer: signal.root}
    checked: list[str] = []
    clock = 20

    def verified(s: Signal) -> bool:
        checked.append(s.request_id)
        return proof.get(s.issuer) == s.root

    plan.update(signals=[signal], grants=[grant], clock=lambda: clock, verify=verified)
    reviewed = consider(**plan)
    changed = replace(grant, estimate=replace(grant.estimate, next_cost=1))
    amended = consider(**{**plan, "grants": [changed]})
    assert grant.root != changed.root and reviewed.root != amended.root
    assert reviewed.decision.report["root"] != amended.decision.report["root"]
    assert reviewed.receipt["selected_kind"] == "advice"
    assert reviewed.decision.run().config == {"page": 4}
    assert grant.estimate.trial.choice() == {"page": 4}
    clock = grant.expires_at
    checked.clear()
    with pytest.raises(ValueError, match="approval"):
        grant.estimate.trial.choice()
    with pytest.raises(ValueError, match="approval"):
        reviewed.decision.run()
    assert reviewed.summary()["decision"]["result"]["recommended"]
    assert not checked


def test_approval_cannot_cross_expiry_inside_a_trust_check() -> None:
    calls: list[str] = []
    plan = _plan(calls)
    clock = 20
    slow = False

    def verify(s: Signal) -> bool:
        nonlocal clock
        if slow:
            clock = 40
        return s == _S

    screen = consider(**{**plan, "verify": verify, "clock": lambda: clock})
    slow = True
    with pytest.raises(ValueError, match="changed during verification"):
        screen.decision.run()
    assert not calls


def test_observation_alone_cannot_authorize_even_a_fully_funded_request() -> None:
    plan = _plan([])
    del plan["permitted"]
    screened = consider(**plan)
    assert _status(screened) == "not-permitted"
    assert not screened.decision.investigation
    assert not screened.receipt["selected"] and not screened.receipt["local_alternative"]
    for changes in ({"permitted": [_EXTRA, _EXTRA]}, {"permitted": ["unbound"]}):
        with pytest.raises(ValueError, match="permit"):
            consider(**{**plan, **changes})
    for wrong in ({"signals": [_S.to_dict()]}, {"grants": [True]}, {"permitted": _EXTRA}):
        with pytest.raises(TypeError):
            consider(**{**plan, **wrong})
    with pytest.raises(ValueError, match="clock"):
        consider(**{**plan, "clock": lambda: float("nan")})
