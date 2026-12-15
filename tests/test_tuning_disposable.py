"""Disposable trials own an anonymous database. A named profile always uses durable claims."""

from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, journal
from librsi.identity import digest
from librsi.resources import Cancelled
from librsi.tuning import Case, prepare


def test_compact_disposable_and_durable_keep_the_same_semantics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved = journal.Journal.save
    paths: dict[str, list[int]] = {}
    owners: set[Path] = set()
    active: list[sqlite3.Connection] = []
    events: list[tuple[int, int]] = []

    def inspect(j: journal.Journal) -> None:
        saved(j)
        assert not j.db.in_transaction
        active[:] = [j.db]
        path = j.db.execute("PRAGMA database_list").fetchone()[-1]
        owners.add(j.directory)
        body, root = j.db.execute("SELECT body,root FROM runs WHERE id=?", (j.run_id,)).fetchone()
        record = json.loads(body)
        assert digest(record) == root
        paths.setdefault(path, []).append(record["evidence"]["version"])
        if "result" in record:
            assert "splits" in record["evidence"]

    monkeypatch.setattr(journal.Journal, "save", inspect)

    def total(items: list[int], *, bulk: Literal[0, 1] = 0) -> int:
        body = active[0].execute("SELECT body FROM runs").fetchone()[0]
        assert "issued_measurement_v1" in json.loads(body)["ledger"]
        events.append((items[0], bulk))
        return items.pop() + items.pop()

    def score(value: int, case: Case) -> dict[str, int]:
        assert case.value == [events[-1][0], 2] and value == case.expected
        case.value.clear()
        return {"reads": 1 if events[-1][1] else 10}

    rows = [Case([n, 2], n + 2) for n in range(6)]

    def run(**kwargs: Any) -> Any:
        return prepare(
            total, rows, measure=score, objective="minimize reads", repeats=1, **kwargs
        ).run()

    temporary = run()
    first = events.copy()
    assert len(events) == temporary.result.resource_usage["compute_units"] == 12
    assert "" in paths and 2 in paths[""] and paths[""][-1] == 1
    assert all(not path.exists() for path in owners)
    with pytest.raises(sqlite3.ProgrammingError):
        active[0].execute("SELECT 1")
    events.clear()
    options: dict[str, Any] = dict(
        profile=RSI.open(tmp_path),
        name="total",
        version="fees1",
        case_key=b"k" * 32,
        run_id="first",
    )
    persistent = run(**options)
    location = tmp_path / "investigations.sqlite"
    assert location.is_file() and set(paths[str(location)]) == {1}
    assert events == first and all(case.value == [n, 2] for n, case in enumerate(rows))
    assert temporary.config == persistent.config == {"bulk": 1}
    assert temporary.fallback == persistent.fallback == {"bulk": 0}
    assert temporary.result.improvements == persistent.result.improvements
    events.clear()
    with closing(sqlite3.connect(location)) as db:
        assert db.execute("SELECT count(*) FROM measurements").fetchone() == (12,)
    options["profile"] = RSI.open(tmp_path)
    assert run(**options).result == persistent.result and not events


def test_parallel_disposable_trials_with_equal_names_have_disjoint_transactions() -> None:
    start = Barrier(2)

    def run(i: int) -> tuple[int, int]:
        calls: list[int] = []

        def host(value: int, *, k: Literal[1, 2] = 1) -> int:
            if not calls:
                start.wait(timeout=5)
            calls.append(k)
            return value if k == 1 or i == 1 else value + 1

        report = prepare(
            host,
            [Case(n, n) for n in range(4)],
            name="same",
            objective="maximize work",
            measure=lambda value, row: {"work": calls[-1]},
        ).run()
        assert not report.result.adopted
        assert report.result.resource_usage["compute_units"] == len(calls)
        return (report.config or report.fallback)["k"], len(calls)

    with ThreadPoolExecutor(max_workers=2) as pool:
        (good, used), (failed, lost) = pool.map(run, [1, 2])
    assert good == 2 and failed == 1 and used == 8 and 4 <= lost <= 8


def test_reference_alias_and_cancelled_dispatch_remain_isolated() -> None:
    calls = []

    def host(first: list[int], *, second: list[int], k: Literal[1, 2] = 1) -> list[int]:
        assert first is second
        calls.append(k)
        first.append(99)
        if len(calls) == 2:
            trial.cancel()
        return first[:-1]

    rows = []
    for i in range(4):
        value = [i]
        rows.append(Case.call((value,), {"second": value}, expected=value))
    trial = prepare(host, rows, repeats=2)
    with pytest.raises(Cancelled):
        trial.run()
    assert calls == [1, 1]
    assert [r.expected for r in rows] == [[0], [1], [2], [3]]
    with pytest.raises(Cancelled):
        trial.run()
    assert len(calls) == 2
