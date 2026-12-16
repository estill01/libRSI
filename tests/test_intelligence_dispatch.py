"""Authority, incurrence and usability are distinct at every advisory boundary."""

from __future__ import annotations

import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.identity import digest
from librsi.intelligence.contracts import Question, Reply, adapter
from librsi.intelligence.dispatch import Advisor, CallBook, Consent, LocalAssessment, Route
from librsi.intelligence.selection import Offer
from librsi.resources import Budget, Cancelled, Ledger

CONTEXT = {"system": "search"}
PUBLIC = {"count": 8, "private": "not-for-review"}
RIGHTS = ("observe", "consult", "disclose", "spend")


def _route(transport, *, name="origin", kind="advice", cost=2, benefit=9, stage="retrieval"):
    return Route(
        offer=Offer(name, kind, (f"{name}/v1",), benefit, cost, verification=1, implementation=0.5),
        send=transport,
        stages=(stage,),
        fields=("count",),
        contract="cache/v1",
        terms=digest([name, cost]),
        expires_at=200,
        limits={"compute_units": 10},
    )


def _consent(route, _stage):
    return Consent(route.root, "owner-v1", 180, RIGHTS)


def _record(calls):
    def respond(q):
        calls.append(q)
        return _reply(q)

    return adapter(respond)


def _advisor(*routes, book=None, authorize=_consent, clock=lambda: 100, ledger=None, **kwargs):
    return Advisor(
        routes,
        ledger=ledger or Ledger(Budget(max_cost_usd=10)),
        book=book,
        authorize=authorize,
        clock=clock,
        **kwargs,
    )


def _ask(owner, key="call-1", **kwargs):
    return owner.consult(
        "retrieval",
        PUBLIC,
        operation_id=key,
        context=CONTEXT,
        check=lambda content: content == {"reference": "review-v1"},
        **kwargs,
    )


def _reply(q: Question):
    return Reply(
        request_root=q.root,
        status="answered",
        content={"reference": "review-v1"},
        actual={"cost_usd": 1.25, "compute_units": 4},
        expires_at=175,
    )


def test_projection_does_not_touch_the_provider_and_every_read_rechecks_the_grant(tmp_path):
    calls: list[Question] = []

    def reply(request):
        calls.append(request)
        assert request.fields == {"count": 8}
        assert b"private" not in request.encode() and b"not-for-review" not in request.encode()
        return _reply(request)

    active = True

    def authorize(route, stage):
        return _consent(route, stage) if active else None

    with CallBook(tmp_path / "funds.sqlite", profile="one", limit_usd=7) as book:
        owner = _advisor(_route(adapter(reply)), book=book, authorize=authorize)
        plan = owner.preview("retrieval", PUBLIC, context=CONTEXT)
        assert not calls and not book.history() and plan.choice == "origin"
        answer = _ask(owner, expected=plan.root)
        receipt = answer.receipt
        assert len(calls) == 1 and answer.read() == {"reference": "review-v1"}
        assert receipt.selection == plan and receipt.answer_root == _reply(calls[0]).root
        assert receipt.actual == {"cost_usd": 1.25, "compute_units": 4}
        assert owner.ledger.usage["cost_usd"] == 1.25 and book.remaining_usd == 5.75
        history = book.history().to_dict()
        assert history[receipt.operation]["returned"]["receipt"] == receipt.root
        assert "review-v1" not in json.dumps(history) and "private" not in json.dumps(
            receipt.to_dict()
        )
        with pytest.raises(ValueError, match="already admitted"):
            _ask(owner)
        assert len(calls) == 1 and owner.ledger.usage["cost_usd"] == 1.25
        active = False
        with pytest.raises(PermissionError):
            answer.read()
        with pytest.raises(ValueError, match="preview"):
            _ask(owner, "changed", expected=plan.root)
        assert len(calls) == 1
    with CallBook(tmp_path / "funds.sqlite", profile="one", limit_usd=7) as reopened:
        new = _advisor(_route(adapter(reply)), book=reopened)
        with pytest.raises(ValueError, match="already admitted"):
            _ask(new)
        assert new.ledger.usage["cost_usd"] == 0 and len(calls) == 1


