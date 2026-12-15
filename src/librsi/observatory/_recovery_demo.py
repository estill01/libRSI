"""Recover an interrupted adaptive pass, then withdraw a change after measured drift."""

from __future__ import annotations

from collections.abc import Mapping
from statistics import fmean
from typing import TYPE_CHECKING, Any

from .contracts import Context, Demo, Outcome

if TYPE_CHECKING:
    from librsi import (
        Action,
        ActionResult,
        LearningCase,
        ReasoningRequest,
        ReasoningResult,
        TaskMeasurement,
    )
    from librsi.resources import Ledger


_PROFILE = "meal-planner"
_PASS = "walk-ins"
_REVIEWER = "meal-count-review-v1"
_MAX_ERROR = 2


class _Interruption(BaseException):
    """Stop at the persisted proposal boundary before any computation or effect."""


def _point(label: str, error: float, phase: str) -> dict[str, str | float]:
    return dict(
        label=label,
        metric="Mean absolute error",
        value=error,
        unit="meals",
        direction="min",
        phase=phase,
    )


class _Planner:
    adapter_id = "meal-counts-v1"

    def __init__(self, ctx: Context, ledger: Ledger):
        self.ctx, self.ledger = ctx, ledger
        self.stages: set[str] = set()

    def usage(self) -> dict[str, float]:
        return {k: v for k, v in self.ledger.usage.items() if k in DEMO.limits}

    def validate_configuration(self, configuration: Mapping[str, Any]) -> None:
        extra = configuration.get("extra")
        if set(configuration) != {"extra"} or type(extra) is not int or not 0 <= extra <= 8:
            raise ValueError("Allow zero through eight additional meals.")

    def evaluate(self, configuration: Mapping[str, Any], case: LearningCase) -> TaskMeasurement:
        from librsi import TaskMeasurement

        self.ctx.checkpoint()
        self.ledger.charge(evaluations=1)
        self.validate_configuration(configuration)
        packed = case.payload["orders"] + configuration["extra"]
        return TaskMeasurement(
            output={"packed": packed}, value=abs(packed - case.payload["demand"])
        )

    def evaluate_stage(
        self, configuration: Mapping[str, Any], case: LearningCase, *, stage: str
    ) -> TaskMeasurement:
        if stage not in self.stages:
            self.stages.add(stage)
            self.ctx.emit(
                "experiment",
                {
                    "training": "Check the proposals against past orders",
                    "historical": "Recheck the selected plan against the original cases",
                    "forward-shadow": "Compare without changing service on two unseen days",
                    "verification": "Verify the applied research revision on two more days",
                }[stage],
                source="AdaptiveLoop.learn",
                usage=self.usage(),
                evidence={"stage": stage},
            )
        return self.evaluate(configuration, case)


