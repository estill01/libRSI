from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery import Action, DiscoveryClient, DiscoverySpec
from librsi.discovery.knowledge import Catalog
from librsi.discovery.lineage import research_key
from librsi.exchange.bridge import Observation, Recipient, shortlist
from librsi.exchange.contracts import Evidence, Workload
from librsi.exchange.contributions import Contribution, requirements
from librsi.exchange.registry import ExchangeError
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.sessions import Case, Cohort, Host, Policy, Request, Route, Sessions

from .exchange_fixtures import NOW, Network, evidence, profile, workload
from .test_session_routes import _host


def test_catalog_requires_explicit_context_consistent_grants_and_propagates_revocation(
    tmp_path: Path,
) -> None:
    network = Network(tmp_path)
    catalog = Catalog(tmp_path / "origin.db", profile="owner", clock=lambda: network.now)
    audience = network.db.info.destination

    def capture(run_id: str, **overrides: Any) -> str:
        params = dict(
            kind="algorithm",
            method="reuse",
            family="routing",
            run_id=run_id,
            operations=("shortlist", "evaluate"),
            gain=0.5,
            cost=1,
            features={**workload().features, **requirements(workload(), stage="generation")},
            dependencies=workload().dependencies,
            requirements=requirements(workload(), stage="generation"),
            share_with=(audience,),
            expires_at=NOW + 60,
        )
        return catalog.capture(**{**params, **overrides}).root

    first = capture("secret-source")
    second = capture("private-loss", gain=-0.1, cost=3)
    failed = capture("failed-arm", gain=None, failure="unavailable", status="failed")

    def prepare(*roots: str) -> Contribution:
        return Contribution.prepare(
            catalog,
            roots,
            destination=audience,
            name="reuse",
            version=1,
            title="Test",
            summary="No inputs retained",
            limitations="Batch only",
            terms="internal",
            method="reuse",
            stage="generation",
            workload=workload(),
            measured_at=NOW,
            basis="recorded",
            extra_cost=0,
            latency_ms=0,
            breaches=0,
            expires_at=NOW + 60,
        )

    capture("middle", lineage=(research_key(first),))
    for invalid in (
        capture("descendant", lineage=("middle",)),
        capture("too-short", expires_at=NOW + 30),
        capture("alias", lineage=(research_key("secret-source"),)),
        capture("ancestry", lineage=("secret-source",)),
        capture("wrong", requirements={}),
        capture("different", dependencies={"ranker": "v2"}),
    ):
        with pytest.raises(ValueError):
            prepare(first, invalid)
    with pytest.raises(PermissionError):
        prepare(first, capture("not-allowed", share_with=("elsewhere",)))
    prepared = prepare(second, failed, first)
    assert prepared == Contribution.from_dict(prepared.to_dict())
    study = prepared.package.evidence
    assert (
        study.gain == pytest.approx(0.2)
        and study.groups == 2
        and study.cost == 5
        and study.failures == 1
    )
    assert "secret-source" not in repr(prepared.package.to_dict())
    with pytest.raises(ValueError):
        replace(prepared, package=replace(prepared.package, evidence=evidence())).submit(
            catalog, network.author, disclose=True
        )
    receipt = prepared.submit(catalog, network.author, disclose=True)
    network.editor.review(receipt.root, approve=True, reason="reviewed for distribution")
    assert prepared.reconcile(catalog, network.author, root=receipt.root) is None
    with pytest.raises(PermissionError):
        prepared.reconcile(catalog, network.other, root=receipt.root)
    catalog.revoke(first, destination=audience)
    with pytest.raises(PermissionError):
        prepared.submit(catalog, network.author, disclose=True)
    outcome = prepared.reconcile(catalog, network.author, root=receipt.root)
    assert outcome and outcome.state == "withdrawn"
    assert network.other.browse().total == 0


def panel(prefix: str = "local", count: int = 256) -> Cohort:
    return Cohort(prefix, tuple(Case(f"{prefix}-{i}", {"case": i}) for i in range(count)))


