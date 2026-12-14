"""Independently rechecked bounds in a named mathematical model."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import KW_ONLY, asdict, dataclass
from fractions import Fraction
from typing import Any

from ..experimental.evidence import _name
from ..experimental.statistics import _number
from ..identity import FrozenMap, digest
from ..resources import Ledger
from .economics import Report, _names

type Point = Mapping[str, Any]


def domain_root(points: Sequence[Point]) -> str:
    """Bind all points of a registered finite domain independently of row order."""
    keys = sorted(digest(point) for point in points)
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("supply a nonempty enumeration without duplicates")
    return digest(keys)


@dataclass(frozen=True, slots=True)
class Scope:
    """Independent registration of a problem and the trusted arithmetic checker."""

    domain: str
    objective: str
    arithmetic: str
    direction: str
    assumptions: tuple[str, ...]
    checker: str
    _: KW_ONLY
    enumeration: str | None = None

    def __post_init__(self) -> None:
        for key in (self.domain, self.objective, self.arithmetic, self.checker):
            _name(key)
        if self.direction not in ("minimize", "maximize") or not self.assumptions:
            raise ValueError("declare the objective direction and all assumptions")
        object.__setattr__(self, "assumptions", _names(self.assumptions))
        if self.enumeration is not None:
            _name(self.enumeration)

    @property
    def root(self) -> str:
        return digest(asdict(self))


@dataclass(frozen=True, slots=True)
class Bound:
    """An untrusted mathematical claim. A matching witness is optional."""

    scope: Scope
    value: float
    certificate: Point | None = None
    witness: Point | None = None

    def __post_init__(self) -> None:
        _number(self.value)
        for key in ("certificate", "witness"):
            if (data := getattr(self, key)) is not None:
                object.__setattr__(self, key, FrozenMap(data))


@dataclass(frozen=True, slots=True, init=False)
class CheckedBound:
    """A transient result of verification. Recheck serialized claims on replay."""

    evidence: FrozenMap

    def __init__(
        self,
        claim: Bound,
        *,
        expected: Scope,
        ledger: Ledger,
        points: Sequence[Point] | None = None,
        evaluate: Callable[[Point], float | None] | None = None,
        verify: Callable[[Bound], bool] | None = None,
        incumbent: Point | None = None,
    ) -> None:
        """Use exact enumeration or an independent host proof checker.

        A checker returns the literal True only for a verified certificate.
        Candidate values must be obtained from a trusted feasibility checker,
        with None for infeasible points. The host enforces external timeouts.
        """
        if expected != claim.scope:
            raise ValueError("the claim differs from the registered mathematical model")
        meter = ledger.child("check-bound")
        sign = 1 if expected.direction == "maximize" else -1
        report: Report = dict(
            scope=asdict(expected),
            root=expected.root,
            bound=claim.value,
            certificate=digest(claim.certificate) if claim.certificate is not None else None,
            method="enumeration" if points is not None else "independent checker",
            checked=0,
            gap=None,
            witness=None,
            status="unverified",
        )
        values: dict[str, float | None] = {}

        def score(point: Point) -> float | None:
            key = digest(point)
            if key not in values:
                if evaluate is None:
                    raise ValueError("a candidate requires an independent evaluator")
                meter.charge(evaluations=1)
                measured = evaluate(FrozenMap(point))
                if measured is not None:
                    _number(measured)
                values[key] = measured
            return values[key]

        def gap(value: float) -> Fraction:
            return sign * (Fraction(str(claim.value)) - Fraction(str(value)))

        def check() -> str:
            best = None
            if points is not None:
                domain = sorted((FrozenMap(p) for p in points), key=digest)
                if expected.enumeration != domain_root(domain):
                    raise ValueError("the enumeration does not cover the registered domain")
                for member in domain:
                    value = score(member)
                    if value is None:
                        continue
                    if gap(value) < 0:
                        report["counterexample"] = digest(member)
                        return "counterexample"
                    if best is None or gap(value) < gap(best):
                        best = value
                    if not gap(value):
                        report["witness"] = digest(member)
                if best is None:
                    return "empty_feasible_domain"
            else:
                if verify is None or not claim.certificate:
                    raise ValueError("an independent checker and a certificate are required")
                meter.charge(evaluations=1)
                if verify(claim) is not True:
                    return "unverified"
            for named, point in (("incumbent", incumbent), ("witness", claim.witness)):
                if point is None:
                    continue
                if points is not None and digest(point) not in values:
                    raise ValueError("point outside the registered domain")
                measured = score(point)
                if measured is None or (named == "witness" and gap(measured) != 0):
                    return "invalid_witness"
                if gap(measured) < 0:
                    report["counterexample"] = digest(point)
                    return "counterexample"
                if not gap(measured):
                    report["witness"] = digest(point)
                if best is None or gap(measured) < gap(best):
                    best = measured
            if best is not None:
                report.update(best=best, gap=float(gap(best)))
            return "optimal" if report["witness"] else "verified_bound"

        try:
            report["status"] = check()
        except TimeoutError:
            report["status"] = "timeout"
        report["verified"] = report["status"] in ("optimal", "verified_bound")
        if not report["verified"]:
            report.update(bound=None, witness=None)
        report["checked"] = len(values)
        object.__setattr__(self, "evidence", FrozenMap(report))

    def to_dict(self) -> Report:
        return self.evidence.to_dict()
