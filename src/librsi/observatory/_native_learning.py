"""One read-only, logical account of a saved AdaptiveLoop pass."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

from ..comparison import SelectionDecision
from ..facade.learning_history import _criteria
from ..improvement import ImprovementResult
from ..records import Metric
from ._learning_proof import Proof
from ._learning_reader import PassReader
from ._native_receipts import receipt
from ._native_records import _meters, _Timeline
from .contracts import Document

_STAGES = {
    "training": "Training comparison",
    "historical": "Historical check",
    "forward-shadow": "Shadow check",
    "verification": "After application",
}
_TITLES = {
    "pending": (
        "Waiting for the host",
        "No terminal result is bound. An outstanding action may have had an effect.",
    ),
    "verified": (
        "Change verified at pass end",
        "The host applied the selected strategy and the recorded verification passed.",
    ),
    "rolled-back": (
        "Previous strategy restored",
        "The host applied a change, then restored the baseline after verification.",
    ),
    "failed": (
        "Investigation failed",
        "Inspect the failed stage. There is no evidence of adoption.",
    ),
    "no-supported-revision": (
        "No supported revision",
        "The investigation did not support taking any proposal into comparative selection.",
    ),
    "no-useful-improvement": (
        "No candidate cleared selection",
        "The measured signal did not satisfy the full selection policy.",
    ),
    "pareto": (
        "Trade-off left open",
        "The passing candidates require a choice between objectives. There is no unique change.",
    ),
    "governance-rejected": (
        "Change rejected",
        "A governance gate withheld the change. Training evidence alone is insufficient.",
    ),
    "governance-failed": (
        "Governance did not finish",
        "A required check failed to complete. Do not assume approval.",
    ),
    "application-failed": (
        "Application failed",
        "Reconcile the host effect before attempting another change.",
    ),
    "activation-disabled": (
        "Evaluation only",
        "The host did not request activation. The prior strategy was retained.",
    ),
}


def _metric(metric: Metric, index: int) -> str:
    return ("Guardrail" if metric.role == "guardrail" else "Objective") + f" {index}"


def _point(metric: Metric, index: int, phase: str, label: str, value: float) -> Document:
    return dict(
        label=label,
        value=value,
        metric=_metric(metric, index),
        direction="min" if metric.direction == "decrease" else "max",
        phase=phase,
        unit="",
    )


def _score(value: float | None) -> str:
    return "unknown" if value is None else f"{value:.6g}"


def _sum(usage: Document, add: Mapping[str, Any]) -> None:
    for name, value in _meters(add).items():
        usage[name] = float(Decimal(str(usage.get(name, 0))) + Decimal(str(value)))


class _Pass:
    def __init__(self, proof: Proof, handle: Callable[[str, str], str]) -> None:
        self.proof = proof
        self.row = proof.attempt
        self.timeline = _Timeline("AdaptiveLoop · checked history and saved comparisons")
        self.usage: Document = {}
        self.handle = handle
        self.calls = 0
        self.routes = 0
        self.sends = 0
        self.unknown = 0
        self.completed: set[str] = set()

    def child(self, name: str) -> Document:
        key = f"{self.row.pass_id}:{name}"
        if run := self.proof.reader.runs.get(key):
            return dict(
                journal=self.handle("runtime", key),
                run_root=run.run.root,
                state_root=run.root,
                status=run.status,
                actions=len(run.results),
                pending=len(run.pending_actions),
            )
        return {}

    def add(
        self, kind: str, title: str, detail: str, evidence: Document, sample: Document | None = None
    ) -> None:
        self.timeline.add(
            kind, title, detail, "active", evidence=evidence, sample=sample, usage=self.usage
        )

    def inputs(self) -> None:
        proof, row = self.proof, self.row
        previous = proof.previous
        value = row.inputs.value
        history = value.get("history", ())
        n = len(proof.cases["training"])
        mode = proof.config.get("verification_mode")
        primary = proof.metrics[0]
        direction = "Reduce" if primary.direction == "decrease" else "Increase"
        self.add(
            "plan",
            f"Pass {row.sequence} · inputs fixed" if row.sequence else "Pass inputs fixed",
            f"{direction} the primary score by at least {_score(proof.policy['minimum_effect'])}. "
            f"{n} training cases, {len(history)} prior attempts in context. "
            + (
                "This follow-up reuses its predecessor’s training cases."
                if previous
                else "The host supplied the scoring rule and case boundaries."
            ),
            dict(
                stage="inputs",
                input_root=row.inputs.root,
                baseline_root=proof.baseline.root,
                sequence=row.sequence,
                follow_up_depth=value.get("follow_up_depth"),
                predecessor=None
                if previous is None
                else self.handle("learning", previous.value["pass_id"]),
                predecessor_input=None if previous is None else previous.root,
                history_count=len(history),
                feedback_count=len(value["feedback"]),
                training=n,
                shadow=len(proof.cases["shadow"]),
                verification=len(proof.cases["verification"]),
                verification_mode=mode if mode in {"repeat", "disjoint"} else "legacy",
                activation_requested=proof.config["activate"],
                min_effect=proof.policy["minimum_effect"],
                candidate_limit=proof.policy["max_candidates"],
                direction=primary.direction,
                metric_root=primary.root,
                objectives=sum(m.role == "objective" for m in proof.metrics),
                guardrails=sum(m.role == "guardrail" for m in proof.metrics),
            ),
        )

    def reasoning(self, suffix: str, role: str) -> None:
        proof, row = self.proof, self.row
        state = proof.reader.runs.get(f"{row.pass_id}:{suffix}")
        if state is None:
            return
        generated = role == "hypothesis-generation"
        result = row.proposal if generated else row.reflection
        action = state.results[-1] if state.results else None
        if action is not None:
            self.calls += int(action.resource_usage.get("calls", 0))
            if charge := action.metadata.get("reasoning_usage"):
                _sum(self.usage, charge)
            if (bill := receipt(action, role)) is not None:
                self.routes += 1
                self.sends += len(bill["attempts"])
                uncertain = sum(
                    "unknown" in (a["cost_source"], a["token_source"]) for a in bill["attempts"]
                )
                self.unknown += uncertain
                self.add(
                    "routing",
                    "Model routing · " + role.replace("-", " "),
                    f"{len(bill['attempts'])} provider attempts. "
                    + (
                        "Usage is incomplete. A retained allowance can exceed the bill."
                        if uncertain
                        else "The receipt and its usage describe the same work."
                    ),
                    bill,
                )
        if result:
            title = (
                f"{len(proof.candidates)} hypotheses proposed"
                if generated
                else "Prior outcomes reviewed"
            )
            detail = (
                "The host validated distinct candidate configurations. Testing determines whether they work."
                if generated
                else "The next proposal can use this reflection. Held-out observations stay outside its feedback."
            )
        else:
            title = "Hypothesis generation" if generated else "Reflection"
            detail = "No validated result. Consult the linked action for its state."
        self.add(
            "finding",
            title,
            detail,
            dict(
                stage=role,
                child=self.child(suffix),
                action_status=None if action is None else action.disposition,
                failure_class=action.failure.classification if action and action.failure else None,
                result_root=result.root if result else None,
                request_root=result.request.root if result else None,
                model_evidence=bool(action and action.metadata.get("model_receipt")),
                uses_reflection=bool(
                    generated
                    and result
                    and row.reflection
                    and row.reflection.ref in result.request.input_refs
                ),
                candidate_roots=[c.root for c in proof.candidates] if generated and result else [],
            ),
        )

    def training(self) -> None:
        p = self.proof
        if not self.row.measurements and not self.child("investigate"):
            return
        self.usage["adapter_calls"] = len(self.row.measurements)
        for ordinal, snapshot in enumerate((p.baseline, *p.candidates)):
            label = f"Candidate {ordinal}" if ordinal else "Baseline"
            for index, (metric, scores) in enumerate(
                zip(p.metrics, p.training_scores(snapshot), strict=True), 1
            ):
                mean = scores["mean"]
                self.add(
                    "experiment",
                    f"{label} · {_metric(metric, index)}",
                    f"Training mean {_score(mean)} over {scores['successful']} of {scores['expected']} cases. "
                    f"{scores['failed']} measurement failures. This is a development signal.",
                    dict(
                        stage="training-scores",
                        ordinal=ordinal,
                        direction=metric.direction,
                        **scores,
                    ),
                    _point(metric, index, "candidate" if ordinal else "baseline", label, mean)
                    if mean is not None
                    else None,
                )
        self.add(
            "finding",
            "Investigation evidence",
            "The investigation looks for support. The later comparison checks minimum effects and guardrails.",
            dict(
                stage="investigation",
                child=self.child("investigate"),
                supported=sum(v == "supported" for v in p.status.values()),
                hypotheses=[
                    dict(ordinal=i, status=p.status.get(root)) for root, i in p.groups.items()
                ],
            ),
        )
        if isinstance(p.screen, SelectionDecision):
            for item in p.screen.assessments:
                for criterion in _criteria("training", item):
                    self.criterion(criterion)
        if improvement := self.child("improvement"):
            accepted: list[str] = []
            if isinstance(p.improvement, ImprovementResult) and p.improvement.handoff:
                selection = p.improvement.handoff.selection
                accepted = [
                    a.batch.candidate.snapshot.root
                    for a in selection.assessments
                    if a.candidate_ref in selection.selected
                ]
            self.add(
                "finding",
                "Selection and handoff",
                f"{len(accepted)} revisions reached a handoff. A handoff alone cannot change the host.",
                dict(
                    stage="selection",
                    child=improvement,
                    selected=accepted,
                    screen_root=p.screen.root if p.screen else None,
                    priorities=bool(p.policy.get("objective_priorities")),
                ),
            )

    def criterion(self, criterion: Mapping[str, Any]) -> None:
        p = self.proof
        stage = criterion["stage"]
        self.completed.add(stage)
        if stage != "training":
            self.usage["adapter_calls"] = len(self.row.measurements) + sum(
                len(p.measurements[s]) for s in self.completed if s != "training"
            )
        idx = p.ids.index(criterion["metric"])
        metric = p.metrics[idx]
        number = p.groups[criterion["candidate_root"]]
        baseline, candidate = criterion["baseline"], criterion["candidate"]
        detail = (
            f"{_metric(metric, idx + 1)} moved from {_score(baseline)} to {_score(candidate)}. "
            f"Favorable effect interval [{_score(criterion['effect_lower'])}, {_score(criterion['effect_upper'])}] "
            f"against a threshold of {_score(criterion['threshold'])}."
        )
        if stage == "historical":
            detail += " This check uses the training cases."
        if stage == "verification" and self.proof.config.get("verification_mode") == "repeat":
            detail += " Shadow cases were reused."
        self.add(
            "experiment",
            f"{_STAGES[stage]} · Candidate {number} · {criterion['decision']}",
            detail,
            {
                key: criterion[key]
                for key in (
                    "stage",
                    "candidate_root",
                    "baseline",
                    "candidate",
                    "method",
                    "units",
                    "effect_lower",
                    "effect_upper",
                    "threshold",
                    "wins",
                    "ties",
                    "losses",
                    "decision",
                )
            }
            | dict(
                ordinal=number,
                metric_index=idx + 1,
                metric_root=metric.root,
                direction=metric.direction,
                role=metric.role,
            ),
            _point(metric, idx + 1, "qualification", _STAGES[stage], candidate)
            if stage in {"verification", "forward-shadow"} and candidate is not None
            else None,
        )

    def gates(self) -> None:
        p = self.proof
        criteria = self.row.report()["criteria"]
        for criterion in criteria:
            if criterion["stage"] in {"historical", "forward-shadow"}:
                self.criterion(criterion)
        if governance := self.child("governance"):
            review = p.review
            decision = p.rsi.governance.disposition if p.rsi else None
            self.add(
                "finding",
                f"Governance · {decision or 'unresolved'}",
                (
                    "An independent reviewer " + review.disposition + " the shadow evaluation. "
                    if review
                    else "No independent review result is bound. "
                )
                + "An approval is distinct from an applied change.",
                dict(
                    stage="governance",
                    child=governance,
                    independent_review=review.disposition if review else None,
                    review_root=review.root if review else None,
                    decision=decision,
                    approval_root=p.rsi.approval.root if p.rsi and p.rsi.approval else None,
                ),
            )
        if p.application is not None and p.application.application is not None:
            self.add(
                "stage",
                "Strategy applied",
                "The host recorded an effect. Verification and any rollback follow this receipt.",
                dict(
                    stage="application",
                    applied_root=p.application.application.produced_snapshot.root,
                    application_root=p.application.application.root,
                ),
            )
        for criterion in criteria:
            if criterion["stage"] == "verification":
                self.criterion(criterion)
        if activation := self.child("activation:application"):
            app = p.application
            self.add(
                "checkpoint",
                "Application and verification",
                "The applied revision was rolled back."
                if app and app.rollback
                else "Read the verification and resulting strategy together. No rollback is recorded here.",
                dict(
                    stage="effect",
                    child=activation,
                    verification=app.verification.disposition if app and app.verification else None,
                    rollback_root=app.rollback.root if app and app.rollback else None,
                ),
            )

    def finish(self) -> Document:
        p = self.proof
        record = self.row.report()
        result = self.row.result
        pending = p.reader.state["pending_pass"] == self.row.pass_id
        code = self.row.disposition
        title, detail = _TITLES.get(
            code, ("Learning pass ended", "Consult the host for this native disposition.")
        )
        final = result.strategy_after if result else None
        if pending and result:
            title, detail = (
                "Finalization pending",
                "A result is saved. The host has not cleared this pass.",
            )
        repeat = record["repeated_cases"]
        verification = record["verification"]
        summary = dict(
            workflow="learning",
            reason=code,
            pending=pending,
            sequence=self.row.sequence,
            input_root=self.row.inputs.root,
            result_root=p.native.root if p.native else None,
            hypotheses=len(p.candidates),
            training_measurements=len(self.row.measurements),
            training_failures=sum(
                r.kind == "learning.measurement-failure" for r in self.row.measurements
            ),
            reasoning_calls=self.calls,
            model_receipts=self.routes,
            provider_attempts=self.sends,
            unknown_charges=self.unknown,
            reflected=self.row.reflection is not None,
            independent_review=p.review.disposition if p.review else None,
            activation_requested=record["activation_requested"],
            verification=verification,
            repeated_cases=repeat,
            rolled_back=record["rolled_back"],
            active_changed=record["active_changed"] if not pending else None,
            baseline_root=p.baseline.root,
            after_root=final.root if final and not pending else None,
            historical_only=True,
        )
        self.timeline.add(
            "decision" if not pending else "checkpoint",
            title,
            detail,
            "waiting" if pending else "completed",
            disposition="pending" if pending else code,
            evidence=dict(decision=summary),
            usage=self.usage,
        )
        limitation = (
            "This is a logical reconstruction. Strategy state is historical. "
            "Adapter counts cover saved comparisons and training. Reasoning charges exclude unmetered work. "
            "Host records do not authenticate an external invoice."
        )
        if self.calls > self.routes:
            limitation += " At least one backend invocation has no model receipt."
        if self.unknown:
            limitation += " Unknown usage can retain a full allowance."
        if verification and repeat:
            limitation += f" Verification repeated {repeat} shadow cases."
        next_step = (
            "Check outstanding effects with the host before resuming."
            if pending
            else "Confirm the host’s current strategy and monitor new cases."
            if result and result.adopted
            else "Inspect the failed or withheld gate before scheduling more work."
        )
        verified = ""
        if verification:
            verified = (
                f"{verification} · {repeat} repeated shadow cases"
                if repeat
                else f"{verification} · distinct panel"
                if p.config.get("verification_mode") == "disjoint"
                else f"{verification} · panel independence unknown"
            )
        return self.timeline.finish(
            {"candidate_limit": p.policy["max_candidates"]},
            limitation,
            next_step,
            baseline=f"Strategy {p.baseline.root[:12]}",
            observed=f"{len(p.candidates)} proposed · {len(self.row.measurements)} training records",
            verified=verified,
            approved=p.rsi.governance.disposition if p.rsi else "",
            active=f"{final.root[:12]} at pass end · current state unknown"
            if final and not pending
            else "",
        )


def learning(reader: PassReader, key: str, handle: Callable[[str, str], str]) -> Document:
    """Use only public aggregates. Hold terminal information until the final step."""
    view = _Pass(Proof(reader, key), handle)
    view.inputs()
    view.reasoning("reflection", "reflection")
    view.reasoning("ideas", "hypothesis-generation")
    view.training()
    view.gates()
    return view.finish()
