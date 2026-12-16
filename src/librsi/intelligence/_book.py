"""One admission per operation across restarts, on the existing Discovery journal."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, localcontext
from pathlib import Path
from sqlite3 import Connection
from typing import Any

from .._metering import ACCOUNTING, available, number
from ..discovery._journal import Journal
from ..identity import FrozenMap
from ..resources import BudgetExceeded
from ._assessment import Consultation
from .contracts import Question, _meters, _pin


class CallBook(Journal):
    """An owner-scoped acquisition ceiling and single-use dispatch marks.

    Reuse the same path and profile across workers sharing one period. Only
    admissions, identities and settlement are kept here. No provider payloads.
    """

    def __init__(self, path: str | Path = ":memory:", *, profile: str, limit_usd: float = 0):
        super().__init__(path, profile=profile)
        self._limit = number(limit_usd, "limit_usd")

    def _balances(self, db: Connection | None) -> tuple[float, dict[str, Any]]:
        starts = self._rows(db, "intelligence-start/v1")
        completions = self._rows(db, "intelligence-return/v1")
        settlements = self._rows(db, "intelligence-reconciled/v1")
        if not completions.keys() <= starts.keys() or not settlements.keys() <= starts.keys():
            raise ValueError("missing consultation intent")
        with localcontext(ACCOUNTING):
            balance = Decimal(str(self._limit))
            for op, row in starts.items():
                if row["limit"] != self._limit:
                    raise ValueError("a period cannot change its approved ceiling")
                receipt = completions.get(op, {})
                actual = receipt.get("actual")
                if op in settlements:
                    if actual is not None:
                        raise ValueError("duplicate settlement")
                    actual = settlements[op]["actual"]
                balance -= Decimal(str((actual or row["maximum"])["cost_usd"]))
                row.update(
                    returned=receipt or None,
                    settlement=settlements.get(op),
                    unresolved=actual is None,
                )
            return available(balance), starts

    @property
    def remaining_usd(self) -> float:
        with self._db() as db:
            return self._balances(db)[0]

    def history(self) -> FrozenMap:
        with self._db() as db:
            return FrozenMap(self._balances(db)[1])

    def _admit(self, question: Question, selection_root: str, grant_root: str) -> None:
        with self._db(write=True) as db:
            remaining, rows = self._balances(db)
            if question.operation in rows:
                raise ValueError("operation already admitted, inspect its original receipt")
            if question.maximum["cost_usd"] > remaining:
                raise BudgetExceeded("insufficient consultation allowance")
            self._append(
                db,
                "intelligence-start/v1",
                question.operation,
                dict(
                    limit=self._limit,
                    stage=question.stage,
                    maximum=question.maximum,
                    request=question.root,
                    selection=selection_root,
                    grant=grant_root,
                    expires_at=question.expires_at,
                ),
            )

    def _finish(self, receipt: Consultation) -> None:
        with self._db(write=True) as db:
            row = self._balances(db)[1][receipt.operation]
            if (
                row["request"] != receipt.request_root
                or row["grant"] != receipt.grant_root
                or row["selection"] != receipt.selection.root
                or row["settlement"] is not None
            ):
                raise ValueError("reservation no longer matches")
            self._append(
                db,
                "intelligence-return/v1",
                receipt.operation,
                dict(
                    receipt=receipt.root,
                    status=receipt.status,
                    actual=receipt.actual,
                    dispatched=receipt.dispatched,
                    answer=receipt.answer_root,
                ),
            )

    def reconcile(
        self,
        operation: str,
        *,
        request_root: str,
        actual: Mapping[str, int | float],
        evidence_root: str,
        terminated: bool,
    ) -> None:
        """Record an independently confirmed invoice after work has stopped.

        Never retry, make advice usable, or refund an in-memory ledger here.
        """
        if terminated is not True:
            raise PermissionError("first confirm that the original work has stopped")
        with self._db(write=True) as db:
            row = self._balances(db)[1].get(_pin(operation))
            invoice = _meters(actual)
            if (
                not row
                or row["request"] != _pin(request_root)
                or invoice.keys() != row["maximum"].keys()
            ):
                raise ValueError("reconciliation must match the unconfirmed operation")
            if (row["returned"] or {}).get("actual") is not None:
                raise ValueError("confirmed invoices cannot be overwritten")
            self._append(
                db,
                "intelligence-reconciled/v1",
                operation,
                dict(actual=invoice, evidence=_pin(evidence_root)),
            )
