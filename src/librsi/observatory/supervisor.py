"""Serialize local execution under one recoverable workspace lease."""

from __future__ import annotations

import re
import shutil
import sqlite3
import threading
import time
from collections.abc import Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path
from typing import Any, Self

from .contracts import Context, Document, Investigation, Outcome, amounts, digest, require
from .journal import TERMINAL, Conflict, Journal


class Cancelled(BaseException):
    """Cooperative stop. A broad except Exception in a runner cannot swallow it."""


class _UsageError(BaseException):
    """Stop when a trusted host reports an overrun or inconsistent invoice."""


def _status(title: str, detail: str = "") -> Document:
    return dict(kind="status", title=title, detail=detail)


def _scratch(journal: Journal, run_id: str) -> Path:
    require(re.fullmatch(journal.mode + "-[a-f0-9]{32}", run_id), "Malformed investigation ID")
    return journal.folder / ("work-" + run_id)


def _lock(folder: Path) -> sqlite3.Connection:
    path = folder / "supervisor.sqlite3"
    require(not path.is_symlink(), "Select a local directory")
    db = sqlite3.connect(path, timeout=0, check_same_thread=False)
    try:
        db.execute("BEGIN EXCLUSIVE")
    except sqlite3.Error as cause:
        db.close()
        raise Conflict(
            "This workspace already has a supervisor. Use --read-only or another workspace."
        ) from cause
    return db


