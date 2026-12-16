"""Offline examples and ordinary owners share one effect-free prefix reader."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from librsi.observatory import Context, Observatory, Outcome
from librsi.observatory.catalog import demo, demos
from librsi.observatory.lessons import guidance
from librsi.observatory.reports import RECORDING, recording, report
from librsi.observatory.server import create_app
from librsi.observatory.service import Service


def test_catalog_notes_are_method_metadata_and_leave_old_recordings_intact(tmp_path: Path):
    immutable = recording()
    with Observatory(tmp_path) as host:
        service = Service(host)
        lesson = service.info()["guidance"]
        assert lesson == guidance()
        assert set(lesson) == {d.key for d in demos()}
        for job in demos():
            note = lesson[job.key]
            assert set(note) == {"source", "supplied", "decided", "inspect", "boundary"}
            assert all(isinstance(v, str) and v.strip() for v in note.values())
            assert job.limits["model_calls"] == job.limits["cost_usd"] == 0
            assert set(note).isdisjoint(job.describe())
            assert not ({"outcome", "results", "measurements", "active"} & note.keys())
        lesson["archive"]["source"] = "spoof"
        assert service.info()["guidance"]["archive"]["source"] != "spoof"
        assert host.history() == []
        assert immutable == service.read(RECORDING)
        assert immutable["plan"] == demo("archive").describe()
        for n in (1, 5, 6, immutable["seq"]):
            prefix = service.read(RECORDING, through=n, include_count=True)
            assert prefix.pop("event_count") == immutable["seq"]
            assert prefix == recording(n)
            assert prefix["events"] == immutable["events"][:n]


@pytest.mark.parametrize("mode", ["demo", "live"])
def test_link_to_earlier_event_carries_length_but_no_later_score_or_debit(tmp_path, mode):
    calls = []

    def evaluate(ctx: Context) -> Outcome:
        calls.append(ctx.run_id)
        ctx.emit("stage", "Visible step", usage={"compute_units": 1})
        ctx.emit(
            "finding",
            "Later score",
            evidence={"answer": "late-marker"},
            usage={"compute_units": 15},
        )
        return Outcome(
            "Later decision",
            "The evidence changed.",
            "hold",
            "Finite panel.",
            "Wait.",
            usage={"compute_units": 16},
        )

    work = replace(demo("archive"), title="Consumer", run=evaluate)
    origin = "http://127.0.0.1:7331"
    with Observatory(tmp_path) as owner:
        key = owner.submit(work, mode=mode, submission="early")
        full = owner.wait(key, timeout=10)
        n = next(e["seq"] for e in full["events"] if e["title"] == "Visible step")
        snapshot = owner.read(key, through=n)
        assert "event_count" not in snapshot
        with TestClient(create_app(Service(owner), port=7331), base_url=origin) as http:
            path = f"/api/runs/{key}"
            url = path + f"?through={n}&include_count=true"
            for _ in range(2):
                response = http.get(url)
                assert response.status_code == 200
                data = response.json()
                assert data.pop("event_count") == full["seq"]
                assert data == snapshot and data["outcome"] is None
                assert data["usage"] == {"compute_units": 1}
                assert all(
                    mark not in json.dumps(data)
                    for mark in ("late-marker", "Later score", "Later decision")
                )
                download = http.get(path + f"/report?through={n}&revision={snapshot['revision']}")
                assert download.text == report(snapshot)
                assert "Later score" not in download.text
            assert http.get(url + "&revision=" + full["revision"]).status_code == 409
            assert http.get(path + "?through=0&include_count=true").status_code == 400
        assert calls == [key]
        assert owner.read(key) == full


def test_written_method_needs_the_same_plan_and_no_conflicting_use():
    prefix = recording(4)
    text = report(prefix)
    note = guidance()["archive"]
    for phrase in note.values():
        assert phrase in text
    assert "No terminal decision" in text and "33.3%" not in text
    for base in (
        dict(prefix, mode="live"),
        dict(prefix, usage={"model_calls": 1}),
        dict(prefix, unconfirmed_model_use=True),
        dict(prefix, plan=dict(prefix["plan"], method="Other algorithm")),
        dict(prefix, plan=dict(prefix["plan"], limits={"evaluations": 9})),
    ):
        assert "Set by the host" not in report(base)
        assert base["plan"]["method"] in report(base)
