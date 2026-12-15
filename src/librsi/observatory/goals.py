"""Preview and run authorized local goals from Python or Observatory."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..intake import IntakeNeedsInformation
from ..resources import Budget, Ledger
from . import _goal_project as project_adapter
from . import _goal_reflection as reflection
from ._goal_classifier import classifier
from ._goal_evidence import reserve
from ._goal_run import historical, investigate
from ._goal_target import GoalTarget, Prepared, prepare
from .contracts import Context, Demo, Document, Outcome, digest, label, require

if TYPE_CHECKING:
    from ..providers.connections import Connections

__all__ = ["DEMO", "GoalTarget", "Goals"]

_FIELDS = {"target", "goal", "max_units", "reflect", "revision"}
type Payload = Mapping[str, Any]
type Plan = Prepared | project_adapter.ProjectPlan


def _factory(name: str) -> tuple[GoalTarget, ...]:
    module, _, member = name.partition(":")
    require(
        all(part.isidentifier() for part in module.split(".")) and member.isidentifier(),
        "Use an importable module:callable",
    )
    created = getattr(import_module(module), member)()
    return (created,) if isinstance(created, GoalTarget) else tuple(created)


def _limits(n: int) -> Document:
    return dict(evaluations=n, compute_units=n, model_calls=0, tokens=0, cost_usd=0)


def _question(*questions: str) -> Document:
    return dict(
        ready=False,
        root="",
        questions=list(questions),
        objective="",
        constraints=[],
        measurements=[],
        alternatives=[],
        strategy="",
        permissions=[],
        limits=_limits(0),
        target="",
        title="",
        mode="",
        goal="",
        reflect=False,
        revision="",
        workload="",
    )


class Goals:
    """Startup-owned registry. Preview accepts only goals, target IDs and limits."""

    def __init__(
        self,
        workspace: Path,
        *,
        factory: str | None = None,
        project: Path | None = None,
        connections: Connections | None = None,
        targets: Sequence[GoalTarget] = (),
    ):
        self.directory = workspace / "goals"
        self.connections = connections
        self.project = project
        self._inventory = None
        if project is not None:
            self._check_project_scope()
            self._inventory = project_adapter.describe(project)
        self._example = classifier()
        self._targets = {self._example.id: self._example}
        for target in (*targets, *(_factory(factory) if factory else ())):
            require(
                type(target) is GoalTarget
                and target.id not in self._targets
                and target.id != "project",
                "Supply unique registered goal targets",
            )
            self._targets[target.id] = target

    def _check_project_scope(self) -> None:
        if self.project is None:
            return
        source = self.project.resolve()
        paths = (
            self.directory.parent,
            self.directory,
            self.directory / "project" / "discovery",
            self.directory / "profiles",
            self.directory / "exposures.sqlite3",
        )
        require(
            all(not path.resolve().is_relative_to(source) for path in paths),
            "Keep Observatory evidence outside the source project",
        )

    def catalog(self) -> Document:
        items = [
            target.describe(example=target is self._example) for target in self._targets.values()
        ]
        if self.project is not None:
            items.append(dict(project_adapter.TARGET))
        return dict(targets=items, project=self._inventory)

    def _plan(self, payload: Payload) -> tuple[Document, Plan]:
        require(isinstance(payload, Mapping) and set(payload) <= _FIELDS, "Unknown goal field")
        goal = label(payload.get("goal", ""), maximum=1000).strip()
        if not goal:
            raise IntakeNeedsInformation("Which measurable outcome should change?")
        options = {item["id"]: item for item in self.catalog()["targets"]}
        name = label(payload.get("target", ""), maximum=64)
        if not name and len(options) == 1:
            name = self._example.id
        if name not in options:
            raise IntakeNeedsInformation("Which registered target should be investigated?")
        info = options[name]
        limit = payload.get("max_units", info["max_units"])
        if type(limit) is not int or not 1 <= limit <= info["max_units"]:
            raise IntakeNeedsInformation(
                f"Which local score limit from 1 to {info['max_units']} should apply?"
            )
        reflect = payload.get("reflect", False)
        require(type(reflect) is bool, "Use an explicit model permission")
        if reflect and not info["reflect"]:
            raise IntakeNeedsInformation(
                "Can you turn off reflection? This host forbids model disclosure."
            )
        plan: Plan
        self._check_project_scope()
        if name == "project":
            assert self.project is not None
            plan = project_adapter.prepare(self.directory / "project", self.project, goal, limit)
            binding = [plan.project.inspection.root, plan.root]
            n = info["max_units"]
        else:
            target = self._targets[name]
            plan = prepare(target, goal, limit)
            try:
                comparison = plan.comparison(target.measure)
            except (TypeError, ValueError):
                raise IntakeNeedsInformation(
                    "Can the host supply disjoint, uniquely identified cases and one case per independent group?"
                ) from None
            if target is not self._example:
                reserve(self.directory, comparison)
            binding = [target.scorer_id, plan.workflow.root, comparison.evidence["root"]]
            n = plan.units
        view = dict(
            ready=True,
            questions=[],
            goal=goal,
            target=name,
            title=info["title"],
            mode=info["mode"],
            limits=_limits(n),
            reflect=reflect,
            revision=label(payload.get("revision", ""), maximum=128) if reflect else "",
            **plan.describe(),
        )
        if reflect:
            reflection.authorize(self.connections, view)
        view["root"] = digest(["librsi.goal/v1", view, limit, binding])
        return view, plan

    def preview(self, payload: Payload) -> Document:
        """Perform bounded observation and deterministic planning with zero inference."""
        try:
            return self._plan(payload)[0]
        except IntakeNeedsInformation as missing:
            return _question(*missing.questions)
        except (OSError, TypeError, ValueError, RuntimeError):
            return _question("Can you check the registered target, goal and score limits?")

    def run(self, payload: Payload, ctx: Context) -> Outcome:
        """Grant this investigation only. Rebuild and compare all scope before dispatch."""
        ctx.checkpoint()
        request = dict(payload)
        approved = request.pop("root", None)
        require(
            type(approved) is str and re.fullmatch("[0-9a-f]{64}", approved),
            "Supply the exact ready preview root",
        )
        try:
            view, plan = self._plan(request)
        except IntakeNeedsInformation as missing:
            raise ValueError(missing.questions[0]) from None
        require(view["root"] == approved, "The approved plan changed. Preview the target again.")
        if isinstance(plan, project_adapter.ProjectPlan):
            return project_adapter.investigate(ctx, self.directory / "project", plan, view["goal"])
        caps = view["limits"]
        ledger = Ledger(
            Budget(
                evaluations=caps["evaluations"],
                compute_units=caps["compute_units"],
                model_calls=caps["model_calls"],
                tokens=caps["tokens"],
                max_cost_usd=caps["cost_usd"],
            )
        )
        live = None if plan.target is self._example else self.directory
        result = investigate(ctx, plan, ledger, live=live)
        if result.source != "ImprovementResult":
            return result
        ctx.checkpoint()
        if not plan.current():
            return historical(ctx, result)
        if view["reflect"]:
            assert self.connections is not None
            return reflection.suggest(
                ctx,
                self.connections,
                view["revision"],
                ledger,
                result,
                plan,
                view["model_check"]["choices"],
            )
        return result


def run(ctx: Context) -> Outcome:
    goals = Goals(ctx.workdir)
    request = {"target": "classifier", "goal": classifier().example}
    return goals.run({**request, "root": goals.preview(request)["root"]}, ctx)


DEMO = Demo(
    key="discovery",
    title="Find a cheaper classifier",
    summary="Compare two ways to route an inbox with fewer rule lookups.",
    capability="Autonomous discovery",
    objective=classifier().example,
    method="Test competing predictions, screen for accuracy and qualify the strongest contender on held-out messages.",
    constraints=(
        "Save at least one lookup per message.",
        "At least 98% correct on the supplied cases.",
        "No deployment.",
    ),
    limits=_limits(18),
    workload="Synthetic inbox. Four development tags and three independent test tags.",
    run=run,
)
