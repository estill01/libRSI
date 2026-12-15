"""Exercise real journal transitions, not just the shape of a report."""

import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from statistics import fmean

import pytest

from librsi.observatory import Context, Observatory, Outcome
from librsi.observatory._archive_demo import DEMO
from librsi.observatory.contracts import canonical, digest
from librsi.observatory.journal import Conflict, CorruptHistory, Journal
from librsi.observatory.reports import recording, report

_DONE = Outcome(
    "Measured",
    "Everything held.",
    "hold",
    "Two files.",
    "Collect more files.",
    usage={"compute_units": 2},
)


def test_archive_matches_independent_panel_and_recording(tmp_path: Path) -> None:
    saved = recording()
    with Observatory(tmp_path) as station:
        rid = station.submit(DEMO, mode="demo", submission="one")
        run = station.wait(rid, timeout=45)
        assert run["state"] == "completed" and run["plan"] == saved["plan"]
        for r in (saved, run):
            out = r["outcome"]
            charges = out["usage"]
            assert charges["compute_units"] == out["evidence"]["decoded"] == 106
            assert charges["cost_usd"] == charges["model_calls"] == 0
            assert charges["evaluations"] == 11
            assert out["decision"] == "qualified" and out["approved"] == "No change authorized"
            assert out["active"] == "Level 1"
            dev, check = r["events"][4:13], r["events"][13:15]
            assert len(dev) == 9 and all(len(e["evidence"]["bytes"]) == 10 for e in dev)
            assert [e["evidence"]["level"] for e in check] == [
                1,
                min(dev, key=lambda e: e["sample"]["value"])["evidence"]["level"],
            ]
            baseline, candidate = [e["evidence"]["bytes"] for e in check]
            measured = out["evidence"]["qualification"]["metrics"]["bytes"]
            assert len(baseline) == len(candidate) == measured["wins"] == 8
            assert measured["candidate"] == fmean(candidate)
            assert measured["baseline"] == fmean(baseline)
            assert [a - b for a, b in zip(baseline, candidate, strict=True)] == measured["deltas"]
            assert measured["lower"] > 0 and measured["mean"] > 0
            assert all(
                field in report(r)
                for field in [
                    out["summary"],
                    out["active"],
                    out["limitation"],
                    out["next_step"],
                    r["revision"],
                ]
            )
        for prefix in (recording(6), station.read(rid, through=6)):
            assert prefix["seq"] == 6 and prefix["state"] == "running"
            assert prefix["outcome"] is None and "qualification" not in report(prefix)
            assert prefix["usage"] == {"compute_units": 20, "evaluations": 2}
            assert "Usage may be incomplete" in report(prefix)
        assert not list(tmp_path.glob("*/*work-*")) and station.history(mode="live") == []
    with Observatory(tmp_path, readonly=True) as reopen:
        assert reopen.read(rid) == run
        with pytest.raises(PermissionError):
            reopen.submit(DEMO, submission="two")