@pytest.mark.parametrize(
    ("kind", "stage", "needed"),
    [
        ("advice", "retrieval", RIGHTS),
        ("license", "retrieval", (*RIGHTS, "license", "purchase")),
        ("research", "research", (*RIGHTS, "experiment", "commission")),
        ("advice", "contribution", (*RIGHTS, "contribute")),
        ("experiment", "replication", (*RIGHTS, "experiment")),
    ],
)
def test_no_other_right_substitutes_for_required_consent(kind, stage, needed):
    calls: list[Question] = []
    route = _route(_record(calls), kind=kind, stage=stage)
    for omitted in needed:
        rights = tuple(k for k in needed if k != omitted) + ("train", "deploy")

        def grant(r, s, allowed=rights):
            return Consent(r.root, "g1", 180, allowed)

        owner = _advisor(route, authorize=grant)
        outcome = owner.consult(
            stage, PUBLIC, operation_id="call", context=CONTEXT, check=lambda _: True
        )
        assert (
            outcome.receipt.status == "held" and not calls and owner.ledger.usage["cost_usd"] == 0
        )
    with pytest.raises(ValueError, match="deployment"):
        replace(route, requires=("deploy",))
    with pytest.raises(ValueError, match="fee"):
        replace(route, limits={"cost_usd": 0})


def test_optional_route_can_stay_local_but_a_mandatory_verifier_never_degrades():
    calls: list[Question] = []
    local = replace(
        _route(
            _record(calls),
            name="local",
            kind="local",
            stage="verification",
        ),
        external=False,
    )
    remote = _route(None, stage="verification", benefit=30)

    def consent(r, s):
        return Consent(r.root, "g1", 180, ("consult", "spend", "observe"))

    owner = _advisor(remote, local, authorize=consent)
    args = dict(context=CONTEXT, check=lambda x: x["reference"] == "review-v1")
    stopped = owner.consult(
        "verification", PUBLIC, operation_id="mandatory", required="origin", **args
    )
    assert stopped.receipt.selection.choice is None and not calls
    verified = owner.consult("verification", PUBLIC, operation_id="optional", **args)
    assert verified.receipt.selection.choice == "local" and len(calls) == 1
    assert verified.read()["reference"] == "review-v1"


@pytest.mark.parametrize(
    "change", ["expiry", "withdraw", "cancel", "invalid", "abstain", "clock", "overrun"]
)
def test_late_rejected_and_excess_work_retains_the_actual_bill(change):
    now = 100
    active = True
    meter = Ledger(Budget(max_cost_usd=10))

    def reply(q):
        nonlocal now, active
        assert meter.remaining_cost_usd == 6.5  # Fee plus both downstream holds.
        if change == "expiry":
            now = 175
        if change == "clock":
            now = 91
        if change == "withdraw":
            active = False
        if change == "cancel":
            meter.cancel()
        if change == "invalid":
            return replace(_reply(q), content={"accepted": True})
        if change == "abstain":
            return replace(_reply(q), content={}, status="abstained")
        if change == "overrun":
            return replace(_reply(q), actual={"cost_usd": 3, "compute_units": 11})
        return _reply(q)

    def authorize(r, s):
        return _consent(r, s) if active else None

    owner = _advisor(_route(adapter(reply)), authorize=authorize, ledger=meter, clock=lambda: now)
    response = _ask(owner)
    receipt = response.receipt
    assert (
        receipt.status
        == {
            "expiry": "expired",
            "withdraw": "revoked",
            "clock": "expired",
            "cancel": "cancelled",
            "invalid": "invalid",
            "abstain": "abstained",
            "overrun": "overrun",
        }[change]
    )
    assert receipt.dispatched and not receipt.used
    with pytest.raises(PermissionError):
        response.read()
    amount = 3 if change == "overrun" else 1.25
    assert meter.usage["cost_usd"] == amount and owner.book.remaining_usd == 10 - amount
    if change == "overrun":
        with pytest.raises(Cancelled):
            meter.check()


def test_expiry_or_change_after_screen_stops_before_send():
    counter = []

    def consent(r, s):
        counter.append(True)
        return Consent(r.root, "g" + str(len(counter)), 190, RIGHTS)

    owner = _advisor(_route(lambda _: pytest.fail("unapproved dispatch")), authorize=consent)
    result = _ask(owner)
    assert result.receipt.status == "revoked" and not result.receipt.dispatched
    assert owner.ledger.usage["cost_usd"] == 0 and owner.book.remaining_usd == 10


