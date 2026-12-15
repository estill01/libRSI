"""Process-local measurement accounting, independent of approval and result publication."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from threading import Lock

from ..resources import BudgetExceeded, Cancelled
from .contracts import Record, integer, number, one_of


@dataclass(frozen=True, slots=True)
class MeasurementStatus(Record):
    """Aggregate callback state. A settled loop says nothing about qualification."""

    stage: str = "waiting"
    withdrawn: bool | None = None
    stop_reason: str | None = None
    prepaid_evaluations: int = 0
    cost_usd: float = 0
    entered: int = 0
    returned: int = 0
    failed: int = 0
    outstanding: int = 0
    suppressed: int = 0
    observer_errors: int = 0

    def __post_init__(self) -> None:
        one_of(self.stage, ("waiting", "admitted", "measuring", "settled", "stopped"))
        if self.stop_reason is not None:
            one_of(
                self.stop_reason,
                (
                    "withdrawn",
                    "permission_lost",
                    "host_cancelled",
                    "budget_exceeded",
                    "interrupted",
                    "error",
                ),
            )
        number(self.cost_usd, 0)
        for value in (
            self.prepaid_evaluations,
            self.entered,
            self.returned,
            self.failed,
            self.suppressed,
        ):
            integer(value)
        integer(self.observer_errors, 0, 1)
        integer(self.outstanding, 0, 1)
        terminal = self.stage in ("settled", "stopped")
        if (
            (self.withdrawn is not None and type(self.withdrawn) is not bool)
            or (self.stop_reason == "withdrawn" and self.withdrawn is not True)
            or (self.stop_reason is not None) != (self.stage == "stopped")
            or (self.prepaid_evaluations == 0) != (self.stage == "waiting")
            or (self.stage == "waiting" and self.cost_usd != 0)
            or (self.stage == "measuring") != bool(self.outstanding)
            or self.entered != self.returned + self.failed + self.outstanding
            or self.entered > self.prepaid_evaluations
            or self.suppressed != (self.prepaid_evaluations - self.entered if terminal else 0)
            or (self.stage == "settled" and self.suppressed)
        ):
            raise ValueError("inconsistent measurement progress")


def _reason(error: BaseException, withdrawn: bool | None) -> str:
    if isinstance(error, Cancelled):
        return "host_cancelled"
    if isinstance(error, BudgetExceeded):
        return "budget_exceeded"
    if isinstance(error, PermissionError):
        return "withdrawn" if withdrawn else "permission_lost"
    if isinstance(error, InterruptedError) or not isinstance(error, Exception):
        return "interrupted"
    return "error"


class MeasurementProgress:
    """Observe one trial or monitor window without receiving private rows or authorizing work.

    Poll snapshot while a host callback may be blocked. Optional notifications
    run after prepayment, after an arm returns or fails, and at loop exit.
    Intermediate notifications leave withdrawal unknown to avoid rereading
    the full journal on each arm. Polling and the exit notification check it.
    There is no observer between the last dispatch guard and the host call.
    The first ordinary observer error disables notifications and is counted.
    """

    def __init__(self, on_update: Callable[[MeasurementStatus], None] | None = None) -> None:
        if on_update is not None and not callable(on_update):
            raise TypeError("expected a measurement observer")
        self._notify = on_update
        self._lock = Lock()
        self._status = MeasurementStatus()
        self._claimed = False
        self._withdrawn: Callable[[], bool | None] | None = None

    def cached(self) -> MeasurementStatus:
        """Read process-local counts without consulting the journal or any callbacks.

        This immutable observation carries no authority. During measurement,
        withdrawal remains unknown even if a separate reader has probed it.
        """
        with self._lock:
            return self._status

    def snapshot(self) -> MeasurementStatus:
        """Read live withdrawal separately. After settlement, retain the last observation."""
        with self._lock:
            probe = self._withdrawn
            status = self._status
        if probe is None or status.withdrawn is True:
            return status
        try:
            withdrawn = probe()
        except Exception:
            # Missing authority evidence must never imply an active grant.
            withdrawn = None
        with self._lock:
            if self._withdrawn is None or self._status.withdrawn is True:
                return self._status
            return replace(self._status, withdrawn=withdrawn)

    def _claim(self) -> None:
        with self._lock:
            if self._claimed:
                raise ValueError("provide fresh progress for each measurement window")
            self._claimed = True

    def _publish(self) -> None:
        if self._notify is None:
            return
        try:
            self._notify(self._status)
        except BaseException as exc:
            self._notify = None
            with self._lock:
                self._status = replace(self._status, observer_errors=1)
            if not isinstance(exc, Exception):
                raise

    def _enter(self) -> None:
        with self._lock:
            state = self._status
            self._status = replace(
                state, stage="measuring", entered=state.entered + 1, outstanding=1
            )

    def _returned(self, valid: bool) -> None:
        with self._lock:
            state = self._status
            self._status = replace(
                state,
                stage="admitted",
                outstanding=0,
                returned=state.returned + int(valid),
                failed=state.failed + int(not valid),
            )
        self._publish()

    def _close(self, error: BaseException | None) -> None:
        status = self.snapshot()
        with self._lock:
            self._status = replace(
                status,
                stage="settled" if error is None else "stopped",
                stop_reason=None if error is None else _reason(error, status.withdrawn),
                suppressed=status.prepaid_evaluations - status.entered,
            )
        # A final notification can withdraw future authority even after all
        # callbacks have settled. Preserve that distinction after detaching.
        notified = self._notify is not None
        try:
            self._publish()
        finally:
            final = self.snapshot() if notified else self._status
            with self._lock:
                self._status = final
                self._withdrawn = self._notify = None


@contextmanager
def observe_window(
    progress: MeasurementProgress | None,
    evaluations: int,
    cost: float,
    withdrawn: Callable[[], bool | None],
) -> Iterator[None]:
    """Only a committed reservation starts a window. Never hold a writer during observation."""
    if progress is None:
        yield
        return
    with progress._lock:
        progress._withdrawn = withdrawn
        progress._status = MeasurementStatus(
            stage="admitted", prepaid_evaluations=evaluations, cost_usd=cost
        )
    try:
        progress._publish()
        yield
    except BaseException as error:
        progress._close(error)
        raise
    else:
        progress._close(None)
