"""A priced scope offer must still have a path to usable independent evidence."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.sessions import Request, Schedule, Sessions
from tests.test_discovery_paths import _ECONOMIC, _menu


def _respond(
    controller: Sessions, name: str, pause: dict[str, Any], *, accept: bool = True
) -> dict[str, Any]:
    offer = pause["discovery"]["scope_review"]
    return controller.review_scope(
        name,
        checkpoint=pause["checkpoint"],
        plan=offer["plan"],
        approval_id=name + offer["method"],
        accept=accept,
    )


@pytest.mark.parametrize("step", ["setup", "replace"])
def test_concurrent_review_does_not_buy_unusable_evidence(tmp_path: Path, step: str) -> None:
    host = _menu(alternative=False, review=True)
    request = Request(policy=_ECONOMIC)
    with Sessions(tmp_path, host) as runs:
        waiting = runs.start("waiting", request)
        if step == "replace":
            waiting = _respond(runs, "waiting", waiting)
        assert waiting["discovery"]["scope_review"]["method"] == step
        assert [r["name"] for r in waiting["discovery"]["next"] if r["funded"]] == [step]
        other = runs.start("other", request)
        other = _respond(runs, "other", other)
        assert _respond(runs, "other", other)["audit_supported"]
    with Sessions(tmp_path, host) as runs:
        latest = runs.report("waiting")
        offers = latest["discovery"]["next"]
        pending = next(o for o in offers if o["name"] == step)
        assert not pending["funded"] and "fresh_evidence_unavailable" in pending["reasons"]
        assert not any(r["funded"] for r in offers)
        with pytest.raises(ValueError, match="fresh"):
            _respond(runs, "waiting", waiting)
        assert runs.report("waiting") == latest
        declined = _respond(runs, "waiting", waiting, accept=False)
        assert declined["spent"] == waiting["spent"]
        assert declined["reason"] == "scope_declined"


def test_approved_scheduled_path_rechecks_before_first_dispatch(tmp_path: Path) -> None:
    base = _menu(alternative=False, review=True)
    now = 0
    host = replace(
        base,
        schedule=Schedule(cadence=10, period_seconds=45, expires_at=120, period_caps=base.caps),
    )
    with Sessions(tmp_path, host, clock=lambda: now) as runs:
        for name in ("waiting", "other"):
            runs.start(name, Request(policy=_ECONOMIC))
            paused = runs.run_due(name, worker="owner")
            assert paused["reason"] == "scope_review"
            approved = _respond(runs, name, paused)
            assert approved["spent"].get("dollars", 0) == 0
        now = 10
        for _ in range(5):
            other = runs.run_due("other", worker="owner")
            if other["status"] == "completed":
                break
            if other["reason"] == "scope_review":
                _respond(runs, "other", other)
            now += 10
        assert other["audit_supported"]
    with Sessions(tmp_path, host, clock=lambda: now) as runs:
        latest = runs.run_due("waiting", worker="owner")
        assert latest["spent"].get("dollars", 0) == 0 and latest["reason"] == "inadequate_evidence"
        assert not runs.store.receipts("waiting")
