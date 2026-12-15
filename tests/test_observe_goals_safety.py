"""Check observation changes and interrupted invoices at real dispatch boundaries."""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from threading import Event

import pytest

from examples.discovery_project import GOAL, fixture
from examples.observatory_batch import register
from librsi.discovery.client import Discovery
from librsi.discovery.isolation import IsolatedPython
from librsi.observatory.contracts import Context, digest
from librsi.observatory.goals import Goals
from librsi.observatory.native import Native
from librsi.observatory.supervisor import Cancelled
from librsi.providers.connections import Completion, Connections, Provider


@pytest.mark.parametrize(
    ("change", "scores", "charged"),
    [("typed", 1, 2), ("resume", 0, 1), ("last score", 15, 15)],
)
def test_no_qualification_after_typed_drift_or_a_stale_resume(tmp_path, change, scores, charged):
    base = register()
    changes = Event()
    checked = Event()
    calls = []
    events: list[dict] = []

    def observe():
        if events and events[-1]["title"] == "Remeasure the registered baseline":
            checked.set()
        value = 1
        if changes.is_set():
            value = True if change == "typed" else 2
        return replace(base.observe(), facts={"private_flag": value})

    def score(cfg, case):
        calls.append(case.case_id)
        if len(calls) == (15 if change == "last score" else 1):
            changes.set()
        return base.measure(cfg, case)

    def checkpoint():
        # The host's revision can change while the supervisor waits for resume.
        if change == "resume" and checked.is_set():
            changes.set()

    app = Goals(tmp_path, targets=(replace(base, observe=observe, measure=score),))
    request = dict(target=base.id, goal=base.example)
    result = app.run(
        dict(**request, root=app.preview(request)["root"]),
        Context("case", tmp_path, events.append, checkpoint),
    )
    assert result.decision == "hold" and "changed" in result.summary
    assert len(calls) == scores and result.usage["evaluations"] == charged
    assert result.source == "ActionResult"
    assert "private_flag" not in json.dumps([events, result.to_dict()])


@pytest.mark.parametrize("change", ["before send", "in flight"])
def test_optional_inference_rechecks_approval_and_preserves_charges(tmp_path, change):
    base = register()
    changed = Event()
    calls = []
    events: list[dict] = []

    def observe():
        return replace(base.observe(), facts={"revision": int(changed.is_set())})

    def answer(call):
        calls.append(call)
        changed.set()
        return Completion(
            '{"content":{"summary":"broaden-cases","observations":["hidden reply"],"open_questions":[]}}',
            model=call.model,
            tokens=21,
            cost_usd=0,
        )

    provider = Provider("fixture", "Fixture", answer, local=True)
    catalog = Connections(tmp_path / "settings", providers={"fixture": provider})
    added = catalog.update(
        dict(action="add", provider="fixture", revision=catalog.view()["revision"])
    )
    catalog.update(
        dict(
            action="configure",
            revision=added["revision"],
            policy=dict(mode="manual", models=[dict(provider="fixture", model="test")]),
        )
    )
    target = replace(base, observe=observe, allow_reflection=True)
    app = Goals(tmp_path, targets=(target,), connections=catalog)
    payload = dict(
        target=target.id, goal=target.example, reflect=True, revision=catalog.view()["revision"]
    )
    request = dict(**payload, root=app.preview(payload)["root"])

    def checkpoint():
        if (
            change == "before send"
            and events
            and events[-1]["title"] == "Request a follow-up suggestion"
        ):
            changed.set()

    result = app.run(request, Context("case", tmp_path, events.append, checkpoint))
    assert result.decision == "hold" and result.evidence["historical_only"]
    assert result.evidence["model_proposal"] is None
    assert result.usage["evaluations"] == 15
    assert result.usage["model_calls"] == len(calls) == int(change == "in flight")
    assert result.usage["tokens"] == 21 * len(calls)
    assert "hidden reply" not in json.dumps([events, result.to_dict()])


@pytest.fixture
def project(tmp_path, monkeypatch):
    if sys.platform != "linux" or not IsolatedPython().available():
        pytest.skip("The isolated project adapter requires Linux")
    source = tmp_path / "source"
    fixture(source)
    workspace = tmp_path / "state"
    app = Goals(workspace, project=source)
    request = dict(target="project", goal=GOAL)
    request["root"] = app.preview(request)["root"]
    started = []
    execute = IsolatedPython.run

    def run(self, source, payload, **kwargs):
        if kwargs.get("entry") == "_measure":
            started.append(1)
        return execute(self, source, payload, **kwargs)

    monkeypatch.setattr(IsolatedPython, "run", run)
    return source, workspace, app, request, started


