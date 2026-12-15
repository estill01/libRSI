"""Durable experiment scheduling and application fencing on a coordinator host."""

from __future__ import annotations

import json
import math
import sqlite3
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, replace
from fractions import Fraction
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..application import ApplicationRequest, ApplicationResult
from ..identity import canonical_json, digest
from ..records import TargetSnapshot
from ..resources import Budget, BudgetExceeded, Ledger
from .contracts import Experiment, Lease, LostLease, Worker, _name
from .schema import initialize

_LIVE = """SELECT a.*, j.document, j.run FROM dist_attempts a
           JOIN dist_jobs j ON j.root=a.job WHERE a.finished IS NULL"""


def _load(row: sqlite3.Row) -> Experiment:
    job = Experiment.from_dict(json.loads(row["document"]))
    if job.root != row["job"] or job.investigation != row["run"]:
        raise ValueError("stored experiment identity mismatch")
    return job


def _ledger(row: sqlite3.Row) -> Ledger:
    # Group deadlines use the coordinator clock, including time spent offline.
    return Ledger.resume(json.loads(row["ledger"]), clock=lambda: 0.0)


def _bill(ledger: Ledger, amounts: Mapping[str, Any]) -> None:
    ledger.charge(**amounts)


def _amounts(usage: Mapping[str, float], budget: Budget) -> tuple[dict[str, Any], bool]:
    """Validate all meters, including those reported as zero. No partial invoices."""
    if set(usage) != set(Ledger(budget).usage):
        raise ValueError("a complete usage report is required")
    amounts = dict(usage)
    seconds = amounts.pop("seconds")
    if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError("invalid execution time")
    exceeded = budget.seconds is not None and seconds > budget.seconds
    try:
        _bill(Ledger(replace(budget, seconds=None)), amounts)
    except BudgetExceeded:
        # All values have passed type and range checks. A failed attempt
        # may report a genuine overrun which cannot be erased on retry.
        exceeded = True
    if amounts["evaluations"] < 1:
        raise ValueError("workers must charge the evaluation")
    return amounts, exceeded


