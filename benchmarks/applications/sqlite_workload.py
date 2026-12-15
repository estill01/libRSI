"""SQ1. Tune a local ticket queue, then measure fresh databases under two traffic mixes."""

from __future__ import annotations

import hashlib
import json
import platform
import sqlite3
from collections import Counter
from collections.abc import Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from random import Random
from time import perf_counter, process_time
from typing import Any, NamedTuple

from librsi.autonomous import Objective
from librsi.identity import digest
from librsi.tuning import Case, tune

_ORDER = "priority DESC, updated DESC, id ASC"
_INDEXES = {
    "none": "",
    "tenant": "CREATE INDEX by_tenant ON tickets(tenant)",
    "tenant_state": "CREATE INDEX by_state ON tickets(tenant, is_open)",
    "queue": f"CREATE INDEX by_queue ON tickets(tenant, is_open, {_ORDER})",
    "pending": f"CREATE INDEX by_pending ON tickets(tenant, {_ORDER}) WHERE is_open=1",
}
_QUERY = (
    "SELECT id, priority, updated, subject FROM tickets WHERE tenant=? AND is_open=1 "
    f"ORDER BY {_ORDER} LIMIT 5"
)
_INSERT = "INSERT INTO tickets VALUES(?, ?, ?, ?, ?, ?)"
_OBJECTIVE = Objective(
    minimize="work", constraints=("errors == 0", "pages <= 32"), minimum_effect=1
)


class Ticket(NamedTuple):
    id: int
    tenant: int
    is_open: int
    priority: int
    updated: int
    subject: str


class Change(NamedTuple):
    is_open: int
    priority: int
    updated: int
    id: int


class Batch(NamedTuple):
    additions: list[Ticket]
    edits: list[Change]
    queries: list[int]


def cases(stage: str, count: int, *, write_heavy: bool = False) -> list[Case]:
    result = []
    for i in range(count):
        group = f"SQ1/{stage}/{i}"
        seed = int.from_bytes(hashlib.sha256(group.encode()).digest(), "big")
        result.append(
            Case(dict(seed=seed, skewed=bool(i % 2), write_heavy=write_heavy), group=group)
        )
    return result


def workload(value: Mapping[str, Any]) -> tuple[list[Ticket], list[Batch]]:
    """Generate the same immutable ticket values and requests for each layout."""
    rng = Random(value["seed"])
    size = 128 if value["write_heavy"] else 8

    def tenant() -> int:
        return 0 if rng.random() < (0.8 if value["skewed"] else 0.25) else rng.randint(1, 5)

    def ticket(key: int, minute: int) -> Ticket:
        issue = rng.choice(("Invoice missing", "Payment declined", "Late delivery", "Login issue"))
        return Ticket(
            key, tenant(), rng.randrange(2), rng.randrange(4), minute + rng.randrange(8), issue
        )

    # Simultaneously opened priority-four tickets straddle the page boundary.
    initial = [Ticket(i, 0, 1, 4, 0, f"Outage {i}") for i in range(1, 9)]
    initial.extend((Ticket(9, 6, 1, 2, 0, "Refund"), Ticket(10, 7, 0, 3, 0, "Closed")))
    initial.extend(ticket(i, 0) for i in range(11, 193))
    batches = []
    for wave, mandatory in enumerate(([0, 6], [6, 7, 8])):
        start = len(initial) + 1 + size * wave
        minute = (wave + 1) * 10
        additions = [ticket(i, minute) for i in range(start, start + size)]
        edits = [Change(wave, 3, minute, 9)]  # Close and reopen the cold tenant's only ticket.
        for key in rng.sample(range(11, start), size - 1):
            edits.append(Change(rng.randrange(2), rng.randrange(4), minute + rng.randrange(8), key))
        queries = list(mandatory)
        if not value["write_heavy"]:
            queries.extend(tenant() for _ in range(24 - len(queries)))
        batches.append(Batch(additions, edits, queries))
    return initial, batches


type Page = tuple[tuple[int, int, int, str], ...]


def reference(value: Mapping[str, Any]) -> tuple[list[Page], list[Ticket]]:
    """An independent Python implementation of the queue and every state mutation."""
    initial, batches = workload(value)
    table = {t.id: t for t in initial}
    answers = []
    for batch in batches:
        for ticket in batch.additions:
            table[ticket.id] = ticket
        for edit in batch.edits:
            table[edit.id] = table[edit.id]._replace(
                is_open=edit.is_open, priority=edit.priority, updated=edit.updated
            )
        for tenant in batch.queries:
            visible = [t for t in table.values() if t.tenant == tenant and t.is_open]
            visible.sort(key=lambda t: (-t.priority, -t.updated, t.id))
            answers.append(tuple((t.id, t.priority, t.updated, t.subject) for t in visible[:5]))
    return answers, [table[key] for key in sorted(table)]


