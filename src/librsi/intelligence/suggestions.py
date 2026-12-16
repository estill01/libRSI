"""Typed research briefs that can motivate a separately owned experiment."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar, Literal, Self

from ..experimental import Intervention
from ..identity import FrozenMap
from ..reasoning import (
    ReasoningRequest,
    ReasoningResult,
    require_reasoning_derivation,
    validate_reasoning_content,
)
from ..records import Evidence, RecordRef, TargetSnapshot
from ..tuning import TrialEstimate
from .contracts import _Message, _payload, _pin
from .opportunities import Grant, Review, Signal
from .understanding import Contrast

type Kind = Literal["hypothesis", "procedure", "observation", "design"]

_STAGES: dict[Kind, tuple[str, str]] = {
    "hypothesis": ("hypothesis-generation", "hypotheses"),
    "procedure": ("intervention-generation", "interventions"),
    "design": ("experiment-design", "experiments"),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Suggestion(_Message):
    """One inert proposal plus the identities of its sources. No authority."""

    schema: ClassVar[str] = "librsi.research-suggestion/v1"
    kind: Kind
    proposal: Mapping[str, Any]
    evidence: tuple[str, ...]

    def __post_init__(self) -> None:
        if type(self.kind) is not str or self.kind not in (*_STAGES, "observation"):
            raise ValueError("unsupported suggestion kind")
        if type(self.evidence) not in (list, tuple) or not 1 <= len(self.evidence) <= 64:
            raise ValueError("identify one to 64 source records")
        roots = tuple(_pin(root) for root in self.evidence)
        if len(set(roots)) != len(roots):
            raise ValueError("duplicate source identity")
        object.__setattr__(self, "evidence", roots)
        object.__setattr__(self, "proposal", _payload(self.proposal))
        self.encode()
        if self.kind == "observation":
            self.as_contrast()
        else:
            stage, key = _STAGES[self.kind]
            validate_reasoning_content(stage, {key: [self.proposal]})

    @property
    def ref(self) -> RecordRef:
        return RecordRef("research_suggestion", self.root)

    @classmethod
    def from_reasoning(cls, result: ReasoningResult, *, index: int = 0) -> Self:
        """Take one proposal while retaining links to the entire result and its inputs."""
        if type(result) is not ReasoningResult:
            raise TypeError("expected a native reasoning result")
        for kind, (stage, key) in _STAGES.items():
            if stage == result.kind:
                rows = result.content[key]
                if type(index) is not int or not 0 <= index < len(rows):
                    raise ValueError("choose an existing proposal")
                return cls(
                    kind=kind,
                    proposal=rows[index],
                    evidence=tuple(dict.fromkeys([result.root, *(r.root for r in result.lineage)])),
                )
        raise ValueError("expected a hypothesis, intervention or experiment design")

    def as_reasoning(self, request: ReasoningRequest) -> ReasoningResult:
        """Answer a host-defined task only if it explicitly names this brief."""
        if self.kind not in _STAGES:
            raise ValueError("use as_contrast for a distinguishing observation")
        stage, key = _STAGES[self.kind]
        if (
            type(request) is not ReasoningRequest
            or request.kind != stage
            or self.ref not in request.input_refs
        ):
            raise ValueError("the host request must name this exact suggestion and stage")
        return ReasoningResult.propose(request=request, content={key: [self.proposal]})

    @classmethod
    def from_contrast(cls, contrast: Contrast) -> Self:
        """Capture conflicting forecasts. No observed result is implied."""
        if type(contrast) is not Contrast:
            raise TypeError("expected a native contrast")
        change = contrast.intervention
        return cls(
            kind="observation",
            proposal=dict(
                hypothesis=change.hypothesis,
                control=change.control,
                changes=change.changes,
                predictions=contrast.predictions,
                receipts=contrast.receipts,
            ),
            evidence=tuple(contrast.receipts.values()),
        )

    def as_contrast(self) -> Contrast:
        """Recover the proposed test for independent checks or local probe pricing."""
        row = self.proposal
        if (
            self.kind != "observation"
            or row.keys() != {"hypothesis", "control", "changes", "predictions", "receipts"}
            or not all(isinstance(row[k], Mapping) for k in row if k != "hypothesis")
        ):
            raise ValueError("expected a distinguishing observation")
        contrast = Contrast(
            Intervention(row["hypothesis"], row["control"], row["changes"]),
            FrozenMap(row["predictions"]),
            FrozenMap(row["receipts"]),
        )
        receipts = tuple(contrast.receipts.values())
        if (
            not contrast.separates
            or len(set(receipts)) != len(receipts)
            or not set(receipts) <= set(self.evidence)
        ):
            raise ValueError("require opposing predictions and a distinct pinned source for each")
        return contrast

    def bind(
        self,
        signal: Signal,
        *,
        expected: str,
        estimate: TrialEstimate,
        revision: str,
        expires_at: int,
        unit: str = "elapsed_ns",
    ) -> Grant:
        """Bind an owner-approved signal to one local trial. Never derive a trial from data."""
        if type(signal) is not Signal or signal.root != _pin(expected) or signal.basis != self.root:
            raise ValueError("suggestion or signal differs from the reviewed request")
        return Grant(signal.root, estimate, revision, expires_at, unit)

    def measurement(
        self,
        signal: Signal,
        grant: Grant,
        review: Review,
        *,
        expected: str,
        source: ReasoningResult | None = None,
        index: int = 0,
        target_snapshot: TargetSnapshot | None = None,
    ) -> Evidence:
        """Attribute a completed local comparison to the selected, precommitted request."""
        if (
            type(signal) is not Signal
            or type(grant) is not Grant
            or type(review) is not Review
            or signal.basis != self.root
            or grant.signal_root != signal.root
            or review.root != _pin(expected)
        ):
            raise ValueError("measurement does not match the retained request and review")
        decision = review.decision.summary()
        investigation = review.decision.investigation
        selected = [r for r in review.receipt["requests"] if r["decision"] == "selected"]
        if (
            len(selected) != 1
            or selected[0]["admission"] != "admitted"
            or selected[0]["signal_root"] != signal.root
            or selected[0]["grant_root"] != grant.root
            or selected[0]["candidate"] != decision["selected"]
            or investigation is None
            or investigation.trial is not grant.estimate.trial
            or decision["state"] != "completed"
            or decision["result"] is None
        ):
            raise ValueError("only the selected request's completed trial has a measurement")
        origin: tuple[RecordRef, ...] = ()
        if source is not None:
            if (
                self.from_reasoning(source, index=index).root != self.root
                or source.request.target_snapshot != target_snapshot
            ):
                raise ValueError("the originating proposal or local target differs")
            origin = (source.ref, *source.lineage)
        elif index or target_snapshot is not None:
            raise ValueError("a proposal index or reasoning target needs its source")
        measured = Evidence(
            evidence_type="librsi.research-suggestion-measurement/v1",
            subject_refs=(self.ref,),
            source_refs=tuple(RecordRef("research_basis", root) for root in self.evidence),
            target_snapshot=target_snapshot,
            lineage=(
                self.ref,
                RecordRef("research_signal", signal.root),
                RecordRef("research_grant", grant.root),
                RecordRef("research_review", review.root),
                RecordRef("trial_decision", decision["decision_root"]),
                *origin,
            ),
            data=dict(
                kind=self.kind,
                summary_root=decision["root"],
                application_calls=decision["application_calls"],
                result=decision["result"],
            ),
        )
        if source is not None:
            require_reasoning_derivation(source, measured)
        return measured
