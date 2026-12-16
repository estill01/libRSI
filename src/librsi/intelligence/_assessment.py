"""Private, reproducible host receipts for decisions about intelligence."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import TYPE_CHECKING, Any

from ..discovery.records import number
from ..identity import FrozenMap, digest
from ..resources.allocation import _display, _price
from .contracts import STAGES, _meters, _pin
from .selection import Selection

if TYPE_CHECKING:
    from .understanding import Understanding

STATUSES = frozenset(
    {
        "answered",
        "abstained",
        "unavailable",
        "denied",
        "revoked",
        "expired",
        "cancelled",
        "invalid",
        "overrun",
        "uncertain",
        "held",
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Consultation:
    """No raw provider inputs or outputs. The owner keeps the underlying evidence."""

    selection: Selection
    stage: str
    status: str
    operation: str
    request_root: str | None
    grant_root: str | None
    answer_root: str | None
    maximum: Mapping[str, int | float]
    actual: Mapping[str, int | float] | None
    elapsed: float
    dispatched: bool

    def __post_init__(self) -> None:
        if (
            self.stage not in STAGES
            or self.status not in STATUSES
            or type(self.dispatched) is not bool
        ):
            raise ValueError("invalid consultation")
        self.selection.validate()
        _pin(self.operation)
        for pin in (self.request_root, self.grant_root, self.answer_root):
            if pin is not None:
                _pin(pin)
        number(self.elapsed, positive=True)
        object.__setattr__(self, "maximum", _meters(self.maximum))
        if self.actual is not None:
            object.__setattr__(self, "actual", _meters(self.actual))
        if self.actual is None:
            if self.status != "uncertain" or not self.dispatched:
                raise ValueError("an uncertain dispatch must retain its full hold")
        elif self.status == "uncertain":
            raise ValueError("an uncertain charge cannot assert a final invoice")
        elif self.maximum.keys() != self.actual.keys():
            raise ValueError("inconsistent charge meters")
        elif any(_price(v) > _price(self.maximum[k]) for k, v in self.actual.items()) != (
            self.status == "overrun"
        ):
            raise ValueError("inconsistent overrun status")
        if self.dispatched:
            if not self.request_root or not self.grant_root or self.selection.choice is None:
                raise ValueError("missing dispatch binding")
            if self.actual is not None and self.answer_root is None:
                raise ValueError("a reported charge needs a bound reply")
        elif (
            self.answer_root
            or self.status in ("answered", "abstained", "overrun")
            or (self.actual and any(self.actual.values()))
        ):
            raise ValueError("no work can be attributed to an unsent call")
        if self.selection.choice is None:
            if any(self.maximum.values()) or self.request_root or self.grant_root:
                raise ValueError("a held selection cannot fund work")
        else:
            selected = self.selection.estimates[self.selection.choice]
            if not selected["eligible"] or self.maximum["cost_usd"] != selected["offer"]["cost"]:
                raise ValueError("ceiling differs from selected terms")

    @property
    def used(self) -> bool:
        """Answered within scope. The host still owns verification and adoption."""
        return self.status == "answered"

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap(
            dict(
                schema="librsi.intelligence.consultation/v1",
                selection=self.selection.to_dict(),
                selection_root=self.selection.root,
                stage=self.stage,
                status=self.status,
                operation=self.operation,
                request_root=self.request_root,
                grant_root=self.grant_root,
                answer_root=self.answer_root,
                maximum=self.maximum,
                actual=self.actual,
                elapsed=self.elapsed,
                dispatched=self.dispatched,
            )
        ).to_dict()

    @property
    def root(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalAssessment:
    """Owner's independent verdict in one currency and horizon. Never an action grant."""

    selection_root: str
    disposition: str
    benefit: float | None
    cost: float | None
    uncertainty: float | None
    measured: bool
    consultation_root: str | None = None
    review_root: str | None = None
    comparison_root: str | None = None

    def __post_init__(self) -> None:
        _pin(self.selection_root)
        for pin in (self.consultation_root, self.review_root, self.comparison_root):
            if pin is not None:
                _pin(pin)
        if self.benefit is not None:
            number(self.benefit)
        for charge in (self.cost, self.uncertainty):
            if charge is not None:
                number(charge, positive=True)
        if (
            self.disposition not in {"declined", "accepted", "rejected", "held", "reconsidered"}
            or type(self.measured) is not bool
        ):
            raise ValueError("invalid local verdict")
        if self.measured and (not self.comparison_root or self.benefit is None):
            raise ValueError("a measured return needs a local comparison")
        if self.disposition == "accepted" and (
            not self.measured
            or self.benefit is None
            or not self.comparison_root
            or self.cost is None
            or self.uncertainty is None
            or _price(self.benefit) <= _price(self.cost) + _price(self.uncertainty)
        ):
            raise ValueError("acceptance needs a comparison and a positive conservative return")

    @property
    def net(self) -> float | None:
        if self.cost is None or self.benefit is None:
            return None
        return _display(_price(self.benefit) - _price(self.cost))

    def validate(
        self,
        selection: Selection,
        *,
        receipt: Consultation | None = None,
        review: Understanding | None = None,
    ) -> None:
        """Check attribution against the owner's records. No provider gets this operation."""
        selection.validate()
        if (
            selection.root != self.selection_root
            or (receipt.root if receipt is not None else None) != self.consultation_root
            or (review.root if review is not None else None) != self.review_root
        ):
            raise ValueError("assessment belongs to different evidence")
        if receipt is not None:
            if receipt.selection.root != selection.root:
                raise ValueError("receipt belongs to a different selection")
            if self.cost is not None and (
                receipt.actual is None or _price(self.cost) < _price(receipt.actual["cost_usd"])
            ):
                raise ValueError("the inclusive cost must cover the confirmed invoice")
        if self.disposition == "accepted":
            if selection.choice is None or (receipt is not None and not receipt.used):
                raise ValueError("no usable recommendation")
            option = selection.estimates[selection.choice]["offer"]
            if receipt is None and option["kind"] not in ("local", "experiment"):
                raise ValueError("external acceptance requires a bound receipt")
            assert (
                self.cost is not None and self.uncertainty is not None and self.benefit is not None
            )
            if _price(self.cost) > sum(
                _price(option[k]) for k in ("cost", "verification", "implementation")
            ):
                raise ValueError("local charge exceeded the approved estimate")
            if (selection.delay_price or selection.max_delay is not None) and receipt is None:
                raise ValueError("bounded or priced delay must be measured")
            delay = _price(receipt.elapsed if receipt is not None else 0)
            if selection.max_delay is not None and delay > _price(selection.max_delay):
                raise ValueError("decision arrived too late")
            hurdle = _price(self.cost) + _price(self.uncertainty) + _price(selection.margin)
            if _price(self.benefit) <= hurdle + delay * _price(selection.delay_price):
                raise ValueError("observed benefit does not clear the local hurdle")
            if review is not None and (review.verdict != "supported" or review.omissions):
                raise ValueError("the conditional finding is not supported")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "librsi.intelligence.assessment/v1",
            "net": self.net,
            **{f.name: getattr(self, f.name) for f in fields(self)},
        }

    @property
    def root(self) -> str:
        return digest(self.to_dict())
