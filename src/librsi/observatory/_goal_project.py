"""Read-only project suggestions and an authorized isolated selector comparison."""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..intake import IntakeNeedsInformation
from ._goal_run import historical
from .contracts import Context, Document, Outcome, digest, require

if TYPE_CHECKING:
    from ..discovery.client import Discovery
    from ..discovery.project import Project

TARGET = dict(
    id="project",
    title="Local workspace",
    mode="live",
    max_units=10,
    reflect=False,
    summary="Check a Python integer-list selector against trusted literal tests in an isolated Linux worker.",
    example="Reduce comparisons. Preserve existing behavior.",
)


def describe(path: Path) -> Document:
    """Only static, library-authored reasons and counts may leave the host."""
    from ..tuning import workspace

    try:
        inventory = workspace(path)
    except (OSError, ValueError):
        return dict(
            opportunities=0,
            kinds=[],
            suggestions=[],
            notes=["Select a smaller, readable directory or register an explicit host target."],
        )
    hints = inventory.opportunities
    return dict(
        opportunities=len(hints),
        kinds=sorted({item["kind"] for item in hints}),
        suggestions=[
            dict(kind=item["kind"], reason=item["reason"], line=item.get("line"), unit=item["unit"])
            for item in hints[:6]
        ],
        notes=[
            "No application code ran. A suggestion needs registered tests or a measurement adapter.",
        ],
    )


@dataclass(frozen=True)
class ProjectPlan:
    project: Project
    root: str
    summary: str

    def describe(self) -> Document:
        return dict(
            objective=(
                f"Reduce integer comparisons per call with a single scan using {self.project.algorithm}. "
                "Preserve every tested answer."
            ),
            measurements=["Mean integer comparisons per call", "Fraction matching literal tests"],
            constraints=["Every tested answer must match.", "No edits or deployment."],
            alternatives=["Current full sort", f"Single pass using {self.project.algorithm}"],
            permissions=[
                "Inspect the authorized project",
                "Evaluate in isolated Linux subprocesses",
                "Retain local evidence",
            ],
            strategy=(
                "Check for fresh test groups at launch. Repeat the baseline, search, confirm, verify "
                "and audit on separate groups. Previously used evidence can stop this study."
            ),
            workload=f"{len(self.project.expected)} supplied test cases across at most 10 local panel evaluations.",
        )


def prepare(directory: Path, path: Path, goal: str, limit: int) -> ProjectPlan:
    from ..discovery.client import Discovery
    from ..discovery.project import Project, read_project

    if limit < 10:
        raise IntakeNeedsInformation("Can you authorize 10 local panel evaluations?")
    try:
        project = read_project(path)
    except (OSError, ValueError, RuntimeError):
        raise IntakeNeedsInformation(
            "Can the host supply a readable, bounded Linux project or a measurement adapter?"
        ) from None
    if not isinstance(project, Project):
        questions = [
            "Can the host supply parseable Python source?"
            if q.startswith("Which compatible parser")
            else q
            for q in project.questions[:3]
        ]
        raise IntakeNeedsInformation(
            *questions, "For other applications, can you register a host scoring adapter?"
        )
    client = Discovery(directory, {"project": project.bind()})
    preview = client.preview("project", goal)
    if not preview["ready"]:
        raise IntakeNeedsInformation(
            "Should the selector reduce integer comparisons while preserving every tested answer?"
        )
    require(preview["caps"] == {"evaluations": 10, "dollars": 0}, "Project grant changed")
    return ProjectPlan(project, preview["root"], preview["summary"])


class _ProjectChanged(BaseException):
    """Unwind a dispatch with a meter checkpoint, without scoring stale work."""


def _cancel(client: Discovery, request_id: str, panels: int) -> None:
    """Cancel the native session and close only a known local panel invoice.

    This adapter runs synchronous local work with a fixed unit charge per
    panel. An interrupted callback leaves a durable minimum in SessionStore.
    The minimum alone cannot settle unknown costs, so check it against the
    independently counted attempts and already settled receipts.
    """
    report = client.cancel("project", request_id)
    pending = [r for r in report["receipts"] if r["status"] == "dispatched"]
    if len(pending) != 1:
        return
    receipt = pending[0]
    due = panels - report["spent"]["evaluations"]
    minimum = receipt.get("minimum", {})
    if (
        0 < due <= receipt["maximum"]["evaluations"]
        and set(minimum) <= {"evaluations", "dollars"}
        and minimum.get("evaluations") == due
        and minimum.get("dollars", 0) == 0
        and receipt["maximum"]["dollars"] == 0
    ):
        client.reconcile(
            "project",
            request_id,
            action_id=receipt["action_id"],
            actual={"evaluations": due, "dollars": 0},
        )


