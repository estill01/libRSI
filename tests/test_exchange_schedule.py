"""Two-stage, prespecified comparisons in an existing recipient journal."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from librsi.exchange.portable import Knowledge
from librsi.exchange.recipient import Agent, Candidate, FollowUp

from .test_exchange_recipient import Workflow


def second(study: Workflow) -> Candidate:
    raw = study.c.knowledge.to_dict()
    raw["version"] += 1
    raw["nodes"]["applies"][-1] += 1
    knowledge = Knowledge.from_dict(raw)
    return replace(study.c, knowledge=knowledge, expected_root=knowledge.root)


def test_followup_survives_restart_and_only_accepts_the_planned_slate(tmp_path: Path) -> None:
    study = Workflow(tmp_path, limit=3)
    candidate = second(study)
    future = FollowUp(study_id="second", knowledge_roots=(candidate.expected_root,))
    assert FollowUp.from_dict(future.to_dict()) == future
    first = study.screen("first", followup=future)
    assert first.action == "trial"
    study.agent = Agent(study.path, profile="west", clock=lambda: study.net.now)
    assert study.screen("first", followup=future) == first
    with pytest.raises(ValueError, match="limit"):
        study.screen("other")
    with pytest.raises(ValueError, match="conflicting"):
        study.screen("first")
    for changed in (study.c, replace(candidate, setup_usd=1), replace(candidate, facts={})):
        with pytest.raises(ValueError, match="reserved slate"):
            study.screen("second", candidates=[changed])
    with pytest.raises(ValueError, match="reserved slate"):
        study.screen("second", candidates=[candidate], followup=replace(future, study_id="third"))
    result = study.screen("second", candidates=[candidate])
    assert result.action == "trial"
    assert study.screen("second", candidates=[candidate]) == result
    assert set(study.agent.history()) == {"routing", "first", "second"}
    with pytest.raises(ValueError, match="limit"):
        study.screen("third")


def test_prescreen_needs_both_slots_and_cannot_rebind_an_existing_study(tmp_path: Path) -> None:
    study = Workflow(tmp_path, limit=2)
    next_screen = FollowUp(study_id="second", knowledge_roots=(second(study).expected_root,))
    with pytest.raises(ValueError, match="limit"):
        study.screen("first", followup=next_screen)
    assert list(study.agent.history()) == ["routing"]
    with pytest.raises(ValueError, match="already used"):
        study.screen("first", followup=replace(next_screen, study_id="routing"))
    with pytest.raises(ValueError, match="distinct"):
        study.screen("first", followup=replace(next_screen, study_id="first"))
    assert study.screen("first").action == "trial"


def test_concurrent_request_cannot_steal_a_followup(tmp_path: Path, monkeypatch) -> None:
    study = Workflow(tmp_path, limit=4)
    future = FollowUp(study_id="second", knowledge_roots=(second(study).expected_root,))
    source = study.args[0]
    get = source.get
    started = False

    def interleave(key: str):
        nonlocal started
        if not started:
            started = True
            assert study.screen("first", followup=future).action == "trial"
        return get(key)

    with monkeypatch.context() as edits:
        edits.setattr(type(source), "get", lambda self, key: interleave(key))
        with pytest.raises(ValueError, match="already reserved"):
            study.screen("racer", followup=future)
    assert started
    assert set(study.agent.history()) == {"routing", "first"}
    assert study.screen("unrelated").action == "trial"
    assert study.screen("second", candidates=[second(study)]).action == "trial"
