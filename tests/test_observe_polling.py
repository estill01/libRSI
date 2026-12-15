"""Overview checks exact per-run evidence even when a caller asks for it repeatedly."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event

import pytest

from librsi.observatory import Observatory, journal
from librsi.observatory.contracts import Document, canonical, digest
from librsi.observatory.journal import CorruptHistory, Journal


def _start(writer: Journal, key: str = "run") -> str:
    plan = {"objective": "Calibrate", "limits": {"tokens": 50}}
    run, new = writer.submit(plan, key, digest([plan, None]))
    assert new
    writer.append(
        run,
        dict(kind="stage", title="Start", detail="", usage={"tokens": 0, "cost_usd": 0}),
        state="running",
    )
    return run


def _checkpoint(status: str, **usage: float) -> Document:
    return dict(
        kind="routing",
        title="Connection",
        detail="",
        source="Connections",
        usage=usage,
        evidence={"schema": "librsi.model-request/v1", "status": status},
    )


def test_history_matches_prefix_meter_patches_and_unconfirmed_model_use(tmp_path: Path) -> None:
    writer = Journal(tmp_path / "live", "live")
    run = _start(writer)
    with Observatory(tmp_path, readonly=True) as watcher:
        (initial,) = watcher.history(mode="live")
        assert initial["usage"] == {"tokens": 0, "cost_usd": 0}
        assert "unconfirmed_model_use" not in initial
        assert not watcher.history(mode="demo") and not (tmp_path / "demo").exists()
        writer.append(run, _checkpoint("pending", model_calls=1))
        for index in range(18):
            writer.append(
                run,
                dict(
                    kind="finding",
                    title=f"Pass {index}",
                    detail="x" * 400,
                    usage={"evaluations": index + 1},
                ),
            )
        writer.append(run, {**_checkpoint("returned"), "source": "Other"})
        (pending,) = watcher.history(mode="live")
        assert pending["unconfirmed_model_use"]
        assert pending["usage"] == dict(tokens=0, cost_usd=0, evaluations=18, model_calls=1)
        assert pending["finding_count"] == 18 and len(pending["findings"]) == 16
        assert pending["findings"][0]["title"] == "Pass 2"
        assert pending["findings"][-1]["detail"] == "x" * 360
        assert watcher.history(mode="live") == [pending]
        writer.append(run, _checkpoint("settled", tokens=13, cost_usd=0.125))
        writer.append(
            run,
            dict(kind="result", title="Keep", detail="", outcome={"checked": [1, 2]}),
            state="completed",
        )
        (final,) = watcher.history(mode="live")
        full = watcher.read(run)
        assert (
            final["usage"]
            == full["usage"]
            == dict(tokens=13, cost_usd=0.125, evaluations=18, model_calls=1)
        )
        assert "unconfirmed_model_use" not in final and "unconfirmed_model_use" not in full
        partial = watcher.read(run, through=pending["seq"])
        assert partial["unconfirmed_model_use"] and partial["usage"] == pending["usage"]
        assert partial["revision"] == pending["revision"] and partial["outcome"] is None
        for _ in range(2):
            final["plan"]["limits"]["tokens"] = 999
            final["outcome"]["checked"].clear()
            final["usage"]["tokens"] = -1
            final["findings"][-1]["title"] = "Corrupted by client"
            (final,) = watcher.history(mode="live")
            assert final["plan"] == full["plan"] and final["outcome"] == full["outcome"]
            assert final["usage"] == full["usage"] and final["findings"] == pending["findings"]


def test_interrupted_request_keeps_last_confirmed_subtotals(tmp_path: Path) -> None:
    writer = Journal(tmp_path / "live", "live")
    run = _start(writer)
    writer.append(run, _checkpoint("pending", model_calls=1))
    with Observatory(tmp_path) as recovered:
        before = writer.file.read_bytes()
        for _ in range(2):
            (row,) = recovered.history(mode="live")
            full = recovered.read(run)
            assert row["state"] == "interrupted" and row["outcome"] is None
            assert row["unconfirmed_model_use"] and full["unconfirmed_model_use"]
            assert row["usage"] == full["usage"] == dict(model_calls=1, tokens=0, cost_usd=0)
        assert writer.file.read_bytes() == before


def test_cache_hits_still_read_every_body_and_fail_closed_on_damage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = Journal(tmp_path / "live", "live")
    run = _start(writer)
    writer.append(run, dict(kind="stage", title="Measure", detail=""))
    reader = Journal(tmp_path / "live", "live", readonly=True)
    decoded = []
    original = journal._load

    def observe(raw: bytes) -> Document:
        item = original(raw)
        if "seq" in item:
            decoded.append(item["seq"])
        return item

    monkeypatch.setattr(journal, "_load", observe)
    expected = reader.recent()
    assert decoded == [1, 2, 3]
    assert reader.recent() == expected and decoded == [1, 2, 3]
    snapshot = writer.file.read_bytes()
    with closing(sqlite3.connect(writer.file)) as db:
        body = db.execute("SELECT body FROM events WHERE seq=2").fetchone()[0]
    changed = canonical({**json.loads(body), "title": "Drift"})
    assert len(body) == len(changed) and body != changed
    for sql, args in (
        ("UPDATE events SET body=? WHERE seq=2", (changed,)),
        ("DELETE FROM events WHERE seq=2", ()),
        ("UPDATE events SET seq=4 WHERE seq=2", ()),
        ("INSERT INTO events VALUES (?,4,?)", (run, body)),
        ("UPDATE runs SET header=?", (b"{}",)),
        ("UPDATE runs SET seal=?", ("stale",)),
    ):
        with closing(sqlite3.connect(writer.file)) as db, db:
            db.execute(sql, args)
        (hidden,) = reader.recent()
        assert hidden == dict(id=run, mode="live", state="unavailable", cursor=1)
        with pytest.raises(CorruptHistory):
            reader.read(run, through=1)
        # Restore a complete known-good file between independent cases.
        writer.file.write_bytes(snapshot)
        assert reader.recent() == expected


def test_bounded_cache_and_cursor_preserve_oversize_and_evicted_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = Journal(tmp_path / "live", "live")
    runs = [_start(writer, str(index)) for index in range(4)]
    monkeypatch.setattr(journal, "_MAX_SUMMARIES", 2)
    monkeypatch.setattr(journal, "_MAX_SUMMARY_BYTES", 4096)
    reader = Journal(writer.folder, "live", readonly=True)
    first = reader.recent(limit=2)
    second = reader.recent(before=first[-1]["cursor"], limit=2)
    assert [row["id"] for row in first + second] == runs[::-1]
    assert len(reader._summaries) == 2 and reader._summary_size <= 4096
    assert reader.recent(limit=2) == first
    last = runs[-1]
    writer.append(last, dict(kind="finding", title="Large", detail="x" * 4096, usage={"tokens": 8}))
    for _ in range(2):
        latest = reader.recent(limit=1)[0]
        assert latest["usage"]["tokens"] == 8 and latest["findings"][0]["title"] == "Large"
        assert last not in reader._summaries
        assert reader._summary_size <= 4096
        assert reader.recent(before=first[-1]["cursor"], limit=2) == second


def test_concurrent_polls_see_one_sqlite_snapshot_and_detect_later_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = Journal(tmp_path / "live", "live")
    run = _start(writer)
    blocked, resume = Event(), Event()
    bodies = journal._bodies

    def pause(db: sqlite3.Connection, row: sqlite3.Row) -> Iterator[bytes]:
        for raw in bodies(db, row):
            if not blocked.is_set():
                blocked.set()
                assert resume.wait(5)
            yield raw

    with (
        closing(sqlite3.connect(writer.file)) as connection,
        Observatory(tmp_path, readonly=True) as reader,
        ThreadPoolExecutor(max_workers=2) as pool,
    ):
        assert connection.execute("PRAGMA journal_mode=wal").fetchone() == ("wal",)
        old = reader.history(mode="live")
        monkeypatch.setattr(journal, "_bodies", pause)
        slow = pool.submit(reader.history, mode="live")
        assert blocked.wait(5)
        try:
            writer.append(run, _checkpoint("pending", model_calls=1))
            (new,) = pool.submit(reader.history, mode="live").result(timeout=5)
            assert new["unconfirmed_model_use"] and new["seq"] == old[0]["seq"] + 1
        finally:
            resume.set()
        assert slow.result(timeout=5) == old
        assert reader.history(mode="live") == [new]
