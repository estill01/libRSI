"""Distinguish screening a proposal from qualifying it against local evidence."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from examples.recipient_study import (
    NOW,
    PROFILE,
    TASK,
    Project,
    evidence,
    publish,
    register,
    tickets,
)
from librsi.exchange import Observation
from librsi.exchange.contracts import cohort_root
from librsi.exchange.recipient import Agent, Alternative, Grant, Impact, Policy
from librsi.resources import Budget, Ledger
from librsi.sessions import Case, Cohort, Host

from .test_exchange_bridge import permission
from .test_exchange_recipient import Workflow, batch, proposal


def measure(config: Mapping[str, Any], case: Case) -> Observation:
    # On each block of 100, the default gets 30 correct and the local method 66.
    share = {"default": 30, "keyword": 66, "code": 60}[config["rule"]]
    if config["rule"] == "code" and case.case_id.startswith("monitor"):
        share = 70
    if config["rule"] == "code" and case.case_id.startswith("strong"):
        share = 80
    return Observation(float(int(case.case_id.rsplit("-", 1)[1]) % 100 < share), 0, 1, False)


class Comparison:
    def __init__(self, path: Path, local: Alternative, panel: Cohort, *, monitor: bool = False):
        source, root = publish(path, register=False)
        host = register(path / "study.db", Project("test", 2, 0.98, 0.98))
        self.agent = Agent(path / "study.db", profile="test", clock=lambda: NOW)
        n = len(panel.cases)
        price = n * 0.01
        profile = replace(PROFILE, trial_cost=price, uses=10_000)
        self.args = source, host, profile
        self.policy = Policy(
            destination=source.identity().registry.destination,
            expires_at=NOW + 200,
            max_screens=4,
            max_monitors=int(monitor),
            monitor_cost_usd=price,
            max_cost_usd=100,
        )
        self.candidate = replace(proposal(root), setup_usd=0, access_usd=0, success_probability=1)
        self.d = self.agent.screen(
            *self.args,
            study_id="s",
            candidates=[self.candidate],
            policy=self.policy,
            alternatives=[local],
        )
        assert self.d.action == "trial" and self.d.increment_usd > 0
        self.ledger = Ledger(Budget(evaluations=2 * n * (1 + int(monitor)), max_cost_usd=100))
        self.out = self.agent.trial(
            *self.args,
            study_id="s",
            candidate=self.candidate,
            panel=panel,
            grant=self.grant("trial", panel),
            measure=measure,
            ledger=self.ledger,
        )

    def grant(self, action: str, panel: Cohort | None = None) -> Grant:
        return Grant(
            decision=self.d.root,
            action=action,
            expires_at=NOW + 60,
            panel=panel.root if panel else None,
            basis="generated" if panel else None,
        )

    def advise(self) -> Host:
        return self.agent.bind(
            *self.args, study_id="s", current=lambda: self.candidate, grant=self.grant("advise")
        )

    def monitor(self) -> Impact:
        panel = tickets("monitor", 0.98)
        return self.agent.monitor(
            *self.args,
            study_id="s",
            window_id="follow",
            candidate=self.candidate,
            panel=panel,
            grant=self.grant("monitor", panel),
            measure=measure,
            ledger=self.ledger,
        )


def test_standard_error_cannot_turn_a_local_loss_into_an_improvement(tmp_path: Path) -> None:
    prior = tickets("prior", 0.98)
    local = Alternative(
        method="keyword",
        workload=TASK,
        evidence=evidence(
            [
                (
                    c.group,
                    measure({"rule": "default"}, c).value,
                    measure({"rule": "keyword"}, c).value,
                )
                for c in prior.cases
            ]
        ),
    )
    fresh = tickets("fresh", 0.98, 4096)
    study = Comparison(tmp_path, local, fresh)
    impact = study.out
    alternative = study.d.options[1]
    assert alternative.gain == 0.375 and impact.observed.gain == pytest.approx(0.30029, abs=1e-5)
    # The old lower-minus-lower check would approve. The direct contrast loses.
    assert alternative.net_usd is not None and alternative.upper is not None
    assert (
        impact.conditional_net_usd is not None and impact.conditional_net_usd > alternative.net_usd
    )
    realized = sum(
        measure({"rule": "code"}, c).value - measure({"rule": "keyword"}, c).value
        for c in fresh.cases
    )
    assert 5000 * realized / 4096 - 40.96 == pytest.approx(-341.25, abs=0.01)
    assert impact.status == "hold" and impact.reasons == ("increment",)
    assert impact.comparator == "keyword" and impact.local_upper_usd is not None
    assert impact.local_upper_usd == pytest.approx(5000 * alternative.upper)
    assert impact.increment_lower_usd == pytest.approx(
        impact.conditional_net_usd - impact.local_upper_usd
    )
    assert study.agent.audit("s")["impact"] == impact.to_dict()
    with pytest.raises(PermissionError, match="withdrawn"):
        study.advise()


def test_monitor_must_still_beat_the_local_upper_bound(tmp_path: Path) -> None:
    local = Alternative(
        method="keyword",
        workload=TASK,
        setup_usd=2,
        evidence=evidence([(f"prior-{i}", 0.0, float(i % 5 == 0)) for i in range(4096)]),
    )
    study = Comparison(tmp_path, local, tickets("strong", 0.98), monitor=True)
    assert study.out.increment_lower_usd is not None and study.out.increment_lower_usd > 0
    assert study.out.status == "eligible"
    bound = study.advise()
    assert permission(bound)
    later = study.monitor()
    assert later.upper >= study.out.lower and later.lower > 0
    assert later.increment_lower_usd is not None and later.increment_lower_usd < 0
    assert later.local_upper_usd == study.out.local_upper_usd
    assert later.reasons == ("increment",) and later.status == "withdraw"
    assert not permission(bound)


def test_legacy_eligibility_label_is_insufficient_for_a_new_lease(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from librsi.exchange.recipient import workflow

    summarize = workflow.summarize

    def legacy(*args: Any, **kwargs: Any) -> Impact:
        measured = summarize(*args, **kwargs)
        assert measured.reasons == ("increment",)
        row = measured.to_dict()
        for field in ("comparator", "local_upper_usd", "increment_lower_usd"):
            del row[field]
        return Impact.from_dict(dict(row, status="eligible", reasons=[]))

    local = Alternative(
        method="keyword",
        workload=TASK,
        evidence=evidence([(f"prior-{i}", 0.0, float(i % 7 == 0)) for i in range(384)]),
    )
    with monkeypatch.context() as old_host:
        old_host.setattr(workflow, "summarize", legacy)
        study = Comparison(tmp_path, local, tickets("strong", 0.98))
    # This local method is too uncertain to select yet still a potential winner.
    assert "gain_bound" in study.d.options[1].reasons
    assert study.out.status == "eligible"
    with pytest.raises(PermissionError, match="insufficient improvement"):
        study.advise()


def test_prior_trial_remains_a_local_alternative_but_never_another_trial(tmp_path: Path) -> None:
    s = Workflow(tmp_path, limit=6)
    prior = s.paired()
    assert prior.status == "eligible"
    urgent = replace(
        prior.observed, cohort=cohort_root(batch("first").groups[:64]), groups=64, cost=5
    )
    alternative = Alternative(
        method="reuse",
        workload=s.settings.workload,
        evidence=prior.observed,
        strata=(("urgent", urgent),),
    )
    decision = s.screen("later", alternatives=[alternative])
    assert decision.action == "local" and decision.net_usd > 0
    assert decision.chosen.evidence == prior.observed
    assert decision.options[-1].reasons == ("already_tested",)
    changed = replace(alternative, evidence=replace(prior.observed, gain=0.85))
    conflicting = s.screen("other", candidates=[], alternatives=[changed])
    assert conflicting.action == "unchanged"
    assert "conflicting_evidence" in conflicting.options[1].reasons
    s.agent.revoke("routing", reason="retired")
    after = s.screen("retired", candidates=[], alternatives=[alternative])
    assert after.action == "unchanged" and after.options[1].reasons == ("prior_veto",)
