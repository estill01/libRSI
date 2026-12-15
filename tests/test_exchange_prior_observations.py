"""Retain an observation's meaning across monitoring, restart and changed protections."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.exchange.bridge import Observation
from librsi.exchange.contracts import cohort_root
from librsi.exchange.recipient import Agent, Alternative, Impact, Protection, Stratum
from librsi.sessions import Case, Cohort

from .test_exchange_bridge import meter
from .test_exchange_recipient import Workflow, batch, measure


def _offer(s: Workflow, result: Impact, panel: Cohort) -> Alternative:
    subset = result.strata[0]
    assert subset.gain is not None
    part = replace(
        result.observed,
        cohort=cohort_root(c.group for c in panel.cases if c.stratum == subset.stratum),
        groups=subset.groups,
        gain=subset.gain,
        cost=5,
    )
    return Alternative(
        method="reuse",
        workload=s.settings.workload,
        evidence=result.observed,
        strata=((subset.stratum, part),),
    )


def _check(
    s: Workflow, name: str, offer: Alternative, reason: str = "conflicting_evidence"
) -> None:
    d = s.screen(name, candidates=[], alternatives=[offer])
    assert d.action == "unchanged" and d.net_usd == 0
    assert reason in d.options[1].reasons


def test_earlier_trial_stratum_cannot_be_rewritten_after_a_change_of_policy(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path, register=True)

    def read(config: Mapping[str, Any], case: Case) -> Observation:
        result = measure(config, case)
        if case.stratum == "urgent" and config["variant"] == 2:
            return replace(result, value=0.7)
        return result

    measured = s.paired(measure=read)
    assert measured.status == "eligible" and measured.strata[0].gain == pytest.approx(0.5)
    s.net.now = s.policy.expires_at + 1
    s.policy = replace(
        s.policy,
        expires_at=s.net.now + 3600,
        protections=(Protection(stratum="urgent", min_groups=64, floor=0.25),),
    )
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)
    authentic = _offer(s, measured, batch("first"))
    _check(s, "natural", authentic, "stratum:urgent")
    urgent = authentic.strata[0][1]
    # These aggregates are each internally possible, but only one was measured.
    for name, change in (
        ("gain", replace(urgent, gain=0.9)),
        ("size", replace(urgent, groups=100)),
        ("cohort", replace(urgent, cohort=cohort_root(batch("other").groups[:64]))),
    ):
        _check(s, name, replace(authentic, strata=(("urgent", change),)))
    assert s.agent.audit("routing")["impact"] == measured.to_dict()


def test_retained_monitor_can_supply_truthful_evidence_without_allowing_relabeling(
    tmp_path: Path,
) -> None:
    s = Workflow(tmp_path, limit=6)
    assert s.paired().status == "eligible"
    s.advise()
    panel = batch("second")
    later = s.monitor(panel, measure, meter())
    assert later.status == "retain"
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)
    original = _offer(s, later, panel)
    accepted = s.screen("current", candidates=[], alternatives=[original])
    assert accepted.action == "local"
    _check(s, "headline", replace(original, evidence=replace(original.evidence, gain=0.9)))
    urgent = original.strata[0][1]
    _check(s, "renamed", replace(original, strata=(("priority", urgent),)))
    _check(s, "different", replace(original, strata=(("urgent", replace(urgent, gain=0.9)),)))
    stored = s.agent.audit("routing")["monitors"][0]["impact"]
    assert stored["strata"][0]["cohort"] == urgent.cohort
    assert "second-0" not in str(stored)


def test_old_impact_preserves_original_record_without_certifying_missing_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Workflow(tmp_path)
    dump = Stratum.to_dict

    def older(row: Stratum) -> dict[str, Any]:
        result = dump(row)
        result.pop("cohort", None)
        return result

    with monkeypatch.context() as legacy:
        legacy.setattr(Stratum, "to_dict", older)
        assert s.paired().status == "eligible"
    s.agent = Agent(s.path, profile="west", clock=lambda: s.net.now)
    historical = s.agent.audit("routing")["impact"]
    result = Impact.from_dict(historical)
    assert "cohort" not in historical["strata"][0] and result.to_dict() == historical
    original = _offer(s, result, batch("first"))
    _check(s, "missing", original, "unverified_stratum")
    urgent = original.strata[0][1]
    _check(s, "different", replace(original, strata=(("urgent", replace(urgent, gain=0.9)),)))