def test_duplicate_concurrent_submission_restart_and_edit(tmp_path: Path) -> None:
    calls = []

    def job(ctx: Context) -> Outcome:
        calls.append(ctx.run_id)
        ctx.emit("finding", "Keep the current setting", usage={"compute_units": 1})
        return _DONE

    test = replace(DEMO, run=job)
    with Observatory(tmp_path) as station, ThreadPoolExecutor(max_workers=8) as pool:
        with pytest.raises(Conflict, match="supervisor"):
            Observatory(tmp_path)
        ids = list(pool.map(lambda _: station.submit(test, submission="repeat"), range(16)))
        run = station.wait(ids[0])
        assert set(ids) == set(calls) == {run["id"]} and len(calls) == 1
        assert station.history()[0]["revision"] == run["revision"]
    with Observatory(tmp_path) as station:
        assert station.submit(test, submission="repeat") == ids[0] and station.wait(ids[0]) == run
        with pytest.raises(Conflict):
            station.submit(test, submission="repeat", binding={"new": True})
        for seq in range(1, run["seq"] + 1):
            prefix = station.read(ids[0], through=seq)
            assert prefix["events"] == run["events"][:seq]
        assert calls == ids[:1]
        with sqlite3.connect(tmp_path / "live/activity.sqlite3") as db:
            data = json.loads(db.execute("SELECT body FROM events WHERE seq=3").fetchone()[0])
            data["title"] = "Change the current setting"
            db.execute("UPDATE events SET body=? WHERE seq=3", (canonical(data),))
        assert station.history()[0]["state"] == "unavailable"
        with pytest.raises(CorruptHistory):
            station.submit(test, submission="repeat")
        for end in (None, 2, 3):
            with pytest.raises(CorruptHistory):
                station.read(ids[0], through=end)
        with sqlite3.connect(tmp_path / "live/activity.sqlite3") as db:
            db.execute("DELETE FROM events WHERE seq=4")
        assert station.history()[0]["state"] == "unavailable"
        with pytest.raises(CorruptHistory):
            station.submit(test, submission="repeat")


def test_interrupted_without_dispatch_or_mutating_read(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "live", "live")
    rid, _ = journal.submit(DEMO.describe(), "reserved", digest([DEMO.describe(), None]))
    directory = journal.folder / ("work-" + rid)
    directory.mkdir()
    with pytest.raises(ValueError, match="Incomplete observation"):
        journal.append(rid, {"title": "Dispatched"}, state="running")
    journal.append(
        rid,
        {
            "kind": "status",
            "title": "Dispatched",
            "detail": "Receipt pending",
            "usage": {"model_calls": 1},
        },
        state="running",
    )
    with Observatory(tmp_path, readonly=True) as watcher:
        assert watcher.history()[0]["state"] == "running"
        assert directory.is_dir()
    with Observatory(tmp_path) as station:
        assert not directory.exists()
        assert station.submit(DEMO, submission="reserved") == rid
        run = station.read(rid)
        assert run["state"] == "interrupted" and run["seq"] == 3
        assert run["usage"] == {"model_calls": 1} and run["outcome"] is None
        assert "Reconcile" in report(run)


@pytest.mark.parametrize("resume", [True, False])
def test_pause_stop_and_retained_charges(tmp_path: Path, resume: bool) -> None:
    started = threading.Event()
    release = threading.Event()
    calls = []

    def job(ctx: Context) -> Outcome:
        calls.append(1)
        started.set()
        assert release.wait(5)
        ctx.emit("experiment", "First measurement", usage={"compute_units": 1})
        calls.append(2)
        return _DONE

    test = replace(DEMO, run=job)
    with Observatory(tmp_path) as station:
        rid = station.submit(test, submission="running")
        assert started.wait(5)
        other = station.submit(test, submission="queued")
        assert station.control(other, "cancel")["state"] == "cancelled"
        assert station.control(rid, "pause")["state"] == "pausing"
        release.set()
        deadline = time.monotonic() + 5
        while station.read(rid)["state"] != "paused":
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert station.read(rid)["usage"] == {"compute_units": 1} and calls == [1]
        station.control(rid, "resume" if resume else "cancel")
        end = station.wait(rid, timeout=5)
        assert end["state"] == ("completed" if resume else "cancelled")
        assert calls == ([1, 2] if resume else [1]) and end["usage"]["compute_units"] == len(calls)
        assert (end["outcome"] is not None) == resume
        assert station.wait(other, timeout=5)["state"] == "cancelled"