@pytest.mark.parametrize("fault", ["timeout", "wrong-root", "wrong-bill", "crash"])
def test_uncertain_invoice_survives_restart_and_cannot_silently_retry(tmp_path: Path, fault: str):
    path = tmp_path / "budget.sqlite"

    def send(raw):
        if fault == "crash":
            raise KeyboardInterrupt
        if fault == "timeout":
            raise TimeoutError("private details")
        r = _reply(Question.from_json(raw))
        if fault == "wrong-root":
            return replace(r, request_root="0" * 64).encode()
        return replace(r, actual={"cost_usd": 0}).encode()

    with CallBook(path, profile="study", limit_usd=3) as book:
        owner = _advisor(_route(send), book=book)
        if fault == "crash":
            with pytest.raises(KeyboardInterrupt):
                _ask(owner)
        else:
            receipt = _ask(owner).receipt
            assert receipt.status == "uncertain" and receipt.actual is None
        assert owner.ledger.usage["cost_usd"] == 2 and book.remaining_usd == 1
    with CallBook(path, profile="study", limit_usd=3) as book:
        [(op, row)] = book.history().items()
        assert row["unresolved"]
        owner = _advisor(_route(send), book=book)
        assert _ask(owner, "second").receipt.status == "held"
        confirmation = dict(
            request_root=row["request"],
            actual={"cost_usd": 1, "compute_units": 2},
            evidence_root=digest("settlement"),
        )
        with pytest.raises(PermissionError):
            book.reconcile(op, terminated=False, **confirmation)
        for _ in range(2):
            book.reconcile(op, terminated=True, **confirmation)
        assert book.remaining_usd == 2 and not book.history()[op]["unresolved"]
        with pytest.raises(ValueError, match="conflicting replay"):
            book.reconcile(
                op,
                terminated=True,
                **(confirmation | {"actual": {"cost_usd": 0, "compute_units": 0}}),
            )
        with pytest.raises(ValueError, match="already admitted"):
            _ask(owner)
    with (
        CallBook(path, profile="study", limit_usd=4) as other,
        pytest.raises(ValueError, match="ceiling"),
    ):
        other.history()
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE discovery_events SET body='{}' WHERE stream='intelligence-start/v1'")
    with (
        CallBook(path, profile="study", limit_usd=3) as corrupted,
        pytest.raises(ValueError, match="integrity"),
    ):
        corrupted.history()


