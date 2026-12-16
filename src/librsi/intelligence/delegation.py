"""Run one authorized research question on the native experiment queue."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import KW_ONLY, dataclass
from threading import Lock
from typing import Any

from ..discovery.records import number
from ..distributed import (
    Evaluator,
    Experiment,
    ExperimentQueue,
    LostLease,
    RemoteCoordinator,
    Worker,
    _usage,
    handle_worker,
    run_one,
)
from ..identity import FrozenMap, digest
from ..resources import Budget
from ._assessment import Consultation
from .contracts import Question, Reply, _name, _payload, _pin

type _Row = dict[str, Any]
type Launcher = Callable[[Worker, Callable[[_Row], _Row]], None]


def _worker(job: Experiment) -> Worker:
    return Worker(
        digest(["librsi.commission.worker/v1", job.root]),
        job.environment,
        (job.capability,),
        investigations=(job.investigation,),
    )


def _invoice(job: Experiment, outcome: _Row, maximum: Mapping[str, int | float]) -> _Row | None:
    usage = outcome["usage"]
    if usage is None:
        return None
    exact = outcome.get("exact_usage")
    charges, excess = _usage.amounts(usage, job.budget, exact)
    # v1 cannot express a worker's exact decimal extension or an unquoted
    # resource. Never round down or silently treat a partial invoice as final.
    if exact or any(charges[k] for k in charges.keys() - maximum.keys() - {"memory_mb"}):
        return None
    if outcome["retryable"] and not excess:
        return None
    return {name: usage[name] for name in maximum}


def _reply(root: str, expiry: int, outcome: _Row, actual: _Row) -> Reply:
    if outcome["status"] == "succeeded":
        content = outcome["output"]
        try:
            result = Reply(
                request_root=root,
                status="answered" if content else "abstained",
                actual=actual,
                content=content,
                expires_at=expiry,
            )
            result.encode()
            return result
        except (ValueError, TypeError, UnicodeError):
            # Even an unencodable proposal has a charge.
            pass
    return Reply(
        request_root=root, status="unavailable", actual=actual, content={}, expires_at=expiry
    )


@dataclass(frozen=True, slots=True)
class Commission:
    """Host transport for a research route. One job, one attempt, no adoption.

    Supply a trusted evaluator for a local worker or a synchronous launcher
    for an authenticated worker endpoint. Only the coordinator owns the queue.
    """

    queue: ExperimentQueue
    _: KW_ONLY
    contract: str
    environment: str
    evaluate: Evaluator | None = None
    launch: Launcher | None = None
    clock: Callable[[], float] = time.time

    def __post_init__(self) -> None:
        _name(self.contract)
        _name(self.environment)
        if (
            not isinstance(self.queue, ExperimentQueue)
            or not callable(self.clock)
            or (self.evaluate is None) == (self.launch is None)
            or not callable(self.launch if self.evaluate is None else self.evaluate)
        ):
            raise TypeError("supply a queue, a clock and exactly one evaluator or launcher")

    def _job(
        self, operation: str, root: str, fields: Mapping[str, Any], maximum: Mapping[str, Any]
    ) -> Experiment:
        return Experiment(
            "commission/" + _pin(operation),
            "research",
            "research/" + self.contract,
            self.environment,
            {"request_root": root, "fields": _payload(fields)},
            budget=Budget(
                evaluations=maximum["evaluations"],
                max_cost_usd=maximum["cost_usd"],
                model_calls=maximum.get("model_calls", 0),
                tokens=maximum.get("tokens", 0),
                compute_units=maximum.get("compute_units", 0),
            ),
            max_attempts=1,
        )

    def withdraw(self, operation: str) -> None:
        """Fence a submitted job. This does not prove worker termination."""
        self.queue.cancel("commission/" + _pin(operation))

    def _attempt(self, job: Experiment) -> _Row:
        state = self.queue.inspect(job.root)
        if len(state["attempts"]) != 1:
            raise LostLease("no unique worker attempt")
        attempt: _Row = state["attempts"][0]
        if (
            attempt["worker"] != _worker(job).to_dict()
            or attempt["attempt"] != 1
            or not attempt["outcome"]
            or attempt["outcome"]["status"] != state["status"]
        ):
            raise LostLease("missing or inconsistent worker settlement")
        return attempt

    def inspect(
        self,
        receipt: Consultation,
        *,
        fields: Mapping[str, Any],
        expires_at: int | None = None,
    ) -> FrozenMap:
        """Check a private worker receipt after restart without returning its answer."""
        if not receipt.dispatched or receipt.stage != "research" or not receipt.request_root:
            raise ValueError("expected a commissioned question")
        job = self._job(receipt.operation, receipt.request_root, fields, receipt.maximum)
        attempt = self._attempt(job)
        outcome = attempt["outcome"]
        actual = _invoice(job, outcome, receipt.maximum)
        if receipt.actual is not None:
            if actual is None or digest(actual) != digest(receipt.actual):
                raise ValueError("consultation charge differs from worker settlement")
            if expires_at is not None:
                reply = _reply(receipt.request_root, expires_at, outcome, actual)
                if reply.root != receipt.answer_root:
                    raise ValueError("consultation answer differs from worker settlement")
        return FrozenMap(
            dict(
                experiment_root=job.root,
                worker_root=digest(attempt["worker"]),
                attempt_root=attempt["receipt"],
                status=outcome["status"],
                usage=outcome["usage"],
                exact_usage=outcome.get("exact_usage"),
                actual=actual,
                answer_checked=receipt.actual is not None and expires_at is not None,
            )
        )

    def __call__(self, request: bytes, /) -> bytes:
        question = Question.from_json(request)
        now = number(self.clock(), positive=True)
        if (
            question.stage != "research"
            or question.contract != self.contract
            or not question.maximum.get("evaluations")
            or now >= question.expires_at
        ):
            return Reply(
                request_root=question.root,
                status="denied",
                content={},
                actual={k: 0 for k in question.maximum},
                expires_at=question.expires_at,
            ).encode()
        job = self._job(question.operation, question.root, question.fields, question.maximum)
        self.queue.start(job.investigation, job.budget)
        self.queue.submit(job)
        self._execute(job, now, question.expires_at)
        outcome = self._attempt(job)["outcome"]
        actual = _invoice(job, outcome, question.maximum)
        if actual is None:
            raise LostLease("worker invoice requires independent reconciliation")
        return _reply(question.root, question.expires_at, outcome, actual).encode()

    def _execute(self, job: Experiment, last: float, expiry: int) -> None:
        worker = _worker(job)
        gate = Lock()
        closed = claimed = started = expired = False

        def request(message: _Row) -> _Row:
            nonlocal claimed, started, expired, last
            with gate:
                op = message["op"]
                if closed or (op != "claim" and not claimed) or (op == "finish" and not started):
                    raise LostLease("commission closed or unconfirmed")
                # Closing an advisory window may prevent work but must never
                # hide a known invoice from a worker that already started.
                if op != "finish":
                    now = number(self.clock(), positive=True)
                    if expired or now < last or now >= expiry:
                        expired = True
                        raise LostLease("commission expired")
                    last = now
                result = handle_worker(self.queue, worker, message)
                if op == "claim" and result["lease"]:
                    claimed = True
                if op == "begin":
                    started = True
                return result

        try:
            if self.launch is not None:
                self.launch(worker, request)
            else:
                assert self.evaluate is not None
                run_one(
                    RemoteCoordinator(request),
                    worker,
                    {job.capability: self.evaluate},
                    heartbeat_seconds=self.queue.lease_seconds / 3,
                )
        except (TimeoutError, ConnectionError, LostLease):
            # A lost final acknowledgement can follow a committed invoice.
            # Only the native queue can establish what actually settled.
            pass
        finally:
            with gate:
                closed = True
            state = self.queue.inspect(job.root)["status"]
            if state == "ready" or (claimed and state == "running"):
                self.queue.cancel(job.investigation)
        if not claimed:
            raise LostLease("no new lease for this operation")