def measure(config: Mapping[str, Any], case: Case) -> Observation:
    candidate = config["variant"] == 2
    return Observation(0.96 if candidate else 0.6, 0.001, 1, False)


def meter() -> Ledger:
    return Ledger(Budget(evaluations=512, max_cost_usd=20))


class Study:
    def __init__(self, directory: Path) -> None:
        self.net = Network(directory)
        self.path = directory / "recipient.db"
        self.journal = Recipient(self.path, profile="west", clock=lambda: self.net.now)
        self.catalog = Catalog(self.path, profile="west", clock=lambda: self.net.now)
        spec = DiscoverySpec(
            "local",
            "user",
            profile="west",
            family="routing",
            features={"batch": True},
            dependencies={"ranker": "v1"},
            catalog=self.catalog,
            actions={"current": Action("search"), "reuse": Action("search")},
        )
        self.host = replace(
            _host(
                (0.8, 0.89, 0.96),
                routes=(Route("current", expected_gain=0.09), Route("reuse", expected_gain=0.08)),
            ),
            discovery=spec,
            policy=Policy(on_target="stop"),
        )
        assert self.host.goal
        task = Workload.from_metric(
            self.host.goal.primary,
            family="routing",
            baseline="current",
            dependencies=spec.dependencies,
            features=spec.features,
        )
        self.settings = profile(workload=task)
        self.root = self.net.publish(replace(self.net.item, workload=task))
        self.ledger = meter()

    def trial(self, **kw: Any) -> Evidence:
        options = dict(
            host=self.host,
            profile=self.settings,
            trial_id="paired",
            basis="recorded",
            measure=measure,
            panel=panel(),
            ledger=self.ledger,
        )
        return self.journal.trial(self.net.other, self.root, **{**options, **kw})

    def approve(self, **kw: Any) -> str:
        return self.journal.approve(
            self.net.other,
            self.host,
            self.settings,
            **{"trial_id": "paired", "expires_at": NOW + 7200, **kw},
        )

    def bind(self, **kw: Any) -> Host:
        return self.journal.bind(self.net.other, self.host, self.settings, trial_id="paired", **kw)


def permission(host: Host) -> bool:
    assert host.discovery and host.discovery.advice
    return host.discovery.advice.permitted()


def test_real_planner_uses_only_local_approved_funded_method_and_keeps_replay(
    tmp_path: Path,
) -> None:
    s = Study(tmp_path)
    assert shortlist(s.net.other, s.settings, now=NOW)[0].decision == "trial"
    assert not shortlist(s.net.other, replace(s.settings, publishers=()), now=NOW)
    assert s.host.discovery and "advice" not in s.host.discovery.to_dict()
    with Sessions(tmp_path / "ordinary", s.host) as runs:
        control = runs.start("control", Request())
    assert control["rounds"][0]["method"] == "current"
    study = s.trial()
    assert study.gain == pytest.approx(0.36) and study.groups == 256
    assert s.trial() == study
    assert s.ledger.usage["cost_usd"] == 20 and s.ledger.usage["evaluations"] == 512
    assert (
        s.journal.review(s.net.other, s.host, s.settings, trial_id="paired").decision == "eligible"
    )
    with pytest.raises(PermissionError):
        s.bind()
    approval = s.approve()
    assert approval == s.approve()
    bound = s.bind()
    assert permission(bound) and bound.root != s.host.root
    client = DiscoveryClient(tmp_path / "recipient", {"app": bound})
    plan = client.preview("app", Request())
    assert plan["ready"]
    report = client.run("app", Request(), request_id="first", plan_root=plan["root"])
    assert report["rounds"][0]["method"] == "reuse"
    replay = client.replay("app", "first")
    assert replay["decisions"][0]["policy"] == {
        "source": "exchange",
        "choice": "reuse",
        "package": s.root,
        "approval": approval,
    }
    assert report["spent"] == control["spent"]
    assert report["recommended"] == {"variant": 2}
    assert report["audit"]["candidate"] == 0.96
    with pytest.raises(PermissionError):
        assert bound.discovery
        bound.discovery.contract(replace(bound, version="changed"))
    s.journal.revoke("paired", reason="owner prefers local")
    assert not permission(bound)
    declined = s.journal.review(s.net.other, s.host, s.settings, trial_id="paired")
    assert declined.decision == "hold" and "revoked" in declined.reasons
    with pytest.raises(PermissionError):
        s.approve()
    assert s.journal.history()["paired"]["revoked"]
    reopened = s.bind()
    assert reopened.root == bound.root and not permission(reopened)
    assert client.run("app", Request(), request_id="first", plan_root=plan["root"]) == report
    with Sessions(tmp_path / "declined", reopened) as sessions:
        assert sessions.start("declined", Request())["rounds"][0]["method"] == "current"


