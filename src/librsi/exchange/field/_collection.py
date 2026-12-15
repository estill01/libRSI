"""Dispatch a reserved field roster and settle any unobserved assignments."""

from __future__ import annotations

from collections.abc import Callable

from ..contracts import timestamp
from ._analysis import _case
from ._records import Clearance, Observation, Registration, Screen


def stopped(cancelled: Callable[[], bool] | None) -> bool:
    if cancelled is None:
        return False
    try:
        return cancelled() is not False
    except Exception:
        return True


def collect(
    study: Registration,
    clearance: Clearance,
    opened: int,
    *,
    clock: Callable[[], float],
    authorize: Callable[[Registration], Clearance],
    observe: Callable[[Registration, Screen], Observation | None],
    settle: Callable[[Registration, Screen, str], Observation],
    cancelled: Callable[[], bool] | None,
    claimed: Callable[[str], bool],
) -> tuple[tuple[Observation, ...], int, bool]:
    """Keep a complete assignment roster even when access ends mid-collection."""
    design, plan = study.design, study.plan.root
    receipts: set[str] = set()
    rows: list[Observation] = []
    spent = 0
    last = opened

    def now() -> int:
        nonlocal last
        tick = timestamp(int(clock()))
        if tick < last:
            raise ValueError("field collection clock moved backwards")
        last = tick
        return tick

    def permitted(*, starting: bool) -> bool:
        # Check both sides of a potentially blocking authorization lookup. An
        # arm may finish at the cutoff, but cannot start there.
        end = min(clearance.expires_at, design.cutoff + (0 if starting else 1))
        if stopped(cancelled) or now() >= end:
            return False
        try:
            renewed = authorize(study)
        except Exception:
            return False
        return (
            isinstance(renewed, Clearance)
            and renewed == clearance
            and not stopped(cancelled)
            and now() < end
        )

    current = True
    for screen in study.screens:
        reason = "not_dispatched"
        row = None
        dispatched = opened
        if current and permitted(starting=True):
            dispatched = last
            try:
                row = observe(study, screen)
                reason = "missing_observation"
            except PermissionError:
                reason = "permission_refused"
            except Exception:
                reason = "measurement_failed"

        if row is None:
            # A stop is final. Settlement has no permission to open outcomes.
            current = False
            row = settle(study, screen, reason)
            if (
                not isinstance(row, Observation)
                or row.censor is None
                or row.outcome.benefit is not None
                or any(option.net is not None for option in row.outcome.alternatives)
                or (reason == "not_dispatched" and (row.outcome.failures or row.outcome.breaches))
            ):
                raise ValueError("provide a censored accounting record without measurements")

        # A returned observation is final even when costly, late, or adverse.
        # A malformed one cannot be exchanged for a different settlement.
        if (
            not isinstance(row, Observation)
            or row.registration != clearance.registration
            or row.outcome.plan != plan
            or not dispatched <= row.outcome.started_at <= row.outcome.measured_at <= now()
            or row.receipt in receipts
            or claimed(row.receipt)
        ):
            raise ValueError("invalid assignment, observation time or reused field receipt")
        case = _case(study, screen, row)
        receipts.add(row.receipt)
        rows.append(row)
        spent += case.charge
        if spent > design.budget or {
            "cost_overrun",
            "outside_bound",
            "breach",
            "late",
        }.intersection(case.issues):
            current = False
        if current:
            current = permitted(starting=False)
    closed = now()
    return tuple(rows), closed, current and closed <= design.cutoff
