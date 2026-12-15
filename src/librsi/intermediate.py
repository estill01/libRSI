"""Infer one early development criterion against a frozen, directly measured goal.

An intermediate criterion may order the queue for further measurement. No
prediction here is an objective measurement, assessment or promotion decision.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from statistics import fmean
from typing import Any

from .comparison import CandidateTrialBatch, ComparativeSelectionPolicy, RiskPolicy
from .experimental import Effect, EvidenceLedger, paired_effect
from .experimental.evidence import _name
from .experimental.statistics import _number
from .identity import FrozenMap, digest
from .intent import EvaluationContract
from .interventions import CandidateSnapshot
from .records import Measurement, Metric, RecordRef
from .resources import Ledger


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """Preserve intake's original goal, effect floors, protections and risk policy."""

    contract: EvaluationContract
    risk_policy: RiskPolicy
    reference_version: str
    diagnostics: tuple[Metric, ...]
    nuisance: tuple[str, ...] = ()
    minimum_skill: float = 0.05
    maximum_error: float = 0.25
    alpha: float = 0.05

    def __post_init__(self) -> None:
        if (
            type(self.contract) is not EvaluationContract
            or type(self.risk_policy) is not RiskPolicy
        ):
            raise TypeError("bind the original contract and risk policy")
        _name(self.reference_version)
        if not (
            0 < _number(self.minimum_skill) < 0.5
            and 0 < _number(self.maximum_error) < 0.5
            and 0 < _number(self.alpha) <= 0.05
        ):
            raise ValueError("require positive predictive skill and a bounded error rate")
        metrics = tuple(self.diagnostics)
        if not 1 <= len(metrics) <= 16 or any(
            type(m) is not Metric or m.role != "diagnostic" or m.direction == "target" or not m.unit
            for m in metrics
        ):
            raise ValueError("supply one to sixteen directional diagnostics with explicit units")
        protected = {item.metric.metric_id.casefold() for item in self.contract.objectives}
        protected.update(item.metric.metric_id.casefold() for item in self.contract.guardrails)
        names = {m.metric_id.casefold() for m in metrics}
        if len(names) != len(metrics) or protected & names:
            raise ValueError("diagnostics must be distinct from direct objectives and guardrails")
        if isinstance(self.nuisance, str) or not set(self.nuisance) <= {
            m.metric_id for m in metrics
        }:
            raise ValueError("declare manipulable signals from the registered diagnostics")
        object.__setattr__(self, "diagnostics", tuple(sorted(metrics, key=lambda m: m.metric_id)))
        object.__setattr__(self, "nuisance", tuple(sorted(set(self.nuisance))))

    @property
    def root(self) -> str:
        return digest(
            [
                "librsi.intermediate.v1",
                self.contract.root,
                self.risk_policy.root,
                self.reference_version,
                [m.root for m in self.diagnostics],
                self.nuisance,
                self.minimum_skill,
                self.maximum_error,
                self.alpha,
            ]
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Reading:
    """Matched early measurements, available before direct outcomes are opened."""

    candidate: CandidateSnapshot
    family: str
    baseline: tuple[Measurement, ...]
    proposed: tuple[Measurement, ...]

    def __post_init__(self) -> None:
        if type(self.candidate) is not CandidateSnapshot:
            raise TypeError("supply a prepared candidate")
        _name(self.family)
        for key in ("baseline", "proposed"):
            rows = tuple(getattr(self, key))
            if any(type(row) is not Measurement for row in rows):
                raise TypeError("supply typed early measurements")
            object.__setattr__(self, key, tuple(sorted(rows, key=lambda r: r.metric)))
        before = {ref for row in self.baseline for ref in row.observation_refs}
        if any(before.intersection(row.observation_refs) for row in self.proposed):
            raise ValueError("baseline and candidate require separate early observations")

    @property
    def case_id(self) -> str:
        return self.candidate.request.candidate_id

    @property
    def payload(self) -> Any:
        # A cosmetic candidate id or revision change cannot create a new case.
        return self.candidate.snapshot.state

    @property
    def root(self) -> str:
        return digest(
            [
                "early.v1",
                self.family,
                self.candidate.root,
                [m.root for m in self.baseline],
                [m.root for m in self.proposed],
            ]
        )

    @property
    def observations(self) -> set[RecordRef]:
        return {ref for row in (*self.baseline, *self.proposed) for ref in row.observation_refs}

    def inputs(self, plan: Plan) -> dict[str, str]:
        """Commit these inputs when designing the subsequent direct experiment."""
        return {"intermediate_plan": plan.root, "intermediate_reading": self.root}

    def changes(self, plan: Plan) -> FrozenMap:
        baseline = plan.contract.baseline.snapshot
        if (
            self.candidate.request.intervention.baseline != baseline
            or self.candidate.snapshot.target != baseline.target
        ):
            raise ValueError("the candidate must extend the exact goal baseline")
        vectors = []
        for rows, snapshot in ((self.baseline, baseline), (self.proposed, self.candidate.snapshot)):
            values = {}
            for metric, row in zip(plan.diagnostics, rows, strict=True):
                if (
                    row.metric != metric.metric_id
                    or row.metric_ref != metric.ref
                    or row.unit != metric.unit
                    or row.target_snapshot != snapshot
                    or not row.observation_refs
                    or any(ref.record_type != "observation" for ref in row.observation_refs)
                ):
                    raise ValueError(
                        "each diagnostic requires its own binding, units and observations"
                    )
                values[metric.metric_id] = _number(row.value)
            vectors.append(values)
        before, after = vectors
        return FrozenMap(
            {
                m.metric_id: _number(
                    (after[m.metric_id] - before[m.metric_id])
                    * (1 if m.direction == "increase" else -1)
                )
                for m in plan.diagnostics
            }
        )


@dataclass(frozen=True, slots=True)
class Criterion:
    """An observed, strictly favorable early change in the registered units."""

    plan: str
    signal: str
    direction: str
    minimum_change: float

    @property
    def root(self) -> str:
        return digest(asdict(self))


@dataclass(frozen=True, slots=True)
class Review:
    criterion: Criterion
    error: Effect
    over_always: Effect
    over_never: Effect
    false_alarms: tuple[str, ...]
    missed: tuple[str, ...]
    unsafe: tuple[str, ...]
    inconclusive: tuple[str, ...]

    def passes(self, plan: Plan) -> bool:
        return (
            self.criterion.plan == plan.root
            and not self.unsafe
            and not self.inconclusive
            and self.error.upper <= plan.maximum_error
            and min(self.over_always.lower, self.over_never.lower) >= plan.minimum_skill
        )


@dataclass(frozen=True, slots=True)
class Report:
    """Private review. A fresh contract or updated risk policy requires fresh evidence."""

    plan: Plan
    development: tuple[Review, ...]
    validation: tuple[Review, ...]
    qualification: Review | None
    evidence: FrozenMap
    references: FrozenMap

    @property
    def disposition(self) -> str:
        final = self.qualification
        if final is None:
            return "no-proposal"
        if any(e.method != "hoeffding" for e in (final.error, final.over_always, final.over_never)):
            return "hold"
        return "development-only" if final.passes(self.plan) else "hold"

    @property
    def root(self) -> str:
        return digest(
            [
                self.plan.root,
                [asdict(r) for r in self.development],
                [asdict(r) for r in self.validation],
                asdict(self.qualification) if self.qualification else None,
                self.evidence,
                self.references,
            ]
        )

    def prioritize(
        self, queue: Sequence[Reading], *, plan: Plan, expected_root: str
    ) -> tuple[Reading, ...]:
        """Stable development ordering only. Keep every item for direct measurement."""
        if self.root != expected_root or plan.root != self.plan.root:
            raise ValueError("changed study or goal contract")
        if self.qualification is None or self.disposition != "development-only":
            raise PermissionError("no independently supported development criterion")
        rule = self.qualification.criterion
        registry = EvidenceLedger.from_dict(self.evidence)
        if (
            rule.plan != plan.root
            or rule.signal in plan.nuisance
            or tuple(self.evidence["seals"]["qualification"][1:]) != (rule.root,)
        ):
            raise ValueError("criterion differs from sealed qualification")
        rows = tuple(queue)
        registry.reserve("future", rows, families=[r.family for r in rows])
        if set(self.references["early"]).intersection(
            ref.root for r in rows for ref in r.observations
        ):
            raise ValueError("development queue overlaps prior diagnostic observations")
        return tuple(
            sorted(rows, key=lambda row: row.changes(plan)[rule.signal] < rule.minimum_change)
        )


@dataclass(frozen=True, slots=True)
class _Label:
    case_id: str
    family: str
    changes: FrozenMap
    success: bool
    unsafe: bool
    inconclusive: bool
    assessment: str


def _label(
    plan: Plan,
    reading: Reading,
    batch: CandidateTrialBatch,
    changes: FrozenMap,
    early: set[RecordRef],
) -> _Label:
    if (
        type(batch) is not CandidateTrialBatch
        or batch.contract != plan.contract
        or batch.candidate != reading.candidate
        or any(batch.experiment.inputs.get(k) != v for k, v in reading.inputs(plan).items())
        or not batch.experiment.validity_requirements.get("require_all_metrics", True)
    ):
        raise ValueError(
            "direct trial evidence must bind the exact contract, candidate and early reading"
        )
    if any(
        o.ref in early or early.intersection(o.source_refs)
        for result in batch.results
        for o in result.observations
    ):
        raise ValueError("a direct goal measurement cannot reuse the diagnostic observation")
    assessment = ComparativeSelectionPolicy.assess(batch, risk_policy=plan.risk_policy)
    unknown = (
        assessment.disposition == "inconclusive"
        or assessment.invalid_trials > 0
        or assessment.unresolved_review is not None
        or any(c.disposition == "inconclusive" for c in assessment.criteria)
    )
    unsafe = any(
        (c.criterion_kind == "guardrail" and c.disposition != "passed")
        or (
            c.criterion_kind == "objective"
            and c.favorable_effect is not None
            and c.favorable_effect.estimate < 0
        )
        for c in assessment.criteria
    )
    return _Label(
        reading.case_id,
        reading.family,
        changes,
        assessment.disposition == "accepted",
        unsafe,
        unknown,
        assessment.root,
    )


def _review(plan: Plan, rule: Criterion, rows: Sequence[_Label], *, held: bool = False) -> Review:
    # Collapse correlated attempts before estimating skill. A popular family
    # cannot create independent evidence by submitting many minor revisions.
    groups: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
    false, missed, unsafe, unknown = [], [], [], []
    for row in rows:
        predicted = row.changes[rule.signal] >= rule.minimum_change
        correct = int(predicted == row.success)
        groups[row.family].append(
            (1 - correct, correct - int(row.success), correct - int(not row.success))
        )
        if predicted and not row.success:
            false.append(row.case_id)
        if not predicted and row.success:
            missed.append(row.case_id)
        if predicted and row.unsafe:
            unsafe.append(row.case_id)
        if row.inconclusive:
            unknown.append(row.case_id)

    def effect(index: int) -> Effect:
        return paired_effect(
            [fmean(v[index] for v in members) for members in groups.values()],
            method="hoeffding" if held else "finite",
            bounds=(0 if index == 0 else -1, 1),
            alpha=plan.alpha,
            comparisons=3,
        )

    return Review(
        rule,
        effect(0),
        effect(1),
        effect(2),
        tuple(false),
        tuple(missed),
        tuple(unsafe),
        tuple(unknown),
    )


def _rank(review: Review) -> tuple[float, float, str, float]:
    # Compare thresholds only within a single diagnostic and unit.
    return (
        review.error.mean,
        -min(review.over_always.mean, review.over_never.mean),
        review.criterion.signal,
        -review.criterion.minimum_change,
    )


def _infer(plan: Plan, rows: Sequence[_Label], ledger: Ledger) -> tuple[Review, ...]:
    options = []
    pin = plan.root
    for metric in plan.diagnostics:
        name = metric.metric_id
        if name in plan.nuisance:
            continue
        values = sorted({r.changes[name] for r in rows if r.changes[name] > 0})
        # Use at most 32 deterministic order statistics of the early changes.
        cuts = (
            values
            if len(values) <= 32
            else [values[i * (len(values) - 1) // 31] for i in range(32)]
        )
        if not cuts:
            continue
        ledger.charge(compute_units=len(rows) * len(cuts))
        reports = (_review(plan, Criterion(pin, name, metric.direction, cut), rows) for cut in cuts)
        options.append(min(reports, key=lambda r: (not r.passes(plan), *_rank(r))))
    return tuple(options)


def study(
    plan: Plan,
    *,
    development: Sequence[Reading],
    validation: Sequence[Reading],
    qualification: Sequence[Reading],
    direct: Callable[[Reading], CandidateTrialBatch],
    ledger: Ledger,
    evidence: EvidenceLedger,
) -> Report:
    """Freeze all early measurements before opening direct labels via the host.

    The host owns the reference data, isolation and durable checkpointing of
    the supplied evidence ledger. Each stage spends one evaluation per batch.
    """
    splits = {
        "development": tuple(development),
        "validation": tuple(validation),
        "qualification": tuple(qualification),
    }
    if any(e.stage in splits for e in evidence.exposures):
        raise ValueError("a study already opened these references, reserve fresh cases")
    changes = {}
    owners: dict[RecordRef, str] = {}
    for stage, rows in splits.items():
        if len({r.family for r in rows}) < 2:
            raise ValueError("each stage needs distinct independent families")
        evidence.reserve(stage, rows, families=[r.family for r in rows])
        for row in rows:
            changes[row.case_id] = row.changes(plan)
            if any(owners.setdefault(ref, row.family) != row.family for ref in row.observations):
                raise ValueError("diagnostic observations overlap independent families")
    early = set(owners)
    pin = digest([plan.root, {stage: [r.root for r in rows] for stage, rows in splits.items()}])
    references: dict[str, Any] = {"early": sorted(ref.root for ref in early)}

    def observe(stage: str, candidates: Sequence[str]) -> tuple[_Label, ...]:
        roster = splits[stage]
        labels = []
        with ledger.child(stage).reserve(evaluations=len(roster)) as credit:
            attempted = 0
            try:
                evidence.seal(stage, candidates=candidates, scorer=digest([pin, references]))
                evidence.expose(
                    stage,
                    "direct-goal",
                    purpose="development" if stage == "development" else "assessment",
                )
                for row in roster:
                    ledger.check()
                    attempted += 1
                    labels.append(_label(plan, row, direct(row), changes[row.case_id], early))
                ledger.check()
            finally:
                credit.settle(evaluations=attempted)
        references[stage] = digest([pin, [(r.case_id, r.assessment) for r in labels]])
        return tuple(labels)

    training = _infer(plan, observe("development", [plan.root]), ledger.child("development"))
    proposed = tuple(r.criterion for r in training if r.passes(plan))
    checks: tuple[Review, ...] = ()
    held = None
    if proposed:
        validation_rows = observe("validation", [c.root for c in proposed])
        checks = tuple(_review(plan, c, validation_rows) for c in proposed)
        shortlist = [r for r in checks if r.passes(plan)]
        if shortlist:
            chosen = min(shortlist, key=_rank).criterion
            final = observe("qualification", [chosen.root])
            held = _review(plan, chosen, final, held=True)
    ledger.check()
    return Report(
        plan, training, checks, held, FrozenMap(evidence.to_dict()), FrozenMap(references)
    )