@dataclass
class Execution:
    index: str
    answers: list[Page]
    tickets: list[Ticket]
    phases: dict[str, int]
    pages: int
    plan: list[str]


def serve(value: Mapping[str, Any], *, index: str = "none") -> Execution:
    """Replay one complete lifecycle, including index construction and write maintenance."""
    if index not in _INDEXES:
        raise ValueError("unknown ticket index")
    initial, batches = workload(value)
    phases: dict[str, int] = {}
    count = 0

    def progress() -> int:
        nonlocal count
        count += 1
        return 0

    def record(phase: str) -> None:
        nonlocal count
        phases[phase] = phases.get(phase, 0) + count
        count = 0

    answers: list[Page] = []
    with closing(sqlite3.connect(":memory:", isolation_level=None, cached_statements=0)) as db:
        db.set_progress_handler(progress, 1)
        db.execute("PRAGMA page_size=4096")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute(
            "CREATE TABLE tickets(id INTEGER PRIMARY KEY, tenant INTEGER NOT NULL, "
            "is_open INTEGER NOT NULL, priority INTEGER NOT NULL, updated INTEGER NOT NULL, "
            "subject TEXT NOT NULL)"
        )
        record("setup")
        db.execute("BEGIN")
        db.executemany(_INSERT, initial)
        db.execute("COMMIT")
        record("load")
        if _INDEXES[index]:
            db.execute(_INDEXES[index])
        record("build")
        for batch in batches:
            db.execute("BEGIN")
            db.executemany(_INSERT, batch.additions)
            db.executemany(
                "UPDATE tickets SET is_open=?, priority=?, updated=? WHERE id=?", batch.edits
            )
            db.execute("COMMIT")
            record("writes")
            answers.extend(tuple(db.execute(_QUERY, (tenant,))) for tenant in batch.queries)
            record("reads")
        tickets = [Ticket(*row) for row in db.execute("SELECT * FROM tickets ORDER BY id")]
        plan = [row[3] for row in db.execute("EXPLAIN QUERY PLAN " + _QUERY, (0,))]
        pages = db.execute("PRAGMA page_count").fetchone()[0]
        if db.execute("PRAGMA page_size").fetchone()[0] != 4096:
            raise RuntimeError("unexpected page size")
        record("audit")
    if not phases["reads"] or not phases["writes"]:
        raise RuntimeError("SQLite progress instrumentation unavailable")
    return Execution(index, answers, tickets, phases, pages, plan)


def score(output: Execution, case: Case) -> dict[str, float]:
    expected, tickets = reference(case.value)
    errors = int(expected != output.answers) + int(tickets != output.tickets)
    return {"work": sum(output.phases.values()), "errors": errors, "pages": output.pages}


def _observation(output: Execution, case: Case) -> dict[str, Any]:
    return {
        "group": case.group,
        "skewed": case.value["skewed"],
        "index": output.index,
        "phases": output.phases,
        "plan": output.plan,
        "answer_root": digest([output.answers, output.tickets]),
        **score(output, case),
    }


def _tune(development: Sequence[Case], qualification: Sequence[Case]) -> dict[str, Any]:
    invoices = []

    def measure(output: Execution, case: Case) -> dict[str, float]:
        row = _observation(output, case)
        invoices.append(row)
        return {key: row[key] for key in ("work", "errors", "pages")}

    started, cpu = perf_counter(), process_time()
    proposal = tune(
        serve,
        development,
        qualification=qualification,
        space={"index": list(_INDEXES)},
        objective=_OBJECTIVE,
        measure=measure,
        trials=4,
        search="grid",
        name="sqlite-ticket-queue",
    )
    result = proposal.result
    selected = proposal.config["index"] if proposal.config is not None else None
    # Reconcile individual application runs with the native invoice. Include
    # every losing proposal and both arms of the protected comparison.
    expected = Counter((case.group, index) for case in development for index in _INDEXES)
    if "qualification" in result.improvements:
        if result.best_candidate is None:
            raise RuntimeError("qualification has no corresponding candidate")
        expected.update(
            (case.group, index)
            for case in qualification
            for index in ("none", result.best_candidate["index"])
        )
    if Counter(
        (row["group"], row["index"]) for row in invoices
    ) != expected or result.resource_usage["compute_units"] != len(invoices):
        raise RuntimeError("incomplete tuning comparison or unaccounted application work")
    return {
        "selected": selected,
        "candidate": result.best_candidate["index"] if result.best_candidate else None,
        "fallback": proposal.fallback["index"],
        "search_order": [trial["config"]["index"] for trial in result.experiments],
        "disposition": result.disposition,
        "improvements": result.improvements.to_dict(),
        "usage": result.resource_usage.to_dict(),
        "work": sum(row["work"] for row in invoices),
        "executions": invoices,
        "seconds": perf_counter() - started,
        "cpu_seconds": process_time() - cpu,
    }


