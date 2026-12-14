"""Focused recipient studies with a real v1 registry, host and catalog."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.exchange.bridge import Measure, Observation
from librsi.exchange.portable import Fact, Knowledge
from librsi.exchange.recipient import (
    Agent,
    Alternative,
    Candidate,
    Decision,
    Grant,
    Impact,
    Policy,
    Protection,
    compare,
)
from librsi.identity import digest
from librsi.resources import BudgetExceeded, Ledger
from librsi.sessions import Case, Cohort, Host, Request, Sessions

from .exchange_fixtures import DESTINATION, NOW, evidence, profile, release, workload
from .test_exchange_bridge import Study, meter, permission


def proposal(root: str) -> Candidate:
    k = Knowledge.from_dict(
        {
            "schema": 1,
            "package": root,
            "version": 1,
            "inputs": {"volume": {"type": "int", "unit": "case", "definition": "requests-v1"}},
            "nodes": {"applies": ["gt", "volume", 10]},
            "claims": [
                {
                    "id": "positive",
                    "kind": "requirement",
                    "node": "applies",
                    "statement": "Enough incoming requests",
                }
            ],
        }
    )
    fact = Fact(value=20, unit="case", definition="requests-v1", revision="r1", status="forecast")
    return Candidate(
        knowledge=k,
        expected_root=k.root,
        facts={"volume": fact},
        setup_usd=12,
        access_usd=7,
        success_probability=0.75,
    )


def test_an_independent_local_choice_sets_the_hurdle_and_failure_fallback() -> None:
    item = release()
    candidate = proposal(item.root)
    local = Alternative(
        method="local",
        workload=workload(),
        evidence=evidence("independent", gain=0.09, extra_cost=0),
        setup_usd=10,
    )
    settings = profile(methods=("reuse", "local"))
    policy = Policy(
        destination=DESTINATION,
        expires_at=NOW + 60,
        max_cost_usd=43,
        max_screens=4,
        monitor_cost_usd=2,
    )

    def decide(alt: Alternative = local, c: Candidate = candidate, p: Policy = policy) -> Decision:
        return compare(
            settings, releases=[item], candidates=[c], alternatives=[alt], policy=p, now=NOW
        )

    decision = decide()
    assert decision.action == "trial" and decision.selected == item.root
    assert decision == Decision.from_dict(decision.to_dict())
    option = decision.chosen
    assert option.fallback == "local" and option.reserve_usd == 16
    assert option.lower and option.has_forecast and option.gain == 0.12
    expected = (
        0.75 * (10_000 * (2 * option.lower + 0.01) - 16) + 0.25 * option.fallback_net_usd - 27
    )
    assert decision.net_usd == pytest.approx(expected)
    assert decision.increment_usd == pytest.approx(expected - option.fallback_net_usd)
    assert decide(c=replace(candidate, access_usd=0)).net_usd == pytest.approx(expected + 7)
    for loss in (
        decide(alt=replace(local, evidence=evidence("better", gain=0.2))),
        decide(c=replace(candidate, success_probability=0)),
        decide(p=replace(policy, min_increment_usd=10_000)),
        decide(p=replace(policy, max_cost_usd=42.99)),
    ):
        assert loss.action == "local" and loss.method == "local" and loss.increment_usd == 0
    same = decide(alt=replace(local, method="reuse"))
    assert same.chosen.fallback == "current"
    assert "budget" in decide(p=replace(policy, max_cost_usd=42.99)).options[-1].reasons


def test_every_hold_is_visible_and_no_graph_overrides_v1() -> None:
    item = release()
    c = proposal(item.root)
    p = Policy(destination=DESTINATION, expires_at=NOW + 10, max_cost_usd=50)
    alternative = Alternative(
        method="reuse",
        workload=workload(features={"batch": 1}),
        evidence=evidence("wrong-population", gain=0.6),
    )

    def screen(proposal_: Candidate = c, **kw: Any) -> Decision:
        args = dict(
            releases=[item], candidates=[proposal_], policy=p, alternatives=[alternative], now=NOW
        )
        return compare(profile(), **{**args, **kw})

    assert screen().action == "trial"
    assert "workload" in screen().options[1].reasons
    fact = dict(c.facts["volume"])
    for d, reason in (
        (screen(replace(c, expected_root=digest("different"))), "knowledge_pin"),
        (screen(replace(c, facts={})), "knowledge_unresolved"),
        (screen(replace(c, facts={"secret": fact})), "invalid_facts"),
        (screen(replace(c, facts={"volume": {**fact, "expires_at": NOW}})), "knowledge_stale"),
        (screen(replace(c, facts={"volume": {**fact, "value": 8}})), "knowledge_violated"),
        (screen(replace(c, registered=True)), "publication_unverified"),
        (screen(releases=[]), "unavailable"),
        (screen(releases=[replace(item, state="superseded")]), "unpublished"),
        (screen(now=NOW + 10), "horizon_expired"),
        (screen(policy=replace(p, destination="exchange.public." + "a" * 64)), "destination"),
    ):
        assert d.action == "unchanged" and d.net_usd == 0
        assert reason in d.options[-1].reasons and d.options[-1].net_usd is None
    with pytest.raises(ValueError, match="distinct"):
        screen(candidates=[c, c])
    with pytest.raises(ValueError, match="range"):
        screen(policy=replace(p, protections=(Protection(stratum="rare", floor=-2, min_groups=1),)))
    unsupported = compare(profile(methods=()), releases=[item], candidates=[c], policy=p, now=NOW)
    assert "method" in unsupported.options[-1].reasons


def batch(label: str, urgent: int = 64) -> Cohort:
    return Cohort(
        label,
        tuple(
            Case(
                f"{label}-{i}",
                {"source": label, "row": i},
                stratum="urgent" if i < urgent else "normal",
            )
            for i in range(256)
        ),
    )


def measure(config: Mapping[str, Any], case: Case) -> Observation:
    if config["variant"] == 1:
        return Observation(0.2, 0.003, 1, False)
    return Observation(0.96, 0.001, 0.5, False)


class Workflow(Study):
    def __init__(self, path: Path, *, register: bool = False, limit: int = 4) -> None:
        super().__init__(path)
        self.agent = Agent(self.path, profile="west", clock=lambda: self.net.now)
        self.args = self.net.other, self.host, self.settings
        self.c = replace(proposal(self.root), registered=register)
        if register:
            self.net.author.submit_knowledge(self.c.knowledge, disclose=True)
            self.net.editor.review_knowledge(
                self.root, self.c.expected_root, approve=True, reason="Reviewed"
            )
        self.policy = Policy(
            destination=self.net.db.info.destination,
            expires_at=NOW + 3600,
            max_cost_usd=60,
            max_screens=limit,
            monitor_cost_usd=5,
            protections=(Protection(stratum="urgent", min_groups=64, floor=0),),
        )
        self.d = self.screen("routing")
        assert self.d.action == "trial"

    def screen(self, name: str, **kw: Any) -> Decision:
        args = dict(study_id=name, candidates=[self.c], policy=self.policy)
        return self.agent.screen(*self.args, **{**args, **kw})

    def grant(self, action: str, p: Cohort | None = None) -> Grant:
        return Grant(
            decision=self.d.root,
            action=action,
            expires_at=NOW + 120,
            panel=p.root if p else None,
            basis="recorded" if p else None,
        )

    def paired(self, **kw: Any) -> Impact:
        p = batch("first")
        args = dict(
            study_id="routing",
            candidate=self.c,
            grant=self.grant("trial", p),
            panel=p,
            measure=measure,
            ledger=self.ledger,
        )
        return self.agent.trial(*self.args, **{**args, **kw})

    def advise(self, **kw: Any) -> Host:
        args = dict(study_id="routing", current=lambda: self.c, grant=self.grant("advise"))
        return self.agent.bind(*self.args, **{**args, **kw})

    def monitor(self, p: Cohort, read: Measure, ledger: Ledger, **kw: Any) -> Impact:
        args = dict(
            study_id="routing",
            window_id=p.name,
            candidate=self.c,
            grant=self.grant("monitor", p),
            panel=p,
            measure=read,
            ledger=ledger,
        )
        return self.agent.monitor(*self.args, **{**args, **kw})


def test_advice_tracks_projected_vs_observed_effect_and_falls_back_on_rare_harm(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path, register=True)
    assert s.screen("routing") == s.d
    with pytest.raises(PermissionError, match="satisfactory"):
        s.advise()
    result = s.paired()
    assert result == s.paired() == Impact.from_dict(result.to_dict())
    assert s.ledger.usage["evaluations"] == 512 and s.ledger.usage["cost_usd"] == 20
    assert result.status == "eligible" and result.observed.gain == pytest.approx(0.76)
    assert result.forecast_gain == 0.12 and result.gain_error == pytest.approx(0.64)
    assert result.strata[0].passed and result.strata[0].lower > 0
    assert result.paired_operating_savings_usd == pytest.approx(0.512)
    assert result.paired_value_usd == pytest.approx(256 * (0.76 * 2 + 0.002))
    assert result.conditional_net_usd != result.forecast_net_usd == s.d.net_usd
    assert "already_tested" in s.screen("renamed").options[-1].reasons
    history = s.agent.history()
    assert history["routing"] == s.d and history["renamed"].action == "unchanged"
    with pytest.raises(PermissionError, match="approved"):
        s.monitor(batch("second"), measure, meter())
    bound = s.advise()
    assert permission(bound)
    with Sessions(tmp_path / "active", bound) as runs:
        assert runs.start("active", Request())["rounds"][0]["method"] == "reuse"

    with pytest.raises(ValueError, match="overlap"):
        s.monitor(batch("first"), measure, meter())
    follow = batch("second")
    ledger = meter()
    healthy = s.monitor(follow, measure, ledger)
    assert healthy.status == "retain" and healthy == s.monitor(follow, measure, ledger)
    assert ledger.usage["cost_usd"] == 5 and ledger.usage["evaluations"] == 512
    assert permission(bound)
    with pytest.raises(ValueError, match="protected exchange trial"):
        s.catalog._reserve_session(replace(s.host.cohorts, development=follow))

    def rare_loss(config: Mapping[str, Any], case: Case) -> Observation:
        if config["variant"] == 2 and case.stratum == "urgent":
            return Observation(0.1, 0.001, 0.5, False)
        return measure(config, case)

    adverse = s.monitor(batch("third"), rare_loss, meter())
    assert adverse.lower > 0 and adverse.reasons == ("stratum:urgent",)
    assert adverse.status == "withdraw" and not permission(bound)
    with Sessions(tmp_path / "fallback", bound) as runs:
        assert runs.start("fallback", Request())["rounds"][0]["method"] == "current"
    audit = s.agent.audit("routing")
    assert audit["revocation"] and audit["impact"] == result.to_dict()
    assert [r["impact"]["status"] for r in audit["monitors"]] == ["retain", "withdraw"]
    assert s.journal.history()[audit["trial_id"]]["revoked"]
    assert "first-0" not in str(audit) and "requests-v1" not in str(audit)
    with pytest.raises(PermissionError, match="withdrawn"):
        s.advise()


def test_prespecification_and_grants_are_independent_and_cannot_be_rebound(tmp_path: Path) -> None:
    s = Workflow(tmp_path, limit=1)
    with pytest.raises(ValueError, match="limit"):
        s.screen("again")
    with pytest.raises(ValueError, match="policy"):
        s.screen("again", policy=replace(s.policy, max_screens=3))
    with pytest.raises(ValueError, match="conflicting"):
        s.screen("routing", candidates=[replace(s.c, success_probability=0.1)])
    with pytest.raises(PermissionError, match="grant"):
        s.paired(grant=s.grant("monitor", batch("first")))
    with pytest.raises(PermissionError, match="grant"):
        s.paired(candidate=replace(s.c, access_usd=0))
    with pytest.raises(PermissionError, match="grant"):
        s.paired(panel=batch("other"))
    with pytest.raises(ValueError, match="insufficient"):
        bad = batch("other", urgent=63)
        s.paired(grant=s.grant("trial", bad), panel=bad)
    with pytest.raises(PermissionError, match="expired"):
        s.paired(grant=replace(s.grant("trial", batch("first")), expires_at=NOW))
    assert s.ledger.usage["cost_usd"] == 0 and not s.journal.history()
    assert s.paired().status == "eligible"
    with pytest.raises(PermissionError, match="grant"):
        s.advise(grant=s.grant("trial", batch("first")))
    bound = s.advise()
    assert permission(bound)
    saved = s.c
    s.c = replace(s.c, facts={})
    assert not permission(bound)
    s.c = saved
    s.agent.revoke("routing", reason="Stopped by owner")
    assert not permission(bound)
    assert s.agent.audit("routing")["revocation"] == {"reason": "Stopped by owner"}


def test_package_and_knowledge_must_still_be_available_on_renewal(tmp_path: Path) -> None:
    s = Workflow(tmp_path, register=True)
    assert s.paired().status == "eligible"
    bound = s.advise()
    assert permission(bound)
    s.net.author.withdraw_knowledge(s.root, s.c.expected_root, reason="Review withdrawn")
    with pytest.raises(PermissionError, match="no longer current"):
        s.advise()
    assert not permission(bound) and s.agent.audit("routing")["invalidations"]


def test_changed_report_snapshot_blocks_before_billing(tmp_path: Path) -> None:
    s = Workflow(tmp_path)
    s.net.other.replicate(s.root, evidence("additional"), disclose=True)
    with pytest.raises(PermissionError, match="current"):
        s.paired()
    assert not s.ledger.usage["evaluations"]
    s.net.author.withdraw(s.root, reason="Expired strategy")
    assert s.screen("withdrawn").action == "unchanged"


def test_failures_and_breaches_remain_visible_without_complete_effect_estimates(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path)

    def fail(config: Mapping[str, Any], case: Case) -> Observation:
        if case.case_id == "first-1":
            raise ValueError("unshared details")
        return replace(measure(config, case), breach=case.case_id == "first-9")

    impact = s.paired(measure=fail)
    assert impact.status == "hold" and impact.observed.failures == impact.observed.breaches == 1
    assert {"stratum:urgent", "failures", "breaches"} <= set(impact.reasons)
    assert impact.conditional_net_usd is None and impact.paired_value_usd is None
    assert impact.increment_lower_usd is None
    assert "unshared details" not in str(s.agent.audit("routing"))
    with pytest.raises(PermissionError):
        s.advise()


def test_expiry_and_interruption_consume_actual_exposures_without_retries(tmp_path: Path) -> None:
    s = Workflow(tmp_path)

    def late(config: Mapping[str, Any], case: Case) -> Observation:
        s.net.now += 121
        return measure(config, case)

    with pytest.raises(PermissionError, match="lifetime"):
        s.paired(measure=late)
    audit = s.agent.audit("routing")
    assert audit["trial"]["evaluations"] == 512 and audit["impact"] is None
    assert s.ledger.usage["cost_usd"] == 20
    other = Alternative(
        method="reuse",
        workload=s.settings.workload,
        evidence=evidence("another-local-run", gain=0.5),
        strata=(("urgent", evidence("subset", gain=0.5, groups=128)),),
    )
    later = s.screen("interrupted", candidates=[], alternatives=[other])
    assert later.action == "unchanged" and later.options[1].reasons == ("prior_veto",)


def test_cancelled_monitor_suspends_live_leases_and_cannot_be_reopened(tmp_path: Path) -> None:
    s = Workflow(tmp_path)
    s.paired()
    bound = s.advise()
    ledger = meter()
    checked = []

    def cancel(config: Mapping[str, Any], case: Case) -> Observation:
        checked.append(permission(bound))
        ledger.cancel()
        return measure(config, case)

    with pytest.raises(BudgetExceeded):
        s.monitor(batch("watch"), cancel, ledger)
    assert checked == [False] and not permission(bound)
    assert s.agent.audit("routing")["monitors"][0]["impact"] is None
    with pytest.raises(ValueError, match="incomplete"):
        s.monitor(batch("watch"), measure, meter())
    with pytest.raises(PermissionError, match="satisfactory"):
        s.monitor(batch("retry"), measure, meter())
    with pytest.raises(PermissionError, match="satisfactory"):
        s.advise()


def test_benchmark_charges_a_failed_trial_and_detects_hidden_shift(tmp_path: Path) -> None:
    from examples.recipient_study import CHECK_COST, PROJECTS, SENSITIVITY, N, benchmark

    projects = [p for p in PROJECTS if p.name in {"old-a", "shift"}]
    study = benchmark(tmp_path, projects)
    rows = study["projects"]
    old, shift = rows["old-a"], rows["shift"]
    assert old["blanket"]["trial"] == "hold" and old["context"]["trial"] is None
    assert old["blanket"]["net_vs_local_usd"] == pytest.approx(-CHECK_COST)
    assert old["context"]["net_vs_local_usd"] == 0
    assert shift["context"]["trial_interval"][0] > 0
    assert shift["context"]["trial"] == "hold"
    assert shift["context"]["increment_lower_usd"] < 0
    assert shift["context"]["comparator"] == "keyword"
    assert shift["context"]["method"] == shift["local"]["method"] == "default"
    assert shift["context"]["net_vs_local_usd"] == pytest.approx(-CHECK_COST)
    assert len({r["cap_usd"] for arms in rows.values() for r in arms.values()}) == 1
    assert all(
        r["evaluations"] <= 4 * N and r["spent_usd"] <= r["cap_usd"]
        for arms in rows.values()
        for r in arms.values()
    )
    extra = benchmark(tmp_path / "larger", projects[1:], design=SENSITIVITY)
    assert extra["exploratory"] and not study["exploratory"]
    later = extra["projects"]["shift"]["context"]
    assert later["trial"] == "eligible" and later["increment_lower_usd"] > 0
    assert later["gain_interval"][1] < 0
    assert later["losses"] > later["wins"]


def test_a_local_comparison_cannot_be_reused_or_outlive_its_evidence(tmp_path: Path) -> None:
    from librsi.exchange.contracts import cohort_root

    s = Workflow(tmp_path)
    prior = batch("prior")
    date = NOW - s.settings.max_age_days * 86400
    old = Alternative(
        method="reuse",
        workload=s.settings.workload,
        evidence=replace(evidence(gain=0.08, measured_at=date), cohort=cohort_root(prior.groups)),
        strata=(("urgent", evidence("subset", gain=0.12, groups=2048, measured_at=date)),),
    )
    decision = s.screen("with-local", alternatives=[old])
    assert decision.action == "trial" and not decision.options[1].reasons
    assert decision.options[1].evidence == old.evidence
    assert decision.chosen.evidence == s.net.item.evidence

    def start(p: Cohort) -> Impact:
        return s.paired(
            study_id="with-local",
            panel=p,
            grant=replace(s.grant("trial", p), decision=decision.root),
        )

    with pytest.raises(ValueError, match="fresh panel"):
        start(prior)
    s.net.now += 1
    with pytest.raises(PermissionError, match="comparison expired"):
        start(batch("later"))
    assert not s.ledger.usage["evaluations"]


def test_nonoverlapping_adverse_drift_withdraws_even_a_positive_effect(tmp_path: Path) -> None:
    s = Workflow(tmp_path, limit=1)
    first = s.paired()
    bound = s.advise()

    def smaller(config: Mapping[str, Any], case: Case) -> Observation:
        reading = measure(config, case)
        return replace(reading, value=0.48) if config["variant"] == 2 else reading

    follow = s.monitor(batch("weaker", urgent=256), smaller, meter())
    assert 0 < follow.lower < follow.upper < first.lower
    assert follow.reasons == ("adverse_drift",) and follow.status == "withdraw"
    assert not permission(bound)
