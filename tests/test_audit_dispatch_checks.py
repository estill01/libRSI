"""Independently check the fixed scheduling study without rerunning any optimizer."""

import pytest

from docs.implementation.audit.scheduling import verify
from tests.test_audit_dispatch import JOB


def test_independent_checker_rejects_wrong_priority_missing_jobs_and_changed_screen():
    source, target, report, jobs, groups = verify.observations()
    # One published case and one malformed tiny witness exercise the replay boundary.
    key = groups["terminal"][0]
    record = target["terminal"][key]["baseline"]
    assert (
        verify.schedule(jobs[key], bytes.fromhex(record["order"]), "ready-short")
        == record["makespan"]
    )
    with pytest.raises(ValueError, match="Wrong dispatch order"):
        verify.schedule(JOB, bytes([0, 1, 2] * 3), "ready-short")
    with pytest.raises(ValueError, match="Bad schedule"):
        verify.schedule(JOB, bytes([0, 1, 2]), "ready-short")
    assert not verify.gates(source)
    with pytest.raises(ValueError, match="Changed decision"):
        verify.gates({**source, "qualified": True})
    altered = {**source["order"], "proposal": source["order"]["memory"]}
    with pytest.raises(ValueError, match="Changed proposal"):
        verify.gates({**source, "order": altered})


def test_challenger_cannot_erase_a_better_control_or_an_adverse_stratum():
    source, target, report, _, _ = verify.observations()
    result = verify.contrasts(source, target, report)
    assert result["assessed"] == 168
    assert result["charged_history"]["50"][2] < 0
    assert result["charged_history"]["300"][1] < 0 < result["charged_history"]["300"][2]
    panels = report["reports"]["challenger"]["50"]
    effects = panels["all"]["pilot"]["effects"]
    assert effects["reinvest"]["lower"] > 0 and effects["memory"]["upper"] < 0
    assert all(
        g["pilot"]["effects"]["original"]["lower"] < 0 for k, g in panels.items() if k != "all"
    )
    controls = panels["all"]["pilot"]["effects"]
    old = controls.pop("memory")
    with pytest.raises(ValueError, match="Missing control"):
        verify.contrasts(source, target, report)
    controls["memory"] = old
    panels.pop("swv11-20")
    with pytest.raises(ValueError, match="Missing protected cohort"):
        verify.contrasts(source, target, report)
