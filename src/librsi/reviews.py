"""Actor separation, approval quorum and unresolved objections across decisions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar

from .errors import RSITransitionError
from .identity import FrozenMap
from .records import (
    RecordRef,
    SemanticRecord,
    _nonnegative_int,
    _require_text,
    register_record_type,
)

if TYPE_CHECKING:
    from .comparison.records import CandidateReview


@dataclass(frozen=True, slots=True)
class ReviewDecision:
    """Disposition and exact unresolved reviews for one candidate evaluation."""

    disposition: str
    reason: str
    objections: tuple[RecordRef, ...]
    missing_roles: tuple[str, ...]


@register_record_type
@dataclass(frozen=True, kw_only=True)
class ReviewPolicy(SemanticRecord):
    """Count distinct host-identified reviewers, preserving every unresolved objection."""

    RECORD_TYPE: ClassVar[str] = "candidate_review_policy"

    minimum_acceptances: int = 1
    reviewer_roles: Mapping[str, str] = field(default_factory=FrozenMap)
    required_roles: tuple[str, ...] = ()
    veto_roles: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if _nonnegative_int(self.minimum_acceptances, "minimum acceptances") < 1:
            raise ValueError("require at least one acceptance")
        if not isinstance(self.reviewer_roles, Mapping):
            raise TypeError("reviewer roles must map reviewer identities to roles")
        roles = {
            _require_text(key, "reviewer id"): _require_text(role, "reviewer role")
            for key, role in self.reviewer_roles.items()
        }
        if len(roles) != len(self.reviewer_roles) or (
            roles and self.minimum_acceptances > len(roles)
        ):
            raise ValueError("reviewer identities must be distinct and sufficient for a quorum")
        object.__setattr__(self, "reviewer_roles", FrozenMap(roles))
        for name in ("required_roles", "veto_roles"):
            values = getattr(self, name)
            if isinstance(values, str) or not isinstance(values, Sequence):
                raise TypeError("supply a sequence of reviewer roles")
            checked = tuple(sorted(_require_text(value, name) for value in values))
            if len(set(checked)) != len(checked) or not set(checked) <= set(roles.values()):
                raise ValueError("roles must be distinct and covered by the reviewer registry")
            object.__setattr__(self, name, checked)
        super().__post_init__()

    def assess(self, reviews: Sequence[CandidateReview]) -> ReviewDecision:
        """An objection requires a new investigation unless its role has an outright veto."""
        from .comparison.records import CandidateReview

        if any(type(item) is not CandidateReview for item in reviews):
            raise TypeError("expected candidate reviews")
        if len({item.lineage for item in reviews}) > 1:
            raise ValueError("reviews must cover one exact evaluation")
        approvals = {
            item.reviewer_id
            for item in reviews
            if item.disposition == "accepted"
            and (not self.reviewer_roles or item.reviewer_id in self.reviewer_roles)
        }
        opposed = [item for item in reviews if item.disposition == "rejected"]
        objections = tuple(item.ref for item in sorted(opposed, key=lambda row: row.root))
        missing = tuple(
            sorted(set(self.required_roles) - {self.reviewer_roles.get(i) for i in approvals})
        )
        if any(self.reviewer_roles.get(item.reviewer_id) in self.veto_roles for item in opposed):
            disposition, reason = "vetoed", "independent reviewer vetoed this evaluation"
        elif opposed:
            disposition, reason = (
                "investigate",
                "unresolved review objections require further investigation",
            )
        elif missing:
            disposition, reason = (
                "investigate",
                f"missing independent review roles: {', '.join(missing)}",
            )
        elif len(approvals) < self.minimum_acceptances:
            disposition, reason = (
                "investigate",
                "independent accepting review is required but absent",
            )
        else:
            disposition, reason = "accepted", "independent review confirmed"
        return ReviewDecision(disposition, reason, objections, missing)

    @staticmethod
    def require_independent_actor(
        *, author_id: str | None, reviewer_id: str | None, subject: str
    ) -> None:
        if author_id is not None and reviewer_id == author_id:
            raise RSITransitionError(f"{subject} cannot independently review it")