class _Proposer:
    def __init__(self, planner: _Planner, interrupt: bool):
        self.planner, self.interrupt = planner, interrupt

    def respond(self, request: ReasoningRequest) -> ReasoningResult:
        from librsi import ReasoningResult

        self.planner.ctx.checkpoint()
        if self.interrupt:
            raise _Interruption
        self.planner.ledger.charge(compute_units=1)
        # Use only the two original feedback records, before seeing later demand.
        gap = round(
            fmean(
                row["case"]["demand"] - row["output"]["packed"]
                for row in request.context["feedback"]
            )
        )
        extras = (gap, gap // 2)
        self.planner.ctx.emit(
            "stage",
            "Compare covering the whole shortfall with covering half",
            f"Try adding {extras[0]} or {extras[1]} meals to each order count.",
            source="ReasoningResult.propose",
            usage=self.planner.usage(),
            disposition="proposed",
            evidence={"extra_meals": extras},
        )
        return ReasoningResult.propose(
            request=request,
            content={
                "hypotheses": [
                    {
                        "statement": f"Add {n} meals for walk-ins",
                        "causal_model": {"configuration": {"extra": n}},
                        "predictions": [{"error": "decrease"}],
                        "confidence": 0.6,
                    }
                    for n in extras
                ]
            },
        )


class _Reviewer:
    def __init__(self, planner: _Planner):
        self.planner = planner

    def review(self, action: Action) -> ActionResult:
        from librsi import CandidateReview, make_review_result, review_command_from_action

        self.planner.ctx.checkpoint()
        self.planner.ledger.charge(compute_units=1)
        command = review_command_from_action(action)
        errors = [
            m.value
            for m in command.evaluation.measurements
            if m.metric == "error" and m.target_snapshot == command.candidate.snapshot
        ]
        passed = (
            command.evaluation.disposition == "passed"
            and len(errors) == 2
            and max(errors) <= _MAX_ERROR
        )
        disposition = "accepted" if passed else "rejected"
        self.planner.ctx.emit(
            "decision",
            f"Independent rule review {disposition} the candidate",
            f"Require a passing comparison and no miss greater than {_MAX_ERROR} meals.",
            source="CandidateReview",
            usage=self.planner.usage(),
            disposition=disposition,
            evidence={
                "evaluation": command.evaluation.root,
                "candidate": command.candidate.snapshot.root,
                "checked_days": len(errors),
                "limit": _MAX_ERROR,
            },
        )
        return make_review_result(
            action=action,
            review=CandidateReview(
                review_id=f"{action.action_id}:review",
                reviewer_id=_REVIEWER,
                candidate=command.candidate,
                experiment=command.experiment,
                evaluation=command.evaluation,
                disposition=disposition,
                findings=("Daily error within allowance" if passed else "Error check failed",),
                lineage=(command.candidate.ref, command.experiment.ref, command.evaluation.ref),
            ),
        )


def run(ctx: Context) -> Outcome:
    from librsi import (
        AdaptiveLoop,
        LearningCase,
        LearningPolicy,
        LearningResult,
        LocalLearningStore,
        Metric,
    )
    from librsi.identity import digest
    from librsi.lifecycle import Lifecycle
    from librsi.longitudinal import EffectivenessPolicy, Observation
    from librsi.resources import Budget, Ledger

    ctx.checkpoint()
    planner = _Planner(
        ctx,
        Ledger(Budget(evaluations=26, compute_units=2, model_calls=0, tokens=0, max_cost_usd=0)),
    )
    directory, database = ctx.workdir / "profile", ctx.workdir / "service.sqlite"
    initial = {"extra": 0}

    def day(orders: int, walk_ins: int = 4) -> LearningCase:
        return LearningCase(f"day-{orders}", {"orders": orders, "demand": orders + walk_ins})

    def engine(store: LocalLearningStore, *, interrupt: bool = False) -> AdaptiveLoop:
        return AdaptiveLoop(
            store,
            adapter=planner,
            proposer=_Proposer(planner, interrupt),
            proposer_id="demand-v1",
            reviewer=_Reviewer(planner),
            reviewer_id=_REVIEWER,
            policy=LearningPolicy(
                objective="Reduce absolute meal count error",
                metric=Metric(metric_id="error", direction="decrease", unit="meal"),
                minimum_effect=0.5,
                max_feedback=2,
                max_cases=2,
                max_candidates=2,
                paired=True,
            ),
        )

    def learn(loop: AdaptiveLoop) -> LearningResult | None:
        return loop.learn(
            _PASS,
            shadow_cases=(day(24), day(27)),
            verification_cases=(day(15), day(33)),
            activate=True,
        )

    ctx.emit(
        "plan",
        "How many meals should the kitchen pack?",
        "Start with confirmed orders. After each day, compare the number packed with actual demand.",
        source="AdaptiveLoop.run_task",
        usage=planner.usage(),
        evidence={"daily_error_limit": _MAX_ERROR, "initial_extra": initial["extra"]},
    )
    with LocalLearningStore(directory, profile_id=_PROFILE, initial_configuration=initial) as store:
        loop = engine(store, interrupt=True)
        baseline = store.active
        feedback = [loop.run_task(day(i)) for i in (19, 32)]
        miss = fmean(item.value["value"] for item in feedback)
        plan = loop.preflight(activate=True)
        ctx.emit(
            "finding",
            f"Packing only confirmed orders missed {miss:g} meals per day",
            "Learn from two days of walk-ins. Interrupt once before generating proposals.",
            source="AdaptiveLoop.preflight",
            usage=planner.usage(),
            disposition="observed",
            evidence={
                "eligible": plan.eligible,
                "max_adapter_calls": plan.adapter_calls,
                "max_proposals": plan.proposer_calls,
                "max_reviews": plan.reviewer_calls,
                "baseline": baseline.root,
            },
            sample=_point("Original", miss, "baseline"),
            next_step="Reopen the saved pass and inspect the active revision.",
        )
        try:
            learn(loop)
        except _Interruption:
            pass
        else:
            raise RuntimeError("The demonstration did not reach the expected interruption.")
    with LocalLearningStore(directory, profile_id=_PROFILE) as store:
        if store.pending_pass != _PASS or store.active != baseline:
            raise RuntimeError("Interrupted learning did not preserve the original state.")
        ctx.emit(
            "checkpoint",
            "Recovered the pending pass after a simulated interruption",
            "The original configuration is intact. Resume using the two saved results.",
            source="LocalLearningStore.pending_pass",
            usage=planner.usage(),
            evidence={"pending": store.pending_pass, "active": store.active.root},
        )
        loop = engine(store)
        result = learn(loop)
        if result is None or not result.adopted or store.pending_pass is not None:
            raise RuntimeError("No verified candidate after resuming.")
        ctx.emit(
            "stage",
            "Check the completed learning record",
            source="AdaptiveLoop.history",
            usage=planner.usage(),
            evidence={"native": result.native.root},
        )
        report = loop.history(limit=1)[0].report()
        verification = next(c for c in report["criteria"] if c["stage"] == "verification")
        if report["verification_mode"] != "disjoint" or report["repeated_cases"]:
            raise RuntimeError("Verification must use fresh cases.")
        ctx.emit(
            "finding",
            "Independent days confirmed the improvement",
            f"Average error fell from {verification['baseline']:g} to {verification['candidate']:g} meals. "
            "The revision is active only in the research profile.",
            source="LearningAttempt.report",
            usage=planner.usage(),
            disposition="verified",
            sample=_point("Verification", verification["candidate"], "qualification"),
            evidence={
                "native": result.native.root,
                "revision": result.strategy_after.root,
                "verification": verification.to_dict(),
                "repeated": report["repeated_cases"],
                "mode": report["verification_mode"],
                "review": report["review"],
            },
            next_step="Reopen the profile and check the next task before local publication.",
        )
    with LocalLearningStore(directory, profile_id=_PROFILE) as store:
        task = engine(store).run_task(day(18))
        if task.target_snapshot != result.strategy_after:
            raise RuntimeError("The new task used the wrong strategy after restart.")
    ctx.checkpoint()
    policy = EffectivenessPolicy(max_age=30)
    with Lifecycle(database) as registry:
        prior = registry.initialize(_PROFILE, initial)
        ctx.checkpoint()
        active = registry.adopt(
            _PROFILE,
            expected=prior,
            configuration=result.strategy_after.state,
            result=result,
            context="orders",
            now=10,
            authorized=True,
            expected_head=registry.history(_PROFILE)[-1]["root"],
        )
        head = registry.history(_PROFILE)[-1]["root"]
        ctx.emit(
            "decision",
            f"The sandbox now packs {active['extra']} extra meals",
            "The host authorized the verified revision for this isolated serving registry.",
            source="Lifecycle.adopt",
            usage=planner.usage(),
            disposition="active",
            evidence={
                "head": head,
                "subject": registry.subject(_PROFILE),
                "next_task_revision": task.target_snapshot.root,
                "next_task_error": task.value["value"],
            },
        )
        # Same operating contract, changed demand. Check both configurations on
        # exactly the same two new days before making any fallback attestation.
        changed = (day(21, 0), day(40, 0))
        errors = [planner.evaluate(active, c).scalar for c in changed]
        fallback = [planner.evaluate(prior, c).scalar for c in changed]
        if max(errors) <= _MAX_ERROR or max(fallback) > _MAX_ERROR:
            raise RuntimeError("No measured failure with a safe fallback.")
        observation = Observation(
            evidence_id=digest([head, [c.record.root for c in changed], errors, fallback]),
            subject=registry.subject(_PROFILE),
            context="orders",
            observed_at=11,
            disposition="rejected",
            protected_failure=True,
        )
        ctx.checkpoint()
        advisory = registry.monitor(
            _PROFILE,
            observations=(observation,),
            policy=policy,
            now=11,
            context="orders",
            expected_head=head,
            fallback_checked=True,
            authorized=False,
        )
        reviewed = registry.history(_PROFILE)[-1]["root"]
        if advisory.action != "deactivate" or registry.active(_PROFILE) != active:
            raise RuntimeError("Advisory monitoring did not preserve serving authority.")
        ctx.emit(
            "finding",
            "Walk-ins stopped. The new plan now overproduces.",
            f"Average error rose to {fmean(errors):g} meals. The fallback missed {fmean(fallback):g}. "
            "Monitoring recommended withdrawal and left the serving plan unchanged.",
            source="Lifecycle.monitor",
            usage=planner.usage(),
            disposition="proposed",
            sample=_point("Demand shift", fmean(errors), "monitor"),
            evidence={
                "head": reviewed,
                "evidence": observation.evidence_id,
                "action": advisory.action,
                "reason": advisory.reason,
                "authorized": False,
                "active_extra": active["extra"],
                "days": len(changed),
                "mean_error": fmean(errors),
                "fallback_error": fmean(fallback),
            },
            next_step="Reopen the registry and authorize withdrawal against that exact review.",
        )
    with Lifecycle(database) as registry:
        ctx.checkpoint()
        decision = registry.monitor(
            _PROFILE,
            policy=policy,
            now=11,
            context="orders",
            expected_head=reviewed,
            authorized=True,
        )
        if decision != advisory or registry.active(_PROFILE) != prior:
            raise RuntimeError("The reviewed withdrawal did not restore the baseline.")
        ctx.emit(
            "decision",
            "Authorized withdrawal restored the original plan",
            "The verified research record remains available for inspection.",
            source="Lifecycle.monitor",
            usage=planner.usage(),
            disposition="withdrawn",
            evidence={
                "authorized": True,
                "reviewed_head": reviewed,
                "decision": decision.input_digest,
                "reason": decision.reason,
                "active_extra": prior["extra"],
            },
        )
    with Lifecycle(database) as registry:
        restored = registry.active(_PROFILE)
        final = planner.evaluate(restored, day(23, 0)).scalar
        last = registry.history(_PROFILE)[-1]
        if restored != prior or last["state"]["status"] != "inactive":
            raise RuntimeError("Serving state did not survive restart.")
        ctx.emit(
            "finding",
            "One more day confirmed recovery after restart",
            f"With no walk-ins, the restored plan missed {final:g} meals.",
            source="Lifecycle.active",
            usage=planner.usage(),
            disposition="observed",
            sample=_point("Restored", final, "monitor"),
            evidence={"head": last["root"], "active_extra": restored["extra"], "error": final},
            next_step="Require fresh verification before any new activation.",
        )
    return Outcome(
        title="The original plan is serving again",
        decision="withdrawn",
        summary=f"Adding {active['extra']} meals covered walk-ins. When demand changed, "
        f"the measured error exceeded {_MAX_ERROR} meals. The checked fallback survived restart.",
        limitation="Synthetic demand and a simulated interruption. Serving changes stay in a temporary registry.",
        next_step="Investigate a demand-sensitive plan on fresh cases before reactivation.",
        baseline=f"Packing confirmed orders left a shortfall of {miss:g} meals per day.",
        observed=f"Adding {active['extra']} meals left {verification['candidate']:g} mean error before the shift.",
        verified="Two fresh verification days, then two changed days with a paired fallback check",
        approved="Local activation followed by authorized withdrawal",
        active="Original plan restored",
        usage=planner.usage(),
        source="Lifecycle.history",
        evidence={
            "pass": _PASS,
            "native": result.native.root,
            "head": last["root"],
            "failure": observation.evidence_id,
            "serving_error": final,
        },
    )


DEMO = Demo(
    key="recovery",
    title="Recover a kitchen plan",
    capability="Learning and recovery",
    summary="Resume an interrupted investigation and roll back a plan when walk-ins stop.",
    objective="Reduce missed meals and withdraw a change if the daily error exceeds two.",
    method="Learn from feedback, reopen local stores and compare a fallback after demand changes.",
    constraints=("Independent verification", "Local authority only", "No external effects"),
    limits={"evaluations": 26, "compute_units": 2, "model_calls": 0, "tokens": 0, "cost_usd": 0},
    workload="Synthetic meal orders and measured serving decisions in a temporary registry",
    run=run,
)
