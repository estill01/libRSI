"""Detached receipts for independently observed service outcomes."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from hashlib import sha256
from typing import TYPE_CHECKING, Any

from ..identity import canonical_json, digest
from ._account import label, number
from .inputs import Cohort, Config

if TYPE_CHECKING:
    from .host import Host


def outcome_message(
    *,
    operation_id: str,
    configuration: Config,
    cohort: Cohort,
    rows: Sequence[Config],
    observed_at: float,
) -> bytes:
    """Bytes for the independent observer to sign over its own ordered measurements.

    The opaque operation binds the registered source, study, plan, session,
    unique audit challenge and arm. The remaining fields bind what was observed.
    """
    return canonical_json(
        [
            "librsi.service-outcome.v1",
            label(operation_id),
            digest(configuration),
            cohort.root,
            digest(rows),
            number(observed_at),
        ]
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class OutcomeReceipt:
    """A detached signature from the independent service, supplied with an audit arm."""

    observed_at: float
    signature: bytes = field(repr=False)

    def __post_init__(self) -> None:
        number(self.observed_at)
        if type(self.signature) is not bytes or not self.signature:
            raise ValueError("a signed outcome receipt is required")


@dataclass(frozen=True, slots=True, kw_only=True)
class OutcomeSource:
    """Operator-pinned, local signature verifier. Never give the evaluator a signing key."""

    reference: str
    key_id: str
    max_age: float
    verify: Callable[[bytes, bytes], bool] = field(repr=False)

    def __post_init__(self) -> None:
        label(self.reference)
        label(self.key_id)
        number(self.max_age, positive=True)
        if not callable(self.verify):
            raise TypeError("register an independent signature verifier")

    def to_dict(self) -> dict[str, Any]:
        return {"reference": self.reference, "key_id": self.key_id, "max_age": self.max_age}

    def validate(self, host: Host) -> None:
        from .studies import Study

        study = host.study
        if (
            type(study) is not Study
            or not study.ready
            or study.method != "matched-randomized"
            or not study.details.get("schedule")
            or "randomized" not in study.details["permissions"]
            or not study.details["protocol"]
            or study.details["reference"] != self.reference
            or self.reference == host.evaluator_id
            or host.goal is None
            or host.goal.primary.key not in study.details["survey_metrics"]
            or host.goal.primary.reference != self.reference
            or host.goal.primary.evaluator == self.reference
            or host.census
            or host.exploratory
            or host.discovery is not None
        ):
            raise ValueError("live outcomes require a bound independent randomized survey study")
        if (
            host.cohorts.provenance.get("simulated")
            or host.cohorts.provenance.get("synthetic")
            or not host.cohorts.audits
            or any(c.outcome_time is not None for a in host.cohorts.audits for c in a.cases)
        ):
            raise ValueError("live outcomes require fresh independent service audits")

    def authenticate(
        self,
        receipt: OutcomeReceipt | None,
        *,
        operation_id: str,
        configuration: Config,
        cohort: Cohort,
        rows: Sequence[Config],
        dispatched_at: float,
        now: float,
    ) -> tuple[float, str]:
        if type(receipt) is not OutcomeReceipt:
            raise ValueError("missing independent service outcome")
        observed = receipt.observed_at
        if not dispatched_at <= observed <= number(now) or now - observed >= self.max_age:
            raise ValueError("service outcome outside the audit window")
        message = outcome_message(
            operation_id=operation_id,
            configuration=configuration,
            cohort=cohort,
            rows=rows,
            observed_at=observed,
        )
        try:
            valid = self.verify(message, receipt.signature)
        except Exception as exc:
            # An offline verifier failure cannot create a disputed provider bill.
            raise ValueError("cannot verify the service outcome") from exc
        if valid is not True:
            raise ValueError("unauthenticated service outcome")
        return observed, sha256(message).hexdigest()
