"""Durable session checkpoints, receipts and spending authority.

Each method is one short SQLite transaction. No transaction spans an external
effect. Only the caller winning dispatch may invoke the provider.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

from ..identity import FrozenMap, digest
from ..resources import BudgetExceeded
from ._account import (
    Cost,
    Record,
    amounts,
    hold,
    increment_allowance,
    invoice,
    label,
    meters,
    number,
    refund,
    require,
    snapshot,
)
from ._schedule import Scheduler, check_worker, stop_worker
from ._session_db import (
    checked,
    claim,
    fingerprints,
    put_receipt,
    receipt_row,
    release_unused,
    remember,
    save,
)


def _state(state: Mapping[str, Any]) -> Record:
    if not isinstance(state, Mapping):
        raise TypeError("session state must be a JSON mapping")
    return FrozenMap(state).to_dict()


def _revision(account: Record, expected: int) -> None:
    if type(expected) is not int or account["revision"] != expected:
        raise ValueError("stale session revision")


def _status(db: sqlite3.Connection, account: Record, status: str) -> None:
    prior = account["status"]
    if status == prior:
        return
    if (
        status not in ("paused", "completed", "cancelled")
        or prior == "cancelled"
        or (prior == "paused" and status != "cancelled")
    ):
        raise ValueError("invalid status transition, explicit approval is required to resume")
    if status == "paused":
        account["resume_status"] = prior
    if status == "cancelled":
        release_unused(db, account, persist=True)
    if status in ("paused", "cancelled"):
        stop_worker(db, account)
    account["status"] = status


def _action(db: sqlite3.Connection, sid: str, action: str) -> Record:
    receipt = receipt_row(db, sid, action)
    if receipt is None:
        raise KeyError(action)
    return receipt


def _receipts(db: sqlite3.Connection, sid: str) -> Iterator[Record]:
    """Check both row integrity and completeness for actions with durable keys."""
    keys = dict(
        db.execute("SELECT id,identity FROM session_keys WHERE session=? AND kind='action'", (sid,))
    )
    for action, body, root in db.execute(
        "SELECT action,body,root FROM session_receipts WHERE session=? ORDER BY rowid", (sid,)
    ):
        receipt = checked((body, root), sid, action)
        assert receipt is not None
        # Historical receipts predate action keys and retain their original identity.
        if keys.pop(action, receipt["identity"]) != receipt["identity"]:
            raise ValueError("session reservation identity mismatch")
        yield receipt
    if keys:
        raise ValueError("missing session receipt, reconcile storage before retry")


def _bind_prior_holds(db: sqlite3.Connection, account: Record, increment: Cost) -> None:
    """Tie pre-existing obligations to their exact actions across an approval."""
    if not account["open"] or not increment:
        return
    pending = []
    for receipt in _receipts(db, account["session_id"]):
        if receipt["status"] in ("reserved", "dispatched"):
            prior = set(receipt.get("prior_holds", ()))
            prior.update(set(receipt["maximum"]).intersection(increment))
            receipt["prior_holds"] = sorted(prior)
            pending.append(receipt)
    if len(pending) != account["open"]:
        raise ValueError("missing session reservation, reconcile storage before approval")
    for receipt in pending:
        put_receipt(db, receipt)


class SessionStore(Scheduler):
    """One durable account per named session, shared across all stages and workers."""

    def create(
        self,
        session_id: str,
        *,
        target: str,
        binding: str,
        state: Mapping[str, Any],
        caps: Cost,
        mandatory: Cost | None = None,
        allowance: Cost | None = None,
        expires_at: float | None = None,
        cadence: float | None = None,
        start_at: float | None = None,
        period_seconds: float | None = None,
        period_caps: Cost | None = None,
    ) -> Record:
        """Admit a plan once. Repeating a declaration never resets its authority."""
        label(session_id)
        label(target)
        label(binding)
        initial = _state(state)
        limits, period = meters(caps), meters(period_caps)
        grant, protected = meters(allowance), meters(mandatory)
        if not limits or any(k not in limits or v > limits[k] for k, v in grant.items()):
            raise ValueError("specify an allowance within finite lifetime caps")
        if (period_seconds is None) != (not period):
            raise ValueError("period limits and a period duration must be supplied together")
        for span in (cadence, period_seconds):
            if span is not None:
                number(span, positive=True)
        for tick in (start_at, expires_at):
            if tick is not None:
                number(tick)
        identity = digest(
            [
                target,
                binding,
                initial,
                caps,
                mandatory,
                allowance,
                expires_at,
                cadence,
                start_at,
                period_seconds,
                period_caps,
            ]
        )
        with self._db(create=True) as db:
            try:
                account = self._read(db, session_id)
            except KeyError:
                now = number(self.clock())
                if expires_at is not None and now >= expires_at:
                    raise BudgetExceeded("session grant expired") from None
                account = dict(
                    session_id=session_id,
                    target=target,
                    binding=binding,
                    identity=identity,
                    state=initial,
                    status="running",
                    revision=0,
                    created_at=now,
                    now=now,
                    expires_at=expires_at,
                    expired=False,
                    caps=limits,
                    allowance={**limits, **grant},
                    mandatory=protected,
                    spent=dict.fromkeys(limits, Decimal(0)),
                    reserved=dict.fromkeys(limits, Decimal(0)),
                    open=0,
                    period=0,
                    period_seconds=period_seconds,
                    period_caps=period,
                    period_spent=dict.fromkeys(period, Decimal(0)),
                    cadence=cadence,
                    next_at=now if cadence is not None and start_at is None else start_at,
                    scheduled=cadence is not None or start_at is not None,
                    run=None,
                    triggers=[],
                    last_finished=None,
                )
                hold(account, {}, {}, False)
                save(db, account)
            if account["identity"] != identity:
                raise ValueError("session id already names a different plan or binding")
            return snapshot(account)

    def load(self, session_id: str, *, binding: str | None = None) -> Record:
        """Inspect a detached snapshot, including quotes while stopped, without writes."""
        with self._db(read=True) as db:
            account = self._read(db, session_id)
            if binding is not None and account["binding"] != binding:
                raise ValueError("session binding changed, supply a new plan")
            return snapshot(account)

    @contextmanager
    def authorize(
        self, session_id: str, *, revision: int, stage: str, lease: str | None = None
    ) -> Iterator[None]:
        """Fence revocation while a local lifecycle CAS is being committed.

        Only local state changes may run inside this short transaction. The
        caller retains a separate durable identity for crash recovery.
        """
        with self._change(session_id) as (db, account):
            _revision(account, revision)
            require(account, stage)
            check_worker(db, account, lease)
            yield

    def cas(
        self,
        session_id: str,
        revision: int,
        state: Mapping[str, Any],
        *,
        status: str | None = None,
        mandatory: Cost | None = None,
        lease: str | None = None,
    ) -> Record:
        """Replace controller state iff the expected checkpoint is still current."""
        with self._change(session_id) as (db, account):
            _revision(account, revision)
            # A pause fences the worker immediately. A user's explicit decline
            # must still be able to retire a slot with a pending provider bill.
            decline = account["status"] == "paused" and status == "cancelled" and lease is None
            if (account["run"] or lease is not None) and not decline:
                check_worker(db, account, lease)
            if mandatory is not None:
                account["mandatory"] = meters(mandatory)
                hold(account, {}, {}, False)
            account["state"] = _state(state)
            if status is not None:
                _status(db, account, status)
            account["revision"] += 1
            return snapshot(account)

    def _stop(self, session_id: str, status: str) -> Record:
        with self._change(session_id) as (db, account):
            if account["status"] != status:
                _status(db, account, status)
                account["revision"] += 1
            return snapshot(account)

    def pause(self, session_id: str) -> Record:
        return self._stop(session_id, "paused")

    def cancel(self, session_id: str) -> Record:
        return self._stop(session_id, "cancelled")

    def resume(
        self,
        session_id: str,
        *,
        revision: int,
        approval_id: str,
        increment: Cost | None = None,
        state: Mapping[str, Any] | None = None,
        mandatory: Cost | None = None,
        defer_to_renewal: bool = False,
    ) -> Record:
        """Authorize one named checkpoint; increments include mandatory checks."""
        if type(defer_to_renewal) is not bool:
            raise TypeError("deferral must be a boolean")
        with self._change(session_id) as (db, account):
            parts = [revision, increment, state, mandatory]
            identity = digest([*parts, True] if defer_to_renewal else parts)
            if remember(db, session_id, "approval", approval_id, identity):
                _revision(account, revision)
                if account["status"] != "paused":
                    raise ValueError("approval requires a paused checkpoint")
                account["status"] = account.pop("resume_status")
                require(account, "monitoring")
                increment_allowance(account, meters(increment))
                if increment is not None:
                    _bind_prior_holds(db, account, increment)
                if mandatory is not None:
                    account["mandatory"] = meters(mandatory)
                try:
                    hold(account, {}, {}, False)
                except BudgetExceeded:
                    # A review audit can finish the current period's allowance.
                    # Record approval now only if a fresh period can carry all
                    # remaining obligations without changing the lifetime grant.
                    due = snapshot(account)["renews_at"]
                    if (
                        not defer_to_renewal
                        or not account["scheduled"]
                        or account["open"]
                        or due is None
                    ):
                        raise
                    hold({**account, "period_spent": {}}, {}, {}, False)
                    account["defer_until"] = due
                if state is not None:
                    account["state"] = _state(state)
                account["revision"] += 1
            return snapshot(account)

    def claim_evidence(
        self,
        session_id: str,
        action_id: str,
        keys: Sequence[str],
        *,
        development: Sequence[str] = (),
    ) -> None:
        """Bind scoped case fingerprints to one action. Only development may repeat."""
        with self._change(session_id) as (db, account):
            require(account, "monitoring")
            claim(db, session_id, action_id, fingerprints(keys), fingerprints(development))

    def reserve(
        self,
        session_id: str,
        action_id: str,
        maximum: Cost,
        *,
        stage: str,
        final: bool = False,
        request: Any = None,
        protect: Cost | None = None,
        lifetime_hold: float = 0,
        revision: int | None = None,
        lease: str | None = None,
        evidence: Sequence[str] = (),
        development: Sequence[str] = (),
    ) -> Record:
        """Reserve a credible maximum before work, atomically with split admission."""
        if type(final) is not bool or maximum is None:
            raise TypeError("supply a maximum and boolean final flag")
        quote, extra = meters(maximum), meters(protect)
        keys, dev = fingerprints(evidence), fingerprints(development)
        number(lifetime_hold)
        parts = [label(stage), amounts(quote), final, request, amounts(extra), keys, dev]
        # Preserve reservation identities for existing sessions.
        identity = digest([*parts, lifetime_hold] if lifetime_hold else parts)
        with self._change(session_id) as (db, account):
            previous = receipt_row(db, session_id, action_id)
            if previous is not None:
                if previous["identity"] != identity:
                    raise ValueError("action id already has a different reservation")
                if previous["status"] != "released":
                    return previous
            elif not remember(db, session_id, "action", action_id, identity):
                # A missing receipt must not make an earlier dispatch look fresh.
                raise ValueError("missing session receipt, reconcile storage before retry")
            if revision is not None:
                _revision(account, revision)
            require(account, stage)
            check_worker(db, account, lease)
            credit = hold(account, quote, extra, final, lifetime_hold=lifetime_hold)
            if keys or dev:
                claim(db, session_id, action_id, keys, dev)
            receipt = dict(
                action_id=action_id,
                session_id=session_id,
                stage=stage,
                request=request,
                status="reserved",
                identity=identity,
                maximum=amounts(quote),
                actual=None,
                result=None,
                final=final,
                credit=amounts(credit),
                protect=amounts(extra),
                reserved_at=account["now"],
                run_id=(account["run"] or {}).get("run_id"),
            )
            if lifetime_hold:
                receipt["lifetime_hold"] = lifetime_hold
            account["open"] += 1
            put_receipt(db, receipt)
            return FrozenMap(receipt).to_dict()

    def dispatch(
        self,
        session_id: str,
        action_id: str,
        *,
        revision: int | None = None,
        lease: str | None = None,
    ) -> bool:
        """Only True authorizes a call. A dispatched receipt needs explicit reconciliation."""
        with self._change(session_id) as (db, account):
            receipt = _action(db, session_id, action_id)
            if "released_reason" in receipt:
                require(account, receipt["stage"])
            if receipt["status"] != "reserved":
                return False
            if revision is not None:
                _revision(account, revision)
            require(account, receipt["stage"])
            check_worker(db, account, lease)
            # Authority may have changed after a pause or period boundary.
            refund(account, receipt, rechecking=True)
            receipt["credit"] = amounts(
                hold(
                    account,
                    meters(receipt["maximum"]),
                    meters(receipt["protect"]),
                    receipt["final"],
                    lifetime_hold=receipt.get("lifetime_hold", 0),
                )
            )
            receipt.update(
                status="dispatched",
                dispatched_at=account["now"],
                period=account["period"],
            )
            put_receipt(db, receipt)
            return True

    def _record_minimum(self, session_id: str, action_id: str, cumulative: Cost) -> None:
        """Persist a lower bound on the outstanding inclusive bill, never a second charge."""
        minimum = meters(cumulative)
        if not any(minimum.values()):
            return
        with self._change(session_id) as (db, account):
            receipt = _action(db, session_id, action_id)
            if receipt["status"] != "dispatched":
                raise ValueError("partial invoice requires an outstanding dispatch")
            for key, previous in meters(receipt.get("minimum")).items():
                minimum[key] = max(previous, minimum.get(key, previous))
            receipt["minimum"] = amounts(minimum)
            put_receipt(db, receipt)
            enforce = {"dollars", *account["caps"], *account["period_caps"]}
            maximum = meters(receipt["maximum"])
            if account["status"] != "cancelled" and any(
                minimum.get(k, 0) > maximum.get(k, 0) for k in enforce
            ):
                _status(db, account, "cancelled")
                account["revision"] += 1

    def settle(
        self,
        session_id: str,
        action_id: str,
        actual: Cost,
        *,
        result: Any = None,
        failed: bool = False,
    ) -> Record:
        """Reconcile an authoritative inclusive bill, even after cancellation or expiry."""
        if type(failed) is not bool or actual is None:
            raise TypeError("supply the actual charge and a boolean failure flag")
        costs = meters(actual)
        with self._change(session_id) as (db, account):
            receipt = _action(db, session_id, action_id)
            if (
                (receipt["status"] == "dispatched" or "dollars" in (receipt["actual"] or {}))
                and receipt["maximum"].get("dollars", 0)
                and "dollars" not in costs
            ):
                raise ValueError("a paid invoice requires an explicit dollar amount")
            for key, minimum in meters(receipt.get("minimum")).items():
                if costs.setdefault(key, minimum) < minimum:
                    raise ValueError(f"invoice below the recorded {key} charge")
            identity = digest([amounts(costs), result, failed])
            if receipt.get("invoice") == identity:
                return receipt
            if receipt["status"] != "dispatched":
                raise ValueError("action is not awaiting settlement or has a conflicting invoice")
            overrun = invoice(account, receipt, costs, failed)
            receipt.update(
                status="failed" if failed or overrun else "settled",
                invoice=identity,
                actual=amounts(costs),
                result=result,
                overrun=overrun,
                settled_at=account["now"],
            )
            account["open"] -= 1
            if overrun and account["status"] != "cancelled":
                _status(db, account, "cancelled")
                account["revision"] += 1
            put_receipt(db, receipt)
            return FrozenMap(receipt).to_dict()

    def release(self, session_id: str, action_id: str) -> Record:
        """Return an unused hold. A possibly dispatched call can never be refunded here."""
        with self._change(session_id) as (db, account):
            receipt = _action(db, session_id, action_id)
            if receipt["status"] == "released":
                return receipt
            if receipt["status"] != "reserved":
                raise ValueError("a dispatched action requires an invoice")
            refund(account, receipt)
            receipt.update(status="released", released_at=account["now"])
            account["open"] -= 1
            put_receipt(db, receipt)
            return receipt

    def receipt(self, session_id: str, action_id: str) -> Record | None:
        with self._db(read=True) as db:
            receipt = receipt_row(db, label(session_id), action_id)
            if receipt is not None and receipt["status"] == "reserved":
                releases: dict[str, Record] = {}
                self._read(db, session_id, releases=releases)
                return releases.get(action_id, receipt)
            return receipt

    def receipts(self, session_id: str) -> tuple[Record, ...]:
        return self.snapshot(session_id)[1]

    def snapshot(self, session_id: str) -> tuple[Record, tuple[Record, ...]]:
        """Read the controller checkpoint and all receipts at the same SQLite snapshot."""
        with self._db(read=True) as db:
            releases: dict[str, Record] = {}
            account = self._read(db, session_id, releases=releases)
            receipts = tuple(
                releases.get(row["action_id"], row) for row in _receipts(db, session_id)
            )
            return snapshot(account), receipts
