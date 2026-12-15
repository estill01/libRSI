"""Host registrations for a single, paired, proposal-only intake cycle."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..comparison import PairedDesign, RiskPolicy
from ..facade.learning_records import LearningCase
from ..improvement import ImprovementBudget, ImprovementRequest
from ..intake import (
    GroundedIntake,
    IntakeAdapter,
    IntakeAgent,
    IntakeComparison,
    IntakeContext,
    IntakeNeedsInformation,
    IntakeRequest,
    SQLiteIntakeStore,
)
from ..protocol import CapabilityBinding
from ..records import Metric, record_from_dict
from .contracts import Document, label, require

type Measure = Callable[[Mapping[str, Any], LearningCase], Mapping[str, float]]


@dataclass(frozen=True, slots=True, kw_only=True)
class GoalTarget:
    """Trusted host binding, never accepted as a dashboard request.

    observe reads bounded, already available facts. measure has permission
    only for one local read-only score per call, with host-owned timeouts.
    All names, units, statements and questions are public display text.
    Version scorer_id whenever the scorer or its dependencies change.
    """

    id: str
    title: str
    summary: str
    example: str
    observe: Callable[[], IntakeContext] = field(repr=False)
    measure: Measure = field(repr=False)
    scorer_id: str
    development: tuple[LearningCase, ...] = field(repr=False)
    qualification: tuple[LearningCase, ...] = field(repr=False)
    max_units: int
    group_key: str | None = None
    allow_reflection: bool = False
    paired: PairedDesign = field(default_factory=lambda: PairedDesign(method="finite"))

    def __post_init__(self) -> None:
        require(re.fullmatch("[a-z][a-z0-9_-]{0,63}", self.id), "Use a short lowercase target ID")
        for value, length in (
            (self.title, 96),
            (self.summary, 512),
            (self.example, 1000),
            (self.scorer_id, 128),
        ):
            label(value, maximum=length, required=True)
        require(
            callable(self.observe) and callable(self.measure), "Register an observer and a scorer"
        )
        require(type(self.allow_reflection) is bool, "Explicit disclosure policy required")
        require(type(self.paired) is PairedDesign, "Specify a paired design")
        if self.group_key is not None:
            label(self.group_key, maximum=128, required=True)
        # Leave room for previews, findings and receipts in a bounded event stream.
        require(
            type(self.max_units) is int and 0 < self.max_units <= 256,
            "Use 1 to 256 callback attempts",
        )
        for name in ("development", "qualification"):
            cases = tuple(getattr(self, name))
            require(
                all(type(item) is LearningCase for item in cases), "Use immutable learning cases"
            )
            object.__setattr__(self, name, cases)

    def describe(self, *, example: bool) -> Document:
        return dict(
            id=self.id,
            title=self.title,
            summary=self.summary,
            example=self.example,
            mode="demo" if example else "live",
            max_units=self.max_units,
            reflect=self.allow_reflection,
        )


def _quantity(value: int | float) -> str:
    """Keep the full value of an approved threshold, even at sub-unit precision."""
    return str(value).removesuffix(".0")


def _rule_text(context: IntakeContext) -> list[str]:
    constraints = [label(item.statement, maximum=512) for item in context.constraints]
    for rule in context.guardrails:
        key = rule.metric.metric_id
        if rule.semantics == "must-satisfy":
            requirement = (
                f"{rule.operator} {_quantity(rule.threshold)}" if rule.threshold is not None else ""
            )
        else:
            requirement = f"allows at most {_quantity(rule.allowed_regression)} regression from {_quantity(context.guardrail_measurements[key])}"
        constraints.append(f"{key} {requirement} {rule.metric.unit or ''}".strip())
    return constraints + ["Investigation only. The host keeps its active configuration."]


@dataclass(frozen=True, slots=True)
class Prepared:
    target: GoalTarget
    request: IntakeRequest
    adapter: IntakeAdapter
    observed: IntakeContext
    workflow: ImprovementRequest
    _observed_root: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_observed_root", self.observed.record(self.request).root)

    def current(self) -> bool:
        """Compare the complete typed observation. Python equality aliases True and 1."""
        try:
            actual = self.target.observe()
            return (
                type(actual) is IntakeContext
                and actual.record(self.request).root == self._observed_root
            )
        except Exception:
            # Raw host errors can contain confidential inputs or local paths.
            return False

    @property
    def metric(self) -> Metric:
        return self.workflow.contract.objectives[0].metric

    @property
    def units(self) -> int:
        return int(self.workflow.budget.max_resource_units)

    def comparison(self, callback: Measure) -> IntakeComparison:
        return IntakeComparison(
            request=self.workflow,
            context=self.observed,
            measure=callback,
            scorer_id=self.target.scorer_id,
            development_cases=self.target.development,
            qualification_cases=self.target.qualification,
            group_key=self.target.group_key,
        )

    def describe(self) -> Document:
        eligible = self.workflow.contract
        observed = self.observed
        n = len(self.target.development)
        held = len(self.target.qualification)
        paired = self.target.paired
        scope = (
            "The result covers the supplied cases only."
            if paired.method == "finite"
            else f"Use {paired.method} intervals with an error budget of {_quantity(paired.alpha)}."
        )
        metrics = [self.metric, *(g.metric for g in eligible.guardrails)]
        text = [
            f"{item.metric_id} ({item.unit or 'unitless'}), baseline {_quantity(eligible.baseline.measurements[item.metric_id])}"
            for item in metrics
        ]
        change = _quantity(eligible.objectives[0].minimum_effect)
        name = self.metric.metric_id.replace("_", " ")
        unit = f" {self.metric.unit}" if self.metric.unit else ""
        objective = (
            f"{self.metric.direction.capitalize()} {name} by at least {change}{unit} "
            "against the current setting on fresh cases. Preserve every listed constraint."
        )
        constraints = _rule_text(observed)
        if self.target.id == "classifier":
            # The registered example describes its single guardrail in full.
            # Present it once and translate the scoring units for first use.
            constraints = [observed.constraints[0].statement, constraints[-1]]
            baseline = eligible.baseline.measurements
            text = [
                f"{_quantity(baseline['cost'])} rule lookups per message",
                f"{_quantity(baseline['accuracy'] * 100)}% accuracy at baseline",
            ]
            objective = (
                f"Save at least {change} rule lookup{'s' if change != '1' else ''} per message. "
                "Check accuracy against the current classifier on fresh messages."
            )
        return dict(
            objective=objective,
            constraints=constraints,
            alternatives=list(observed.alternatives),
            measurements=text,
            strategy=(
                "Remeasure the baseline and test each prediction. Among supported alternatives that "
                "meet every criterion, compare the largest gain against the baseline on fresh pairs. "
                f"Stop after one comparison or if none qualify. {scope}"
            ),
            workload=f"{n} development cases and {held} held-out pairs. Up to {self.units} local scores.",
            permissions=[
                "Read the registered snapshot and cases",
                "Run the local scorer",
                "Retain local evidence",
            ],
        )


def prepare(target: GoalTarget, goal: str, limit: int) -> Prepared:
    try:
        context = target.observe()
    except Exception:
        # Observer diagnostics can include private files, inputs and trace details.
        raise IntakeNeedsInformation(
            "Can the host refresh the registered observations and measurement adapter?"
        ) from None
    if type(context) is not IntakeContext:
        raise IntakeNeedsInformation("Can the host supply a measured intake context?")
    n = len(context.alternatives)
    if not 2 <= n <= 32:
        raise IntakeNeedsInformation("Can the host register 2 to 32 distinct alternatives?")
    if min(len(target.development), len(target.qualification)) < 2:
        raise IntakeNeedsInformation(
            "Can the host supply at least two independent cases in each split?"
        )
    units = (n + 1) * len(target.development) + 2 * len(target.qualification)
    if units > target.max_units:
        raise IntakeNeedsInformation(
            f"Can the host reduce the case set or revise its {target.max_units}-score cap? The comparison needs {units}."
        )
    if units > limit:
        raise IntakeNeedsInformation(
            f"Can you authorize {units} local scores? Your limit is {limit}."
        )
    for name in context.alternatives:
        label(name, maximum=112, required=True)
        require(name.casefold() != "baseline", "Reserve the baseline label for the current state")
    for metric in (*[m.metric for m in context.metrics], *[g.metric for g in context.guardrails]):
        label(metric.metric_id, maximum=96, required=True)
        label(metric.unit or "", maximum=64)
    # Recreate this exact native request in a fresh per-run service profile.
    request = IntakeRequest("comparison", goal, adapter_id=target.id)
    adapter = IntakeAdapter(
        target.id,
        f"{target.title}. {target.summary}",
        lambda _: context,
        (
            CapabilityBinding(
                action_kind="improvement-cycle", family="reasoner", posture="external"
            ),
        ),
        workflows=("improvement",),
        max_hypotheses=n,
        budget=ImprovementBudget(
            max_iterations=1, max_retries=0, max_experiments=n + 1, max_resource_units=units
        ),
        risk_policy=RiskPolicy(policy_id="observatory-pairs-v1", paired=target.paired),
    )
    agent = IntakeAgent(GroundedIntake(), (adapter,), SQLiteIntakeStore())
    try:
        receipt = agent.prepare(request)
    finally:
        agent.close()
    if "prepared" not in receipt:
        questions = []
        for question in receipt["result"]["questions"]:
            if target.id == "classifier" and "metric_id" in question:
                question = (
                    "Should this example reduce cost by making fewer rule lookups per message "
                    "while keeping at least 98% accuracy? Use the suggested goal or register a "
                    "different measurement."
                )
            elif target.id == "classifier" and "registered percentage guardrail" in question:
                question = (
                    "This example enforces 98% accuracy. Can the host register a stronger check "
                    "for the requested threshold?"
                )
            questions.append(
                question.replace("metric_id", "measurement").replace("adapter_id", "target")
            )
        raise IntakeNeedsInformation(*questions)
    workflow = record_from_dict(receipt["prepared"]["request"])
    if not isinstance(workflow, ImprovementRequest):
        raise ValueError("Expected an improvement proposal")
    return Prepared(target, request, adapter, context, workflow)