def test_shared_budget_excludes_a_second_caller_while_first_is_in_flight(tmp_path):
    ready = threading.Event()
    resume = threading.Event()

    def wait(q):
        ready.set()
        assert resume.wait(8)
        return _reply(q)

    def client():
        return _advisor(
            _route(adapter(wait)),
            book=CallBook(tmp_path / "shared.sqlite", profile="period", limit_usd=3),
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(_ask, client())
        try:
            assert ready.wait(8)
            assert _ask(client(), "concurrent").receipt.status == "held"
        finally:
            resume.set()
        assert pending.result().receipt.status == "answered"
    assert client().book.remaining_usd == 1.75


def test_measured_return_includes_charges_and_cannot_be_authorized_by_a_forecast():
    receipt = _ask(_advisor(_route(adapter(_reply)), margin=1)).receipt
    evaluation = LocalAssessment(
        selection_root=receipt.selection.root,
        consultation_root=receipt.root,
        comparison_root=digest("local"),
        disposition="accepted",
        benefit=5,
        cost=3,
        uncertainty=0.25,
        measured=True,
    )
    assert evaluation.net == 2
    evaluation.validate(receipt.selection, receipt=receipt)
    for bad in ({"cost": 1}, {"benefit": 4}, {"cost": 3.75}):
        with pytest.raises(ValueError):
            replace(evaluation, **bad).validate(receipt.selection, receipt=receipt)
    with pytest.raises(ValueError):
        replace(evaluation, measured=False)
    with pytest.raises(ValueError):
        replace(evaluation, comparison_root=None)
    with pytest.raises(ValueError):
        replace(evaluation, consultation_root=None).validate(receipt.selection)
    with pytest.raises(ValueError):
        replace(evaluation, benefit=3.25)
    uncertain = replace(receipt, status="uncertain", actual=None, answer_root=None)
    with pytest.raises(ValueError, match="inclusive"):
        replace(evaluation, disposition="held", consultation_root=uncertain.root).validate(
            receipt.selection, receipt=uncertain
        )


def test_authority_to_consult_never_substitutes_for_permission_to_train(tmp_path):
    from librsi.discovery.learning import ResearchMemory

    route = _route(adapter(_reply))
    args = dict(
        disposition="accepted",
        benefit=6,
        cost=3,
        uncertainty=0.3,
        measured=True,
        comparison_root=digest("owner test"),
    )
    grant = Consent(route.root, "version-1", 181, (*RIGHTS, "train"))

    def authority(r, s):
        return grant

    with ResearchMemory(tmp_path / "past.sqlite", profile="host") as memory:
        unapproved = _ask(_advisor(route))
        with pytest.raises(PermissionError):
            unapproved.record_development(
                memory, unapproved.assess(**args), run_id="no", lineage=("t0",)
            )
        assert memory.episodes() == ()
        owner = _advisor(route, authorize=authority)
        approved = _ask(owner, "paid")
        observation = approved.assess(**args)
        approved.record_development(memory, observation, run_id="dev", lineage=("family-1",))
        (episode,) = memory.episodes()
        assert episode.run_id == approved.receipt.operation and "dev" in episode.lineage
        assert (
            approved.record_development(memory, observation, run_id="dev", lineage=("family-1",))
            == episode.root
        )
        with pytest.raises(ValueError, match="conflicting replay"):
            approved.record_development(memory, observation, run_id="alias", lineage=("family-2",))
        assert episode.reward == 6 and episode.cost == 3
        assert (
            approved.receipt.root in episode.lineage
            and observation.comparison_root in episode.lineage
        )
        with pytest.raises(ValueError, match="development"):
            approved.record_development(
                memory,
                replace(observation, disposition="held", measured=False),
                run_id="new",
                lineage=("family-2",),
            )
        grant = replace(grant, revision="version-2", permissions=RIGHTS)
        with pytest.raises(PermissionError):
            approved.assess(**args)
        with pytest.raises(PermissionError):
            approved.record_development(memory, observation, run_id="new", lineage=("family-3",))
        assert memory.episodes() == (episode,)


def test_every_model_attempt_has_call_and_token_limits():
    with pytest.raises(ValueError, match="model routes"):
        _route(None, kind="model")
    op = replace(
        _route(adapter(_reply)),
        limits={"model_calls": 1, "tokens": 200},
        offer=Offer("model", "model", ("llm/v2",), 9, 2),
    )
    low = _advisor(op, ledger=Ledger(Budget(max_cost_usd=3, model_calls=1, tokens=199)))
    result = _ask(low)
    assert not result.receipt.dispatched and low.ledger.usage["tokens"] == 0


def test_sibling_attempt_loses_the_last_reservation_without_a_phantom_debit(tmp_path):
    barrier = threading.Barrier(2)
    path = tmp_path / "period.db"

    def client():
        checks = 0

        def current(r, stage):
            nonlocal checks
            checks += 1
            if checks == 1:
                barrier.wait(5)
            return _consent(r, stage)

        return _advisor(
            _route(adapter(_reply)),
            authorize=current,
            book=CallBook(path, profile="p", limit_usd=2),
        )

    left, right = client(), client()
    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(_ask, owner, key) for owner, key in ((left, "a"), (right, "b"))]
        replies = [future.result().receipt for future in calls]
    assert sorted(r.status for r in replies) == ["answered", "held"]
    assert sum(o.ledger.usage["cost_usd"] for o in (left, right)) == 1.25
    assert left.book.remaining_usd == 0.75


def test_bundle_requires_full_authority_and_cannot_reopen_a_withdrawn_reply():
    calls: list[Question] = []
    rights = (*RIGHTS, "commission", "experiment", "license", "purchase")
    offer = Offer("bundle", "combined", ("model-1", "catalog-1", "lab-1"), 9, 2)
    base = _route(_record(calls))
    with pytest.raises(ValueError, match="component"):
        replace(base, offer=offer)
    components = ("model", "license", "research")
    with pytest.raises(ValueError, match="token"):
        replace(base, offer=offer, components=components)
    route = replace(
        base,
        offer=offer,
        components=components,
        limits={"model_calls": 1, "tokens": 25},
        send=adapter(
            lambda q: replace(_reply(q), actual={"cost_usd": 2, "model_calls": 1, "tokens": 13})
        ),
    )
    assert route.permissions("retrieval") == set(rights)
    allowed = False

    def consent(r, s):
        return Consent(r.root, "owner", 190, rights if allowed else rights[:-1])

    advisor = _advisor(route, authorize=consent)
    assert _ask(advisor).receipt.status == "held"
    allowed = True
    response = _ask(advisor)
    assert response.read()["reference"] == "review-v1"
    allowed = False
    with pytest.raises(PermissionError):
        response.read()
    allowed = True
    with pytest.raises(PermissionError):
        response.read()
    assert advisor.ledger.usage["tokens"] == 13