class ExperimentQueue:
    """Single-coordinator SQLite queue. Each public operation is one transaction.

    Workers never hold a transaction while performing experiments. The owner
    supplies revisioned workers and grants them only the worker protocol.
    """

    def __init__(
        self, path: Path | str, *, lease_seconds: float = 60, clock: Callable[[], float] = time.time
    ) -> None:
        if not math.isfinite(lease_seconds) or lease_seconds <= 0:
            raise ValueError("lease duration must be positive and finite")
        if not str(path) or str(path) == ":memory:":
            raise ValueError("the queue requires a durable database path")
        self.path = Path(path).absolute()
        self._clock = clock
        self.lease_seconds = lease_seconds
        with self._transaction() as db:
            initialize(db)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def start(self, investigation: str, budget: Budget) -> None:
        """Idempotently open a shared budget before submitting jobs."""
        _name(investigation)
        document = canonical_json(asdict(budget))
        with self._transaction() as db:
            now = self._clock()
            saved = db.execute(
                "SELECT budget FROM dist_runs WHERE id=?", (investigation,)
            ).fetchone()
            if saved:
                if saved["budget"] != document:
                    raise ValueError("cannot change an investigation budget")
                return
            account = Ledger(replace(budget, seconds=None), clock=lambda: 0.0)
            deadline = None if budget.seconds is None else now + budget.seconds
            db.execute(
                "INSERT INTO dist_runs VALUES (?,?,?,?,?,NULL)",
                (investigation, document, canonical_json(account.checkpoint()), now, deadline),
            )

    @staticmethod
    def _run(db: sqlite3.Connection, investigation: str) -> sqlite3.Row:
        row = db.execute("SELECT * FROM dist_runs WHERE id=?", (investigation,)).fetchone()
        if row is None:
            raise KeyError(investigation)
        return row

    def submit(self, experiment: Experiment) -> str:
        """Reject a changed experiment at an existing logical identity."""
        job = experiment
        with self._transaction() as db:
            row = self._run(db, job.investigation)
            saved = db.execute(
                "SELECT root FROM dist_jobs WHERE run=? AND task=?",
                (job.investigation, job.task_id),
            ).fetchone()
            if saved:
                if saved["root"] != job.root:
                    raise ValueError("task already identifies another experiment")
                return job.root
            if row["stopped"] or (row["deadline"] is not None and row["deadline"] <= self._clock()):
                raise BudgetExceeded("investigation stopped")
            if (
                job.budget.seconds == 0
                or not _ledger(row).budget.limits().keys() <= job.budget.limits().keys()
            ):
                raise ValueError("each constrained resource needs an explicit per-attempt cap")
            db.execute(
                """INSERT INTO dist_jobs
                       (root, run, task, environment, capability, document, priority, status)
                       VALUES (?,?,?,?,?,?,?,'ready')""",
                (
                    job.root,
                    job.investigation,
                    job.task_id,
                    job.environment,
                    job.capability,
                    canonical_json(job.to_dict()),
                    job.priority,
                ),
            )
        return job.root

    def _register(self, db: sqlite3.Connection, worker: Worker, now: float) -> None:
        changed = db.execute(
            """INSERT INTO dist_workers VALUES (?,?,?)
                ON CONFLICT(id) DO UPDATE SET seen=excluded.seen
                WHERE document=excluded.document""",
            (worker.worker_id, canonical_json(worker.to_dict()), now),
        )
        if changed.rowcount != 1:
            raise ValueError("worker capacities or environment changed under the same id")

    def workers(self, *, max_age: float | None = None) -> tuple[Worker, ...]:
        """Discover workers seen at claim or renewal, including currently idle workers."""
        with self._transaction() as db:
            cutoff = -math.inf if max_age is None else self._clock() - max_age
            return tuple(
                Worker(**json.loads(row[0]))
                for row in db.execute(
                    "SELECT document FROM dist_workers WHERE seen>=? ORDER BY id", (cutoff,)
                )
            )

    @staticmethod
    def _available(db: sqlite3.Connection, worker: Worker) -> dict[str, Fraction] | None:
        active = db.execute(_LIVE + " AND a.worker=?", (worker.worker_id,)).fetchall()
        if len(active) >= worker.slots:
            return None
        capacity = {key: Fraction(str(value)) for key, value in worker.capacity.items()}
        for row in active:
            for key, amount in _load(row).requirements.items():
                capacity[key] = capacity.get(key, Fraction(0)) - Fraction(str(amount))
        return capacity

    @staticmethod
    def _affordable(db: sqlite3.Connection, job: Experiment, run: sqlite3.Row) -> bool:
        # Permanent charges and the maximum of every concurrent reservation
        # must fit. Never mark a temporarily blocked job as permanently lost.
        ledger = _ledger(run)
        try:
            _bill(ledger, job.budget.limits())
        except BudgetExceeded:
            db.execute("UPDATE dist_jobs SET status='budget-exhausted' WHERE root=?", (job.root,))
            return False
        memory = Fraction(str(job.budget.memory_mb or 0))
        limit = ledger.budget.memory_mb
        for row in db.execute(_LIVE + " AND j.run=?", (job.investigation,)):
            other = _load(row).budget
            # The ledger tracks observed peak memory, whereas these reservations
            # may overlap. Sum their declared bounds using the same decimal units.
            memory += Fraction(str(other.memory_mb or 0))
            if limit is not None and memory > Fraction(str(limit)):
                return False
            try:
                _bill(ledger, other.limits())
            except BudgetExceeded:
                return False
        return True

    def _expires(self, run: sqlite3.Row, job: Experiment, started: float, now: float) -> float:
        until = now + self.lease_seconds
        if job.budget.seconds is not None:
            until = min(until, started + job.budget.seconds)
        if run["deadline"] is not None:
            until = min(until, run["deadline"])
        return until

    def claim(self, worker: Worker) -> Lease | None:
        with self._transaction() as db:
            now = self._clock()
            self._recover(db, now)
            self._register(db, worker, now)
            available = self._available(db, worker)
            if available is None:
                return None
            rows = db.execute(
                """SELECT root AS job, run, document, attempt FROM dist_jobs
                WHERE status='ready' AND environment=? ORDER BY priority DESC,rowid""",
                (worker.environment,),
            )
            for row in rows:
                job = _load(row)
                if not worker._accepts(job, available):
                    continue
                run = self._run(db, job.investigation)
                if not self._affordable(db, job, run):
                    continue
                lease = Lease(
                    job, worker, row["attempt"] + 1, uuid4().hex, self._expires(run, job, now, now)
                )
                db.execute(
                    "UPDATE dist_jobs SET status='claimed', attempt=? WHERE root=?",
                    (lease.attempt, job.root),
                )
                db.execute(
                    "INSERT INTO dist_attempts VALUES (?,?,?,?,?,?,NULL,NULL,NULL)",
                    (lease.token, job.root, worker.worker_id, lease.attempt, now, lease.expires_at),
                )
                return lease
            return None

    @staticmethod
    def _lookup(db: sqlite3.Connection, lease: Lease) -> sqlite3.Row:
        row = db.execute(
            """SELECT a.*, j.document, j.run, w.document AS identity
               FROM dist_attempts a JOIN dist_jobs j ON a.job=j.root
               JOIN dist_workers w ON w.id=a.worker WHERE token=?""",
            (lease.token,),
        ).fetchone()
        if (
            row is None
            or lease.worker != Worker(**json.loads(row["identity"]))
            or lease.attempt != row["attempt"]
            or lease.experiment.root != row["job"]
        ):
            raise LostLease("lease does not match the exact worker and experiment")
        return row

    def begin_attempt(self, lease: Lease) -> None:
        """Permit one evaluator entry for this exact live assignment, even across restarts."""
        self._confirm(lease, start=True)

    def renew(self, lease: Lease) -> float:
        return self._confirm(lease, start=False)

    def _confirm(self, lease: Lease, *, start: bool) -> float:
        with self._transaction() as db:
            now = self._clock()
            row = self._lookup(db, lease)
            if row["finished"] is not None or now >= row["expires"]:
                raise LostLease("experiment was revoked or expired")
            if start:
                entered = db.execute(
                    """UPDATE dist_jobs SET status='running'
                       WHERE root=? AND attempt=? AND status='claimed'""",
                    (row["job"], row["attempt"]),
                )
                if entered.rowcount != 1:
                    raise LostLease("experiment attempt already started")
            self._register(db, lease.worker, now)
            expires = self._expires(self._run(db, row["run"]), _load(row), row["started"], now)
            db.execute("UPDATE dist_attempts SET expires=? WHERE token=?", (expires, lease.token))
            return expires

    def _settle(
        self, db: sqlite3.Connection, row: sqlite3.Row, now: float, outcome: dict[str, Any]
    ) -> None:
        job = _load(row)
        status = outcome["status"]
        overrun = False
        amounts: dict[str, Any]
        if outcome["usage"] is None:
            # A vanished worker may already have spent its entire allowance.
            amounts = job.budget.limits()
            outcome["charged_upper_bound"] = amounts
        else:
            amounts, overrun = _amounts(outcome["usage"], job.budget)
            if overrun and status != "failed":
                raise BudgetExceeded("cannot accept output beyond the attempt budget")
        ledger = _ledger(self._run(db, job.investigation))
        # The attempt receipt and group ledger share this transaction. Never
        # turn an over-limit failure into a free attempt, even when settling
        # concurrent reservations after an earlier overrun stopped the run.
        try:
            ledger.account_usage(**amounts)
        except BudgetExceeded:
            if not overrun and status != "budget-exhausted":
                raise
        db.execute(
            "UPDATE dist_runs SET ledger=? WHERE id=?",
            (canonical_json(ledger.checkpoint()), job.investigation),
        )
        db.execute(
            """UPDATE dist_attempts SET finished=?, outcome=?, receipt=? WHERE token=?""",
            (
                now,
                canonical_json(outcome),
                digest([row["job"], row["worker"], row["attempt"], outcome]),
                row["token"],
            ),
        )
        if (
            status == "failed"
            and not overrun
            and outcome["retryable"]
            and row["attempt"] < job.max_attempts
        ):
            status = "ready"
        db.execute("UPDATE dist_jobs SET status=? WHERE root=?", (status, job.root))
        if overrun:
            self._stop(db, job.investigation, now, "budget-exhausted")

    def finish(
        self,
        lease: Lease,
        *,
        usage: Mapping[str, float],
        output: Mapping[str, Any] | None = None,
        error: str | None = None,
        retryable: bool = False,
    ) -> None:
        if (output is None) == (error is None) or type(retryable) is not bool:
            raise ValueError("supply one output or one failure")
        if output is not None and (retryable or not isinstance(output, Mapping)):
            raise ValueError("successful output must be a final JSON object")
        if error is not None:
            _name(error)
        outcome = dict(
            status="failed" if error is not None else "succeeded",
            usage=usage,
            output=output,
            error=error,
            retryable=retryable,
        )
        with self._transaction() as db:
            now = self._clock()
            row = self._lookup(db, lease)
            if row["finished"] is not None:
                if row["outcome"] == canonical_json(outcome):
                    return
                raise LostLease("experiment already closed with another result")
            if now >= row["expires"]:
                raise LostLease("experiment lease expired")
            self._settle(db, row, now, outcome)

    def _stop(self, db: sqlite3.Connection, investigation: str, now: float, reason: str) -> None:
        db.execute(
            "UPDATE dist_runs SET stopped=? WHERE id=? AND stopped IS NULL", (reason, investigation)
        )
        db.execute(
            "UPDATE dist_jobs SET status=? WHERE run=? AND status='ready'", (reason, investigation)
        )
        for row in db.execute(_LIVE + " AND j.run=?", (investigation,)).fetchall():
            self._settle(
                db, row, now, dict(status=reason, usage=None, error=reason, retryable=False)
            )

    def cancel(self, investigation: str) -> None:
        with self._transaction() as db:
            self._run(db, investigation)
            self._stop(db, investigation, self._clock(), "cancelled")

    def _recover(self, db: sqlite3.Connection, now: float) -> None:
        for row in db.execute(
            "SELECT id FROM dist_runs WHERE stopped IS NULL AND deadline<=?", (now,)
        ).fetchall():
            self._stop(db, row["id"], now, "budget-exhausted")
        for row in db.execute(_LIVE + " AND a.expires<=?", (now,)).fetchall():
            self._settle(
                db,
                row,
                now,
                dict(status="failed", usage=None, error="lease expired", retryable=True),
            )

    def usage(self, investigation: str) -> dict[str, Any]:
        """Settled charges and all pending maximums, including unknown lost work."""
        with self._transaction() as db:
            self._recover(db, self._clock())
            run = self._run(db, investigation)
            charges = _ledger(run).usage
            charges["seconds"] = self._clock() - run["started"]
            reservations = [
                _load(row).budget.limits()
                for row in db.execute(_LIVE + " AND j.run=?", (investigation,))
            ]
            return {"charged": charges, "reserved": reservations, "stopped": run["stopped"]}

    def inspect(self, root: str) -> dict[str, Any]:
        with self._transaction() as db:
            self._recover(db, self._clock())
            saved = db.execute(
                "SELECT root AS job, document, run, status FROM dist_jobs WHERE root=?", (root,)
            ).fetchone()
            if saved is None:
                raise KeyError(root)
            job = _load(saved)
            attempts = []
            for row in db.execute(
                """SELECT a.*, w.document FROM dist_attempts a
                    JOIN dist_workers w ON a.worker=w.id WHERE job=? ORDER BY attempt""",
                (root,),
            ):
                outcome = None if row["outcome"] is None else json.loads(row["outcome"])
                if outcome is not None and row["receipt"] != digest(
                    [root, row["worker"], row["attempt"], outcome]
                ):
                    raise ValueError("experiment receipt differs from the stored outcome")
                attempts.append(
                    dict(
                        worker=json.loads(row["document"]),
                        attempt=row["attempt"],
                        started=row["started"],
                        expires=row["expires"],
                        finished=row["finished"],
                        receipt=row["receipt"],
                        outcome=outcome,
                    )
                )
            # Both a reserved slot and an executing evaluator are active work.
            status = "running" if saved["status"] == "claimed" else saved["status"]
            return dict(experiment=job.to_dict(), status=status, attempts=attempts)

    def register_target(self, snapshot: TargetSnapshot) -> None:
        """Fence the prior snapshot before delegating a native application to a single owner."""
        with self._transaction() as db:
            db.execute(
                "INSERT OR IGNORE INTO dist_targets VALUES (?,?,NULL)",
                (snapshot.target.root, snapshot.root),
            )
            if (
                db.execute(
                    "SELECT snapshot FROM dist_targets WHERE target=?", (snapshot.target.root,)
                ).fetchone()[0]
                != snapshot.root
            ):
                raise ValueError("target already has a different authoritative snapshot")

    def begin_application(self, request: ApplicationRequest) -> bool:
        """Grant one effect owner. False means resume by request ID, never execute twice."""
        if type(request) is not ApplicationRequest or not request.apply:
            raise ValueError("only an authorized native application can request ownership")
        prior = request.current_snapshot
        with self._transaction() as db:
            if db.execute(
                "SELECT 1 FROM dist_applications WHERE request=?", (request.root,)
            ).fetchone():
                return False
            row = db.execute(
                "SELECT * FROM dist_targets WHERE target=?", (prior.target.root,)
            ).fetchone()
            if (
                row is None
                or row["snapshot"] != prior.root
                or row["pending"] not in (None, request.root)
            ):
                raise ValueError("missing, stale or already claimed target")
            if row["pending"]:
                return False
            db.execute(
                "UPDATE dist_targets SET pending=? WHERE target=?",
                (request.root, prior.target.root),
            )
            return True

    def finish_application(
        self, result: ApplicationResult, *, observed_snapshot: TargetSnapshot | None = None
    ) -> None:
        """Close one native result. An apply failure also needs a fresh host observation."""
        if type(result) is not ApplicationResult or result.authoritative_snapshot is None:
            raise ValueError("need a settled authoritative snapshot")
        if observed_snapshot is not None and observed_snapshot != result.authoritative_snapshot:
            raise ValueError("unexpected live target snapshot")
        if result.disposition == "application-failed":
            if type(observed_snapshot) is not TargetSnapshot:
                raise ValueError("confirm the unchanged live snapshot after an application failure")
        elif (
            result.disposition not in {"verified", "rolled-back"}
            or result.verification is None
            or result.verification.binding_version != 2
        ):
            raise ValueError("need a verified or restored authoritative snapshot")
        with self._transaction() as db:
            prior = result.request.current_snapshot
            saved = db.execute(
                "SELECT result FROM dist_applications WHERE request=?", (result.request.root,)
            ).fetchone()
            if saved and saved[0] == result.root:
                return
            changed = db.execute(
                """UPDATE dist_targets SET snapshot=?, pending=NULL
                WHERE target=? AND snapshot=? AND pending=?""",
                (
                    result.authoritative_snapshot.root,
                    prior.target.root,
                    prior.root,
                    result.request.root,
                ),
            )
            if changed.rowcount != 1:
                raise ValueError("no matching application owner")
            db.execute(
                "INSERT INTO dist_applications VALUES (?,?)", (result.request.root, result.root)
            )
