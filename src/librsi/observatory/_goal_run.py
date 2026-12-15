"""Invoke a registered paired comparison through the public service protocol."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from statistics import fmean
from typing import Any

from ..comparison import CriterionAssessment
from ..facade.learning_records import LearningCase
from ..identity import digest
from ..improvement import ImprovementResult
from ..intake import GroundedIntake, IntakeContext, IntakeRequest
from ..records import record_from_dict
from ..resources import Ledger
from ..runtime import Action, ActionResult, RuntimeFailure
from ._goal_evidence import reserve
from ._goal_target import Prepared
from .contracts import Context, Document, Outcome, require

_SOURCE = "IntakeComparison"
_LOCAL = "The active configuration is unchanged."
_SCOPE = "Only the supplied evaluation cases were tested. Check representative fresh data before wider use."
_METERS = ("evaluations", "compute_units", "model_calls", "tokens", "cost_usd")


def usage(ledger: Ledger) -> Document:
    totals = ledger.usage
    return {key: totals.get(key, 0) for key in _METERS}


def _point(plan: Prepared, name: str, value: float, phase: str) -> Document:
    metric = plan.metric
    return dict(
        label=name,
        metric=metric.metric_id,
        value=value,
        unit=metric.unit or "",
        phase=phase,
        direction="min" if metric.direction == "decrease" else "max",
    )


class _Progress:
    """Observe authorized scores without exposing case IDs, values or payloads."""

    def __init__(self, ctx: Context, plan: Prepared, ledger: Ledger):
        self.ctx, self.plan, self.ledger = ctx, plan, ledger
        self.names = {
            digest(plan.observed.snapshot.state): "Baseline",
            **{digest(config): name for name, config in plan.observed.alternatives.items()},
        }
        self.held = {case.case_id for case in plan.target.qualification}
        self.values: dict[str, list[dict[str, float]]] = defaultdict(list)
        self.means: dict[str, dict[str, float]] = {}
        self.qualification = 0
        self.stale = False

    def collect(self, _: IntakeRequest) -> IntakeContext:
        if self.plan.current():
            return self.plan.observed
        self.stale = True
        raise ValueError("The host observation changed or is unavailable. Preview fresh evidence.")

    def measure(self, config: Mapping[str, Any], case: LearningCase) -> Mapping[str, float]:
        ctx, plan = self.ctx, self.plan
        name = self.names[digest(config)]
        held = case.case_id in self.held
        if held and not self.qualification:
            ctx.emit(
                "stage",
                "Recheck the strongest supported alternative",
                "The development comparison is closed. Score only this candidate and the baseline on the sealed pairs.",
                source=_SOURCE,
            )
        ctx.checkpoint()
        self.ledger.charge(evaluations=1, compute_units=1)
        try:
            self.collect(plan.request)
            # A pause can outlive the observation. Recheck at dispatch even
            # when the request was current before the safe boundary.
            ctx.checkpoint()
            self.collect(plan.request)
            row = plan.target.measure(config, case)
            scores = {key: row[key] for key in plan.workflow.contract.baseline.measurements}
            if not all(
                type(v) in (int, float) and math.isfinite(v) and abs(v) <= 1e300
                for v in scores.values()
            ):
                raise ValueError("Missing or unusable host scores")
        except BaseException:
            # A cancellation arriving after admission still incurred an attempt.
            ctx.emit(
                "experiment",
                "Score unavailable",
                "Stopped at the first failed observation.",
                source=_SOURCE,
                usage=usage(self.ledger),
                disposition="hold",
            )
            raise
        if held:
            self.qualification += 1
            ctx.emit(
                "experiment",
                f"Qualification · {name}",
                f"Recorded score {self.qualification} of {len(self.held) * 2} on held-out pairs.",
                source=_SOURCE,
                usage=usage(self.ledger),
            )
            if self.qualification == len(self.held) * 2:
                # There is no next score to catch drift inside this callback
                # or while the final measurement event was paused.
                self.collect(plan.request)
        else:
            rows = self.values[name]
            rows.append(scores)
            total = len(plan.target.development)
            mean = {}
            sample = None
            if len(rows) == total:
                mean = {key: fmean(r[key] for r in rows) for key in scores}
                self.means[name] = mean
                sample = _point(
                    plan,
                    name,
                    mean[plan.metric.metric_id],
                    "baseline" if name == "Baseline" else "candidate",
                )
            ctx.emit(
                "experiment",
                f"Development · {name}",
                f"Recorded score {len(rows)} of {total}.",
                source=_SOURCE,
                usage=usage(self.ledger),
                evidence={"means": mean} if mean else {},
                sample=sample,
            )
        return scores


def historical(ctx: Context, result: Outcome) -> Outcome:
    """Keep a completed comparison inspectable after its observation changes."""
    reason = "The host observation changed or became unavailable. The comparison is historical."
    ctx.emit(
        "finding",
        "Refresh the target",
        reason,
        source=result.source,
        disposition="hold",
        usage=result.usage,
    )
    return replace(
        result,
        title="Refresh the target",
        summary=reason,
        decision="hold",
        verified="No current qualification.",
        approved="No approval.",
        active="Check the current configuration with the host.",
        limitation="Measurements describe only the earlier registered observation.",
        next_step="Preview the current target and register fresh cases.",
        evidence={**result.evidence, "historical_only": True},
    )


def _criterion(item: CriterionAssessment) -> Document:
    before, after, gain = item.baseline, item.candidate, item.favorable_effect
    return dict(
        metric=item.metric_id,
        disposition=item.disposition,
        reason=item.reason,
        baseline=before.estimate if before else None,
        candidate=after.estimate if after else None,
        effect=[gain.lower, gain.upper] if gain else None,
        pairs=gain.sample_count if gain else 0,
        method=gain.method if gain else "",
    )


def _summary(means: Mapping[str, float]) -> str:
    return ", ".join(f"{k} {v:.6g}" for k, v in means.items())


def _outcome(progress: _Progress, result: ImprovementResult, evidence: Document) -> Outcome:
    plan, ctx = progress.plan, progress.ctx
    require(
        result.request == plan.workflow and not result.request.apply,
        "Result differs from the authorized request",
    )
    iteration = result.iterations[0]
    for branch in iteration.proposal.investigation.branches:
        name = branch.hypothesis.causal_model["alternative"]
        failures = sum(e.evidence_type == "counterexample" for e in branch.evidence)
        means = progress.means[name]
        ctx.emit(
            "finding",
            f"{name} · {branch.status}",
            f"Development means were {_summary(means)}. {failures} of {len(branch.evidence)} cases contradicted the prediction.",
            evidence={
                "branch": branch.root,
                "alternative": name,
                "means": means,
                "counterexamples": failures,
            },
            source="InvestigationResult",
            disposition=branch.status,
            limitation="Development scores rank candidates. They cannot establish independent success.",
        )
    batch = iteration.proposal.batches[0]
    candidate = progress.names[digest(batch.candidate.snapshot.state)]
    assessment = iteration.selection.assessments[0]
    criteria = [_criterion(c) for c in assessment.criteria]
    evidence.update(
        result_root=result.root,
        disposition=result.disposition,
        stop_reason=result.stop_reason,
        selection=iteration.selection.root,
        candidate=candidate,
        assessment=assessment.disposition,
        criteria=criteria,
        experiment=batch.experiment.root,
    )
    objective = criteria[0]
    for role, name in (("baseline", "Baseline"), ("candidate", candidate)):
        if objective[role] is not None:
            ctx.emit(
                "experiment",
                f"Held-out mean · {name}",
                source="CriterionAssessment",
                sample=_point(plan, name, objective[role], "qualification"),
            )
    for item in criteria:
        ctx.emit(
            "finding",
            f"{item['metric']} · {item['disposition']}",
            item["reason"].capitalize() + ".",
            evidence=item,
            source="ComparativeSelectionPolicy",
            disposition=item["disposition"],
            limitation=_SCOPE,
        )
    passed = result.disposition == "improved" and result.handoff is not None
    n = objective["pairs"]
    name = plan.metric.metric_id.replace("_", " ")
    if plan.metric.unit:
        name += f" ({plan.metric.unit})"
    if plan.target.id == "classifier":
        name = "rule lookups per message"
    text = (
        f"Mean {name} changed from {objective['baseline']:.6g} to {objective['candidate']:.6g} "
        f"over {n} held-out pairs."
        if objective["baseline"] is not None and objective["candidate"] is not None
        else "Independent scores were incomplete."
    )
    return Outcome(
        title=f"{candidate} qualified on these cases" if passed else "Keep the baseline",
        summary=text
        + (
            " All registered checks passed."
            if passed
            else " The evidence did not clear every check."
        ),
        decision="qualified" if passed else "hold",
        baseline=f"Development · {_summary(progress.means['Baseline'])}",
        observed=f"Development · {candidate} · {_summary(progress.means[candidate])}",
        verified="Passed the paired comparison." if passed else "No verified improvement.",
        approved="Proposal only.",
        active=_LOCAL,
        limitation=_SCOPE,
        next_step=(
            "Review independent evidence before considering separate deployment approval."
            if passed
            else "Inspect the failed or inconclusive criterion and register fresh cases."
        ),
        usage=usage(progress.ledger),
        evidence=evidence,
        source="ImprovementResult",
    )


def _stopped(action: Action, ledger: Ledger, error: BaseException) -> ActionResult:
    """Close an accepted, exclusively owned action without retrying a score."""
    cancelled = not isinstance(error, Exception)
    failure = RuntimeFailure(
        classification="cancelled" if cancelled else "execution",
        message="The registered comparison stopped before returning a result.",
        lineage=(action.ref,),
    )
    return ActionResult(
        action=action,
        disposition="cancelled" if cancelled else "failed",
        resource_usage={"units": ledger.usage["evaluations"]},
        failure=failure,
        lineage=(action.ref, failure.ref),
    )


def investigate(ctx: Context, plan: Prepared, ledger: Ledger, *, live: Path | None) -> Outcome:
    from ..service import LibRSIService

    progress = _Progress(ctx, plan, ledger)
    comparison = plan.comparison(progress.measure)
    adapter = replace(plan.adapter, collect=progress.collect)
    ctx.emit(
        "plan",
        "Test competing predictions",
        plan.workflow.question.prompt,
        source="GroundedIntake",
        evidence={
            "contract": plan.workflow.contract.root,
            "request": plan.workflow.root,
            "guardrails": plan.describe()["constraints"],
        },
    )
    for hypothesis in plan.workflow.initial_hypotheses:
        ctx.emit(
            "stage",
            "Proposed hypothesis",
            hypothesis.statement,
            source="IntakeAgent",
            disposition="proposed",
            evidence={"hypothesis": hypothesis.root},
        )
    profile = ctx.workdir / "comparison" if live is None else live / "profiles" / digest(ctx.run_id)
    profile.mkdir(mode=0o700, parents=True, exist_ok=False)
    with LibRSIService.local(
        profile, intake_backend=GroundedIntake(), intake_adapters=(adapter,)
    ) as service:
        receipt = service.intake(plan.request)["data"]
        require(receipt["disposition"] == "started", "Refresh the target observations")
        run_id = receipt["run_id"]
        action = record_from_dict(service.next_actions(run_id)["data"]["action"])
        if not isinstance(action, Action) or comparison.resource_claim(action) != plan.units:
            raise ValueError("The admitted resource claim differs from the preview")
        try:
            ctx.emit(
                "stage",
                "Remeasure the registered baseline",
                f"At most {plan.units} scores. A changed baseline stops this investigation.",
                source="LibRSIService",
                evidence={"action": action.root},
            )
            if live is not None:
                reserve(live, comparison, run=digest(ctx.run_id))
            measured = comparison.improve_cycle(action)
            require(
                measured.resource_usage["units"] == ledger.usage["evaluations"],
                "The provider and native ledger disagree",
            )
        except BaseException as error:
            # We own this synchronous action and no result has been submitted.
            # Never try to settle twice on an ambiguous service write.
            service.submit_result(run_id, _stopped(action, ledger, error), authority="external")
            raise
        state = service.submit_result(run_id, measured, authority="external")["data"]
        require(state["terminal"], "The native comparison has not completed")
        evidence = dict(
            action_result=measured.root,
            contract=plan.workflow.contract.root,
            splits=comparison.evidence["root"],
            scores=measured.resource_usage["units"],
        )
        if measured.failure is not None:
            reason = (
                "The registered observation changed during measurement."
                if progress.stale
                else measured.failure.message + "."
            )
            ctx.emit(
                "finding",
                "Comparison stopped",
                reason,
                source=_SOURCE,
                disposition="hold",
                evidence=evidence,
                limitation="Qualification did not finish.",
            )
            return Outcome(
                title="Keep the baseline",
                summary=reason,
                decision="hold",
                limitation="No independent result was established.",
                next_step="Check the registered scorer and refresh the cases.",
                verified="Unverified.",
                approved="No approval.",
                active="Check the current configuration with the host."
                if progress.stale
                else _LOCAL,
                usage=usage(ledger),
                evidence=evidence,
                source="ActionResult",
            )
        raw = service.get_outcome(run_id)["data"]["projection"]
        result = record_from_dict(raw["result"])
        if not isinstance(result, ImprovementResult) or raw["result_root"] != result.root:
            raise ValueError("No verified native improvement result")
        return _outcome(progress, result, evidence)
