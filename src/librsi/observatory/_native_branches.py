"""Explain the one committed frontier of a typed, observation-only investigation."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from math import fsum
from typing import Any

from .._operation import decoding_scope
from ..epistemics import LinearEvidenceAggregator, _is_invalid_execution
from ..investigation import (
    INVESTIGATION_DISPOSITIONS,
    INVESTIGATION_EXPERIMENT_ACTION_KIND,
    INVESTIGATION_REASONING_ACTION_KIND,
    InvestigationBranch,
    InvestigationEvidenceBatch,
    InvestigationExperimentRequest,
    InvestigationExperimentResultValidator,
    InvestigationFrontier,
    InvestigationPolicy,
    InvestigationReasoningResultValidator,
    InvestigationRequest,
    InvestigationResult,
    InvestigationWorkflow,
    derive_investigation_action,
    investigation_batch_from_action_result,
    investigation_experiment_request_from_action,
    investigation_outcome,
)
from ..investigation.actions import _investigation_reasoning_context
from ..reasoning import ReasoningRequest, ReasoningResult, reasoning_result_from_action_result
from ..records import (
    _RECORD_SCHEMA,
    _RECORD_TYPES,
    BeliefState,
    Evidence,
    ExperimentSpec,
    Hypothesis,
    Question,
    TargetComponent,
    TargetRef,
    TargetSnapshot,
)
from ..runtime import Action, ActionResult, RunState, Transition
from .contracts import Document, require

# Actions carry inner documents separate from the checked runtime envelope.
# Never resolve arbitrary record classes on behalf of the observer.
_TYPES = {
    cls.RECORD_TYPE: cls
    for cls in (
        Question,
        Hypothesis,
        TargetRef,
        TargetComponent,
        TargetSnapshot,
        BeliefState,
        Evidence,
        ExperimentSpec,
        ReasoningRequest,
        ReasoningResult,
        InvestigationBranch,
        InvestigationRequest,
        InvestigationExperimentRequest,
        InvestigationFrontier,
        InvestigationEvidenceBatch,
    )
}
_LIMIT = 8
_PRIOR_LIMIT = 2
_THRESHOLDS = LinearEvidenceAggregator()
_METHODS = {INVESTIGATION_EXPERIMENT_ACTION_KIND, INVESTIGATION_REASONING_ACTION_KIND}


def _bounded(payload: Mapping[str, Any]) -> None:
    """Bound the inner record graph before invoking the built-in action codecs."""
    stack: list[Any] = [payload]
    records = 0
    while stack:
        item = stack.pop()
        if isinstance(item, Mapping):
            require(len(item) <= 1024, "Investigation mapping is too large")
            if item.get("$schema") == _RECORD_SCHEMA:
                name = item["record_type"]
                require(
                    name in _TYPES and _RECORD_TYPES.get(name) is _TYPES[name],
                    "Unsupported investigation record",
                )
                records += 1
                require(records <= 4096, "Investigation payload is too large")
            stack.extend(item.values())
        elif isinstance(item, tuple):
            require(len(item) <= 1024, "Investigation roster is too large")
            stack.extend(item)


@dataclass(frozen=True)
class Note:
    kind: str
    title: str
    detail: str
    branch: Document | None = None
    decision: Document | None = None


def _roster(items: tuple[InvestigationBranch, ...], *, initial: bool = False) -> list[Document]:
    result = []
    for index, item in enumerate(items[:_LIMIT], 1):
        row: Document = dict(
            ordinal=index,
            hypothesis_root=item.hypothesis.root,
            belief_root=item.belief.root,
            confidence=item.belief.confidence,
            status=item.status,
            retired_reason=item.retired_reason,
            experiments=len(item.experiments),
            gathered=len(item.gathered_evidence_refs),
            reused=len(item.reused_evidence_refs),
        )
        if initial and item.reused_evidence_refs:
            # The checked initial roster has only reused evidence. The
            # terminal roster also contains newly gathered observations.
            row["prior"] = _summary(item.evidence, _PRIOR_LIMIT)
        result.append(row)
    return result


def _summary(items: tuple[Evidence, ...], limit: int) -> Document:
    counts = Counter(e.evidence_type for e in items)
    return dict(
        invalid_observations=sum(_is_invalid_execution(e) for e in items),
        relationships=dict(counts),
        weights={
            key: fsum(e.weight for e in items if e.evidence_type == key and e.weight is not None)
            for key in counts
        },
        evidence_items=[
            dict(root=e.root, relationship=e.evidence_type, weight=e.weight) for e in items[:limit]
        ],
        truncated=len(items) > limit,
    )


def _observations(row: Document, batch: InvestigationEvidenceBatch) -> str:
    row.update(batch_root=batch.root, collection=batch.disposition)
    if batch.disposition == "unavailable":
        return "The experiment returned no evidence. The branch closed without a new observation."
    row.update(_summary(batch.evidence, _LIMIT))
    labels = ", ".join(f"{key} × {n}" for key, n in sorted(row["relationships"].items()))
    detail = f"Recorded {labels}. Policy score {row['before']:.4g} → {row['after']:.4g}."
    if invalid := row["invalid_observations"]:
        detail += f" Invalid observations carried zero weight ({invalid} total)."
    if row["status"] == "active":
        detail += " The evidence remains inconclusive."
    elif row["retired_reason"]:
        detail += " The " + row["retired_reason"].replace("-", " ") + " closed this branch."
    return detail


class Branches:
    """Validate consecutive saved frontiers without replaying a managed investigation."""

    def __init__(self) -> None:
        self.request: InvestigationRequest | None = None
        self.hypotheses: tuple[Hypothesis, ...] = ()
        self.items: tuple[InvestigationBranch, ...] | None = None
        self.pending: Document | None = None
        self.policy = InvestigationPolicy()
        self.workflow = InvestigationWorkflow(self.policy)
        self.unavailable = self.batches = 0
        self.observed = False

    def _initial(self, frontier: InvestigationFrontier) -> None:
        # The host might have consulted a store at this point. Bind only the
        # disclosed reused observations to the original ordered hypotheses.
        self.items = tuple(
            self.policy.initial_branch(
                investigation=frontier.investigation,
                branch_id=f"hypothesis-{i}",
                hypothesis=h,
                evidence=b.evidence,
            )
            for i, (h, b) in enumerate(zip(self.hypotheses, frontier.branches, strict=True), 1)
        )

    def _request(self, state: RunState, action: Action) -> Note:
        require(
            self.pending is None and state.pending_actions == (action,),
            "Unexpected investigation action",
        )
        _bounded(action.payload)
        measuring = action.kind == INVESTIGATION_EXPERIMENT_ACTION_KIND
        if measuring:
            experiment = investigation_experiment_request_from_action(action)
            frontier = experiment.frontier
        else:
            _, frontier, _, _ = _investigation_reasoning_context(action)
        request, selected = frontier.investigation, frontier.selected_branch
        if self.request is None:
            require(state.run == request.canonical_run(), "Unbound investigation")
            self.request = request
            self.hypotheses = request.initial_hypotheses
        require(request == self.request, "Investigation request changed")
        initial = self.items is None
        if initial:
            self._initial(frontier)
        require(self.items == frontier.branches, "Investigation frontier changed")
        self.observed = True
        row: Document = dict(
            stage="hypotheses",
            mode=request.portfolio_mode,
            source="host" if request.initial_hypotheses else "reasoning",
            action_role="experimenter" if measuring else "reasoner",
            aggregation=request.aggregation,
            request_root=request.root,
            action_root=action.root,
            frontier_root=frontier.root,
            action_status="requested",
            hypothesis_limit=request.max_hypotheses,
            experiment_limit=request.max_experiments,
            redesign_limit=request.max_redesigns_per_hypothesis,
            support_scale=_THRESHOLDS.support_scale,
            counterexample_scale=_THRESHOLDS.counterexample_scale,
            qualification_scale=_THRESHOLDS.qualification_scale,
            null_is_neutral=_THRESHOLDS.null_is_neutral,
            supported_threshold=_THRESHOLDS.supported_threshold,
            rejected_threshold=_THRESHOLDS.rejected_threshold,
        )
        self.pending = row
        if selected is None:
            require(not self.hypotheses and initial, "Unexpected proposal request")
            return Note(
                "plan",
                "Request competing hypotheses",
                "The host asked a reasoner for falsifiable proposals. No observation has been recorded.",
                row,
            )
        items = frontier.branches
        ordinal = items.index(selected) + 1
        iteration = len(selected.experiments) + int(not measuring)
        stage = "measurement" if measuring else "design" if iteration == 1 else "redesign"
        sequential = request.portfolio_mode == "sequential"
        row.update(
            stage=stage,
            ordinal=ordinal,
            iteration=iteration,
            basis="first-active" if sequential else "fewest-designs-nearest-neutral",
            hypotheses=len(items),
            eligible=sum(item.status == "active" for item in items),
            hypothesis_root=selected.hypothesis.root,
            belief_before_root=selected.belief.root,
            before=selected.belief.confidence,
            reused=len(selected.reused_evidence_refs),
            gathered=len(selected.gathered_evidence_refs),
        )
        if initial:
            row.update(branches=_roster(items, initial=True), truncated=len(items) > _LIMIT)
        if selected.experiments:
            field = "experiment_root" if measuring else "prior_experiment_root"
            row[field] = selected.experiments[-1].root
        rationale = (
            "Sequential selection follows the first active hypothesis in order."
            if sequential
            else "Parallel selection prefers fewer designs, then a score nearer 0.5, then original order."
        )
        if initial:
            resolved = len(items) - row["eligible"]
            if resolved:
                noun = "hypothesis" if resolved == 1 else "hypotheses"
                rationale += f" Prior observations already resolved {resolved} {noun}."
        if stage == "redesign":
            rationale += " Earlier observations left this branch unresolved and another design fits the limits."
        verb = {
            "measurement": "Observe",
            "design": "Design a test for",
            "redesign": "Redesign the test for",
        }[stage]
        return Note("stage", f"{verb} hypothesis {ordinal}", rationale, row)

    def _reply(self, state: RunState, result: ActionResult) -> Note:
        request, items, pending = self.request, self.items, self.pending
        if request is None or items is None or pending is None:
            raise ValueError("Missing investigation request")
        require(result.action.root == pending["action_root"], "Investigation reply changed")
        _bounded(result.payload)
        if result.action.kind == INVESTIGATION_REASONING_ACTION_KIND:
            InvestigationReasoningResultValidator().validate(state, result)
        else:
            InvestigationExperimentResultValidator().validate(state, result)
        self.pending = None
        row = {k: v for k, v in pending.items() if k not in {"branches", "truncated"}}
        row.update(action_status=result.disposition, response_root=result.root)
        stage = row["stage"]
        if result.disposition != "succeeded":
            require(
                state.status in {"failed", "cancelled"} and result.failure is not None,
                "Unsettled investigation failure",
            )
            row["failure_class"] = result.failure.classification if result.failure else None
            return self._end(state, result, row)
        if stage == "hypotheses":
            proposal = reasoning_result_from_action_result(result)
            self.hypotheses = self.policy.hypotheses_from_result(
                investigation=request, result=proposal
            )
            # No assumption about knowledge used before the next branch request.
            self.items = None
            row.update(
                hypotheses=len(self.hypotheses),
                proposals=[
                    dict(
                        ordinal=i,
                        hypothesis_root=h.root,
                        proposal_score=h.confidence,
                        predictions=len(h.predictions),
                    )
                    for i, h in enumerate(self.hypotheses[:_LIMIT], 1)
                ],
                truncated=len(self.hypotheses) > _LIMIT,
            )
            return Note(
                "finding",
                f"{len(self.hypotheses)} competing hypotheses proposed",
                "The policy starts each hypothesis at 0.5. Proposer scores carry no evidence weight.",
                row,
            )
        # Only designs and observations reach this pure workflow reducer. The
        # generation path that can query knowledge is handled above.
        changed = self.workflow._apply_success(request, items, result, None)
        self.items = self.workflow._normalize_branches(request, changed)
        branch = self.items[row["ordinal"] - 1]
        spec = branch.experiments[-1]
        row.update(
            after=branch.belief.confidence,
            belief_root=branch.belief.root,
            status=branch.status,
            retired_reason=branch.retired_reason,
            experiment_root=spec.root,
            method=spec.design["method"],
            measurements=len(spec.requested_measurements),
            gathered=len(branch.gathered_evidence_refs),
        )
        if stage == "measurement":
            batch = investigation_batch_from_action_result(result)
            self.batches += 1
            self.unavailable += int(batch.disposition == "unavailable")
            detail = _observations(row, batch)
            return Note("finding", f"Hypothesis {row['ordinal']} · {branch.status}", detail, row)
        count = row["measurements"]
        return Note(
            "stage",
            f"Observation {row['iteration']} designed for hypothesis {row['ordinal']}",
            f"The reasoner chose {row['method']} with {count} measurement field{'s' if count != 1 else ''}. "
            "No new evidence yet.",
            row,
        )

    def _end(
        self, state: RunState, failed: ActionResult | None = None, branch: Document | None = None
    ) -> Note:
        request, items = self.request, self.items
        result: InvestigationResult | None = None
        if state.status == "completed":
            require(self.pending is None, "Unanswered investigation request")
            if request is not None and items is not None:
                require(
                    derive_investigation_action(request, items) is None,
                    "Investigation completed with an active branch",
                )
                result = self.policy.build_result(
                    investigation=request, branches=self.policy.settle(request, items)
                )
        elif failed is not None and request is not None and items is not None:
            result = self.policy.build_result(
                investigation=request,
                branches=self.policy.settle(request, items, reason="runtime-failure"),
                failure_result=failed,
                terminal_status=state.status,
                terminal_failure=state.failures[-1],
            )
        if result is not None:
            require(state.outcome == investigation_outcome(result), "Investigation outcome changed")
            items = result.branches
        self.observed = True
        if state.status != "completed":
            why = "runtime-failure" if failed else "runtime-" + state.status
            title = "Observation workflow " + state.status
            detail = (
                "An operational interruption supplies no evidence for or against any hypothesis."
            )
            if self.pending:
                detail += " A requested action has no receipt. Reconcile it with the host."
        elif result:
            why = result.stop_reason
            title = "Investigation · " + result.disposition.replace("-", " ")
            count = len(result.findings)
            stop = {
                "sufficient": "At least one hypothesis has sufficient support.",
                "experiment-budget": "The allowed number of experiments was reached.",
                "evidence-unavailable": "The remaining tests could not supply evidence.",
                "no-viable-hypotheses": "No eligible branch remains.",
            }[why]
            detail = f"{count} supported finding{'s' if count != 1 else ''}. {stop}"
        else:
            why = "frontier-unavailable"
            title = "Investigation closed without a saved branch roster"
            detail = "The runtime has an outcome reference. Its branch evidence cannot be independently reconstructed."
        decision = dict(
            workflow="branches",
            reason=why,
            terminal_status=state.status,
            disposition=result.disposition if result else None,
            result_root=result.root if result else None,
            request_root=request.root if request else None,
            portfolio_mode=request.portfolio_mode if request else None,
            aggregation=request.aggregation if request else None,
            branches_known=items is not None,
            hypotheses=len(self.hypotheses) if request else None,
            experiments=sum(len(b.experiments) for b in items) if items is not None else None,
            batches=self.batches,
            unavailable=self.unavailable,
            missing_receipt=self.pending is not None,
            findings=len(result.findings) if result else None,
            supported=sum(b.status == "supported" for b in items) if items is not None else None,
            rejected=sum(b.status == "rejected" for b in items) if items is not None else None,
            retired=sum(b.status == "retired" for b in items) if items is not None else None,
            gathered=sum(len(b.gathered_evidence_refs) for b in items)
            if items is not None
            else None,
            reused=sum(len(b.reused_evidence_refs) for b in items) if items is not None else None,
            branches=_roster(items) if items is not None else None,
            truncated=items is not None and len(items) > _LIMIT,
        )
        return Note("decision", title, detail, branch, decision)

    @decoding_scope()
    def observe(self, step: Transition) -> Note | None:
        """Use no state or outcome from a later transition."""
        event, state = step.event, step.next_state
        if event.action is not None:
            if event.action.kind not in _METHODS and self.request is None:
                return None
            require(
                state.action_count == 1 or self.request is not None,
                "Investigation started after unrelated work",
            )
            return self._request(state, event.action)
        if self.request is not None:
            if event.result is not None:
                return self._reply(state, event.result)
            if state.status in {"completed", "failed", "cancelled"}:
                return self._end(state)
        elif (
            not state.actions
            and event.kind == "run_completed"
            and state.outcome
            and state.outcome.status in INVESTIGATION_DISPOSITIONS
            and state.outcome.lineage
            and state.outcome.lineage[0].record_type == "investigation_result"
        ):
            return self._end(state)
        return None