def test_trial_requires_prespecified_eligible_fresh_groups_and_honors_local_veto(
    tmp_path: Path,
) -> None:
    s = Study(tmp_path)
    with pytest.raises(PermissionError, match="basis"):
        s.trial(basis="generated")
    with pytest.raises(BudgetExceeded):
        s.trial(ledger=Ledger(Budget(evaluations=8)))
    assert not s.journal.history()
    with pytest.raises(PermissionError, match="declined"):
        s.trial(profile=replace(s.settings, min_replications=1))
    with pytest.raises(PermissionError, match="registered task"):
        s.trial(
            profile=replace(
                s.settings,
                workload=replace(s.settings.workload, features={"batch": True, "tier": "a"}),
            )
        )
    with pytest.raises(PermissionError):
        s.trial(host=replace(s.host, discovery=None))
    with pytest.raises(ValueError, match="independent"):
        s.trial(panel=Cohort("alias", (*panel(count=255).cases, s.host.cohorts.audits[0].cases[0])))
    assert s.ledger.usage["evaluations"] == 0
    s.trial()
    with pytest.raises(ValueError, match="conflicting"):
        s.trial(panel=panel("fresh"))
    with pytest.raises(ValueError, match="prespecified"):
        s.trial(trial_id="rerun")
    with pytest.raises(ValueError, match="overlap"):
        s.trial(host=replace(s.host, version="v2"), panel=panel("renamed"), trial_id="renamed")
    s.approve()
    bound = s.bind()
    s.catalog.capture(
        kind="algorithm",
        family="routing",
        method="reuse",
        run_id="contrary",
        operations=("reuse",),
        gain=-0.1,
        cost=3,
        features={"batch": True},
        dependencies={"ranker": "v1"},
    )
    with pytest.raises(PermissionError, match="contradicts"):
        s.approve()
    with Sessions(tmp_path / "contrary", bound) as sessions:
        report = sessions.start("contrary", Request())
        assert report["rounds"][0]["method"] == "current"


def test_failure_is_preserved_and_can_be_reported_without_authorizing_use(tmp_path: Path) -> None:
    s = Study(tmp_path)
    arms = []

    def fail(config: Mapping[str, Any], case: Case) -> Observation:
        arms.append(config["variant"])
        if case.case_id == "local-0":
            raise RuntimeError("private error")
        return Observation(0.2, 0.01, 1, case.case_id == "local-7")

    result = s.trial(measure=fail)
    assert len(arms) == 512 and arms[::2].count(1) == 128
    assert all(a != b for a, b in zip(arms[::2], arms[1::2], strict=True))
    assert result.groups == 255 and result.failures == 1 and result.breaches == 1
    assert "private error" not in str(s.journal.history())
    with pytest.raises(PermissionError, match="approval refused"):
        s.approve()
    assert s.net.other.browse().replications == 0
    s.net.other.replicate(s.root, result, disclose=True)
    assert s.net.author.browse().items[0].adverse == 1
    assert shortlist(s.net.author, s.settings, now=NOW)[0].decision == "hold"
    assert s.journal.review(s.net.other, s.host, s.settings, trial_id="paired").decision == "hold"