def _effects(deltas: Mapping[str, int]) -> dict[str, Any]:
    worst = min(deltas, key=lambda group: deltas[group])
    return {
        "wins": sum(x > 0 for x in deltas.values()),
        "ties": sum(x == 0 for x in deltas.values()),
        "losses": sum(x < 0 for x in deltas.values()),
        "worst_group": worst,
        "worst_savings": deltas[worst],
        "gross_savings": sum(deltas.values()),
    }


def compare(
    rows: Sequence[dict[str, Any]], groups: Sequence[str], *, selected: str | None, setup: int
) -> dict[str, Any]:
    """Price each alternative separately. One harmed group can veto a positive mean."""
    if type(setup) is not int or setup < 0 or (selected is not None and selected not in _INDEXES):
        raise ValueError("invalid tuning cost or layout")
    expected = Counter((group, index) for group in groups for index in _INDEXES)
    if (
        len(set(groups)) != len(groups)
        or {r["skewed"] for r in rows} != {True, False}
        or Counter((r["group"], r["index"]) for r in rows) != expected
    ):
        raise ValueError("supply one observation for every layout on every distinct database")
    table = {(row["group"], row["index"]): row for row in rows}
    for group in groups:
        matched = [table[group, name] for name in _INDEXES]
        if len({(r["answer_root"], r["skewed"]) for r in matched}) != 1 or any(
            r["errors"]
            or type(r["pages"]) is not int
            or r["pages"] <= 0
            or set(r["phases"]) != {"setup", "load", "build", "writes", "reads", "audit"}
            or any(type(v) is not int or v < 0 for v in r["phases"].values())
            or r["work"] != sum(r["phases"].values())
            for r in matched
        ):
            raise ValueError(f"invalid matched evidence for {group}")
    totals = {name: sum(table[g, name]["work"] for g in groups) for name in _INDEXES}
    infeasible = sorted({r["index"] for r in rows if _OBJECTIVE.violations(r)})
    feasible = [name for name in _INDEXES if name not in infeasible]
    chosen = selected if selected is not None else "none"
    comparisons = {}
    for control in ("none", "queue"):
        deltas = {g: table[g, control]["work"] - table[g, chosen]["work"] for g in groups}
        summary = _effects(deltas)
        net = summary["gross_savings"] - setup
        passed = selected is not None and not infeasible and not summary["losses"] and net > 0
        comparisons[control] = {
            **summary,
            "by_group": deltas,
            "skewed": _effects({g: d for g, d in deltas.items() if table[g, chosen]["skewed"]}),
            "net_savings": net,
            "decision": "benefit" if passed else "hold",
        }
    return {
        "chosen": chosen,
        "tuning_work": setup,
        "work_by_layout": totals,
        "full_panel_work": sum(totals.values()),
        "infeasible": infeasible,
        "best_fixed_in_hindsight": min(feasible, key=lambda key: totals[key]) if feasible else None,
        "comparisons": comparisons,
    }


def evaluate(cases: Sequence[Case], *, selected: str | None, setup: int) -> dict[str, Any]:
    """Run the preselected policy and all controls with no feedback into tuning."""
    started, cpu = perf_counter(), process_time()
    order = list(_INDEXES)
    rows, groups = [], []
    for i, case in enumerate(cases):
        if not case.group:
            raise ValueError("each evaluation needs an independent database group")
        groups.append(case.group)
        offset = i % len(order)
        for index in order[offset:] + order[:offset]:
            rows.append(_observation(serve(case.value, index=index), case))
    return {
        **compare(rows, groups, selected=selected, setup=setup),
        "executions": rows,
        "seconds": perf_counter() - started,
        "cpu_seconds": process_time() - cpu,
    }


def run() -> dict[str, Any]:
    """Registered SQ1 experiment. See docs/sqlite-application.md for the frozen design."""
    dev, qualification = cases("development", 4), cases("qualification", 4)
    final = {
        "ordinary": cases("ordinary", 12),
        "write_heavy": cases("write_heavy", 12, write_heavy=True),
    }
    roster = [*dev, *qualification, *final["ordinary"], *final["write_heavy"]]
    if (
        len({case.group for case in roster}) != 32
        or len({case.value["seed"] for case in roster}) != 32
    ):
        raise RuntimeError("overlapping database groups")
    tuning = _tune(dev, qualification)
    panels = {
        name: evaluate(panel, selected=tuning["selected"], setup=tuning["work"])
        for name, panel in final.items()
    }
    return {
        "protocol": "SQ1",
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "tuning": tuning,
        "panels": panels,
        "all_study_work": tuning["work"] + sum(p["full_panel_work"] for p in panels.values()),
    }


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, separators=(",", ":")))