@pytest.mark.parametrize("stop_at", [0, 1, 3, 10])
def test_project_cancel_closes_only_the_exact_local_bill(tmp_path, stop_at, project):
    source, workspace, app, request, started = project
    events: list[dict] = []
    checkpoints = 0

    def checkpoint():
        nonlocal checkpoints
        checkpoints += 1
        # The third checkpoint follows admission and debit of the first
        # panel. Every later pause follows one emitted panel receipt.
        if checkpoints >= 3 and len(started) >= stop_at:
            raise Cancelled

    with pytest.raises(Cancelled):
        app.run(request, Context("test", tmp_path, events.append, checkpoint))
    assert len(started) == stop_at
    report = Discovery.project(workspace / "goals" / "project", source).report(
        "project", digest("test")
    )
    assert report["status"] == "cancelled"
    assert not any(report["reserved"].values())
    assert all(r["status"] in {"settled", "failed"} for r in report["receipts"])
    assert report["spent"]["evaluations"] == events[-1]["usage"]["evaluations"] == max(stop_at, 1)
    assert report["spent"]["dollars"] == 0


@pytest.mark.parametrize("stage", ["before launch", "during search", "after audit"])
def test_project_rechecks_source_after_pauses(tmp_path, stage, project):
    source, _, app, request, started = project
    events: list[dict] = []
    changed = False
    ticks = 0

    def checkpoint():
        nonlocal ticks, changed
        ticks += 1
        if not changed and (
            (stage == "before launch" and ticks == 3)
            or (stage == "during search" and len(started) == 4)
            or (
                stage == "after audit"
                and events
                and events[-1]["evidence"].get("panel") == "Audit"
                and events[-1]["evidence"].get("role") == "candidate"
            )
        ):
            target = source / "demand.py"
            target.write_bytes(target.read_bytes() + b"\n")
            changed = True

    result = app.run(request, Context("test", tmp_path, events.append, checkpoint))
    assert changed
    assert result.decision == "hold" and result.evidence["current"] is False
    assert result.evidence["historical_only"] and "current" in result.verified
    assert len(started) == {"before launch": 0, "during search": 4, "after audit": 10}[stage]
    assert result.usage["evaluations"] == max(1, len(started))
    assert "demand.py" not in json.dumps([result.to_dict(), events])


def test_project_scopes_cover_nested_and_redirected_evidence(tmp_path):
    folder = tmp_path / "goals"
    folder.mkdir()
    with pytest.raises(ValueError, match="outside"):
        Goals(tmp_path, project=folder)

    source = tmp_path / "source"
    fixture(source)
    app = Goals(tmp_path, project=source)
    request = dict(target="project", goal=GOAL)
    (folder / "project").symlink_to(source, target_is_directory=True)
    assert not app.preview(request)["ready"]
    assert not (source / "discovery").exists()


@pytest.mark.parametrize("when", ["before reservation", "before scorer", "after scorer"])
def test_registered_stop_closes_admitted_action_with_native_usage(tmp_path, when):
    base = register()
    events: list[dict] = []
    calls = []
    checking = Event()

    def observe():
        if events and events[-1]["title"] == "Remeasure the registered baseline":
            checking.set()
        return base.observe()

    def score(cfg, case):
        calls.append(case.case_id)
        return base.measure(cfg, case)

    def checkpoint():
        if (
            (
                when == "before reservation"
                and events
                and events[-1]["title"] == "Remeasure the registered baseline"
            )
            or (when == "before scorer" and checking.is_set())
            or (when == "after scorer" and calls)
        ):
            raise Cancelled

    target = replace(base, observe=observe, measure=score)
    app = Goals(tmp_path, targets=(target,))
    req = dict(target=target.id, goal=target.example)
    with pytest.raises(Cancelled):
        app.run(
            dict(**req, root=app.preview(req)["root"]),
            Context("native", tmp_path, events.append, checkpoint),
        )
    native = Native(tmp_path / "goals" / "profiles")
    (row,) = native.view()["journals"]
    record = native.read(row["id"])
    assert record["state"] == "cancelled"
    assert record["events"][-1]["evidence"]["pending"] == 0
    charged = int(when != "before reservation")
    assert record["usage"] == {"units": charged}
    assert events[-1]["usage"].get("evaluations", 0) == charged
    assert len(calls) == int(when == "after scorer")
    assert app.preview(req)["ready"] == (when == "before reservation")


def test_development_labels_match_their_samples_without_implying_qualification(tmp_path):
    target = register()
    app = Goals(tmp_path, targets=(target,))
    request = dict(target=target.id, goal=target.example)
    events: list[dict] = []
    result = app.run(
        dict(**request, root=app.preview(request)["root"]),
        Context("screen", tmp_path, events.append, lambda: None),
    )
    candidates = {
        e["sample"]["label"]: e["sample"]["value"]
        for e in events
        if e["sample"] and e["sample"]["phase"] == "candidate"
    }
    findings = [e["evidence"] for e in events if "branch" in e["evidence"]]
    assert len(candidates) == len(findings) == 2
    assert all(f["means"]["time"] == candidates[f["alternative"]] for f in findings)
    assert all("counterexamples" in f for f in findings)
    winner = result.evidence["candidate"]
    assert result.observed.startswith(f"Development · {winner} ·")
    assert f"time {candidates[winner]:.6g}" in result.observed
    assert "held-out pairs" in result.summary
    assert result.baseline.startswith("Development ·")