def test_refresh_offline_and_revocation_preserve_history_but_drop_permission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Study(tmp_path)
    trial = s.trial()
    original = s.approve()
    assert permission(s.bind())
    with monkeypatch.context() as mp:

        def offline(key: str) -> None:
            raise ExchangeError(503, "offline")

        mp.setattr(s.net.other, "get", offline)
        assert not permission(s.bind())
    s.net.other.replicate(s.root, trial, disclose=True)
    assert not permission(s.bind())
    approval = s.approve()
    assert approval != original and not permission(s.bind(approval_id=original))
    host = s.bind(lease_seconds=3)
    assert permission(host)
    s.net.now += 3
    assert not permission(host)
    assert permission(s.bind())
    s.net.author.withdraw(s.root, reason="author retired procedure")
    assert not permission(s.bind())
    assert s.journal.history()["paired"]["result"] == trial.to_dict()


def test_new_description_cannot_erase_unshared_local_failure(tmp_path: Path) -> None:
    s = Study(tmp_path)
    local = s.trial(
        measure=lambda config, _: Observation(1 if config["variant"] == 1 else 0, 0, 0, False)
    )
    assert local.gain == -1 and not s.net.other.get(s.root).replications
    original = s.net.other.get(s.root).package
    s.root = s.net.publish(replace(original, version=2, title="New title"))
    second = meter()
    fresh = Cohort("other", tuple(Case(f"new-{i}", {"different": i}) for i in range(256)))
    with pytest.raises(ValueError, match="prespecified"):
        s.trial(
            host=replace(s.host, cases_id="latest"), trial_id="updated", panel=fresh, ledger=second
        )
    assert second.usage["evaluations"] == 0


@pytest.mark.parametrize("at", ["trial", "approval", "dispatch"])
def test_contribution_pins_cannot_hide_a_scoped_local_loss(tmp_path: Path, at: str) -> None:
    s = Study(tmp_path)
    pins = requirements(s.settings.workload, stage=s.settings.stage)

    def contrary(key: str, **changed: str) -> None:
        scope = {**pins, **changed}
        s.catalog.capture(
            kind="algorithm",
            family="routing",
            method="reuse",
            run_id=key,
            operations=("reuse",),
            gain=-0.1,
            cost=1,
            features={"batch": True, **scope},
            requirements=scope,
            dependencies={"ranker": "v1"},
        )

    # A different comparison is irrelevant, including a different baseline.
    contrary("other", exchange_baseline="another")
    if at == "trial":
        contrary("matching")
        with pytest.raises(PermissionError, match="contradicts"):
            s.trial()
        assert s.ledger.usage["evaluations"] == 0
        return
    s.trial()
    if at == "approval":
        contrary("matching")
        review = s.journal.review(s.net.other, s.host, s.settings, trial_id="paired")
        assert review.decision == "hold" and "local_conflict" in review.reasons
        with pytest.raises(PermissionError, match="contradicts"):
            s.approve()
        return
    s.approve()
    bound = s.bind()
    contrary("matching")
    with Sessions(tmp_path / "bound", bound) as runs:
        report = runs.start("scope", Request())
        assert report["rounds"][0]["method"] == "current"


def test_scoped_screen_is_a_veto_only_and_preserves_legacy_number_semantics(tmp_path: Path) -> None:
    s = Study(tmp_path)
    pins = requirements(s.settings.workload, stage=s.settings.stage)
    s.catalog.capture(
        kind="algorithm",
        family="routing",
        method="reuse",
        run_id="group",
        operations=("reuse",),
        gain=-0.1,
        cost=1,
        features={"size": 1.0},
    )
    s.catalog.capture(
        kind="algorithm",
        family="routing",
        method="current",
        run_id="second",
        operations=("current",),
        gain=0.2,
        cost=1,
        features=pins,
        requirements=pins,
    )

    def screen(value: int | bool | float, *, scoped: bool = True):
        return s.catalog.screen(
            family="routing",
            dependencies={},
            features={"size": value},
            alternatives=("reuse", "current"),
            comparison=pins if scoped else None,
        )

    assert screen(True) == screen(1, scoped=False) == ((), frozenset())
    assert screen(1) == screen(1.0, scoped=False) == ((), frozenset({"reuse"}))