def test_affordability_survives_ledger_changes_during_admission():
    bills: list[Question] = []
    account = Ledger(Budget(max_cost_usd=10))

    def changed(route, stage):
        account.charge(cost_usd=8, operation_id="other-use")
        return _consent(route, stage)

    advisor = _advisor(_route(_record(bills)), ledger=account, authorize=changed)
    held = _ask(advisor)
    assert not bills and not held.receipt.dispatched and held.receipt.status == "held"
    assert account.remaining_cost_usd == 2 and not advisor.book.history()


def test_dispatch_protects_funding_for_follow_up_and_releases_only_that_hold():
    from librsi.resources import BudgetExceeded

    account = Ledger(Budget(max_cost_usd=3.5))

    def reply(q):
        assert account.remaining_cost_usd == 0
        with pytest.raises(BudgetExceeded):
            account.charge(cost_usd=0.01)
        return _reply(q)

    result = _ask(_advisor(_route(adapter(reply)), ledger=account))
    assert result.receipt.used and account.remaining_cost_usd == 2.25


def test_bounded_delay_needs_an_observation_even_if_time_is_free():
    from librsi.intelligence.selection import choose

    option = Offer("offline", "local", ("host",), 10, 1)
    plan = choose([option], context=CONTEXT, available=2, max_delay=1)
    verdict = LocalAssessment(
        selection_root=plan.root,
        disposition="accepted",
        benefit=4,
        uncertainty=0.1,
        cost=1,
        measured=True,
        comparison_root=digest("measured"),
    )
    with pytest.raises(ValueError, match="delay"):
        verdict.validate(plan)


def test_preview_pins_exact_authority_and_projection_but_learning_uses_scope():
    calls: list[Question] = []
    route = _route(_record(calls))
    initial = _advisor(route).preview("retrieval", PUBLIC, context=CONTEXT)
    changed = PUBLIC | {"count": 66}
    advisor = _advisor(route)
    updated = advisor.preview("retrieval", changed, context=CONTEXT)
    assert initial.root != updated.root
    assert initial.context == updated.context
    assert (
        initial.episode(run_id="a", cost=1, before=0, after=2).features
        == updated.episode(run_id="b", cost=2, before=0, after=3).features
    )
    with pytest.raises(ValueError, match="preview"):
        advisor.consult(
            "retrieval",
            changed,
            operation_id="changed",
            context=CONTEXT,
            check=lambda x: True,
            expected=initial.root,
        )
    for amended in (
        _advisor(replace(route, fields=("private",))),
        _advisor(replace(route, terms=digest("amended"))),
        _advisor(replace(route, contract="cache/v2")),
        _advisor(route, authorize=lambda r, s: Consent(r.root, "owner-v2", 180, RIGHTS)),
    ):
        with pytest.raises(ValueError, match="preview"):
            _ask(amended, expected=initial.root)
    assert not calls


def test_elapsed_authorization_window_stops_before_send():
    calls: list[Question] = []
    advisor = _advisor(_route(_record(calls)), max_delay=0)
    response = _ask(advisor)
    assert response.receipt.status == "expired" and not calls
    assert advisor.ledger.usage["cost_usd"] == 0 and advisor.book.remaining_usd == 10


def test_semantically_empty_reply_with_bound_overrun_is_not_a_discount():
    route = _route(
        adapter(
            lambda q: replace(_reply(q), actual={"cost_usd": 3, "compute_units": 4}, content={})
        )
    )
    owner = _advisor(route)
    assert _ask(owner).receipt.status == "overrun"
    assert owner.ledger.usage["cost_usd"] == 3 and owner.book.remaining_usd == 7
    with pytest.raises(Cancelled):
        owner.ledger.check()


@pytest.mark.parametrize(("gain", "usable"), [(6, False), (-2, True)])
def test_rejected_recommendations_cannot_be_taught_as_profitable(tmp_path, gain, usable):
    from librsi.discovery.learning import ResearchMemory

    advisor = _advisor(
        _route(adapter(_reply)),
        authorize=lambda r, s: Consent(r.root, "one", 180, (*RIGHTS, "train")),
    )
    response = _ask(advisor)
    assessment = response.assess(
        disposition="rejected",
        benefit=gain,
        cost=3,
        uncertainty=0.25,
        measured=True,
        comparison_root=digest("host test"),
    )
    with ResearchMemory(tmp_path / "decisions.sqlite", profile="app") as memory:
        response.record_development(memory, assessment, run_id="trial", lineage=("family",))
        (episode,) = memory.episodes()
        assert episode.cost == 3 and assessment.root in episode.lineage
        if usable:
            assert episode.reward == -2 and episode.status == "observed"
        else:
            assert episode.reward is None and episode.status == "failed"
