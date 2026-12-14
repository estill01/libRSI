"""An optional local host adapter for shadow scoring and matched controlled trials.

No network or persistence backend is selected here. The host owns assignment
integrity, routing, consent, outcome collection, storage and rollback capability.
"""

from __future__ import annotations

from _thread import LockType
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import KW_ONLY, InitVar, dataclass, field
from functools import wraps
from statistics import fmean
from threading import Lock
from types import MappingProxyType
from typing import Any, Concatenate

from ..experimental import paired_effect
from ..experimental.statistics import _number
from ..identity import digest

type Record = dict[str, Any]


@dataclass(frozen=True)
class Permission:
    """Host-supplied capability, independent of an optimizer's request."""

    population: str
    reference: str
    expires_at: float
    authorized: Callable[[str, str], bool]
    change: Callable[[str, str, str], None]
    rollback: Callable[[str], None]
    # Independent outcome store. An optimizer cannot authorize its own report.
    observe: Callable[[str], tuple[float, float, float] | None] | None = None

    def __post_init__(self) -> None:
        if (
            any(not callable(h) for h in (self.authorized, self.change, self.rollback))
            or self.observe is not None
            and not callable(self.observe)
        ):
            raise TypeError("bind host operations and an independent response store")


@dataclass(slots=True)
class _TrialState:
    closed: bool = False
    reverted: bool = False
    rollback_reason: str | None = None
    unsettled: dict[str, Record] = field(default_factory=dict)
    receipts: dict[str, Record] = field(default_factory=dict)
    lock: LockType = field(default_factory=Lock)


def _exclusive[**P, R](
    operation: Callable[Concatenate[Comparison, P], R],
) -> Callable[Concatenate[Comparison, P], R]:
    """A retry must see a settled operation or a busy trial, never duplicate an effect."""

    @wraps(operation)
    def execute(self: Comparison, /, *args: P.args, **kwargs: P.kwargs) -> R:
        if not self._state.lock.acquire(blocking=False):
            raise RuntimeError("field operation in progress, retry with the original key")
        try:
            return operation(self, *args, **kwargs)
        finally:
            self._state.lock.release()

    return execute


