"""Discovery choices use the existing session controller and approval ledger."""

from __future__ import annotations

import shutil
from copy import deepcopy
from dataclasses import replace

import pytest

from librsi.discovery.application import check
from librsi.discovery.contracts import DiscoverySpec
from librsi.identity import digest
from librsi.lifecycle import Lifecycle
from librsi.sessions import Case, Cohort, Request, Sessions
from tests.test_goal_contracts import session_host


def _activation(*, drift=False, ordinary=False):
    h = session_host(two_candidates=True)

    def evaluate(point, group):
        if ordinary:
            if point["depth"] == 1:
                return [{"accuracy": 0} for _ in group.cases]
            return h.evaluate(point, group)
        good = point["depth"] == 2 and (not drift or group.name != "drift")
        return [{"accuracy": int(good)} for _ in group.cases]

    def batch(name):
        return Cohort(name, tuple(Case(f"{name}-{i}", f"{name}-case-{i}") for i in range(2)))

    return replace(
        h,
        discovery=DiscoverySpec("binding", "alice"),
        evaluate=evaluate,
        cohorts=replace(
            h.cohorts,
            development=batch("dev"),
            confirmations=(batch("confirm"),),
            verifications=(batch("verify"),),
            audits=(batch("audit"),),
            monitoring=(batch("after"), batch("drift")),
        ),
        allow_adoption=True,
        costs={**h.costs, "adoption": {"dollars": 1}, "monitoring": {"dollars": 2}},
    )


