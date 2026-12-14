"""Information value, governed acquisition and preference review."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pytest

from librsi.discovery.acquisition import Inquiry, Snapshot
from librsi.discovery.contracts import Action, DiscoverySpec
from librsi.discovery.information import Opportunity, gaps, refresh, sample, stress
from librsi.discovery.preferences import Preference, review
from librsi.discovery.source_value import evaluate_source
from librsi.resources import Budget, Ledger
from librsi.sessions import Case, Cohort, Cohorts, Criterion, Goal, Request, Route, Sessions
from librsi.sessions.curation import CaseSource
from librsi.sessions.metrics import assess, select
from tests.test_goal_contracts import ACCURACY, LATENCY, session_host


def test_dsc_032_gaps():
    rows = Cohort(
        "training",
        (
            Case("a", {"v": 2}, entity="repeat"),
            Case("b", {"v": 3}, entity="repeat"),
            Case("c", {"v": 4}, time=4),
            Case("d", {"x": 1}, time=4),
        ),
    )
    panels = Cohorts(rows, (), ())
    kwargs: dict[str, Any] = dict(
        annotations={"a": ["A", "B"], "c": ["C", "C"], "d": ["A"]},
        predictions={"a": "A", "c": "D"},
        expected={"all": 0.8, "absent": 0.2},
        required=["v"],
        as_of=5,
        max_age=2,
    )
    result = gaps(panels, **kwargs)
    assert result["counts"] == {
        "missing:v": 1,
        "stale": 1,
        "contradiction": 1,
        "model_error": 1,
        "no_prediction": 1,
        "unlabeled": 1,
    }
    assert result["entities"] == 3 and result["duplicates"] == 1 and result["missing"] == ["absent"]
    assert result["coverage"]["absent"]["interval"][1] > 0 and result[
        "selection_distance"
    ] == pytest.approx(0.2)
    assert any(r["kind"] == "coverage" and "Recruit" in r["test"] for r in result["requests"])
    with pytest.raises(PermissionError):
        gaps(panels, **{**kwargs, "annotations": {"assessment": ["A"]}})


def test_dsc_033_sampling():
    trial = Opportunity("trial", "optimize", 3, 1, 1)
    proposal = Opportunity("target", "label", 10, 0.8, 3, entity="new", stratum="rare")
    other = replace(proposal, name="similar", entity="old", stratum="common")
    quote = sample(
        [trial, proposal, other], budget=7, coverage={"common": {"expected": 0.25, "observed": 0.8}}
    )
    assert quote["choice"] == "target" and not quote["representative"]
    assert quote["log"][1]["selection_probability"] == 1
    assert sample([trial, replace(proposal, price=7)], budget=7)["choice"] == "trial"
    assert sample([trial, proposal], budget=7, prior_entities=["new"])["choice"] == "trial"
    assert sample([replace(proposal, wait=2)], budget=7, wait_price=3)["choice"] == "stop"


def _inquiry(**changes):
    return replace(
        Inquiry(
            "catalog",
            "v1",
            "adjudication",
            respondent="owner",
            maximum={"dollars": 3},
            expires_at=40,
            retention=10,
            permitted=True,
            allow=("document",),
            fields={"document": "record-v1", "secret": "private-payload"},
        ),
        **changes,
    )


def _adapter(inquiry, seen):
    base = session_host()

    def execute(point, cohort, information=None):
        if point["depth"]:
            seen.append(information)
            assert information is not None
        return base.evaluate(point, cohort)

    spec = DiscoverySpec(
        "adapter",
        "owner",
        actions={
            "ask": Action(
                "acquisition",
                stage="experiment",
                source=inquiry.source,
                diagnostic=not inquiry.operational,
            )
        },
        inquiries={"ask": inquiry},
        sources={inquiry.source: inquiry.version},
    )
    return replace(
        base, discovery=spec, routes=(Route("ask", expected_gain=0.1),), evaluate=execute
    )


def test_dsc_034_acquire(tmp_path):
    seen: list[Any] = []
    queued: list[Any] = []
    inquiry = _inquiry(handler=lambda req: queued.append(req))
    host = _adapter(inquiry, seen)
    answer: dict[str, Any] = dict(
        source="catalog",
        version="v1",
        respondent="owner",
        reference="doc-ref",
        actual={"dollars": 2},
    )
    with Sessions(tmp_path, host, clock=lambda: 1) as s:
        plan = s.plan(Request())
        assert plan["projected_cost"]["minimum"]["dollars"] == 5
        initial = s.start("consult", Request(expected_plan=plan["root"]))
        assert initial["reason"] == "pending_receipt" and initial["reserved"]["dollars"] == 3
        request = initial["receipts"][0]["action_id"]
        assert queued[0]["fields"] == {"document": "record-v1"} and not seen
        assert "private-payload" not in json.dumps(s.store.receipts("consult"))
    with Sessions(tmp_path, host, clock=lambda: 3) as s:
        s.start("consult", Request())
        assert len(queued) == 1
        with pytest.raises(PermissionError):
            s.answer("consult", request, **{**answer, "respondent": "unknown"})
        disputed = s.answer(
            "consult", request, **{**answer, "reference": None, "disposition": "disputed"}
        )
        assert disputed["reserved"]["dollars"] == 3 and not seen
        assert disputed["discovery"]["questions"][0]["status"] == "disputed"
        assert disputed == s.answer(
            "consult", request, **{**answer, "reference": None, "disposition": "disputed"}
        )
        open_receipt = s.store.receipt("consult", request)
        assert open_receipt is not None and not inquiry.matches(open_receipt)
    with Sessions(tmp_path, host, clock=lambda: 3) as s:
        assert s.report("consult") == disputed
        settled = s.answer("consult", request, **answer)
        assert s.answer("consult", request, **answer) == settled
        assert s.replay("consult")["invoice"]["by_stage"]["acquisition"]["dollars"] == 2
        assert len(seen) == 1 and seen[0]["reference"] == "doc-ref"
        assert settled["spent"]["dollars"] == 3 and settled["recommended"] is None
        receipt = s.store.receipt("consult", request)
        assert receipt is not None
        assert receipt["disputes"] == [{"at": 3, "claimed": {"dollars": 2}}]
        assert inquiry.usable(receipt, 3) and not inquiry.usable(receipt, 13)
        assert not inquiry.usable(dict(receipt, settled_at=7), 13)
        assert not inquiry.usable(dict(receipt, request={**receipt["request"], "fields": {}}), 3)
        assert not inquiry.matches(dict(receipt, action_id="another-question"))
        with pytest.raises(ValueError, match="conflicting"):
            s.answer("consult", request, **{**answer, "actual": {"dollars": 1}})


@pytest.mark.parametrize("reason", ["denied", "revoked", "expired", "cancelled", "error"])
def test_unusable_answers_never_reach_a_trial(tmp_path, reason):
    seen: list[Any] = []
    now = [2]
    revoked = [False]

    def indirect(_question):
        if reason == "error":
            raise TimeoutError

    host = _adapter(_inquiry(revoked=lambda: revoked[0], handler=indirect), seen)
    with Sessions(tmp_path, host, clock=lambda: now[0]) as s:
        first = s.start("q", Request())
        token = first["receipts"][0]["action_id"]
        if reason == "expired":
            now[0] = 40
        if reason == "revoked":
            revoked[0] = True
        if reason == "cancelled":
            s.cancel("q")
        if reason == "error":
            s.reconcile("q", token, {"dollars": 1})
            result = s.start("q", Request())
        else:
            result = s.answer(
                "q",
                token,
                source="catalog",
                version="v1",
                respondent="owner",
                reference=None if reason == "denied" else "ignored",
                actual={"dollars": 1},
                disposition="denied" if reason == "denied" else "accepted",
            )
        assert not seen and result["recommended"] is None and result["spent"]["dollars"] == 1
        assert len(result["receipts"]) == 1
        receipt = s.store.receipt("q", token)
        revoked[0] = False
        assert receipt is not None and receipt["status"] == "failed"
        assert "ignored" not in json.dumps(receipt)
        assert host.discovery is not None
        assert not host.discovery.inquiries["ask"].usable(receipt, 3)
        if reason != "error":
            assert host.discovery.inquiries["ask"].matches(receipt)
            assert receipt["result"]["disposition"] == reason


@pytest.mark.parametrize("mode", ["timely", "expired", "overrun", "revoked"])
def test_question_is_bound_to_session_expiry_and_invoice(tmp_path, mode):
    now = [1]
    revoked = [False]
    source = _inquiry(handler=lambda _: None, revoked=lambda: revoked[0], operational=True)
    seen: list[Any] = []
    adapter = replace(_adapter(source, seen), expires_at=5)
    with Sessions(tmp_path / mode, adapter, clock=lambda: now[0]) as s:
        initial = s.start("q", Request())
        question = initial["discovery"]["questions"][0]
        assert question["expires_at"] == 5
        key = question["id"]
    now[0] = 5 if mode == "expired" else 2
    revoked[0] = mode == "revoked"
    amount = 4 if mode == "overrun" else 1
    answer = dict(
        source=source.source,
        version=source.version,
        respondent=source.respondent,
        reference="handle-for-trial",
        actual={"dollars": amount},
    )
    with Sessions(tmp_path / mode, adapter, clock=lambda: now[0]) as s:
        result = s.answer("q", key, **answer)
        first = s.store.receipt("q", key)
        assert first is not None and source.matches(first)
        assert s.replay("q")["invoice"]["by_stage"]["acquisition"]["dollars"] == amount
        if mode == "timely":
            assert seen and source.usable(first, 2, operational=True)
            assert not source.usable(first, 5, operational=True)
        else:
            assert not seen and result["recommended"] is None
            assert first["status"] == "failed" and first["result"]["disposition"] == mode
            assert "handle-for-trial" not in json.dumps(first)
            revoked[0] = False
            assert not source.usable(first, now[0], operational=True)
        now[0] = 6
        s.answer("q", key, **answer)
        assert s.store.receipt("q", key) == first
        with pytest.raises(ValueError, match="conflicting"):
            s.answer("q", key, **{**answer, "reference": "different"})


def test_dsc_035_stress():
    cases = Cohorts(Cohort("dev", (Case("base", {"x": 2}, entity="prior-household"),)), (), ())
    quota = Ledger(Budget(evaluations=0, compute_units=2))
    generated = stress(
        cases,
        failures=["base"],
        version="edge-v1",
        ledger=quota,
        mutations={"lower": lambda p: {"x": p["x"] - 2}, "upper": lambda p: {"x": p["x"] + 1}},
    )
    assert quota.usage["compute_units"] == 2
    with pytest.raises(ZeroDivisionError):
        [1 / c.payload["x"] for c in generated.cases]
    derived = Case("translation", "zero", ancestors=(generated.cases[0].case_id,))
    source = CaseSource("additional", "v2", (derived,), permitted=True)
    with pytest.raises(ValueError, match="additional"):
        refresh(
            cases,
            source,
            generated=(generated,),
            development=1,
            confirmations=(),
            verifications=(),
            audits=(),
        )
    renamed = Case("elsewhere", "different", ancestors=("prior-household",))
    claimed = Case("claim", "other", entity="base")
    revised = refresh(
        cases,
        replace(source, cases=(derived, renamed, claimed, Case("a", 1), Case("b", 5))),
        generated=(generated,),
        development=1,
        confirmations=(),
        verifications=(),
        audits=(1,),
    )
    assert revised.provenance["previous"] == cases.root and revised.provenance["new_scope"] == "v2"
    assert {c.case_id for group in revised.all for c in group.cases} == {"a", "b"}


def test_dsc_036_preferences():
    guard = replace(ACCURACY, key="preserved")
    goal = Goal(
        (Criterion(ACCURACY), Criterion(LATENCY), Criterion(guard, "constraint", tolerance=0)),
        priorities=("latency", "accuracy"),
    )
    cases = Cohort("dev", tuple(Case(str(k), k) for k in range(10)))

    def rows(n, elapsed, preserved=1):
        return cases.rows(
            [dict(accuracy=int(k < n), latency=elapsed, preserved=preserved) for k in range(10)]
        )

    reports = {
        k: assess(goal, rows(4, 30), candidate, alpha=0.05, census=True)
        for k, candidate in {
            "fast": rows(7, 1),
            "exact": rows(9, 4),
            "unsafe": rows(10, 0.1, 0),
        }.items()
    }
    assert select(goal, reports)["winner"] == "fast"
    initial = review(goal, reports, scope="a", price=2)
    question = initial.comparison
    assert question and question["left"] == "exact" and question["right"] == "fast"
    assert review(goal, {"fast": reports["fast"]}, scope="a").status == "no_tradeoff"
    with pytest.raises(PermissionError, match="private gate"):
        review(goal, {"fast": {**reports["fast"], "look": 1}}, scope="a")
    with pytest.raises(PermissionError, match="constraints"):
        review(goal, reports, scope="a", hypotheses=[replace(goal, criteria=goal.criteria[:-1])])
    with pytest.raises(ValueError, match="repeated preference"):
        review(goal, reports, scope="a", hypotheses=[goal, goal])
    with pytest.raises(ValueError, match="unknown preference"):
        Preference(question["id"], "skip", 0)
    with pytest.raises(ValueError, match="authorized comparison"):
        review(goal, reports, scope="a", price=2, responses=[Preference(question["id"], "left", 3)])

    def ask(*values):
        return review(
            goal,
            reports,
            scope="a",
            price=2,
            responses=[Preference(question["id"], value, 1) for value in values],
        )

    updated = ask("left")
    assert updated.status == "review" and updated.cost == 1
    replayed = ask("left", "left")
    assert replayed == updated and replayed.root == updated.root and replayed.cost == 1
    assert ask("left", "right", "left") == ask("left", "right")
    with pytest.raises(ValueError, match="conflicting charge"):
        review(
            goal,
            reports,
            scope="a",
            price=2,
            responses=[Preference(question["id"], "left", cost) for cost in (1, 2)],
        )
    next_goal = updated.approve(scope="a", expected=updated.root, accept=True)
    assert next_goal.primary.key == "accuracy" and next_goal.criteria == goal.criteria
    with pytest.raises(ValueError, match="contract"):
        select(next_goal, reports)
    fresh = {
        k: assess(next_goal, rows(4, 30), candidate, alpha=0.05, census=True)
        for k, candidate in {
            "fast": rows(7, 1),
            "exact": rows(9, 4),
            "unsafe": rows(10, 0.1, 0),
        }.items()
    }
    assert select(next_goal, fresh)["winner"] == "exact"
    for outcome in (ask("left", "right"), ask("tie"), ask("uncertain"), ask("decline")):
        assert outcome.revision is None
        assert outcome.approve(scope="a", expected=outcome.root, accept=False) == goal
        with pytest.raises(PermissionError, match="unambiguous"):
            outcome.approve(scope="a", expected=outcome.root, accept=True)
    assert ask("left", "right").status == "inconsistent"
    with pytest.raises(ValueError, match="stale"):
        updated.approve(scope="b", expected=updated.root, accept=True)


def test_dsc_037_value(tmp_path):
    snapshot = Snapshot("owner", {"record-v1": "source-version-a"}, {"dollars": 1})
    source = _inquiry(kind="document", version=snapshot.version, handler=snapshot, operational=True)
    seen: list[Any] = []
    host = _adapter(source, seen)
    with Sessions(tmp_path, host, clock=lambda: 1) as session:
        report = session.start("add", Request())
        assert report["target_met"] and len(seen) == 4
        receipt = session.store.receipt("add", report["receipts"][0]["action_id"])
        assert receipt is not None
    cases = Cohort("new", tuple(Case(f"fresh-{i}", i) for i in range(10)))

    def scores(n):
        return [{"accuracy": int(k < n)} for k in range(10)]

    def trial(inquiry=source, **kwargs):
        assert host.goal
        return evaluate_source(
            host.goal,
            inquiry,
            **{
                "receipt": receipt,
                "now": 2,
                "previous": host.cohorts,
                "fresh": cases,
                "control": scores(6),
                "assisted": scores(9),
                "direct": scores(7),
                "census": True,
                "direct_cost": 2,
                "assisted_cost": 2,
                "retrieval_per_use": 0.02,
                "uses": 100,
                "calibrated": True,
                "look": 1,
                **kwargs,
            },
        )

    linked = Cohort(
        "linked",
        (
            replace(cases.cases[0], entity="renamed-entity"),
            replace(cases.cases[1], ancestors=("renamed-entity",)),
            *cases.cases[2:],
        ),
    )
    with pytest.raises(ValueError, match="lineage"):
        trial(fresh=linked)
    result = trial()
    assert result["accepted"] and result["recurring"] == 2
    assert not trial(answer_identities=("fresh-2",))["accepted"]
    assert not trial(calibrated=False)["accepted"]
    assert not trial(now=15)["accepted"]
    assert trial(now=15, fallback=scores(8))["route"] == "fallback"
    assert not trial(direct=scores(10))["accepted"]
    with pytest.raises(ValueError, match="horizon"):
        trial(uses=-1)
    denied = replace(source, fields={"document": "missing"})
    with Sessions(tmp_path / "denied", _adapter(denied, []), clock=lambda: 1) as session:
        failed = session.start("denied", Request())
        invoice = session.store.receipt("denied", failed["receipts"][0]["action_id"])
        assert invoice is not None and invoice["status"] == "failed"
    fallback = trial(denied, receipt=invoice, fallback=scores(8))
    assert fallback["accepted"] and fallback["route"] == "fallback" and fallback["recurring"] == 0
    # Even a separately qualified fallback must include the authoritative
    # acquisition bill and match the actual source at the time of the check.
    invalid: tuple[dict[str, Any], ...] = (
        {"receipt": {}},
        {"receipt": invoice},
        {"receipt": {**receipt, "status": "dispatched"}},
        {"receipt": {**receipt, "settled_at": 2}},
        {"now": 0.5},
    )
    for overrides in invalid:
        with pytest.raises(ValueError, match="receipt"):
            trial(fallback=scores(8), **overrides)
    related = Cohort("related", tuple(replace(c, ancestors=("shared",)) for c in cases.cases))
    with pytest.raises(ValueError, match="ancestor"):
        trial(fresh=related)
    # Rows from a common ancestor can contribute once as a single cluster.
    cluster = Cohort("cluster", tuple(replace(c, entity="single") for c in related.cases))
    assert trial(fresh=cluster)["comparison"]["metrics"]["accuracy"]["n"] == 1
    delayed = Cohort("delayed", tuple(replace(c, time=1, outcome_time=3) for c in cases.cases))
    with pytest.raises(ValueError, match="future"):
        trial(fresh=delayed, now=2.99)
    assert trial(fresh=delayed, now=3)["accepted"]
    with pytest.raises(ValueError, match="fresh"):
        trial(fresh=host.cohorts.audits[0])
    with pytest.raises(ValueError, match="matched"):
        trial(direct_cost=3)


def test_bound_delivery_and_late_answer(tmp_path):
    from threading import Event

    from librsi.discovery import Answer

    waiting = Event()
    released = Event()

    def blocked(question):
        waiting.set()
        released.wait(3)
        return Answer("owner", "late", {"dollars": 1})

    used: list[Any] = []
    host = _adapter(_inquiry(handler=blocked, maximum={"dollars": 2, "seconds": 0.1}), used)
    try:
        with Sessions(tmp_path, host, clock=lambda: 1) as s:
            report = s.start("timed", Request())
            assert waiting.is_set() and report["reason"] == "pending_receipt"
            assert report["reserved"]["dollars"] == 2 and not used
            (receipt,) = s.store.receipts("timed")
            assert receipt["minimum"]["seconds"] > 0
    finally:
        released.set()
    with Sessions(tmp_path, host, clock=lambda: 3) as s:
        assert s.start("timed", Request())["reason"] == "pending_receipt"
        s.answer(
            "timed",
            receipt["action_id"],
            source="catalog",
            version="v1",
            respondent="owner",
            reference=None,
            actual={"dollars": 1},
            disposition="cancelled",
        )
        assert not used and s.replay("timed")["invoice"]["complete"]


def test_source_dependent_export_rechecks_rights(tmp_path):
    import librsi.discovery as discovery
    from librsi.discovery import Development, DiscoveryClient, Proposal
    from librsi.discovery.client import Discovery as Owner
    from librsi.discovery.contracts import Development as View
    from librsi.discovery.contracts import Proposal as Offer
    from librsi.discovery.records import Discovery as Record

    assert discovery.Discovery is Record and DiscoveryClient is Owner
    assert View is Development and Offer is Proposal and discovery.Snapshot is Snapshot
    with pytest.raises(AttributeError):
        _ = discovery.unknown
    snapshot = Snapshot("owner", {"record-v1": "restricted-value"}, {"dollars": 1})
    revoked = False
    grant = _inquiry(
        version=snapshot.version,
        handler=snapshot,
        operational=True,
        revoked=lambda: revoked,
        expires_at=4102444800,
        retention=86400,
    )
    owner = DiscoveryClient(tmp_path, {"app": _adapter(grant, [])})
    preview = owner.preview("app", Request())
    r = owner.run("app", Request(), request_id="source", plan_root=preview["root"])
    assert r["audit_supported"]
    artifact = owner.export("app", "source")
    assert artifact["status"] == "qualified"
    assert "restricted-value" not in json.dumps(artifact)
    assert artifact["required_source"]["requires_live_recheck"]
    revoked = True
    denied = owner.export("app", "source")
    assert denied["status"] == "no-change" and "artifact" not in denied
    assert any("source rights" in item for item in denied["blockers"])


def test_dsc_info_preference_votes_match_session_utility():
    """Equal counts at equal prices remain tied even when floats disagree."""
    from tests.test_goal_contracts import SATISFACTION

    goal = Goal(
        (Criterion(ACCURACY), Criterion(SATISFACTION)),
        priorities=("accuracy", "satisfaction"),
    )
    equal = Goal(goal.criteria, weights={"accuracy": 1, "satisfaction": 1})
    cases = Cohort("dev", tuple(Case(str(i), i) for i in range(10)))

    def scores(a, b):
        return cases.rows([dict(accuracy=int(i < a), satisfaction=int(i < b)) for i in range(10)])

    def measured(rule):
        return {
            name: assess(rule, scores(0, 0), scores(a, b), alpha=0.05, census=True)
            for name, a, b in [("a", 1, 2), ("b", 3, 0)]
        }

    reports = measured(goal)
    assert select(goal, reports)["winner"] == "b"
    assert select(equal, measured(equal))["winner"] is None
    unranked = Goal(goal.criteria)
    assert review(goal, reports, scope="tradeoff", hypotheses=[equal, unranked]).comparison is None
    hypotheses = (goal, equal)
    prompt = review(goal, reports, scope="tradeoff", hypotheses=hypotheses)
    assert prompt.comparison is not None
    question = prompt.comparison["id"]

    def answer(response):
        return review(
            goal,
            reports,
            scope="tradeoff",
            hypotheses=hypotheses,
            responses=[Preference(question, response, 0)],
        )

    assert answer("tie").revision == equal
    assert answer("left").status == "inconsistent"
    assert answer("right").revision == goal
    assert answer("uncertain").revision is None
    for weight, expected in ((0.25, "b"), (2, "a")):
        stronger = Goal(goal.criteria, weights={"accuracy": 1, "satisfaction": weight})
        assert select(stronger, measured(stronger))["winner"] == expected
        prompt = review(goal, reports, scope="tradeoff", hypotheses=(equal, stronger))
        assert prompt.comparison is not None
        revised = review(
            goal,
            reports,
            scope="tradeoff",
            hypotheses=(equal, stronger),
            responses=[
                Preference(prompt.comparison["id"], "left" if expected == "a" else "right", 0)
            ],
        )
        assert revised.revision == stronger