@dataclass(frozen=True, slots=True, eq=False)
class Comparison:
    """One immutable matched design with one final analysis and a safety stop."""

    entities: InitVar[Sequence[str]]
    _: KW_ONLY
    population: str
    baseline: str
    candidate: str
    reference: str
    seed: int
    due: float
    mode: str = "shadow"
    permission: Permission | None = field(default=None, repr=False)
    max_attrition: float = 0
    minimum_baseline: float = 0
    simulation: bool = False
    root: str = field(init=False)
    assignment: Mapping[str, tuple[int, tuple[str, ...]]] = field(init=False, repr=False)
    _pair_keys: dict[tuple[int, str], str] = field(default_factory=dict, init=False, repr=False)
    _state: _TrialState = field(default_factory=_TrialState, init=False, repr=False)

    def __post_init__(self, entities: Sequence[str]) -> None:
        baseline, candidate = self.baseline, self.candidate
        population, reference = self.population, self.reference
        seed, due, mode = self.seed, self.due, self.mode
        max_attrition, minimum_baseline = self.max_attrition, self.minimum_baseline
        permission, simulation = self.permission, self.simulation
        if (
            isinstance(entities, str)
            or len(entities) < 4
            or len(entities) % 2
            or len(set(entities)) != len(entities)
            or any(not isinstance(x, str) or not x.strip() for x in entities)
        ):
            raise ValueError("supply at least two independent pairs")
        if (
            baseline == candidate
            or type(seed) is not int
            or not all(
                isinstance(k, str) and k.strip()
                for k in (baseline, candidate, population, reference)
            )
            or mode not in ("shadow", "controlled")
        ):
            raise ValueError("unknown method or mismatched candidate")
        if (
            type(simulation) is not bool
            or not 0 <= _number(max_attrition) < 1
            or not 0 <= _number(minimum_baseline) <= 1
        ):
            raise ValueError("declare a response floor and permitted attrition")
        _number(due)
        assignment: dict[str, tuple[int, tuple[str, ...]]] = {}
        if mode == "controlled" and (
            permission is None
            or permission.population != population
            or permission.reference != reference
            or _number(permission.expires_at) <= self.due
        ):
            raise PermissionError("a separate current field grant is required")
        root = digest(
            [
                entities,
                population,
                baseline,
                candidate,
                mode,
                seed,
                due,
                reference,
                max_attrition,
                minimum_baseline,
                simulation,
            ]
        )
        object.__setattr__(self, "root", root)
        for i, entity in enumerate(entities):
            pair = i // 2
            flip = int(digest([self.root, pair, seed]), 16) % 2
            both = (baseline, candidate)
            methods = both if mode == "shadow" else (both[(i + flip) % 2],)
            assignment[entity] = (pair, methods)
            if mode == "controlled":
                self._pair_keys[pair, methods[0]] = digest([self.root, entity, methods[0]])
        object.__setattr__(self, "assignment", MappingProxyType(assignment))

    @property
    def role(self) -> str:
        return self.mode

    @property
    def closed(self) -> bool:
        return self._state.closed

    @property
    def reverted(self) -> bool:
        return self._state.reverted

    @property
    def rollback_reason(self) -> str | None:
        return self._state.rollback_reason

    @property
    def unsettled(self) -> Mapping[str, Record]:
        return MappingProxyType({key: dict(row) for key, row in self._state.unsettled.items()})

    @_exclusive
    def expose(
        self, entity: str, *, when: float, measure: Callable[[str, str], float]
    ) -> list[str]:
        """Shadow invokes the read-only measurement capability for both versions.

        A controlled invocation additionally needs per-entity authorization.
        Durably deduplicate the operation key at the host effect boundary.
        """
        if (
            self.closed
            or self.reverted
            or _number(when) >= self.due
            or entity not in self.assignment
        ):
            raise ValueError("expired, rolled back or unassigned")
        pair, arms = self.assignment[entity]
        operations = []
        for method in arms:
            op = digest([self.root, entity, method])
            operations.append(op)
            if op in self._state.receipts:
                continue
            if self.role == "controlled" and not self._authorized(entity, method):
                raise PermissionError("no permission for this assignment")
            try:
                if self.role == "controlled":
                    assert self.permission
                    self.permission.change(op, entity, method)
                cost = _number(measure(op, method))
                if cost < 0:
                    raise ValueError("reconcile actual exposure charges")
            except BaseException:
                self._state.unsettled[op] = dict(pair=pair, method=method, when=when)
                self._state.closed = True
                if self.role == "controlled":
                    self._restore("unconfirmed exposure")
                raise
            self._state.receipts[op] = dict(
                pair=pair, entity=entity, method=method, exposed=when, cost=cost
            )
        return operations

    @_exclusive
    def respond(
        self, op: str, *, when: float, source: str, outcome: float, charge: float = 0
    ) -> None:
        if source != self.reference or op not in self._state.receipts:
            raise PermissionError("unknown or unexposed outcome")
        row = self._state.receipts[op]
        if (
            not row["exposed"] <= _number(when) <= self.due
            or not 0 <= _number(outcome) <= 1
            or _number(charge) < 0
            or self.reverted
            or self.closed
        ):
            raise ValueError("invalid timing, outcome or charge")
        response = dict(received=when, outcome=outcome, charge=charge)
        if self.role == "controlled":
            grant = self.permission
            if not grant or not self._authorized(row["entity"], row["method"]):
                raise PermissionError("outcome permission is no longer current")
            if not self._observed(op, response):
                raise PermissionError("no matching independent response")
        if row.setdefault("response", response) != response:
            raise ValueError("contradictory response")

    @_exclusive
    def restore(self, reason: str) -> None:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("supply a rollback reason")
        self._restore(reason)

    def _restore(self, reason: str) -> None:
        if self.role != "controlled" or self.permission is None:
            raise PermissionError("shadow changes no serving state")
        if not self.reverted:
            self._state.closed = True
            self._state.rollback_reason = reason
            self.permission.rollback(digest([self.root, "rollback"]))
            self._state.reverted = True

    def _authorized(self, entity: str, method: str) -> bool:
        try:
            return (
                self.permission is not None and self.permission.authorized(entity, method) is True
            )
        except Exception:
            return False

    def _observed(self, op: str, response: Record) -> bool:
        if not self.permission or not self.permission.observe:
            return False
        try:
            record = self.permission.observe(op)
            return isinstance(record, tuple) and tuple(_number(x) for x in record) == (
                response["received"],
                response["outcome"],
                response["charge"],
            )
        except Exception:
            return False

    def _current(self) -> bool:
        return bool(
            self.permission
            and self.permission.observe
            and not self._state.unsettled
            and all(
                self._authorized(row["entity"], row["method"])
                and ("response" not in row or self._observed(op, row["response"]))
                for op, row in self._state.receipts.items()
            )
        )

    @_exclusive
    def report(self, *, now: float) -> Record:
        finished = _number(now) >= self.due
        self._state.closed |= finished
        counts: Counter[str] = Counter()
        complete: Counter[str] = Counter()
        observed = {}
        incurred = 0.0
        for op, row in self._state.receipts.items():
            if row["exposed"] > now:
                continue
            arm = row["method"]
            counts[arm] += 1
            incurred += row["cost"]
            response = row.get("response")
            if response and response["received"] <= now:
                observed[op] = response["outcome"]
                complete[arm] += 1
                incurred += response["charge"]
        expected = len(self.assignment) if self.role == "shadow" else len(self.assignment) // 2
        attrition = {m: 1 - complete[m] / expected for m in (self.baseline, self.candidate)}
        pairs = []
        if self.role == "shadow":
            keys = [
                [digest([self.root, e, m]) for m in (self.baseline, self.candidate)]
                for e in self.assignment
            ]
        else:
            keys = [
                [self._pair_keys[i, m] for m in (self.baseline, self.candidate)]
                for i in range(expected)
            ]
        for control, treated in keys:
            if control in observed and treated in observed:
                pairs.append((observed[control], observed[treated]))
        drift = bool(pairs and fmean(row[0] for row in pairs) < self.minimum_baseline)
        ready = finished and len(pairs) >= 2 and max(attrition.values()) <= self.max_attrition
        current = bool(
            self.role == "controlled"
            and self.rollback_reason is None
            and self.permission
            and now < self.permission.expires_at
            and self._current()
        )
        allowed = ready and current and not drift and not self.simulation
        # Never use an early look for a positive claim. Missing outcomes can
        # erase the apparent gain. Give every missing pair the worst contrast.
        deltas = [b - a for a, b in pairs] + [-1.0] * (expected - len(pairs))
        effect = paired_effect(deltas, method="hoeffding", bounds=(-1, 1)) if ready else None
        return dict(
            root=self.root,
            evidence="local control" if self.simulation else self.role,
            authority_current=current,
            exposed=dict(counts),
            responses=dict(complete),
            attrition=attrition,
            pairs=len(pairs),
            actual_cost=incurred if not self._state.unsettled else None,
            unsettled=sorted(self._state.unsettled),
            drift=drift,
            reverted=self.reverted,
            rollback_reason=self.rollback_reason,
            effect=effect.to_dict() if effect else None,
            customer_benefit=bool(allowed and effect and effect.lower > 0),
        )