@pytest.mark.slow
def test_dsc_052_recheck(tmp_path, monkeypatch):
    adapter = replace(_activation(drift=True), expires_at=150)
    active = tmp_path / "owner"
    with Sessions(active, adapter, clock=lambda: 100) as s:
        assert not s.plan(Request(mode="automatic_if_qualified"))["ready"]
        report = s.start("s", Request())
        assert report["active"] == report["baseline"] and report["audit_supported"]
        artifact = digest(report["recommended"])
        args = dict(
            artifact_root=artifact, target_root=report["active_version"], approval_id="owner"
        )
        with pytest.raises(ValueError, match="exact"):
            s.apply("s", **{**args, "artifact_root": "changed"})
        with pytest.raises(ValueError, match="exact"):
            s.apply("s", **{**args, "target_root": "changed"})
        original = s.store.settle

        def interrupted(sid, key, *rest, **kwargs):
            if key.startswith("adoption:"):
                raise KeyboardInterrupt
            return original(sid, key, *rest, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(s.store, "settle", interrupted)
            with pytest.raises(KeyboardInterrupt):
                s.apply("s", **args)
    # Clone a closed checkpoint once. Reuse the same authentic proof on
    # independent branches instead of running a new learning pass per fault.
    expired = shutil.copytree(active, tmp_path / "expired")
    with Sessions(expired, adapter, clock=lambda: 151) as s:
        closed = s.apply("s", **args)
        assert closed["active"] == report["baseline"]
        assert closed["discovery"]["application"]["status"] == "rolled_back"
        assert closed["discovery"]["application"]["interrupted_by"] == "expired"
        assert closed["spent"]["dollars"] == report["spent"]["dollars"] + 1
        assert not s.store.load("s")["open"]
        assert closed == s.apply("s", **args)
    for overrun in (False, True):
        lost = shutil.copytree(active, tmp_path / f"lost-{overrun}")

        def missing(*args, **kwargs):
            raise TimeoutError

        with Sessions(lost, replace(adapter, evaluate=missing), clock=lambda: 110) as s:
            pending = s.apply("s", **args)
            assert pending["reason"] == "pending_receipt"
            assert pending["active"] == report["recommended"]
            assert not pending["discovery"]["application_current"]
            with pytest.raises(ValueError):
                s.rollback("s", artifact_root=artifact, approval_id="early")
            assert pending == s.apply("s", **args)
            s.reconcile("s", "monitoring:0", {"dollars": 3 if overrun else 1})
            recovered = s.apply("s", **args)
            assert recovered["active"] == report["baseline"]
            assert recovered["status"] == ("cancelled" if overrun else "completed")
            assert recovered["discovery"]["application"]["status"] == "rolled_back"
    with Sessions(active, adapter, clock=lambda: 110) as s:
        applied = s.apply("s", **args)
        assert applied["discovery"]["application"]["status"] == "verified"
        assert applied["active"] == report["recommended"]
        assert applied["spent"]["dollars"] == report["spent"]["dollars"] + 3
        assert s.apply("s", **args) == applied
        token, plan = s._open("s")
        altered = deepcopy(token["state"])
        altered["publication"]["root"] = "altered"
        with pytest.raises(ValueError, match="receipt"):
            check(s._worker("s", plan), altered)
    cancelled = shutil.copytree(active, tmp_path / "cancelled")
    with Sessions(cancelled, adapter, clock=lambda: 155) as s:
        s.cancel("s")
        withdrawal = dict(artifact_root=artifact, approval_id="withdraw")
        with pytest.raises(ValueError):
            s.rollback("s", artifact_root="unreviewed", approval_id="bad-id")
        with pytest.raises(ValueError):
            s.rollback("s", artifact_root=artifact, approval_id="owner")
        old = Lifecycle.monitor

        def interrupted_restore(*args, **kwargs):
            old(*args, **kwargs)
            raise KeyboardInterrupt

        with monkeypatch.context() as patch:
            patch.setattr(Lifecycle, "monitor", interrupted_restore)
            with pytest.raises(KeyboardInterrupt):
                s.rollback("s", **withdrawal)
        undone = s.rollback("s", **withdrawal)
        assert undone["status"] == "cancelled" and undone["active"] == report["baseline"]
        assert undone["spent"] == applied["spent"]
        assert s.rollback("s", **withdrawal) == undone
    with Sessions(active, adapter, clock=lambda: 110) as s:
        assert s.report("s") == applied
        old = Lifecycle.monitor

        def crash(*args, **kwargs):
            old(*args, **kwargs)
            raise KeyboardInterrupt

        with monkeypatch.context() as patch:
            patch.setattr(Lifecycle, "monitor", crash)
            with pytest.raises(KeyboardInterrupt):
                s.monitor("s")
    with Sessions(active, adapter, clock=lambda: 110) as s:
        reverted = s.monitor("s")
        assert reverted["active"] == report["baseline"]
        assert reverted["discovery"]["application"]["status"] == "rolled_back"
        assert reverted["monitoring"][-1]["action"] == "deactivate"
        assert reverted["spent"]["dollars"] == applied["spent"]["dollars"] + 2
        with pytest.raises(ValueError):
            s.monitor("s")
        assert s.apply("s", **args) == reverted
    with Lifecycle(active / "lifecycle.sqlite", compress=True) as registry:
        assert [ev["kind"] for ev in registry.history(adapter.target_id)].count("deactivate") == 1


def _approval(report):
    return dict(
        artifact_root=digest(report["recommended"]),
        target_root=report["active_version"],
        approval_id="apply-approved-artifact",
    )


def test_proposals_cannot_override_scope_or_change_probe_identity(tmp_path):
    from librsi.discovery.contracts import Action, Proposal
    from librsi.discovery.diagnosis import Probe
    from librsi.sessions import Route

    base = session_host(two_candidates=True)
    options: list[Proposal] = []
    spec = DiscoverySpec(
        "env",
        "alice",
        actions={"ideal": Action("probe", diagnostic=True), "test": Action("search")},
        probes={"ideal": Probe("ideal", ("reason",), "ideal", label_assisted=True)},
        propose=lambda view: tuple(options),
    )
    host = replace(base, candidates=({"depth": 1},), routes=(Route("ideal"),), discovery=spec)
    with pytest.raises(ValueError, match="native search"):
        replace(host, routes=(), candidates=(), discovery=replace(spec, propose=None))
    # Empty dictionaries still override fixed host prices.
    for i, route in enumerate(
        (
            Route("test", search_cost={}),
            Route("test", confirmation_cost={}),
            Route("test", development_groups=1),
        )
    ):
        options[:] = [Proposal({"depth": 2}, route)]
        with (
            Sessions(tmp_path / str(i), host) as s,
            pytest.raises(ValueError, match="before discovery"),
        ):
            s.start("s", Request())
    for i, config in enumerate((1, 2)):
        options[:] = [Proposal({"depth": config}, Route("test"))]
        if config == 2:
            options.append(Proposal({"depth": 2}, Route("ideal")))
        with Sessions(tmp_path / f"clash-{i}", host) as s:
            with pytest.raises(PermissionError, match="another operation"):
                s.start("s", Request())
            assert not s.store.receipts("s")
    options[:] = [Proposal({"depth": 2}, Route("test"))] * 2
    with Sessions(tmp_path / "duplicates", host) as s:
        r = s.start("s", Request())
        assert [row["method"] for row in r["rounds"]].count("test") == 1
        assert r["recommended"] == {"depth": 2}


def test_activation_claims_current_independent_evidence(tmp_path):
    from librsi.discovery.lineage import identifiers

    adapter = _activation(drift=True)
    with Sessions(tmp_path / "consumed", adapter) as s:
        report = s.start("s", Request())
        s.store.claim_evidence(
            "s", "different-assessment", tuple(identifiers(adapter.cohorts.monitoring[0]))
        )
        with pytest.raises(ValueError, match="evidence"):
            s.apply("s", **_approval(report))
        assert s.report("s") == report
    bad_first = replace(
        adapter,
        cohorts=replace(adapter.cohorts, monitoring=tuple(reversed(adapter.cohorts.monitoring))),
    )
    with Sessions(tmp_path / "contradicted", bad_first) as s:
        report = s.start("s", Request())
        stale = s.monitor("s")
        assert stale["audit_supported"] and not stale["recommendation_current"]
        with pytest.raises(ValueError, match="supported"):
            s.apply("s", **_approval(report))
        assert s.report("s") == stale


@pytest.mark.parametrize("boundary", ["reserved", "dispatched", "proof"])
def test_expired_application_never_issues_new_work(tmp_path, monkeypatch, boundary):
    from librsi.sessions.publication import _Review

    stamp = 100

    def clock():
        return stamp

    h = replace(_activation(), expires_at=150)

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    with Sessions(tmp_path, h, clock=clock) as s:
        report = s.start("s", Request())
        approval = _approval(report)
        with monkeypatch.context() as patch:
            if boundary == "proof":
                patch.setattr(_Review, "govern", interrupted)
            elif boundary == "reserved":
                patch.setattr(s.store, "dispatch", interrupted)
            else:
                original = s.store.dispatch

                def interrupt_dispatch(*args, **kwargs):
                    assert original(*args, **kwargs)
                    raise KeyboardInterrupt

                patch.setattr(s.store, "dispatch", interrupt_dispatch)
            with pytest.raises(KeyboardInterrupt):
                s.apply("s", **approval)
        with pytest.raises(ValueError, match="recovery"):
            s.start("other", Request())
        with pytest.raises(PermissionError, match="application"):
            s.start("s", Request())
        with pytest.raises(ValueError, match="outstanding application"):
            s.cancel("s")
    stamp = 151
    with Sessions(tmp_path, h, clock=clock) as s:
        closed = s.apply("s", **approval)
        assert closed["discovery"]["application"]["status"] == "expired"
        assert closed["active"] == report["baseline"]
        assert closed["spent"]["dollars"] == report["spent"]["dollars"] + int(
            boundary != "reserved"
        )
        assert not s.store.load("s")["open"]
        assert s.apply("s", **approval) == closed


def test_dsc_048_integrate(tmp_path):
    """Only hidden measured responses vary, the plan and chooser stay the same."""
    from librsi.discovery.acquisition import Inquiry, Snapshot
    from librsi.discovery.contracts import Action, Proposal
    from librsi.discovery.diagnosis import Probe
    from librsi.sessions import Policy, Route
    from tests.test_session_routes import _host

    probes = {
        "data": Probe("data", ("index",), "information"),
        "procedure": Probe("procedure", ("solver",)),
    }
    lookup = Snapshot("owner", {"table": "table-reference"}, {"dollars": 3})
    grant = Inquiry(
        "new-index",
        lookup.version,
        "dataset",
        maximum={"dollars": 5},
        respondent="owner",
        permitted=True,
        operational=True,
        expires_at=50,
        retention=5,
        fields={"document": "table"},
        allow=("document",),
        handler=lookup,
    )

    def alternatives(view):
        effects = view.diagnosis.get("probes", {})
        if not probes.keys() <= effects.keys():
            return []
        return [
            Proposal({"variant": index}, Route(method))
            for index, (method, probe) in enumerate(
                (("buy", "data"), ("reformulate", "procedure")), start=3
            )
            if effects[probe]["gain"] > 0 and effects[probe]["feasible"]
        ]

    spec = DiscoverySpec(
        "project",
        "owner",
        sources={"new-index": lookup.version},
        probes=probes,
        inquiries={"buy": grant},
        propose=alternatives,
        actions={
            **{key: Action("probe", stage="diagnosis", diagnostic=True) for key in probes},
            "buy": Action(
                "acquisition",
                stage="experiment",
                requires=tuple(probes),
                source=grant.source,
                impact="data",
            ),
            "reformulate": Action(
                "invention", requires=tuple(probes), impact="procedure", level="architecture"
            ),
        },
    )
    for i, (data, structure, winner) in enumerate(
        ((0.94, 0.89, "buy"), (0.89, 0.94, "reformulate"), (0.80, 0.8, None))
    ):
        scores = (0.8, data, structure, data, structure)
        h = _host(scores)

        def evaluate(point, group, information=None, scores=scores):
            variant = point["variant"]
            if variant in (1, 2):
                assert group.name == "development"
            if variant == 3:
                assert information["reference"] == "table-reference"
            return [{"quality": scores[variant]}]

        adapter = replace(
            h,
            discovery=spec,
            policy=Policy(on_target="stop"),
            candidates=h.candidates[:2],
            routes=(Route("data"), Route("procedure")),
            evaluate=evaluate,
        )
        with Sessions(tmp_path / str(i), adapter, clock=lambda: 2) as s:
            r = s.start("s", Request())
            methods = [row["method"] for row in r["rounds"]]
            assert methods == ["data", "procedure"] + ([winner] if winner else [])
            invoice = s.replay("s")["invoice"]
            assert ("acquisition" in invoice["by_stage"]) == (winner == "buy")
            if winner:
                choice = r["rounds"][-1]["intent"]
                assert choice["predictions"][winner]["gain"] == pytest.approx(0.14)
                assert r["target_met"] and r["audit_supported"]
                assert r["discovery"]["diagnosis"]["recommended"] == (
                    "data" if winner == "buy" else "procedure"
                )
            else:
                assert r["recommended"] is None and r["looks"] == 0
                assert r["reason"] == "search_exhausted"
            assert r["baseline"] == r["active"]
            assert invoice["complete"] and invoice["spent"] == r["spent"]


def test_dsc_049_gates(tmp_path):
    from librsi.sessions import Route
    from tests.test_session_routes import _host

    h = _host((0.8, 0.89, 0.99, 0.99), tuple(Route(name) for name in ("first", "second", "last")))

    def evaluate(point, split):
        if split.name == "verification-1" and point["variant"] == 2:
            return [{"quality": 0.62}]
        return h.evaluate(point, split)

    adapter = replace(
        h,
        discovery=DiscoverySpec("version", "actor"),
        evaluate=evaluate,
        cohorts=replace(h.cohorts, verifications=h.cohorts.verifications[:2]),
    )
    with Sessions(tmp_path, adapter) as s:
        report = s.start("gates", Request())
        assert report["first_hit_round"] == 1 and report["first_hit_cost"] == 10
        assert report["recommended"] == {"variant": 1} and report["target_met"]
        assert report["reason"] == "inadequate_evidence"
        first, late = report["rounds"]
        assert first["qualified"] and not late["qualified"]
        assert late["search"]["gain"] > first["search"]["gain"]
        assert late["confirmation"]["qualified"] and not late["verification"]["qualified"]
        assert len(report["audits"]) == 1 and report["audit_supported"]
        assert report["audit"]["candidate"] == 0.89 and report["looks"] == 5
        # A new investigation can repeat the development measurement but
        # cannot reuse the previous direct evidence under another request ID.
    with Sessions(tmp_path, adapter) as s:
        assert s.start("gates", Request()) == report
        fresh = s.start("other", Request())
        assert fresh["reason"] == "inadequate_evidence" and not fresh["audit_supported"]
        assert fresh["active"] == report["baseline"] and fresh["recommended"] is None
        assert [r["stage"] for r in fresh["receipts"]] == ["search"]


def test_dsc_050_spending(tmp_path):
    from librsi.sessions import Policy, Route
    from tests.test_exploration_sessions import _registered
    from tests.test_session_routes import _host
    from tests.test_session_schedule import GOAL, scheduled

    spec = DiscoverySpec("native", "owner")
    base = _host(
        (0.8, 0.93, 0.88),
        (
            Route("large", expected_gain=0.13, probability=0.8, search_cost={"dollars": 13}),
            Route("small", expected_gain=0.08, probability=0.6, search_cost={"dollars": 3}),
        ),
    )
    h = replace(base, discovery=spec)
    checks = [
        (Policy(), ["large", "small"], "search_exhausted", 21),
        (Policy(on_target="stop"), ["large"], "target_reached", 16),
        (Policy(on_target="stop", least_cost=True), ["small"], "target_reached", 6),
        (Policy(economic=True, uses_per_period=100, dollars_per_unit=1), ["small"], "low_value", 6),
        (Policy(economic=True, uses_per_period=1, dollars_per_unit=1), [], "low_value", 0),
    ]
    for i, (policy, methods, reason, amount) in enumerate(checks):
        with Sessions(tmp_path / f"mode{i}", h) as s:
            r = s.start("s", Request(policy=policy))
            assert [row["method"] for row in r["rounds"]] == methods
            assert r["reason"] == reason and r["spent"]["dollars"] == amount
            assert not any(r["reserved"].values())
    with Sessions(tmp_path / "short", h) as s:
        short = s.start("s", Request(caps={"dollars": 5}))
        assert short["status"] == "needs-information"
        assert not (tmp_path / "short" / "sessions.sqlite").exists()
    visits: list[tuple[str, int]] = []
    now = 0
    with Sessions(
        tmp_path / "stream", replace(scheduled(visits, 4), discovery=spec), clock=lambda: now
    ) as s:
        assert s.start("s", Request(GOAL))["round_count"] == 0
        assert s.run_due("s", worker="first", ttl=2)["round_count"] == 1
        now = 5
        assert s.run_due("s", worker="blocked", ttl=2)["round_count"] == 1
        now = 20
        assert s.run_due("s", worker="next", ttl=2)["round_count"] == 2
    for late in (0.90, 0.95):
        curve = (0.80, 0.88, *([0.90] * 11), late)
        adapter = replace(_registered(scores=curve, caps=151, reserve=10), discovery=spec)
        with Sessions(tmp_path / str(late), adapter) as s:
            r = s.start("s", Request())
            assert (r["status"], r["reason"]) == ("paused", "exploration_exhausted")
            assert r["first_hit_round"] == 1 and r["round_count"] > 1
            assert r["exploration"]["probes"] == 1 and r["exploration"]["spent"] == 10
            assert r["spent"] == {"dollars": 101}
            assert r["audit"]["candidate"] == late
            assert r["rounds"][-1]["strategy"] == "probe"
            assert r["rounds"][-1]["config"] == {"variant": 13}
    for engine in ("grid", "adaptive"):
        adapter = replace(_registered(), candidates=(), search=engine, discovery=spec)
        with Sessions(tmp_path / engine, adapter) as s:
            r = s.start("s", Request())
            initial, probe = r["rounds"]
            assert initial["method"] == engine and probe["strategy"] == "probe"
            assert probe["method"] != engine


def _scoped():
    from librsi.discovery.contracts import Action
    from librsi.sessions import Route
    from tests.test_session_routes import _host

    base = _host(
        (0.8, 0.89, 0.94),
        (Route("calibrate", expected_gain=0.09), Route("replace", expected_gain=0.14)),
    )
    return replace(
        base,
        discovery=DiscoverySpec(
            "registration",
            "owner",
            actions={
                "calibrate": Action("search"),
                "replace": Action(
                    "invention",
                    level="architecture",
                    requires=("calibrate",),
                    review_risks=("May change response order",),
                    review_checks=("Recheck quality on direct independent observations",),
                ),
            },
        ),
    )


def test_dsc_051_interrupt(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    from librsi.discovery.contracts import Action
    from librsi.resources import BudgetExceeded
    from tests.test_dsc_information import _adapter, _inquiry

    h = _scoped()
    with pytest.raises(ValueError, match="risks"):
        Action("change", review_risks=("latency",))
    for accept in (False, True):
        path = tmp_path / str(accept)
        with Sessions(path, h) as s:
            paused = s.start("s", Request())
            assert paused["reason"] == "scope_review"
            scope = paused["discovery"]["scope_review"]
            assert scope["space"]["level"] == "architecture"
            assert scope["cost"] == {"dollars": 10} and scope["final_reserve"] == {"dollars": 1}
            assert scope["risks"] and scope["checks"] and scope["alternatives"]
            assert paused["spent"] == {"dollars": 10} and paused["recommended"] == {"variant": 1}
            args = dict(
                plan=scope["plan"],
                accept=accept,
                approval_id="scope",
                checkpoint=paused["checkpoint"],
            )
            with pytest.raises(ValueError, match="scope"):
                s.review_scope("s", **{**args, "plan": "different"})
            with pytest.raises(ValueError, match="scope"):
                s.review_scope("s", **{**args, "accept": 1})
            with pytest.raises(PermissionError, match="scope"):
                s.resume("s", paused["checkpoint"], "misdirected", 20)
            assert paused == s.report("s")
        with (
            Sessions(path, replace(h, evaluator_id="different")) as stale,
            pytest.raises(ValueError),
        ):
            stale.review_scope("s", **args)

        def confirm(_, path=path, args=args):
            with Sessions(path, h) as worker:
                try:
                    return worker.review_scope("s", **args)
                except RuntimeError as exc:
                    # The nonblocking target lock may reject one caller until
                    # the other releases its ownership. Retry after the join.
                    assert "owns this target" in str(exc)
                    return None

        with ThreadPoolExecutor(2) as pool:
            left, right = pool.map(confirm, range(2))
        assert left or right
        left = left or confirm(1)
        right = right or confirm(2)
        assert left == right and left["audit_supported"]
        assert left["spent"] == {"dollars": 21 if accept else 11}
        assert left["recommended"] == {"variant": 2 if accept else 1}
        assert left["baseline"] == left["active"] == paused["baseline"]
        assert len(left["discovery"]["scope_decisions"]) == 1
        assert left["discovery"]["scope_review"] is None
        with Sessions(path, h) as s:
            assert s.start("s", Request()) == left
            assert s.store.load("s")["allowance"] == h.caps
            with pytest.raises(ValueError, match="another"):
                s.review_scope("s", **{**args, "accept": not accept})

    now = 1
    adapter = replace(h, expires_at=5)
    with Sessions(tmp_path / "expire", adapter, clock=lambda: now) as s:
        paused = s.start("s", Request())
        now = 6
        with pytest.raises(BudgetExceeded):
            s.review_scope(
                "s",
                checkpoint=paused["checkpoint"],
                plan=paused["discovery"]["scope_review"]["plan"],
                accept=True,
                approval_id="late",
            )
        assert paused["spent"] == s.report("s")["spent"]

    # A worker can vanish after delivering the question. The source is
    # revoked before its authorized respondent eventually sends a bill.
    questions = []
    used: list[object] = []
    revoked = False

    def lost(q):
        questions.append(q["id"])
        raise ConnectionError

    adapter = _adapter(_inquiry(handler=lost, revoked=lambda: revoked), used)
    path = tmp_path / "deferred"
    with Sessions(path, adapter, clock=lambda: 1) as s:
        pending = s.start("q", Request())
        assert pending["reason"] == "pending_receipt" and pending["reserved"]["dollars"] == 3
    revoked = True
    with Sessions(path, adapter, clock=lambda: 2) as s:
        s.start("q", Request())
        (key,) = questions
        args = dict(
            source="catalog",
            version="v1",
            respondent="owner",
            reference="opaque-handle",
            actual={"dollars": 2},
        )
        r = s.answer("q", key, **args)
        assert not used and r["spent"]["dollars"] == 2 and r["recommended"] is None
        assert s.answer("q", key, **args) == r
        assert s.replay("q")["invoice"]["complete"]

    with Sessions(tmp_path / "decline", h) as s:
        pause = s.start("r", Request())
        closed = s.decline("r", checkpoint=pause["checkpoint"])
        assert closed["status"] == "cancelled" and closed["spent"] == pause["spent"]
    with Sessions(tmp_path / "decline", h) as s:
        assert closed == s.start("r", Request())
        with pytest.raises(ValueError):
            s.review_scope(
                "r",
                accept=True,
                approval_id="too-late",
                checkpoint=pause["checkpoint"],
                plan=pause["discovery"]["scope_review"]["plan"],
            )


@pytest.mark.slow
def test_recheck_source_on_return_and_before_monitoring_commit(tmp_path, monkeypatch):
    """A good measurement cannot renew access to a revoked dependency."""
    from librsi.discovery import Action, Inquiry, Snapshot
    from librsi.sessions import Route

    base = _activation()
    status = {"during": False, "blocked": False, "error": False}

    def revoked():
        if status["error"]:
            raise ConnectionError("provider offline")
        return status["blocked"]

    source = Snapshot("operator", {"table": "table-ref"}, {"dollars": 1})
    grant = Inquiry(
        "table",
        source.version,
        "document",
        respondent=source.respondent,
        maximum={"dollars": 2},
        expires_at=50,
        retention=40,
        permitted=True,
        operational=True,
        handler=source,
        revoked=revoked,
        allow=("document",),
        fields={"document": "table"},
    )
    spec = DiscoverySpec(
        "edition",
        "alice",
        sources={grant.source: grant.version},
        actions={
            "standard": Action("search"),
            "buy": Action("acquisition", source=grant.source, requires=("standard",)),
        },
        inquiries={"buy": grant},
    )

    def evaluate(point, cohort, information=None):
        if point["depth"] == 2:
            assert information and information["reference"] == "table-ref"
            if cohort.name == "after" and status["during"]:
                status["blocked"] = True
        return base.evaluate(point, cohort)

    host = replace(
        base, discovery=spec, routes=(Route("standard"), Route("buy")), evaluate=evaluate
    )
    active = tmp_path / "source"
    with Sessions(active, host, clock=lambda: 1) as s:
        report = s.start("s", Request())
        assert report["recommended"] == {"depth": 2} and report["audit_supported"]
        args = _approval(report)
        original = s.store.settle

        def interrupt(sid, key, *a, **kw):
            if key.startswith("adoption:"):
                raise KeyboardInterrupt
            return original(sid, key, *a, **kw)

        with monkeypatch.context() as patch:
            patch.setattr(s.store, "settle", interrupt)
            with pytest.raises(KeyboardInterrupt):
                s.apply("s", **args)
    for event in ("callback", "after-settlement", "later"):
        path = shutil.copytree(active, tmp_path / event)
        status.update(during=event == "callback", blocked=False, error=False)
        with Sessions(path, host, clock=lambda: 1) as s:
            if event == "after-settlement":
                original = s.store.settle

                def late(sid, key, *a, original=original, **kw):
                    receipt = original(sid, key, *a, **kw)
                    if key.startswith("monitoring:"):
                        status["error"] = True
                        raise KeyboardInterrupt
                    return receipt

                with monkeypatch.context() as patch:
                    patch.setattr(s.store, "settle", late)
                    with pytest.raises(KeyboardInterrupt):
                        s.apply("s", **args)
            outcome = s.apply("s", **args)
            if event == "later":
                assert outcome["discovery"]["application_current"]
                status["blocked"] = True
                assert not s.report("s")["discovery"]["application_current"]
                outcome = s.monitor("s")
            assert outcome["active"] == report["baseline"]
            assert not outcome["recommendation_current"]
            assert not outcome["discovery"]["application_current"]
            assert outcome["discovery"]["application"]["status"] == "rolled_back"
            assert s.replay("s")["invoice"]["complete"]
            assert s.apply("s", **args) == outcome


def test_unselected_offers_stay_bound_to_their_original_scope(tmp_path):
    from librsi.discovery import Action, Proposal
    from librsi.sessions import Route
    from tests.test_session_routes import _host

    def propose(view):
        name = "ordinary" if view.history else "architecture"
        return [Proposal({"variant": 2}, Route(name, expected_gain=0.1))]

    spec = DiscoverySpec(
        "local",
        "owner",
        actions={
            "architecture": Action(
                "reformulate",
                level="architecture",
                review_risks=("serving cost",),
                review_checks=("cost regression",),
            ),
            "ordinary": Action("search"),
            "check": Action("diagnosis", diagnostic=True),
        },
        propose=propose,
    )
    host = replace(
        _host((0.8, 0.88, 0.95)),
        candidates=({"variant": 1},),
        routes=(Route("check", expected_gain=0.2),),
        discovery=spec,
        max_rounds=2,
    )
    for _ in range(2):
        with Sessions(tmp_path, host) as controller:
            with pytest.raises(PermissionError, match="another operation"):
                controller.start("attempt", Request())
            report = controller.report("attempt")
            assert report["recommended"] is None and report["active"] == report["baseline"]
            assert [r["method"] for r in report["rounds"]] == ["check"]
            assert [r["stage"] for r in report["receipts"]] == ["search"]
            assert not report["discovery"]["scope_decisions"]
