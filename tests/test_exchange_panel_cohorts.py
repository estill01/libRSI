"""A previously summarized panel or stratum cannot supply a fresh measurement."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog
from librsi.exchange.bridge import Recipient
from librsi.exchange.contracts import Release, cohort_root
from librsi.exchange.recipient import Agent, Alternative
from librsi.sessions import Cohort

from .exchange_fixtures import evidence
from .test_exchange_bridge import meter, permission
from .test_exchange_recipient import Workflow, batch, measure, proposal


def _alternative(study: Workflow, panel: Cohort) -> Alternative:
    """An unpersuasive local result conceals a particularly strong subgroup."""
    groups = panel.groups + tuple(f"previous-{i}" for i in range(16384 - len(panel.cases)))
    share = len(panel.cases) / len(groups)
    total = replace(
        evidence(
            "total",
            gain=0.76 * share,
            groups=len(groups),
            extra_cost=-0.002 * share,
            latency_ms=-0.5 * share,
        ),
        cohort=cohort_root(groups),
    )
    subset = replace(
        evidence("part", gain=0.76, groups=len(panel.cases), extra_cost=-0.002, latency_ms=-0.5),
        cohort=cohort_root(panel.groups),
    )
    return Alternative(
        method="reuse",
        workload=study.settings.workload,
        evidence=total,
        strata=(("urgent", subset),),
    )


def _reopen(s: Workflow) -> None:
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)


@pytest.mark.parametrize("exposure", ["local", "replication"])
def test_restart_cannot_reuse_a_losing_options_subset_or_replication(
    tmp_path: Path, exposure: str
) -> None:
    s = Workflow(tmp_path, register=True)
    old = batch("earlier", urgent=256)
    local = _alternative(s, old)
    if exposure == "local":
        s.d = s.screen("challenge", alternatives=[local])
        assert "gain_bound" in s.d.options[1].reasons
    else:
        sibling = s.net.publish(
            replace(s.net.item, name="second", method="other", workload=s.settings.workload)
        )
        s.net.other.replicate(sibling, local.strata[0][1], disclose=True)
        s.d = s.screen("challenge", candidates=[s.c, proposal(sibling)])
        assert any(o.package == sibling and "method" in o.reasons for o in s.d.options)
    assert s.d.action == "trial" and s.d.selected == s.root
    _reopen(s)
    with pytest.raises(ValueError, match="fresh panel"):
        s.paired(study_id="challenge", panel=old, grant=s.grant("trial", old))
    audit = s.agent.audit("challenge")
    assert cohort_root(old.groups) in audit["cohorts"]
    assert "earlier-0" not in str(audit)
    assert audit["grant"] is audit["trial"] is None
    assert not s.ledger.usage["evaluations"] and not s.ledger.usage["cost_usd"]
    result = s.paired(study_id="challenge")
    assert result.status == "eligible" and result.observed.cohort != cohort_root(old.groups)
    assert permission(s.advise(study_id="challenge"))


def test_relabeling_a_screened_panel_as_one_monitor_stratum_does_not_restore_freshness(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path)
    follow = batch("monitor")
    earlier = Cohort("subset", follow.cases[:64][::-1])
    s.d = s.screen("challenge", alternatives=[_alternative(s, earlier)])
    assert s.paired(study_id="challenge").status == "eligible"
    bound = s.advise(study_id="challenge")
    _reopen(s)
    limit = meter()
    with pytest.raises(ValueError, match="fresh panel"):
        s.monitor(follow, measure, limit, study_id="challenge")
    assert not limit.usage["evaluations"] and not limit.usage["cost_usd"]
    assert not s.agent.audit("challenge")["monitors"] and permission(bound)
    assert s.monitor(batch("another"), measure, limit, study_id="challenge").status == "retain"


@pytest.mark.parametrize("standalone", [False, True])
def test_earlier_screen_cannot_be_omitted_when_reserving_new_work(
    tmp_path: Path, standalone: bool
) -> None:
    s = Workflow(tmp_path)
    old = batch("old", urgent=256)
    s.screen("later", candidates=[], alternatives=[_alternative(s, old)])
    _reopen(s)
    with pytest.raises(ValueError, match="fresh panel"):
        if standalone:
            s.trial(panel=old)
        else:
            s.paired(panel=old, grant=s.grant("trial", old))
    assert not s.ledger.usage["evaluations"] and not s.journal.history()


def test_disclosing_a_trial_later_does_not_change_its_completed_replay(tmp_path: Path) -> None:
    s = Workflow(tmp_path)
    prior = s.paired()
    known = Alternative(method="reuse", workload=s.settings.workload, evidence=prior.observed)
    s.screen("later", candidates=[], alternatives=[known])
    _reopen(s)
    replay = meter()
    assert s.paired(ledger=replay) == prior
    assert not replay.usage["evaluations"]


def test_new_disclosure_during_registry_refresh_precedes_the_final_reservation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path)
    panel = batch("intervening", urgent=256)
    get = s.net.other.get
    refreshes = 0

    def fetch(package: str) -> Release:
        nonlocal refreshes
        refreshes += 1
        if refreshes == 2:
            # The agent has recorded the grant but v1 has not charged the trial.
            assert s.agent.audit("routing")["grant"]
            Agent(s.path, profile="west", clock=lambda: s.net.now).screen(
                *s.args,
                study_id="other",
                policy=s.policy,
                candidates=[],
                alternatives=[_alternative(s, panel)],
            )
        return get(package)

    monkeypatch.setattr(s.net.other, "get", fetch)
    with pytest.raises(ValueError, match="fresh panel"):
        s.paired(
            panel=panel,
            grant=s.grant("trial", panel),
            measure=lambda *_: pytest.fail("unexpected observation"),
        )
    assert refreshes == 2 and not s.journal.history()
    assert not s.ledger.usage["evaluations"] and not s.ledger.usage["cost_usd"]


def test_standalone_recipient_checks_current_release_subsets_and_respects_owner_scope(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path)
    earlier = batch("outside", urgent=256)
    s.screen("old", candidates=[], alternatives=[_alternative(s, earlier)])
    spec = s.host.discovery
    assert spec
    host = replace(
        s.host,
        discovery=replace(
            spec, profile="east", catalog=Catalog(s.path, profile="east", clock=lambda: s.net.now)
        ),
    )
    recipient = Recipient(s.path, profile="east", clock=lambda: s.net.now)
    mixed = batch("mixed")
    subset = _alternative(s, Cohort("screened", mixed.cases[:64])).strata[0][1]
    s.net.other.replicate(s.root, subset, disclose=True)
    args: dict[str, Any] = dict(
        trial_id="comparison", basis="recorded", measure=measure, ledger=s.ledger
    )
    with pytest.raises(ValueError, match="independent groups"):
        recipient.trial(s.net.other, s.root, host, s.settings, panel=mixed, **args)
    assert not s.ledger.usage["evaluations"]
    result = recipient.trial(s.net.other, s.root, host, s.settings, panel=earlier, **args)
    assert result.groups == 256 and s.ledger.usage["evaluations"] == 512


def test_older_mixed_screen_preserves_audit_but_cannot_establish_freshness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    append = Agent._append

    def previous(owner: Agent, db: Any, stream: str, key: str, row: Any) -> None:
        entry = dict(row)
        if stream == "exchange_screens":
            entry.pop("cohorts", None)
        append(owner, db, stream, key, entry)

    old = batch("old", urgent=256)
    with monkeypatch.context() as legacy:
        legacy.setattr(Agent, "_append", previous)
        s = Workflow(tmp_path)
        mixed = s.screen("challenge", alternatives=[_alternative(s, old)])
    _reopen(s)
    assert s.agent.history()["challenge"] == mixed
    with pytest.raises(PermissionError, match="cohort"):
        s.paired(
            study_id="challenge",
            panel=old,
            grant=replace(s.grant("trial", old), decision=mixed.root),
        )
    assert not s.ledger.usage["evaluations"]
    s.agent.revoke("challenge", reason="cannot establish independent data")
    assert s.agent.audit("challenge")["revocation"]
    # A historical single release can still be refreshed by its exact pinned snapshot.
    assert s.paired().status == "eligible"