def investigate(ctx: Context, directory: Path, plan: ProjectPlan, goal: str) -> Outcome:
    from ..discovery.client import Discovery
    from ..discovery.isolation import IsolatedPython

    panels = 0
    stale = False

    def current() -> bool:
        nonlocal stale
        if not stale and target.recheck is not None:
            try:
                target.recheck()
            except Exception:
                stale = True
        return not stale

    class Observed(IsolatedPython):
        """The native project charges one evaluation before entering this runner."""

        def run(
            self,
            source: str,
            payload: Any,
            *,
            entry: str = "main",
            cancel: threading.Event | None = None,
        ) -> Any:
            nonlocal panels
            panels += 1
            launched = False
            try:
                ctx.checkpoint()
                # Project.evaluate checked the source before charging. A pause
                # at this boundary may have outlived that observation.
                if not current():
                    raise _ProjectChanged
                launched = True
                measured = super().run(source, payload, entry=entry, cancel=cancel)
            finally:
                ctx.emit(
                    "experiment",
                    f"Isolated panel {panels} of at most 10",
                    "One charged test group. Independent checks determine the final result."
                    if launched
                    else "One panel attempt was charged before execution stopped.",
                    source="Project.evaluate",
                    usage={"evaluations": panels, "compute_units": panels},
                )
            # Never accept measurements after a paused or in-flight source change.
            if not current():
                raise _ProjectChanged
            return measured

    target = replace(plan.project, runner=Observed(**vars(plan.project.runner))).bind()
    client = Discovery(directory, {"project": target})
    ctx.emit(
        "plan",
        "Compare the selector against a single scan",
        plan.summary,
        source="Discovery.preview",
        evidence={"plan": plan.root},
    )
    request_id = digest(ctx.run_id)
    try:
        report = client.run("project", goal, request_id=request_id, plan_root=plan.root)
    except BaseException as interrupted:
        # Cooperative stops unwind through the active native dispatch. The
        # worker has exited and its meter floor has now been checkpointed.
        if panels and not isinstance(interrupted, Exception):
            _cancel(client, request_id, panels)
        if not isinstance(interrupted, _ProjectChanged):
            raise
        report = client.report("project", request_id)
    spent = report["spent"]
    n = spent["evaluations"]
    require(panels <= n <= 10 and spent["dollars"] == 0, "Project accounting mismatch")
    usage = dict(evaluations=n, compute_units=n, cost_usd=0, model_calls=0, tokens=0)
    evidence = dict(
        outcome_root=report["outcome_root"],
        plan=plan.root,
        reason=report["reason"],
        audit_supported=report["audit_supported"],
        current=report["recommendation_current"],
    )
    passed = bool(
        report["audit_supported"] and report["recommendation_current"] and report["recommended"]
    )
    text = "No new independently verified candidate. Check the test groups and any earlier reservations."
    if n == 0 and report["reason"] == "inadequate_evidence":
        text = (
            "The study stopped before scoring because independent evidence was unavailable. "
            "Check whether an earlier study used these test groups and supply fresh cases."
        )
    # Discovery.review describes the best verification panel. The final audit
    # is a separate check, possibly with a different result or no measurements.
    verification = report["review"].get("measured") or {}
    audit = (report.get("audit") or {}).get("metrics") or {}
    sentences = []
    for stage, readings, source in (
        ("Verification", verification, "Discovery.review"),
        ("Audit", audit, "Discovery.audit"),
    ):
        if "comparisons" not in readings or "behavior" not in readings:
            continue
        item = readings["comparisons"]
        answers = readings["behavior"]
        for role, label in (("baseline", "Full sort"), ("candidate", "Single scan")):
            ctx.emit(
                "experiment",
                f"{stage} · {label}",
                f"Mean comparisons across {item['count']} cases. Matched {answers[role]:.2%} of tested answers.",
                source=source,
                evidence=dict(panel=stage, role=role, count=item["count"], behavior=answers[role]),
                sample=dict(
                    label=f"{label} · {stage.lower()}",
                    metric="Comparisons",
                    unit="per call",
                    value=item[role],
                    phase="qualification",
                    direction="min",
                ),
            )
        sentences.append(
            f"{stage} on {item['count']} cases measured {item['baseline']:.6g} vs. "
            f"{item['candidate']:.6g} comparisons per call with {answers['candidate']:.2%} of answers matching."
        )
        panel = dict(
            baseline=item["baseline"],
            candidate=item["candidate"],
            count=item["count"],
            behavior=answers["candidate"],
        )
        if stage == "Verification":
            evidence.update(panel)
        else:
            evidence["audit"] = panel
    if sentences:
        text = " ".join(sentences)
    if not current():
        evidence["current"] = False
        passed = False
        text = "The registered project changed or became unavailable. Inspect the current source."
    decision = "qualified" if passed else "hold"
    title = (
        f"Single scan using {plan.project.algorithm} passed audit"
        if passed
        else "Keep the current selector"
    )
    limitation = "Comparison counts cover the supplied literal tests. Timing and broader equivalence remain unknown."
    ctx.emit(
        "finding",
        title,
        text,
        source="Discovery.review",
        evidence=evidence,
        usage=usage,
        disposition=decision,
        limitation=limitation,
    )
    result = Outcome(
        title=title,
        summary=text,
        decision=decision,
        limitation=limitation,
        next_step="Review the test scope and provide new independent cases before another investigation.",
        baseline="Full sort",
        observed=text,
        verified="Independent audit passed." if passed else "No verified improvement.",
        approved="Proposal only." if passed else "No change authorized.",
        active="Source files unchanged.",
        usage=usage,
        evidence=evidence,
        source="Discovery",
    )
    if not current():
        return historical(ctx, replace(result, evidence={**evidence, "current": False}))
    return result
