"""Read-only project suggestions and an authorized isolated selector comparison."""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..intake import IntakeNeedsInformation
from .contracts import Context, Document, Outcome, digest, require

if TYPE_CHECKING:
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
            "Static suggestions require registered tests or a measurement adapter.",
            f"Found {len(hints)} possible measurement sites. No application code ran.",
        ],
    )


@dataclass(frozen=True)
class ProjectPlan:
    project: Project
    root: str
    summary: str

    def describe(self) -> Document:
        return dict(
            objective=self.summary,
            measurements=["Mean integer comparisons per call", "Fraction matching literal tests"],
            constraints=["Every tested answer must match.", "No edits or deployment."],
            alternatives=["Current full sort", f"Single pass using {self.project.algorithm}"],
            permissions=[
                "Inspect the authorized project",
                "Evaluate in isolated Linux subprocesses",
                "Retain local evidence",
            ],
            strategy="Repeat the baseline, search, confirm, verify and audit using separate test groups.",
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


def investigate(ctx: Context, directory: Path, plan: ProjectPlan, goal: str) -> Outcome:
    from ..discovery.client import Discovery
    from ..discovery.isolation import IsolatedPython

    panels = 0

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
            ctx.checkpoint()
            panels += 1
            try:
                return super().run(source, payload, entry=entry, cancel=cancel)
            finally:
                ctx.emit(
                    "experiment",
                    f"Isolated panel {panels} of at most 10",
                    "One charged test group. Independent checks determine the final result.",
                    source="Project.evaluate",
                    usage={"evaluations": panels, "compute_units": panels},
                )

    target = replace(plan.project, runner=Observed(**vars(plan.project.runner))).bind()
    client = Discovery(directory, {"project": target})
    ctx.emit(
        "plan",
        "Compare the selector against a single scan",
        plan.summary,
        source="Discovery.preview",
        evidence={"plan": plan.root},
    )
    report = client.run("project", goal, request_id=digest(ctx.run_id), plan_root=plan.root)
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
    measured = report["review"].get("measured") or {}
    text = "No new independently verified candidate. Check the test groups and any earlier reservations."
    if "comparisons" in measured and "behavior" in measured:
        item = measured["comparisons"]
        for role in ("baseline", "candidate"):
            ctx.emit(
                "experiment",
                f"Mean comparisons · {role}",
                source="Discovery.review",
                sample=dict(
                    label=role,
                    metric="Comparisons",
                    unit="per call",
                    value=item[role],
                    phase=role,
                    direction="min",
                ),
            )
        text = (
            f"Mean comparisons changed from {item['baseline']:.6g} to {item['candidate']:.6g} "
            f"on {item['count']} cases. The candidate matched {measured['behavior']['candidate']:.2%} of tested answers."
        )
        evidence.update(
            baseline=item["baseline"],
            candidate=item["candidate"],
            count=item["count"],
            behavior=measured["behavior"]["candidate"],
        )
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
    return Outcome(
        title=title,
        summary=text,
        decision=decision,
        limitation=limitation,
        next_step="Review the test scope and provide new independent cases before another investigation.",
        baseline="Full sort",
        observed=text,
        verified="Independent audit passed." if passed else "No verified improvement.",
        approved="Proposal only.",
        active="Source files unchanged.",
        usage=usage,
        evidence=evidence,
        source="Discovery",
    )
