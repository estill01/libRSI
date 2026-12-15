"""Recover historical exclusions from exact private inputs without authorizing their use."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog
from librsi.exchange.bridge import Recipient
from librsi.exchange.contracts import Release
from librsi.exchange.recipient import Agent, Alternative
from librsi.identity import digest

from .test_exchange_bridge import meter
from .test_exchange_panel_cohorts import _alternative
from .test_exchange_recipient import Workflow, batch, measure, proposal


def _older(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Workflow, Alternative, tuple[Release, Release]]:
    s = Workflow(path, register=True, limit=8)
    local = _alternative(s, batch("local", urgent=256))
    sibling = s.net.publish(
        replace(s.net.item, name="other", method="different", workload=s.settings.workload)
    )
    s.net.other.replicate(
        sibling, _alternative(s, batch("shared", urgent=256)).strata[0][1], disclose=True
    )
    append = Agent._append

    def old(agent: Agent, db: Any, stream: str, key: str, row: Any) -> None:
        entry = dict(row)
        if stream == "exchange_screens":
            entry.pop("cohorts", None)
        append(agent, db, stream, key, entry)

    with monkeypatch.context() as historical:
        historical.setattr(Agent, "_append", old)
        decision = s.screen(
            "earlier",
            candidates=[s.c, proposal(sibling), proposal(digest("missing"))],
            alternatives=[local],
        )
    assert decision.selected == s.root and any(
        o.reasons == ("unavailable",) for o in decision.options
    )
    return s, local, (s.net.other.get(s.root), s.net.other.get(sibling))


def test_archives_only_exclude_previous_panels_and_never_reactivate_the_old_study(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s, local, originals = _older(tmp_path, monkeypatch)
    decisions = s.agent.history()
    old = s.agent.audit("earlier")
    assert s.agent.cohort_gaps() == ("earlier",)
    # No registry, approving host, facts or usable clock available during recovery.
    offline = Agent(s.path, profile="west", clock=lambda: pytest.fail("unexpected clock read"))
    with monkeypatch.context() as blocked:
        blocked.setattr(s.net.other, "get", lambda *_: pytest.fail("unexpected registry read"))
        result = offline.attach_cohorts(
            "earlier", s.settings, alternatives=[local], releases=originals[::-1]
        )
        assert (
            offline.attach_cohorts("earlier", s.settings, alternatives=[local], releases=originals)
            == result
        )
    assert result == tuple(
        sorted(
            {r.package.evidence.cohort for r in originals}
            | {
                local.evidence.cohort,
                local.strata[0][1].cohort,
                originals[1].replications[0].evidence.cohort,
            }
        )
    )
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)
    assert not s.agent.cohort_gaps() and s.agent.history() == decisions
    after = s.agent.audit("earlier")
    supplement = after.pop("cohort_supplement")
    assert set(supplement) == {"scope", "cohorts"} and supplement["cohorts"] == list(result)
    assert after == old
    with pytest.raises(PermissionError, match="cohort"):
        s.paired(
            study_id="earlier",
            grant=replace(s.grant("trial", batch("first")), decision=decisions["earlier"].root),
        )
    local_panel = batch("local", urgent=256)
    shared = batch("shared", urgent=256)
    with pytest.raises(ValueError, match="fresh panel"):
        s.paired(panel=local_panel, grant=s.grant("trial", local_panel))
    with pytest.raises(ValueError, match="fresh panel"):
        s.trial(panel=shared)
    assert not s.ledger.usage["evaluations"] and not s.journal.history()
    assert s.paired().status == "eligible"
    s.advise()
    followup = meter()
    with pytest.raises(ValueError, match="fresh panel"):
        s.monitor(shared, measure, followup)
    assert not followup.usage["evaluations"]


def test_missing_revised_or_duplicated_inputs_cannot_reseal_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s, local, snapshots = _older(tmp_path, monkeypatch)
    a, b = snapshots
    altered = replace(local, strata=(("urgent", replace(local.strata[0][1], gain=0.7)),))
    for profile, offers, releases in (
        (replace(s.settings, uses=s.settings.uses + 1), [local], snapshots),
        (s.settings, [], snapshots),
        (s.settings, [altered], snapshots),
        (s.settings, [local], (a,)),
        (s.settings, [local], (a, a)),
        (s.settings, [local], (a, replace(b, replications=()))),
    ):
        with pytest.raises(ValueError):
            s.agent.attach_cohorts("earlier", profile, alternatives=offers, releases=releases)
        assert s.agent.cohort_gaps() == ("earlier",)
        assert "cohort_supplement" not in s.agent.audit("earlier")
    with pytest.raises(ValueError, match="already"):
        s.agent.attach_cohorts("routing", s.settings, releases=[a])


def test_supplements_cannot_cross_owner_boundaries_or_renew_withdrawn_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s, local, snapshots = _older(tmp_path, monkeypatch)
    s.agent.revoke("earlier", reason="withdraw")
    east = Agent(s.path, profile="east", clock=lambda: s.net.now)
    with pytest.raises(ValueError, match="unknown"):
        east.attach_cohorts("earlier", s.settings, alternatives=[local], releases=snapshots)
    s.agent.attach_cohorts("earlier", s.settings, alternatives=[local], releases=snapshots)
    assert s.agent.audit("earlier")["revocation"] == {"reason": "withdraw"}
    assert not east.history() and not east.cohort_gaps()
    spec = s.host.discovery
    assert spec
    host = replace(
        s.host, discovery=replace(spec, profile="east", catalog=Catalog(s.path, profile="east"))
    )
    recipient = Recipient(s.path, profile="east", clock=lambda: s.net.now)
    trial = recipient.trial(
        s.net.other,
        s.root,
        host,
        s.settings,
        trial_id="fresh",
        panel=batch("local", urgent=256),
        basis="recorded",
        measure=measure,
        ledger=s.ledger,
    )
    assert trial.groups == 256 and not s.journal.history()
    s.net.now = snapshots[0].package.expires_at + 1
    assert s.agent.attach_cohorts("earlier", s.settings, alternatives=[local], releases=snapshots)
    assert s.agent.audit("earlier")["revocation"] == {"reason": "withdraw"}


def test_inconsistent_supplement_fails_closed_before_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s, _, _ = _older(tmp_path, monkeypatch)
    # Simulate a locally imported record copied from another valid screen.
    with s.agent._db(write=True) as db:
        s.agent._append(
            db, "exchange_screen_cohorts", "earlier", {"scope": digest("other"), "cohorts": []}
        )
    with pytest.raises(ValueError, match="supplement"):
        s.agent.cohort_gaps()
    with pytest.raises(ValueError, match="supplement"):
        s.agent.audit("earlier")
    with pytest.raises(ValueError, match="supplement"):
        s.paired()
    assert not s.ledger.usage["evaluations"] and not s.journal.history()