def test_inflight_final_bill_and_failure_privacy(tmp_path: Path) -> None:
    started = threading.Event()
    release = threading.Event()

    def job(ctx: Context) -> Outcome:
        started.set()
        assert release.wait(5)
        return _DONE

    def failed(ctx: Context) -> Outcome:
        ctx.emit("checkpoint", "Attempted", usage={"compute_units": 1})
        raise RuntimeError("do-not-disclose")

    with Observatory(tmp_path) as station:
        rid = station.submit(replace(DEMO, run=job), submission="running")
        assert started.wait(5)
        assert station.control(rid, "cancel")["state"] == "cancelling"
        release.set()
        end = station.wait(rid, timeout=5)
        assert end["state"] == "cancelled" and end["outcome"] is None
        assert end["usage"]["compute_units"] == 2
        bad = station.wait(station.submit(replace(DEMO, run=failed), submission="bad"))
        assert bad["state"] == "failed" and bad["usage"]["compute_units"] == 1
        assert "do-not-disclose" not in json.dumps(bad) + report(bad)


def test_full_queue_retries_and_immediate_cancellation(tmp_path: Path) -> None:
    start, release = threading.Event(), threading.Event()
    entered = []

    def work(ctx: Context) -> Outcome:
        entered.append(ctx.run_id)
        start.set()
        assert release.wait(15)
        return _DONE

    job = replace(DEMO, run=work)
    with Observatory(tmp_path) as station:
        first = station.submit(job, submission="first")
        try:
            assert start.wait(5)
            waiting = [station.submit(job, submission=str(i)) for i in range(15)]
            assert station.submit(job, submission="first") == first
            with pytest.raises(Conflict, match="full"):
                station.submit(job, submission="new")
            assert station.submitted(submission="new", mode="live") is None
            for rid in waiting:
                station.control(rid, "cancel")
                assert station.wait(rid, timeout=0.25)["state"] == "cancelled"
            latest = station.submit(job, submission="new")
        finally:
            release.set()
        assert station.wait(latest, timeout=3)["state"] == "completed"
        assert entered == [first, latest]


@pytest.mark.parametrize("value", [1, 5])
def test_inconsistent_invoice_stops_and_preserves_high_water(tmp_path: Path, value: int) -> None:
    def work(ctx: Context) -> Outcome:
        ctx.emit("stage", "First invoice", usage={"compute_units": 4})
        return replace(_DONE, usage={"compute_units": value})

    job = replace(DEMO, run=work, limits={"compute_units": 4})
    with Observatory(tmp_path) as station:
        run = station.wait(station.submit(job, submission="work"), timeout=5)
        assert run["state"] == "failed" and run["outcome"] is None
        assert run["usage"] == {"compute_units": max(4, value)}
        reason = "decreased" if value == 1 else "overrun"
        assert run["events"][-1]["evidence"][reason] == ["compute_units"]
        assert "Highest observed charges" in report(run)
        rid = station.submitted(mode="live", submission="work")
        assert rid == run["id"]
        with pytest.raises(Conflict):
            station.submitted(mode="live", submission="work", binding={"other": True})


def test_cooperative_host_stop_and_missing_workspace(tmp_path: Path) -> None:
    from librsi.observatory.supervisor import Cancelled

    def job(ctx: Context) -> Outcome:
        ctx.emit("stage", "First invoice", usage={"evaluations": 1})
        raise Cancelled

    with Observatory(tmp_path, readonly=True) as watch, pytest.raises(KeyError):
        watch.read("live-" + "0" * 32)
    with Observatory(tmp_path) as station:
        run = station.wait(station.submit(replace(DEMO, run=job), submission="stop"), timeout=5)
        assert run["state"] == "cancelled" and run["usage"] == {"evaluations": 1}


def test_unclean_shutdown_warning_survives_a_successful_measurement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def deny(path: Path) -> None:
        assert path.name.startswith("work-live-")
        raise OSError("private host diagnostic")

    with Observatory(tmp_path) as station, monkeypatch.context() as patch:
        patch.setattr("librsi.observatory.supervisor.shutil.rmtree", deny)
        job = replace(DEMO, run=lambda _: _DONE)
        run = station.wait(station.submit(job, submission="finish"), timeout=5)
        assert run["state"] == "completed"
        assert "Temporary files" in report(run)
        assert "private host diagnostic" not in report(run)
        assert "Temporary files" not in report(station.read(run["id"], through=run["seq"] - 1))