class Observatory:
    """Programmatic supervisor. One worker, one owner and two separate histories.

    Keep the object open while work runs. Closing it cancels pending work
    and waits for the current safe boundary. It never retries a host callback.
    """

    def __init__(self, workspace: Path, *, readonly: bool = False) -> None:
        self.root = Path(workspace).expanduser().absolute()
        require(not self.root.is_symlink(), "Choose a local workspace")
        self.readonly = readonly
        self._gate = threading.Condition()
        self._closed = False
        self._active: dict[str, threading.Event] = {}
        self._jobs: dict[str, Future[None]] = {}
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="libRSI")
        self._lease: sqlite3.Connection | None = None
        if not readonly:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            self._lease = _lock(self.root)
        try:
            self._journals = {
                mode: Journal(self.root / mode, mode, readonly=readonly)
                for mode in ("demo", "live")
            }
            if not readonly:
                for journal in self._journals.values():
                    for run_id in journal.pending():
                        # Opening with an exclusive lease proves the previous supervisor
                        # no longer owns these rows. Never reissue uncertain work.
                        journal.read(run_id)
                        path = _scratch(journal, run_id)
                        if path.exists() and not path.is_symlink():
                            shutil.rmtree(path)
                        journal.append(
                            run_id,
                            _status(
                                "Previous supervisor stopped",
                                "Last observed charges are a lower bound. Reconcile the host record before starting again.",
                            ),
                            state="interrupted",
                        )
        except BaseException:
            if self._lease:
                self._lease.close()
            raise

    def _journal(self, run_id: str) -> Journal:
        if type(run_id) is not str or not re.fullmatch("(demo|live)-[a-f0-9]{32}", run_id):
            raise KeyError("Unknown investigation")
        return self._journals[run_id.split("-")[0]]

    def read(
        self, run_id: str, *, through: int | None = None, include_count: bool = False
    ) -> Document:
        return self._journal(run_id).read(run_id, through=through, include_count=include_count)

    def history(
        self, *, mode: str | None = None, before: int | None = None, limit: int = 100
    ) -> list[Document]:
        if mode is not None:
            require(mode in self._journals, "Choose demo or live history")
            return self._journals[mode].recent(before=before, limit=limit)
        require(before is None, "Choose a history for pagination")
        return sorted(
            [row for journal in self._journals.values() for row in journal.recent(limit=limit)],
            key=lambda r: r.get("started", ""),
            reverse=True,
        )[:limit]

    def _writable(self) -> None:
        if self.readonly or self._closed:
            raise PermissionError("Supervisor is closed or read-only")

    def submitted(
        self, *, mode: str, submission: str, binding: Mapping[str, Any] | None = None
    ) -> str | None:
        """Find a previous submission bound to exactly this host request."""
        require(mode in self._journals, "Choose demo or live history")
        return self._journals[mode].submitted(submission, binding)

    def submit(
        self,
        job: Investigation,
        *,
        submission: str,
        mode: str = "live",
        binding: Mapping[str, Any] | None = None,
    ) -> str:
        """Authorize one named operation. The submission ID survives restarts.

        Supply a stable binding to the complete host request, including
        measurement version and authority. Only its hash is persisted.
        """
        with self._gate:
            self._writable()
            require(mode in self._journals, "Invalid scope")
            journal = self._journals[mode]
            meta = job.describe()
            if not meta["available"]:
                raise PermissionError(meta["setup"])
            run_id, created = journal.submit(
                meta, submission, digest([meta, binding]), capacity=len(self._active) < 16
            )
            if created:
                signal = self._active[run_id] = threading.Event()
                try:
                    self._jobs[run_id] = self._pool.submit(
                        self._execute, journal, job, run_id, signal, meta["limits"]
                    )
                except BaseException:
                    self._active.pop(run_id, None)
                    journal.append(
                        run_id,
                        _status("Dispatch unavailable"),
                        state="interrupted",
                        expected="queued",
                    )
                    raise
            return run_id

    def control(self, run_id: str, action: str) -> Document:
        with self._gate:
            self._writable()
            journal = self._journal(run_id)
            old = journal.state(run_id)
            if action == "cancel":
                if old in TERMINAL or old == "cancelling":
                    return journal.read(run_id)
                state = "cancelled" if old == "queued" else "cancelling"
                note = "Cancelled before dispatch" if state == "cancelled" else "Stop requested"
            elif action == "pause" and old == "running":
                state, note = "pausing", "Waiting for the next safe pause"
            elif action == "resume" and old in ("pausing", "paused"):
                state, note = "running", "Resumed by the host"
            else:
                raise Conflict("That operation is unavailable in the current state")
            journal.append(run_id, _status(note), state=state, expected=old)
            if state == "cancelled" and run_id in self._jobs and self._jobs[run_id].cancel():
                self._active.pop(run_id, None)
                del self._jobs[run_id]
            if run_id in self._active:
                self._active[run_id].set()
            self._gate.notify_all()
            return journal.read(run_id)

    def _execute(
        self,
        journal: Journal,
        job: Investigation,
        run_id: str,
        signal: threading.Event,
        limits: Document,
    ) -> None:
        path = _scratch(journal, run_id)
        charged: Document = {}
        fault: Document = {}

        def reconcile(value: Document) -> None:
            # Native budgets make dispatch decisions. This second check keeps
            # conflicting host totals from becoming a credible recommendation.
            used = amounts(value.get("usage"))
            lower = [k for k, v in used.items() if v < charged.get(k, 0)]
            over = [k for k, v in used.items() if k in limits and v > limits[k]]
            for key, quantity in used.items():
                charged[key] = max(quantity, charged.get(key, 0))
            if lower or over:
                fault.update(decreased=lower, overrun=over, reported=used)
            if fault:
                raise _UsageError

        def checkpoint() -> None:
            if fault:
                raise _UsageError
            if not signal.is_set():
                return
            with self._gate:
                while True:
                    state = journal.state(run_id)
                    if self._closed or state in ("cancelling", "cancelled"):
                        raise Cancelled
                    if state == "running":
                        signal.clear()
                        return
                    if state == "pausing":
                        journal.append(
                            run_id, _status("Paused before another operation"), state="paused"
                        )
                    elif state != "paused":
                        raise Conflict("Unexpected state")
                    self._gate.notify_all()
                    self._gate.wait()

        def publish(event: Document) -> None:
            with self._gate:
                try:
                    reconcile(event)
                except _UsageError:
                    # Keep the public provider receipt even on an overrun.
                    # Its ledger debit may differ from the reported amount.
                    if (
                        event.get("kind") == "routing"
                        and event.get("source") == "Connections"
                        and event.get("evidence", {}).get("schema") == "librsi.model-use/v1"
                    ):
                        journal.append(
                            run_id,
                            dict(
                                event,
                                title="Model charge requires review",
                                detail="Verification of the provider invoice failed. No advice is authorized.",
                                disposition="hold",
                                usage=dict(charged),
                            ),
                        )
                    raise
                journal.append(run_id, event)
                self._gate.notify_all()

        end = "failed"
        final = _status(
            "Investigation failed",
            "The operation stopped. Inspect the last confirmed observation and check the configured host before retrying.",
        )
        created = False
        try:
            with self._gate:
                if journal.state(run_id) == "cancelled":
                    return
                journal.append(
                    run_id,
                    _status("Investigation started", job.method),
                    state="running",
                    expected="queued",
                )
                self._gate.notify_all()
            path.mkdir(mode=0o700)
            created = True
            context = Context(run_id, path, publish, checkpoint)
            checkpoint()
            result = job.run(context)
            require(isinstance(result, Outcome), "Expected a native decision projection")
            outcome = result.to_dict()
            with self._gate:
                reconcile(outcome)
                outcome["usage"] = dict(charged)
            end = "completed"
            final = dict(
                kind="result",
                title=result.title,
                detail=result.summary,
                usage=outcome["usage"],
                disposition=result.decision,
                source=result.source,
                outcome=outcome,
            )
        except Cancelled:
            end = "cancelled"
        except BaseException as exc:
            # No raw exception, path, token, prompt, or response goes into the journal.
            final["detail"] = (
                "No further work is scheduled. Charges after the last observation may be unknown."
            )
            final["reason"] = (
                "permission"
                if isinstance(exc, PermissionError)
                else "input"
                if isinstance(exc, ValueError)
                else "execution"
            )
        finally:
            cleanup = True
            if created:
                try:
                    shutil.rmtree(path)
                except OSError:
                    cleanup = False
            with self._gate:
                try:
                    old = journal.state(run_id)
                    if old not in TERMINAL:
                        if old == "cancelling" or end == "cancelled":
                            # A dispatched operation may return a final invoice while
                            # its host is cancelling. Keep the charge, never adopt.
                            charges = final.get("usage", {})
                            end = "cancelled"
                            final = _status(
                                "Investigation cancelled",
                                "No further operations will start. Calls already dispatched can still be charged.",
                            )
                            final["usage"] = charges
                        if fault:
                            if end != "cancelled":
                                end = "failed"
                                final = _status("Inconsistent resource usage")
                            final["detail"] = (
                                "Reported usage decreased or exceeded the authorized ceiling. Highest observed charges are retained. Check the native account."
                            )
                            final["evidence"] = fault
                        if charged:
                            final["usage"] = dict(charged)
                        if not cleanup:
                            final["cleanup"] = (
                                "Temporary files could not be removed. Check the workspace."
                            )
                        journal.append(run_id, final, state=end, expected=old)
                finally:
                    self._active.pop(run_id, None)
                    self._jobs.pop(run_id, None)
                    self._gate.notify_all()

    def wait(self, run_id: str, timeout: float | None = None) -> Document:
        with self._gate:
            deadline = None if timeout is None else time.monotonic() + timeout
            while run_id in self._active:
                remain = None if deadline is None else deadline - time.monotonic()
                if remain is not None and remain <= 0:
                    raise TimeoutError("Investigation is still active")
                self._gate.wait(remain)
            result = self.read(run_id)
            if not self.readonly and result["state"] not in TERMINAL:
                raise Conflict(
                    "Worker stopped without a final receipt. Check local storage before reopening."
                )
            return result

    def close(self) -> None:
        with self._gate:
            if self._closed:
                return
            for run_id, signal in list(self._active.items()):
                signal.set()
                with suppress(ValueError, sqlite3.Error):
                    self.control(run_id, "cancel")
            self._closed = True
            self._gate.notify_all()
        self._pool.shutdown(wait=True)
        if self._lease:
            self._lease.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
