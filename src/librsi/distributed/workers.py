"""Trusted evaluation bindings for in-process workers and authenticated transports."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from inspect import signature
from threading import Event, Thread
from typing import Any
from uuid import uuid4

from ..application import APPLICATION_ACTION_KINDS
from ..capabilities import Experimenter
from ..identity import FrozenMap, thaw
from ..records import record_from_dict
from ..resources import Ledger
from ..runtime import Action, ActionResult
from . import _usage
from .contracts import Coordinator, Evaluator, Experiment, Lease, LostLease, Worker, _name


def _check_assignment(worker: Worker, lease: Lease) -> None:
    if lease.worker != worker or not worker._accepts(lease.experiment):
        raise LostLease("assignment exceeds the worker's identity, scope or capacity")


def _begin_attempt(coordinator: Coordinator, lease: Lease) -> None:
    # Custom coordinators with only the original protocol must ensure unique
    # delivery themselves. Always confirm the lease before entering user code.
    begin = getattr(coordinator, "begin_attempt", None)
    if begin is None:
        coordinator.renew(lease)
    else:
        begin(lease)


def _finish(
    coordinator: Coordinator,
    lease: Lease,
    *,
    usage: Mapping[str, float],
    exact_usage: Mapping[str, str] | None,
    output: Mapping[str, Any] | None,
    error: str | None,
    retryable: bool,
) -> None:
    # Preserve the original coordinator protocol for ordinary invoices. An
    # unaware adapter with **kwargs must not silently discard a real overrun.
    extra: dict[str, Any] = {}
    if exact_usage is not None:
        if "exact_usage" not in signature(coordinator.finish).parameters:
            raise TypeError("coordinator.finish must support exact_usage for this receipt")
        extra["exact_usage"] = exact_usage
    coordinator.finish(lease, usage=usage, output=output, error=error, retryable=retryable, **extra)


def native_experimenter(provider: Experimenter, *, action_kind: str) -> Evaluator:
    """Adapt an existing pure Experimenter for one owner-approved action kind."""
    if action_kind in APPLICATION_ACTION_KINDS:
        raise ValueError("workers have no application authority")

    def evaluate(job: Experiment, account: Ledger) -> Mapping[str, Any]:
        action = record_from_dict(thaw(job.inputs["action"]))
        if type(action) is not Action or action.kind != action_kind:
            raise ValueError("experiment requires the declared runtime action")
        result = provider.experiment(action)
        if type(result) is not ActionResult or result.action != action:
            raise ValueError("provider did not answer the exact assigned action")
        # run_one has charged the first evaluation. A legacy 'calls' meter
        # measures backend invocations, not the number of nested model calls.
        usage = dict(result.resource_usage)
        usage["evaluations"] = max(0, usage.get("evaluations", 0) - 1)
        account.account_result(replace(result, resource_usage=usage))
        return result.to_dict()

    return evaluate


def run_one(
    coordinator: Coordinator,
    worker: Worker,
    evaluators: Mapping[str, Evaluator],
    *,
    heartbeat_seconds: float = 10,
) -> bool:
    """Execute one attempt. Return False on idle. Heartbeat loss cancels nested work."""
    if not math.isfinite(heartbeat_seconds) or heartbeat_seconds <= 0:
        raise ValueError("heartbeat interval must be positive")
    if not set(worker.capabilities) <= evaluators.keys():
        raise ValueError("every advertised capability needs a local binding")
    lease = coordinator.claim(worker)
    if lease is None:
        return False
    _check_assignment(worker, lease)
    _begin_attempt(coordinator, lease)
    job = lease.experiment
    account = Ledger(job.budget)
    done = Event()
    revoked = Event()

    def heartbeat() -> None:
        while not done.wait(heartbeat_seconds):
            try:
                coordinator.renew(lease)
            except Exception:
                # Unknown connectivity cannot extend a lease. Stop local work
                # and let the owner decide whether to retry after expiry.
                revoked.set()
                account.cancel()
                return

    thread = Thread(target=heartbeat, daemon=True)
    thread.start()
    output: Mapping[str, Any] | None = None
    error = None
    retryable = False
    try:
        account.charge(evaluations=1)
        output = evaluators[job.capability](job, account)
        account.check()
        if not isinstance(output, Mapping):
            raise TypeError("evaluation must return a JSON object")
        output = FrozenMap(output).to_dict()
    except Exception as exc:
        output = None
        error = str(exc) or type(exc).__name__
        retryable = isinstance(exc, (TimeoutError, ConnectionError))
    finally:
        done.set()
        thread.join()
    if revoked.is_set():
        raise LostLease("worker could not confirm continued ownership")
    usage, exact = _usage.snapshot(account)
    _finish(
        coordinator,
        lease,
        usage=usage,
        exact_usage=exact or None,
        output=output,
        error=error,
        retryable=retryable,
    )
    return True


def run_workers(
    coordinator: Coordinator,
    workers: Sequence[Worker],
    evaluators: Mapping[str, Evaluator],
    *,
    heartbeat_seconds: float = 10,
) -> int:
    """Drain ready work in parallel. One execution slot per advertised worker slot."""

    def drain(worker: Worker) -> int:
        completed = 0
        while run_one(coordinator, worker, evaluators, heartbeat_seconds=heartbeat_seconds):
            completed += 1
        return completed

    slots = [worker for worker in workers for _ in range(worker.slots)]
    if not slots:
        raise ValueError("supply at least one worker")
    with ThreadPoolExecutor(len(slots)) as pool:
        completed = 0
        while True:
            # An idle worker may be the only one eligible for a job blocked
            # by another worker's reservation. Recheck after settlements.
            attempts = sum(pool.map(drain, slots))
            completed += attempts
            if not attempts or len(workers) == 1:
                return completed


class RemoteCoordinator:
    """JSON RPC client over a host-authenticated, timeout-bounded transport.

    The transport must map lease conflicts to LostLease. No Python objects or
    arbitrary method names are sent. No operator control methods are exposed.
    """

    def __init__(self, request: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        self._request = request

    def claim(self, worker: Worker) -> Lease | None:
        data = self._request({"op": "claim", "worker": worker.to_dict()})["lease"]
        if data is None:
            return None
        lease = Lease.from_dict(data)
        _check_assignment(worker, lease)
        return lease

    def renew(self, lease: Lease) -> float:
        return self._request({"op": "renew", "lease": lease.to_dict()})["expires_at"]

    def begin_attempt(self, lease: Lease) -> None:
        """A delayed or cached acknowledgement cannot admit a second execution."""
        nonce = uuid4().hex
        reply = self._request({"op": "begin", "lease": lease.to_dict(), "nonce": nonce})
        if reply.get("started") != nonce:
            raise LostLease("unconfirmed experiment start")

    def finish(
        self,
        lease: Lease,
        *,
        usage: Mapping[str, float],
        exact_usage: Mapping[str, str] | None = None,
        output: Mapping[str, Any] | None = None,
        error: str | None = None,
        retryable: bool = False,
    ) -> None:
        # A legacy handler rejects an extra meter instead of silently ignoring
        # an unfamiliar top-level argument and settling the rounded amount.
        invoice: dict[str, Any] = dict(usage)
        if exact_usage is not None:
            invoice["exact"] = exact_usage
        message = FrozenMap(
            dict(
                op="finish",
                lease=lease.to_dict(),
                usage=invoice,
                output=output,
                error=error,
                retryable=retryable,
            )
        )
        # Only settlement is replay-safe. Keep the original elapsed time,
        # output and invoice even if a transport mutates its request body.
        try:
            self._request(message.to_dict())
        except (TimeoutError, ConnectionError):
            self._request(message.to_dict())


def handle_worker(
    coordinator: Coordinator, authorized: Worker, message: Mapping[str, Any]
) -> dict[str, Any]:
    """Server half. Resolve *authorized* from service authentication, outside the message."""
    op = message["op"]
    if op == "claim":
        if Worker(**message["worker"]) != authorized:
            raise PermissionError("worker differs from its authenticated identity")
        lease = coordinator.claim(authorized)
        if lease is not None:
            _check_assignment(authorized, lease)
        return {"lease": lease.to_dict() if lease else None}
    if op not in ("begin", "renew", "finish"):
        raise ValueError("unsupported worker operation")
    supplied = Lease.from_dict(message["lease"])
    if supplied.worker != authorized or not authorized._accepts(supplied.experiment):
        raise PermissionError("lease exceeds the authenticated worker's authority")
    if op == "begin":
        nonce = _name(message["nonce"])
        _begin_attempt(coordinator, supplied)
        return {"started": nonce}
    if op == "renew":
        return {"expires_at": coordinator.renew(supplied)}
    if not isinstance(message["usage"], Mapping):
        raise ValueError("expected worker usage object")
    usage = dict(message["usage"])
    if "exact" in usage and not isinstance(usage["exact"], Mapping):
        raise ValueError("expected exact worker charges")
    exact = usage.pop("exact", None)
    _finish(
        coordinator,
        supplied,
        usage=usage,
        exact_usage=exact,
        output=message["output"],
        error=message["error"],
        retryable=message["retryable"],
    )
    return {}
