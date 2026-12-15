"""Native learning-result views shared by execution and historical inspection."""

from __future__ import annotations

from dataclasses import dataclass

from ..improvement import ImprovementResult
from ..investigation import InvestigationResult
from ..records import Observation, Outcome, TargetSnapshot
from ..rsi import RSIResult
from .learning_requests import reasoning_run, reflection_request
from .learning_store import LearningReader

LearningTerminal = Outcome | InvestigationResult | ImprovementResult | RSIResult


@dataclass(frozen=True)
class LearningResult:
    """A native terminal result, never an independent acceptance decision."""

    pass_id: str
    native: LearningTerminal
    strategy_after: TargetSnapshot

    @property
    def disposition(self) -> str:
        if isinstance(self.native, Outcome):
            return self.native.status
        if isinstance(self.native, InvestigationResult):
            return (
                "no-supported-revision"
                if self.native.terminal_status == "completed"
                else self.native.terminal_status
            )
        if (
            isinstance(self.native, ImprovementResult)
            and self.native.handoff is not None
            and len(self.native.handoff.selection.selected) > 1
        ):
            return "pareto"
        return self.native.disposition

    @property
    def adopted(self) -> bool:
        return isinstance(self.native, RSIResult) and self.native.disposition == "verified"


def verification_version(inputs: Observation) -> int:
    """Choose the activation contract declared by the saved learning pass."""
    version = inputs.value.get("learning_version")
    if version is None:
        return 1
    if type(version) is not int or version not in (2, 3):
        raise ValueError("unsupported learning pass version")
    return 2 if version == 3 else 1


def learning_result(
    store: LearningReader, inputs: Observation, native: LearningTerminal
) -> LearningResult:
    """Bind a native result to its historical inputs, without asserting currentness."""
    if not isinstance(native, (Outcome, InvestigationResult, ImprovementResult, RSIResult)):
        raise ValueError("pass result is not a native terminal result")
    pass_id = inputs.value["pass_id"]
    baseline = inputs.target_snapshot
    if baseline is None or baseline.target != store.target:
        raise ValueError("learning result belongs to another profile")
    if isinstance(native, RSIResult):
        matches = (
            native.request.rsi_id == pass_id
            and native.request.declaration.target_snapshot == baseline
            and native.request.verification_version == verification_version(inputs)
        )
    elif isinstance(native, ImprovementResult):
        matches = native.request.request_id == pass_id and native.request.baseline == baseline
    elif isinstance(native, InvestigationResult):
        matches = (
            native.investigation.investigation_id == f"{pass_id}:investigate"
            and native.investigation.target_snapshot == baseline
        )
    else:
        state = store.runtime.resume(f"{pass_id}:ideas")
        matches = state is not None and state.status == "failed" and state.outcome == native
        if not matches:
            request = reflection_request(inputs)
            state = store.runtime.resume(f"{pass_id}:reflection") if request is not None else None
            matches = (
                request is not None
                and state is not None
                and state.run == reasoning_run(request)
                and state.status == "failed"
                and state.outcome == native
            )
    if not matches:
        raise ValueError("terminal result belongs to another learning pass")
    after = native.authoritative_snapshot if isinstance(native, RSIResult) else baseline
    if after is None:
        raise RuntimeError("native result leaves strategy authority unresolved")
    return LearningResult(pass_id, native, after)
