"""Assess continuing effectiveness against a host-supplied evidence history.

The policy is pure. The host supplies a monotonic time scale, a current
context, a complete history for one subject and the last applied state.
Only the host can authenticate evidence, authorize or execute a transition.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from itertools import groupby
from typing import Any, Literal

from .comparison import CandidateAssessment
from .identity import FrozenMap, digest

__all__ = ["EffectivenessDecision", "EffectivenessPolicy", "Observation"]

Status = Literal["active", "inactive", "retired"]
Action = Literal["retain", "deactivate", "reactivate", "retire"]


def _identity(value: str) -> None:
    if type(value) is not str or not value or value != value.strip():
        raise ValueError("provide a nonempty identifier without surrounding whitespace")


def _tick(value: int, *, minimum: int = 0) -> None:
    if type(value) is not int or value < minimum:
        raise ValueError(f"provide an integer greater than or equal to {minimum}")


@dataclass(frozen=True, slots=True)
class Observation:
    """A distinct comparison, bound to the evaluated subject and operating context."""

    evidence_id: str
    subject: str
    context: str
    observed_at: int
    disposition: str
    protected_failure: bool = False
    independent_review: bool = False
    stale: bool = False

    def __post_init__(self) -> None:
        for key in (self.evidence_id, self.subject, self.context):
            _identity(key)
        _tick(self.observed_at)
        if self.disposition not in ("accepted", "rejected", "inconclusive"):
            raise ValueError("unsupported comparison disposition")
        for flag in (self.protected_failure, self.independent_review, self.stale):
            if type(flag) is not bool:
                raise ValueError("observation flags must be booleans")

    @classmethod
    def from_assessment(
        cls, assessment: CandidateAssessment, *, context: str, observed_at: int, stale: bool = False
    ) -> Observation:
        """Bind an exact comparison. Regrading one evaluation cannot create a new sample."""
        if type(assessment) is not CandidateAssessment:
            raise TypeError("expected a comparative assessment")
        reviews = assessment.batch.independent_reviews
        return cls(
            evidence_id=assessment.batch.evaluation.root,
            subject=assessment.batch.candidate.snapshot.root,
            context=context,
            observed_at=observed_at,
            disposition=assessment.disposition,
            protected_failure=any(
                c.criterion_kind == "guardrail" and c.disposition == "failed"
                for c in assessment.criteria
            ),
            independent_review=bool(reviews) and all(r.disposition == "accepted" for r in reviews),
            stale=stale,
        )


@dataclass(frozen=True, slots=True)
class EffectivenessDecision:
    """A transition recommendation with provenance and an expiry reminder."""

    subject: str
    context: str
    previous_status: Status
    status: Status
    action: Action
    reason: str
    requalify: bool
    evidence_ids: tuple[str, ...]
    expired_ids: tuple[str, ...]
    stale_ids: tuple[str, ...]
    prior_ids: tuple[str, ...]
    confirmation_ids: tuple[str, ...]
    failure_ids: tuple[str, ...]
    next_review_at: int | None
    input_digest: str

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap(asdict(self)).to_dict()


@dataclass(frozen=True, slots=True)
class EffectivenessPolicy:
    """A rolling lifetime, a retirement threshold and a recovery threshold."""

    max_age: int
    retire_after: int = 3
    confirmations: int = 1

    def __post_init__(self) -> None:
        for count in (self.max_age, self.retire_after, self.confirmations):
            _tick(count, minimum=1)

    def assess(
        self,
        observations: Iterable[Observation],
        *,
        subject: str,
        context: str,
        status: Status,
        now: int,
        since: int,
    ) -> EffectivenessDecision:
        """Recompute a recommendation. Times are nonnegative integer ticks.

        The current period begins at since. Inactive and retired subjects need
        evidence strictly after that transition to return. Fresh approvals must
        follow any adverse observation or invalidation of the prior context.
        """
        _identity(subject)
        _identity(context)
        _tick(now)
        _tick(since)
        if since > now or status not in ("active", "inactive", "retired"):
            raise ValueError("invalid current state or transition time")
        history = list(observations)
        seen: set[str] = set()
        for row in history:
            if type(row) is not Observation:
                raise TypeError("expected effectiveness observations")
            if row.subject != subject or row.observed_at > now:
                raise ValueError("observation is out of scope or in the future")
            if row.evidence_id in seen:
                raise ValueError("duplicate evidence identifier")
            seen.add(row.evidence_id)
        history.sort(key=lambda row: (row.observed_at, row.evidence_id))
        # A drift marker supersedes previous approvals even when the host later
        # restores the earlier configuration. A same-tick review cannot clear it.
        invalidated = max(
            (r.observed_at for r in history if r.stale or r.context != context),
            default=-1,
        )
        prior, expired, stale = [], [], []
        current: list[Observation] = []
        for row in history:
            if row.observed_at < since:
                prior.append(row.evidence_id)
            elif now - row.observed_at >= self.max_age:
                expired.append(row.evidence_id)
            elif row.observed_at <= invalidated:
                stale.append(row.evidence_id)
            else:
                current.append(row)

        approvals: list[str] = []
        failures: list[str] = []
        protected = False
        for tick, group in groupby(current, key=lambda row: row.observed_at):
            rows = tuple(group)
            adverse = [r for r in rows if r.protected_failure or r.disposition == "rejected"]
            if adverse:
                approvals.clear()
                failures.extend(r.evidence_id for r in adverse)
                protected |= any(r.protected_failure for r in adverse)
            elif status == "active" or tick > since:
                approvals.extend(
                    r.evidence_id
                    for r in rows
                    if r.independent_review and r.disposition == "accepted"
                )
                if len(approvals) >= self.confirmations:
                    failures.clear()
                    protected = False

        qualified = len(approvals) >= self.confirmations
        target: Status
        action: Action
        if qualified:
            target = "active"
            reason = "qualified" if status == "active" else "requalified"
        elif len(failures) >= self.retire_after:
            target, reason = "retired", "repeated_failure"
        else:
            target = "retired" if status == "retired" else "inactive"
            if failures:
                reason = "protected_failure" if protected else "rejected"
            elif current:
                reason = "insufficient_reviewed_evidence"
            elif stale:
                reason = "context_invalidated"
            elif expired:
                reason = "evidence_expired"
            else:
                reason = "no_current_evidence"
        if target == status:
            action = "retain"
        elif target == "active":
            action = "reactivate"
        elif target == "retired":
            action = "retire"
        else:
            action = "deactivate"
        return EffectivenessDecision(
            subject=subject,
            context=context,
            previous_status=status,
            status=target,
            action=action,
            reason=reason,
            requalify=not qualified,
            evidence_ids=tuple(r.evidence_id for r in current),
            expired_ids=tuple(expired),
            stale_ids=tuple(stale),
            prior_ids=tuple(prior),
            confirmation_ids=tuple(approvals),
            failure_ids=tuple(failures),
            next_review_at=current[0].observed_at + self.max_age if current else None,
            input_digest=digest(
                [asdict(self), subject, context, status, now, since, [asdict(r) for r in history]]
            ),
        )
