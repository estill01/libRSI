"""One read-only, logical account of a saved AdaptiveLoop pass."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from decimal import Decimal, localcontext
from typing import Any

from .._metering import ACCOUNTING, display
from ..comparison import SelectionDecision
from ..facade.learning import _winner
from ..facade.learning_history import _criteria
from ..facade.learning_reasoning import dispatch_marker, usage_scope
from ..facade.learning_records import STAGE_BINDING, LearningPolicy, binds_stage
from ..improvement import ImprovementResult
from ..records import Metric
from ._learning_proof import Proof
from ._learning_reader import PassReader
from ._native_receipts import receipt
from ._native_records import _meters, _Timeline
from .contracts import Document, require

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
        "Selection left open",
        "Several candidates reached the handoff. The policy did not identify a unique change.",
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


def _count(n: int, singular: str, plural: str | None = None) -> str:
    return f"{n} {singular if n == 1 else plural or singular + 's'}"


def _selection(p: Proof, child: Document) -> tuple[str, Document]:
    """Expose the saved full screen separately from the possibly narrowed handoff."""
    screen = p.screen
    evidence: Document = dict(
        stage="selection",
        child=child,
        selected=[],
        screen_root=None,
        handoff_root=None,
        rankings=[],
        winner=None,
        basis="pending",
        priorities=False,
        objective_order=[],
    )
    if not isinstance(screen, SelectionDecision):
        return "There is no bound training screen. A candidate cannot be inferred.", evidence

    # Restore the frozen policy for the same pure winner function used by AdaptiveLoop.
    fields = dict(p.policy)
    metrics = iter(p.metrics)
    fields["metric"] = next(metrics)
    for name in ("additional_objectives", "guardrails"):
        fields[name] = tuple((next(metrics), bound) for _, bound in fields.get(name, ()))
    policy = LearningPolicy(**fields)
    order = [p.ids.index(name) + 1 for name in policy.objective_priorities]
    choice = _winner(screen, policy)
    roots = {a.candidate_ref: a.batch.candidate.snapshot.root for a in screen.assessments}
    require(len(set(roots.values())) == len(screen.assessments), "Duplicated screened strategy")
    if p.investigation is not None:
        require(
            set(roots.values())
            == {root for root, status in p.status.items() if status == "supported"},
            "Screen differs from the supported investigation branches",
        )
    ranks = {r.assessment.candidate_ref: r.rank for r in screen.rankings}
    rankings = [
        dict(ordinal=p.groups[root], eligible=ref in ranks, rank=ranks.get(ref))
        for ref, root in roots.items()
    ]
    winner = p.groups[roots[choice]] if choice else None
    if not screen.selected:
        basis = "none-accepted"
        why = "No assessed candidate cleared all training requirements."
    elif len(screen.selected) == 1:
        basis = "sole-leader"
        why = (
            f"Candidate {winner} was the only eligible proposal."
            if len(ranks) == 1
            else f"Candidate {winner} alone ranked first using the lower bounds of favorable objective effects."
        )
    elif not policy.additional_objectives:
        basis = "stable-tie"
        why = (
            "The best lower bounds tied on the only objective. The smallest candidate reference "
            f"digest chose candidate {winner}. The tie-break shows no measured advantage."
        )
    elif not order:
        basis = "unresolved"
        why = "Several eligible candidates ranked first. The host supplied no objective priority order."
    else:
        basis = "priorities" if winner else "priority-tie"
        why = (
            "Comparing favorable lower bounds in objective order "
            + ", ".join(map(str, order))
            + (
                f" favored candidate {winner} at the first difference."
                if winner
                else " still left a tie for first place."
            )
        )
    evidence.update(
        screen_root=screen.root,
        rankings=rankings,
        winner=winner,
        basis=basis,
        priorities=bool(order),
        objective_order=order,
    )
    handoff = p.improvement.handoff if isinstance(p.improvement, ImprovementResult) else None
    if handoff:
        refs = handoff.selection.selected
        require(
            refs == ((choice,) if choice else screen.selected), "Handoff disagrees with screening"
        )
        evidence.update(
            selected=[
                roots[a.candidate_ref]
                for a in handoff.selection.assessments
                if a.candidate_ref in refs
            ],
            handoff_root=handoff.root,
        )
        why += f" {_count(len(refs), 'revision')} reached a handoff. It grants no application authority."
    else:
        why += " No handoff is bound to this pass."
    return why, evidence


def _sum(usage: Document, add: Mapping[str, Any]) -> None:
    with localcontext(ACCOUNTING):
        for name, value in _meters(add).items():
            previous = usage.get(name, 0)
            usage[name] = (
                max(previous, value)
                if name == "memory_mb"
                else display(Decimal(str(previous)) + Decimal(str(value)))
            )


class _Pass:
    def __init__(self, proof: Proof, handle: Callable[[str, str], str]) -> None:
        self.proof = proof
        self.row = proof.attempt
        self.timeline = _Timeline("AdaptiveLoop · checked history and saved comparisons")
        self.usage: Document = {}
        self.handle = handle
        self.calls = 0
        self.routes = 0
        self.consultations = 0
        self.incomplete = False
        self.sends = 0
        self.unknown = 0
        self.interrupted = False
        self.counted: set[str] = set()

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
            f"{_count(n, 'training case')}, {_count(len(history), 'prior attempt')} in context. "
            + (
                "This follow-up reuses its predecessor’s training cases."
                if previous
                else "The host supplied the scoring rule and case boundaries."
            ),
            dict(
                stage="inputs",
                input_root=row.inputs.root,
                measurement_binding=STAGE_BINDING if binds_stage(row.inputs) else "legacy",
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
        scope = usage_scope(action) if action is not None else None
        if state.pending_actions:
            key, expected = dispatch_marker(row.inputs, state.pending_actions[0], role)
            if (marker := proof.reader.cached(row.pass_id, key)) is not None:
                require(marker == expected, "Unbound reasoning dispatch")
                scope = "pending"
                self.interrupted = True
                self.unknown += 1
        extra: Document = {}
        if action is not None:
            self.calls += int(action.resource_usage.get("calls", 0))
            charge = action.metadata.get("reasoning_usage")
            if scope in {"legacy-account", "interrupted", "unattributed"}:
                self.unknown += 1
                self.interrupted |= scope == "interrupted"
            elif charge:
                _sum(self.usage, charge)
            if action.metadata.get("intelligence_incomplete"):
                self.incomplete = True
                self.unknown += int(scope == "invocation")
                extra["intelligence_incomplete"] = True
            if (advice := action.metadata.get("intelligence_receipt")) is not None:
                from ..intelligence.native import _covered

                # attempt() checked the entire closed vocabulary and the
                # action binding. Usage above includes this debit exactly once.
                covered = _covered(advice, charge or {})
                self.consultations += 1
                self.sends += int(advice["dispatched"])
                self.unknown += int(
                    scope == "invocation" and (advice["actual"] is None or not covered)
                )
                extra["intelligence"] = dict(
                    **advice,
                    receipt_root=action.metadata["intelligence_receipt_root"],
                    covered=covered,
                )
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
                    f"{_count(len(bill['attempts']), 'provider attempt')}. "
                    + (
                        "Usage is incomplete. A retained allowance can exceed the bill."
                        if uncertain
                        else "The receipt and its usage describe the same work."
                    ),
                    bill,
                )
        if result:
            title = (
                f"{_count(len(proof.candidates), 'hypothesis', 'hypotheses')} proposed"
                if generated
                else "Prior outcomes reviewed"
            )
            detail = (
                "The host checked the proposed settings. The experiments measure their effect."
                if generated
                else "The next proposal can use this reflection. Held-out observations stay outside its feedback."
            )
        else:
            title = "Hypothesis generation" if generated else "Reflection"
            detail = "No validated result. Consult the linked action for its state."
        if extra.get("intelligence_incomplete"):
            detail += (
                " No confirmed consultation receipt. Check the owner’s ledger before retrying."
            )
        elif (call := extra.get("intelligence")) is not None:
            if call["actual"] is None:
                detail += " The final charge is unknown. Recorded usage may include a full hold."
            elif not call["covered"]:
                detail += (
                    " The recorded debit falls short of the receipt. Reconcile the host account."
                )
            elif not call["dispatched"]:
                detail += " No question was sent."
            elif not result:
                detail += " The reported charge still applies."
        if scope == "legacy-account":
            detail += " The historical account can include earlier work. Its balance is excluded from this pass."
        elif scope == "unattributed":
            detail += " Ledger charges could not be assigned to this invocation."
        elif scope == "interrupted":
            detail = "A dispatch was saved without its result. The call and cost are unknown. Check with the host before new work."
        elif scope == "pending":
            detail = "A metered action is pending. The runtime has no reply yet. Check with the host before retrying."
        self.add(
            "finding",
            title,
            detail,
            dict(
                stage=role,
                reasoning_usage_scope=scope,
                **extra,
                child=self.child(suffix),
                action_status=None if action is None else action.disposition,
                failure_class=action.failure.classification if action and action.failure else None,
                result_root=result.root if result else None,
                request_root=action.action.input_refs[0].root if action else None,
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
                    f"{_count(scores['failed'], 'measurement failure')}. This is a development signal.",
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
                    dict(ordinal=i, status=p.status.get(root), **p.signals.get(root, {}))
                    for root, i in p.groups.items()
                ],
            ),
        )
        if isinstance(p.screen, SelectionDecision):
            for item in p.screen.assessments:
                for criterion in _criteria("training", item):
                    self.criterion(criterion)
        improvement = self.child("improvement")
        if improvement or p.screen:
            why, evidence = _selection(p, improvement)
            self.add("finding", "Selection and handoff", why, evidence)

    def _count_gate(self, stage: str) -> None:
        self.counted.add(stage)
        self.usage["adapter_calls"] = len(self.row.measurements) + sum(
            len(self.proof.measurements[s]) for s in self.counted
        )

    def criterion(self, criterion: Mapping[str, Any]) -> None:
        p = self.proof
        stage = criterion["stage"]
        if stage != "training":
            self._count_gate(stage)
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

    def _gate(self, stage: str, criteria: tuple[Mapping[str, Any], ...]) -> None:
        for criterion in criteria:
            if criterion["stage"] == stage:
                self.criterion(criterion)
        if calls := self.proof.incomplete.get(stage):
            self._count_gate(stage)
            self.add(
                "experiment",
                f"{_STAGES[stage]} · saved calls",
                f"{calls['successful']} successful and {calls['failed']} failed out of "
                f"{calls['expected']} planned adapter calls. No assessment is bound to the pass."
                + (
                    " A stored verifier failure was reconciled against the original action."
                    if calls.get("reconciled")
                    else ""
                ),
                calls,
            )

    def gates(self) -> None:
        p = self.proof
        criteria = self.row.report()["criteria"]
        self._gate("historical", criteria)
        self._gate("forward-shadow", criteria)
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
        self._gate("verification", criteria)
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
        planned = record["planned_repeated_cases"]
        repeat = p.repeated_cases
        verification = record["verification"]
        failures = sum(r.kind == "learning.measurement-failure" for r in self.row.measurements)
        summary = dict(
            workflow="learning",
            reason=code,
            pending=pending,
            sequence=self.row.sequence,
            input_root=self.row.inputs.root,
            result_root=p.native.root if p.native else None,
            hypotheses=len(p.candidates),
            training_measurements=len(self.row.measurements),
            training_failures=failures,
            adapter_failures=failures + sum(row["failed"] for row in p.incomplete.values()),
            reasoning_calls=None if self.interrupted else self.calls,
            model_receipts=self.routes,
            **({"intelligence_receipts": self.consultations} if self.consultations else {}),
            provider_attempts=None if self.interrupted or self.incomplete else self.sends,
            unknown_charges=self.unknown,
            reflected=self.row.reflection is not None,
            independent_review=p.review.disposition if p.review else None,
            activation_requested=record["activation_requested"],
            verification=verification,
            planned_repeated_cases=planned,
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
            "Adapter counts cover saved measurements and failures. Unsaved calls are unknown. "
            "Reasoning charges exclude unmetered work. "
            "Host records do not authenticate an external invoice."
        )
        if not binds_stage(self.row.inputs):
            limitation += " Legacy measurements lack a stage in their identity. Matching scores on repeated cases cannot establish separate calls."
        if self.calls > self.routes + self.consultations:
            limitation += " At least one backend invocation has no model receipt."
        if self.unknown:
            limitation += " Unknown usage can retain a full allowance."
        if self.interrupted:
            limitation += " A metered action lacks a confirmed result. Reconcile with the host before further work."
        if repeat:
            limitation += f" Verification repeated {_count(repeat, 'shadow case')}."
        if planned and p.measurements.get("verification"):
            limitation += " Repeats count successful baseline and candidate pairs in both panels."
        elif planned:
            limitation += " Panel overlap was planned. No verification measurements are recorded."
        next_step = (
            "Check outstanding effects with the host before resuming."
            if pending
            else "Confirm the host’s current strategy and monitor new cases."
            if result and result.adopted
            else "Review the shadow evidence before authorizing a separate application and verification."
            if code == "activation-disabled"
            else "Inspect the failed or withheld gate before scheduling more work."
        )
        verified = ""
        if verification:
            verified = (
                f"{verification} · {_count(repeat, 'repeated shadow case')}"
                if planned
                else f"{verification} · distinct panel"
                if p.config.get("verification_mode") == "disjoint"
                else f"{verification} · panel independence unknown"
            )
        return self.timeline.finish(
            {"candidate_limit": p.policy["max_candidates"]},
            limitation,
            next_step,
            baseline=f"Strategy {p.baseline.root[:12]}",
            observed=f"{len(p.candidates)} proposed · {_count(len(self.row.measurements), 'training record')}",
            verified=verified,
            approved="Application approval recorded" if p.rsi and p.rsi.approval else "",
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
