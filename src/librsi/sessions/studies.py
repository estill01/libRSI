"""Design matched studies and restrict calibrated scorers to development."""

from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

from ..autonomous.calibration import CalibratedEvaluator
from ..autonomous.contracts import invoke
from ..comparison.paired import _student_multiplier
from ..evaluators import (
    Counterexample,
    EvaluatorPlan,
    EvaluatorQuality,
    EvaluatorResult,
    Proxy,
    ReferenceCase,
    _passes,
    develop_evaluator,
    evaluate_proxy,
)
from ..experimental import EvidenceLedger, paired_power, sample_balance, sample_size
from ..experimental.evidence import _name
from ..experimental.statistics import Effect, _number
from ..fitting import LinearSolver
from ..identity import FrozenMap, canonical_json, digest
from ..resources import Ledger
from .inputs import Cohort, Cohorts, Config
from .metrics import Goal, Metric, look_alpha

if TYPE_CHECKING:
    from .host import Host


@dataclass(frozen=True)
class Study:
    """A feasibility decision for one registered matched cohort."""

    cohort_root: str
    method: str
    required_groups: int
    details: FrozenMap
    questions: tuple[str, ...]

    @property
    def ready(self) -> bool:
        return not self.questions

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.details.to_dict(),
            "cohort": self.cohort_root,
            "method": self.method,
            "required_groups": self.required_groups,
            "questions": list(self.questions),
            "ready": self.ready,
        }

    def observe(
        self, config: Config, cohort: Cohort, measurements: Sequence[Config]
    ) -> list[dict[str, Any]]:
        """Verify reference and candidate links before handing fresh results to the host.

        A link is necessary for a new response. Actual randomization, collection,
        completeness and truth of observations remain the registered provider's job.
        """
        if not self.ready or cohort.root != self.cohort_root:
            raise ValueError("study is not ready or the predeclared cohort changed")
        return self.validate(config, cohort, measurements)

    def validate(
        self, config: Config, cohort: Cohort, measurements: Sequence[Config]
    ) -> list[dict[str, Any]]:
        """Enforce this design on each independent gate registered by the host."""
        if not self.ready or len(set(cohort.groups)) < self.required_groups:
            raise ValueError("study needs permission and adequate independent groups")
        if (
            "schedule" in self.details
            and cohort.root not in self.details["schedule"]
            and cohort.root not in self.details.get("confirmation_panels", ())
        ):
            raise ValueError("cohort is outside the registered study schedule")
        if any(c.synthetic for c in cohort.cases):
            raise ValueError("synthetic cases cannot establish direct outcomes")
        expected = self.details["strata"]
        if (
            expected is not None
            and sample_balance([c.stratum for c in cohort.cases], expected).missing
        ):
            raise ValueError("required strata missing in this cohort")
        rows = cohort.rows(measurements)
        response_rate = None
        for row in rows:
            if row.pop("_source", None) != self.details["reference"]:
                raise ValueError("outcome is missing its independent source")
            if self.method != "paired-replay" and row.pop("_candidate", None) != digest(config):
                raise ValueError("collect a fresh outcome for this response")
            if self.method == "matched-randomized":
                if row.pop("_protocol", None) != self.details["protocol"]:
                    raise ValueError("provide results from the registered allocation protocol")
                rate = _number(row.pop("_response_rate", 0))
                if not self.details["minimum_response"] <= rate <= 1 or (
                    response_rate is not None and rate != response_rate
                ):
                    raise ValueError("survey response rate falls outside the registered limits")
                response_rate = rate
        if response_rate is not None:
            self._check_responses(rows, response_rate)
        return rows

    def _check_responses(self, rows: Sequence[Config], rate: float) -> None:
        """A missing response cannot count toward the declared arm participation."""
        keys = self.details.get("survey_metrics") or {
            key for row in rows for key in row if not key.startswith("_")
        }
        if not keys:
            raise ValueError("the survey requires measured outcomes")
        groups = {row["_cluster"] for row in rows}
        expected = self.details["strata"]
        for key in keys:
            observed = [row for row in rows if row.get(key) is not None]
            respondents = {row["_cluster"] for row in observed}
            if (
                len(observed) / len(rows) < rate
                or len(respondents) / len(groups) < self.details["minimum_response"]
            ):
                raise ValueError("survey respondent coverage cannot support the declared rate")
            if expected and sample_balance([row["_group"] for row in observed], expected).missing:
                raise ValueError("survey respondents are missing required strata")


def plan_study(
    cohort: Cohort,
    *,
    outcome: str,
    effect: float,
    sd: float,
    reference: str | None = None,
    permissions: Sequence[str] = ("replay",),
    protocol: str | None = None,
    power: float = 0.8,
    alpha: float = 0.05,
    comparisons: int = 1,
    looks: int = 1,
    precision: float | None = None,
    strata: Mapping[str, float] | None = None,
    minimum_response: float | None = None,
) -> Study:
    """Predeclare a paired mean-difference study with independent entity clusters.

    A randomized study needs matched pairs of independent entities, allocated
    by the approved host. The normal-theory calculation is for differences
    across pairs. It must not be used as a power claim for a tail quantile.
    """
    methods = {
        "known-label": ("paired-replay", "replay"),
        "new-response": ("blind-judgment", "judge"),
        "satisfaction": ("matched-randomized", "randomized"),
    }
    if outcome not in methods:
        raise ValueError("choose known-label, new-response or satisfaction")
    method, permission = methods[outcome]
    if isinstance(permissions, str) or _number(effect) <= 0 or _number(sd) <= 0:
        raise ValueError("use explicit permissions, positive effect and paired deviation")
    authority = sorted({_name(p) for p in permissions})
    questions = []
    if permission not in authority:
        questions.append(f"Can the owner authorize {permission} measurement?")
    if not reference:
        questions.append("Which versioned independent reference can observe this outcome?")
    else:
        _name(reference)
    if protocol is not None:
        _name(protocol)
    if any(c.synthetic for c in cohort.cases):
        questions.append("Which independent non-synthetic population will confirm the outcome?")
    if outcome == "satisfaction":
        if not protocol:
            questions.append(
                "Which controlled survey protocol defines allocation and response-bias checks?"
            )
        if minimum_response is None:
            questions.append("What minimum survey response rate is required in each arm?")
    if minimum_response is not None and not 0 < _number(minimum_response) <= 1:
        raise ValueError("a response-rate floor must be in (0,1]")
    required = sample_size(
        effect=effect, sd=sd, power=power, alpha=alpha, comparisons=comparisons, looks=looks
    )
    adjusted = alpha / (comparisons * looks)

    def margin(n: int) -> float:
        return _student_multiplier(n - 1, adjusted, 2) * sd / math.sqrt(n)

    if precision is not None:
        if _number(precision) <= 0:
            raise ValueError("target half-width must be positive")
        lo, hi = required - 1, required
        while margin(hi) > precision:
            if hi > 10_000_000:
                raise ValueError("precision exceeds supported study size")
            hi *= 2
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if margin(mid) <= precision:
                hi = mid
            else:
                lo = mid
        required = hi
    count = len(set(cohort.groups))
    if count < required:
        questions.append(
            f"Can you supply {required - count} additional independent groups for {cohort.name}?"
        )
    balance = {}
    if strata is not None:
        coverage = sample_balance([c.stratum for c in cohort.cases], strata)
        balance = {
            "variation": coverage.total_variation,
            "underrepresented": coverage.underrepresented,
        }
        if coverage.missing:
            questions.append(
                f"Can you supply cases for absent strata {', '.join(coverage.missing)}?"
            )
    details = FrozenMap(
        {
            "outcome": outcome,
            "reference": reference,
            "permissions": authority,
            "protocol": protocol,
            "sampling_unit": "matched-pair" if outcome == "satisfaction" else "entity",
            "independent_groups": count,
            "observations": len(cohort.cases),
            "effect": effect,
            "paired_sd": sd,
            "target_power": power,
            "alpha": alpha,
            "comparisons": comparisons,
            "looks": looks,
            "per_look_alpha": adjusted,
            "precision": precision,
            "attainable_power": paired_power(
                count, effect=effect, sd=sd, alpha=alpha, comparisons=comparisons, looks=looks
            )
            if count >= 2
            else None,
            "half_width": margin(count) if count >= 2 else None,
            "strata": strata,
            "coverage": balance,
            "minimum_response": minimum_response,
        }
    )
    return Study(cohort.root, method, required, details, tuple(questions))


type Measurement = Callable[..., Mapping[str, Any]]


def _unavailable(*args: Any) -> Mapping[str, float]:
    raise ValueError("this binding supplies no independent direct outcome")


def _bindings(
    plan: EvaluatorPlan,
    version: str,
    signals: Measurement,
    direct: Measurement | None,
    protected: Measurement | None,
) -> None:
    _name(version)
    if not callable(signals) or any(
        callback is not None and not callable(callback) for callback in (direct, protected)
    ):
        raise ValueError("provide executable measurement bindings")
    if protected is None and (len(plan.objective.priorities) > 1 or plan.objective.rules):
        raise ValueError("provide protected measurements for other metrics and constraints")


@dataclass(frozen=True)
class DevelopmentScorer:
    """A qualified proxy on one unprotected axis plus separate direct collection."""

    calibration: CalibratedEvaluator
    cohorts: Cohorts
    version: str
    exploratory: bool

    def __post_init__(self) -> None:
        _name(self.version)
        splits = self.calibration.result.evidence["splits"].values()
        refs = {key for split in splits for key in (*split["ids"], *split["families"])}
        _check_exclusions(
            self.cohorts, refs, {key for split in splits for key in split["payloads"]}
        )
        for cohort in self.cohorts.all:
            if any(
                digest(a) in refs for c in cohort.cases for a in (c.case_id, c.group, *c.ancestors)
            ):
                raise ValueError("target ancestry overlaps calibration references")
            self.calibration.validate_monitor(
                [
                    {"case_id": c.case_id, "payload": c.payload, "entity": c.group}
                    for c in cohort.cases
                ],
                "entity",
            )

    @property
    def cohorts_root(self) -> str:
        return self.cohorts.root

    @property
    def root(self) -> str:
        return digest([self.calibration.root, self.cohorts_root, self.version, self.exploratory])

    def __call__(self, config: Config, cohort: Cohort, *, ledger: Ledger) -> list[dict[str, Any]]:
        if cohort.root != self.cohorts.development.root:
            raise ValueError("proxy predictions are permitted only in development")
        return [
            self.calibration.development(config, c.payload, ledger=ledger).to_dict()
            for c in cohort.cases
        ]

    def direct(self, config: Config, cohort: Cohort, *, ledger: Ledger) -> list[dict[str, Any]]:
        if self.exploratory:
            raise ValueError("no direct outcomes are available, retain exploratory results only")
        if cohort.root not in {c.root for c in self.cohorts.all}:
            raise ValueError("unregistered measurement cohort")
        objective = self.calibration.result.plan.objective
        rows = []
        for case in cohort.cases:
            raw = invoke(self.calibration.direct, config, case.payload, ledger)
            values = objective.measure(raw).to_dict()
            if isinstance(raw, Mapping):
                values.update({key: value for key, value in raw.items() if key.startswith("_")})
            rows.append(values)
        return rows

    def check_drift(
        self, observations: Sequence[ReferenceCase], *, ledger: Ledger
    ) -> EvaluatorQuality:
        """Screen fresh external outcomes before renewing a calibration."""
        result = self.calibration.result
        families = [r.group for r in observations]
        if len(set(families)) < 2:
            raise ValueError("drift screening needs at least two independent families")
        registry = EvidenceLedger.from_dict(result.evidence)
        registry.reserve("drift", observations, families=families)
        _isolated_references(self.cohorts, observations)
        ledger.charge(evaluations=1)
        review = evaluate_proxy(result.active, observations, plan=result.plan)
        if not _passes(review, result.plan):
            raise ValueError("calibration drift requires fresh qualification")
        return review


def _check_exclusions(cohorts: Cohorts, identities: set[str], payloads: set[str]) -> None:
    if payloads.intersection(cohorts.provenance.get("originals", ())):
        raise ValueError("original target inputs overlap evaluator references")
    previous = set(cohorts._prior.get("marks", ()))
    if (
        identities.intersection(cohorts._prior.get("families", ()))
        or any("id:" + key in previous for key in identities)
        or any("payload:" + key in previous for key in payloads)
    ):
        raise ValueError("evaluator references overlap prior target exposure")


def _isolated_references(cohorts: Cohorts, references: Sequence[ReferenceCase]) -> None:
    """Reject collisions before fitting, including ancestry and original payloads."""
    identifiers = {r.case_id for r in references} | {r.group for r in references}
    payloads = {digest(r.payload) for r in references}
    _check_exclusions(cohorts, {digest(key) for key in identifiers}, payloads)
    for cohort in cohorts.all:
        for case in cohort.cases:
            if (
                identifiers.intersection((case.case_id, case.group, *case.ancestors))
                or digest(case.payload) in payloads
            ):
                raise ValueError("target cases or ancestry overlap evaluator references")


def fit_scorer(
    plan: EvaluatorPlan,
    *,
    incumbent: Proxy,
    development: Sequence[ReferenceCase],
    validation: Sequence[ReferenceCase],
    qualification: Sequence[ReferenceCase],
    cohorts: Cohorts,
    version: str,
    signals: Measurement,
    direct: Measurement | None,
    ledger: Ledger,
    protected: Measurement | None = None,
    alternatives: Sequence[Proxy] = (),
    solver: LinearSolver | None = None,
) -> DevelopmentScorer:
    """Develop a scorer under the shared preparation budget, with three reference splits."""

    _bindings(plan, version, signals, direct, protected)
    _isolated_references(cohorts, (*development, *validation, *qualification))
    report = develop_evaluator(
        plan,
        incumbent=incumbent,
        development=development,
        validation=validation,
        qualification=qualification,
        ledger=ledger,
        alternatives=alternatives,
        solver=solver,
    )
    calibrated = CalibratedEvaluator(
        report, signals, direct if direct is not None else _unavailable, protected
    )
    return DevelopmentScorer(calibrated, cohorts, version, direct is None)


def _restore_report(
    plan: EvaluatorPlan,
    document: Config,
    references: FrozenMap,
    incumbent: Proxy,
    *,
    solver_identity: str | None = None,
) -> EvaluatorResult:
    """Restore a sealed linear model without executing the fitter again."""

    def quality(record: Config) -> EvaluatorQuality:
        return EvaluatorQuality(
            **{
                **record,
                "counterexamples": tuple(Counterexample(**x) for x in record["counterexamples"]),
            }
        )

    candidates = tuple(
        Proxy(x["name"], x["weights"], x["intercept"]) for x in document["candidates"]
    )
    if FrozenMap(document["references"]) != references or candidates[0] != incumbent:
        raise ValueError("saved calibration references or incumbent changed")
    if document.get("solver_identity") != solver_identity:
        raise ValueError("saved calibration solver identity changed")
    by_root = {p.root: p for p in candidates}
    result = EvaluatorResult(
        plan,
        candidates[0],
        candidates,
        tuple(map(quality, document["validation"])),
        by_root[document["proposed"]],
        tuple(map(quality, document["qualification"])),
        Effect(**document["improvement"]),
        document["disposition"],
        FrozenMap(document["evidence"]),
        references,
        solver_identity=solver_identity,
        _restored_binding=digest([plan.root, incumbent.root, references]),
    )
    if digest(result.to_dict()) != digest(document):
        raise ValueError("inconsistent saved calibration")
    return result


@dataclass(frozen=True, kw_only=True)
class ScorerPreparation:
    """Bind to Host.prepare, Host.development and Host.evaluate in a paid session.

    Keep this directory private. A restart uses the sealed report, without
    taking another look at external qualification labels or fitting again.
    """

    directory: Path
    plan: EvaluatorPlan
    incumbent: Proxy
    development: Sequence[ReferenceCase]
    validation: Sequence[ReferenceCase]
    qualification: Sequence[ReferenceCase]
    cohorts: Cohorts
    version: str
    signals: Measurement
    direct: Measurement | None
    protected: Measurement | None = None
    alternatives: Sequence[Proxy] = ()
    solver: LinearSolver | None = None

    def __post_init__(self) -> None:
        _bindings(self.plan, self.version, self.signals, self.direct, self.protected)
        if self.solver is not None and not isinstance(self.solver, LinearSolver):
            raise TypeError("supply a LinearSolver")
        for key in ("development", "validation", "qualification", "alternatives"):
            object.__setattr__(self, key, tuple(getattr(self, key)))
        _isolated_references(
            self.cohorts, (*self.development, *self.validation, *self.qualification)
        )

    @property
    def cohorts_root(self) -> str:
        return self.cohorts.root

    @property
    def exploratory(self) -> bool:
        return self.direct is None

    @cached_property
    def _references(self) -> FrozenMap:
        # Match the identities sealed by develop_evaluator. This also checks a
        # saved report against the actual registered references on restart.
        return FrozenMap(
            {
                stage: digest(
                    [
                        self.plan.root,
                        [
                            (r.case_id, r.payload, r.signals, r.outcome, r.group)
                            for r in getattr(self, stage)
                        ],
                    ]
                )
                for stage in ("development", "validation", "qualification")
            }
        )

    @cached_property
    def root(self) -> str:
        original = digest(
            [
                "scorer-preparation-v1",
                self.cohorts_root,
                self.version,
                self.plan.root,
                self.incumbent.root,
                [p.root for p in self.alternatives],
                self.protected is not None,
                self.exploratory,
                self._references,
            ]
        )
        if self.solver is None:
            return original
        return digest(["scorer-preparation-solver-v1", original, self.solver.identity])

    @property
    def path(self) -> Path:
        return self.directory / f"{self.root}.json"

    def prepare(self, *, ledger: Ledger) -> dict[str, str]:
        ledger.check()
        if not self.path.exists():
            fitted = fit_scorer(
                self.plan,
                incumbent=self.incumbent,
                development=self.development,
                validation=self.validation,
                qualification=self.qualification,
                cohorts=self.cohorts,
                version=self.version,
                signals=self.signals,
                direct=self.direct,
                protected=self.protected,
                alternatives=self.alternatives,
                solver=self.solver,
                ledger=ledger,
            )
            report = fitted.calibration.result.to_dict()
            record = {"binding": self.root, "report": report, "digest": digest([self.root, report])}
            self.directory.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=self.directory) as staging:
                path = Path(staging) / "report.json"
                with path.open("w", encoding="utf-8") as handle:
                    handle.write(canonical_json(record))
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(path, self.path)
        return {"notes": f"Qualified development scorer {self.scorer.calibration.root}"}

    @cached_property
    def scorer(self) -> DevelopmentScorer:
        if not self.path.is_file():
            raise ValueError("complete the authorized scorer preparation first")
        event = json.loads(self.path.read_text(encoding="utf-8"))
        if event.get("binding") != self.root or event.get("digest") != digest(
            [self.root, event.get("report")]
        ):
            raise ValueError("invalid saved calibration or changed scorer binding")
        report = _restore_report(
            self.plan,
            event["report"],
            self._references,
            self.incumbent,
            solver_identity=None if self.solver is None else self.solver.identity,
        )
        calibrated = CalibratedEvaluator(
            report,
            self.signals,
            self.direct if self.direct is not None else _unavailable,
            self.protected,
        )
        return DevelopmentScorer(calibrated, self.cohorts, self.version, self.exploratory)

    def __call__(self, config: Config, cohort: Cohort, *, ledger: Ledger) -> list[dict[str, Any]]:
        return self.scorer(config, cohort, ledger=ledger)

    def evaluate(self, config: Config, cohort: Cohort, *, ledger: Ledger) -> list[dict[str, Any]]:
        return self.scorer.direct(config, cohort, ledger=ledger)


def _gates(cohorts: Cohorts) -> tuple[Cohort, ...]:
    return (
        *cohorts.confirmations,
        *cohorts.verifications,
        *cohorts.audits,
        *cohorts.monitoring,
    )


def _survey_metrics(host: Host, goal: Goal) -> tuple[Metric, ...]:
    """Resolve satisfaction by registered identity, including secondary and protected axes."""

    def survey(name: str) -> bool:
        words = re.split(r"[^a-z0-9]+", name.casefold())
        return bool({"satisfaction", "csat", "customersatisfaction"}.intersection(words))

    aliases = {metric for alias, metric in host.metrics.items() if survey(alias)}
    return tuple(metric for metric in goal.metrics if metric in aliases or survey(metric.key))


def _confirmation_panels(host: Host) -> dict[str, Cohort]:
    """Freeze every reduced panel reachable before a candidate opens a fresh gate."""
    panels = {}
    for route in host.routes:
        if route.confirmation_groups is not None:
            for gate in host.cohorts.confirmations:
                panel = host.route_cohort(route, gate, "confirmation")
                if len(panel.cases) < len(gate.cases):
                    panels[panel.root] = panel
    return panels


def _gate_questions(
    study: Study, gates: Sequence[Cohort], goal: Goal, census: bool, panels: Sequence[Cohort]
) -> list[str]:
    """Check each planned assessment, including the independent audit and monitoring."""
    questions = []
    expected = study.details["strata"]
    primary = next(c for c in goal.criteria if c.metric == goal.primary)
    # Each route chooses its panel before opening the gate. No second look
    # at the remaining cases is allowed, so only gates count toward alpha.
    for gate in (*gates, *panels):
        counts = Counter(c.group for c in gate.cases if primary.subgroup in (None, c.stratum))
        # The session estimator weights observations, so a single very large
        # entity can leave fewer independent units than the raw entity count.
        effective = (
            len(counts)
            if census or not counts
            else counts.total() ** 2 / sum(n * n for n in counts.values())
        )
        if effective < study.required_groups:
            questions.append(
                f"Can you supply {study.required_groups} effective independent groups for {gate.name} "
                f"({effective:.2f} available)?"
            )
        if expected is not None:
            missing = sample_balance([c.stratum for c in gate.cases], expected).missing
            if missing:
                questions.append(
                    f"Can you supply {gate.name} cases for strata {', '.join(missing)}?"
                )
    if not census and gates:
        last_alpha = look_alpha(goal.alpha, len(gates)) / (6 * len(goal.criteria))
        planned = study.details["per_look_alpha"]
        if planned > last_alpha and not math.isclose(planned, last_alpha, rel_tol=1e-12):
            questions.append("Can the study plan power for all registered gates and criteria?")
        if goal.primary.aggregation == "p95":
            questions.append("Which quantile-specific study supports the primary p95 outcome?")
    return questions


def study_questions(host: Host, goal: Goal) -> tuple[str, ...]:
    """Check delegated bindings against the resolved request before funding work."""
    questions = []
    scorer = host.development
    panels = _confirmation_panels(host)
    if isinstance(scorer, (ScorerPreparation, DevelopmentScorer)):
        development = host.cohorts.development
        if (panels and not host.exploratory) or any(
            len(host.route_cohort(route, development, "search").cases) < len(development.cases)
            for route in host.routes
        ):
            questions.append("Can each route use the full cohorts registered for this scorer?")
        plan = (
            scorer.plan if isinstance(scorer, ScorerPreparation) else scorer.calibration.result.plan
        )
        direct = {key for key, _, _ in plan.objective.rules}
        fields = direct | set(plan.objective.priorities)
        missing = sorted({m.key for m in goal.metrics} - fields)
        if missing:
            questions.append(f"Which direct scorer supplies {', '.join(missing)}?")
        metric = next((m for m in goal.objectives if m.key == plan.metric), None)
        if metric is None or metric.sign != plan.objective.direction(plan.metric):
            questions.append(
                f"Which unprotected objective and direction match the {plan.metric} scorer?"
            )
        elif metric.reference != plan.reference_id:
            questions.append(
                f"Can you qualify the scorer against the registered reference for {plan.metric}?"
            )
    study = host.study
    surveys = _survey_metrics(host, goal)
    if (
        surveys
        and not host.exploratory
        and (
            (isinstance(study, Study) and study.method != "matched-randomized")
            or (study is None and isinstance(scorer, (ScorerPreparation, DevelopmentScorer)))
        )
    ):
        questions.append(
            "Which authorized fresh survey measures satisfaction with each new response?"
        )
    if isinstance(study, Study) and not host.exploratory and study.ready:
        for metric in surveys or (goal.primary,):
            if study.details["reference"] != metric.reference:
                questions.append(f"Can the study use the registered reference for {metric.key}?")
        if study.details.get("primary", goal.primary.root) != goal.primary.root:
            questions.append(f"Can the study use the registered reference for {goal.primary.key}?")
        if "survey_metrics" in study.details and any(
            metric.key not in study.details["survey_metrics"] for metric in surveys
        ):
            questions.append("Can the study cover the additional survey outcomes?")
        gates = _gates(host.cohorts)
        if tuple(panels) != study.details.get("confirmation_panels", ()) or (
            "schedule" in study.details
            and (
                study.details["schedule"] != tuple(c.root for c in gates)
                or study.details["census"] != host.census
            )
        ):
            questions.append("Can the study be planned again for the changed evidence schedule?")
        questions.extend(_gate_questions(study, gates, goal, host.census, tuple(panels.values())))
    return tuple(questions)


def bind_study(
    host: Host,
    *,
    outcome: str,
    effect: float,
    sd: float,
    permissions: Sequence[str] = ("replay",),
    protocol: str | None = None,
    minimum_response: float | None = None,
    power: float = 0.8,
    precision: float | None = None,
    strata: Mapping[str, float] | None = None,
    scorer: ScorerPreparation | None = None,
) -> Host:
    """Select and register a study for a complete host without executing callbacks.

    The host declares how outcomes become observable. Use the tightest
    lifetime allocation across every registered assessment. A supplied scorer
    explicitly selects its own development and direct bindings and requires
    an existing preparation quote. No fit runs until session admission.
    """
    if host.study is not None:
        raise ValueError("a study is already registered")
    goal = host.goal
    if goal is None or not host.cohorts.confirmations:
        raise ValueError("register a goal and independent confirmation cohort to design the study")
    gates = _gates(host.cohorts)
    looks = len(gates)
    surveys = _survey_metrics(host, goal) or (goal.primary,)
    # look_alpha(a, L) = a / (L * (L+1)). assess then divides this by
    # six simultaneous estimates per criterion. Plan for the last allocation.
    study = plan_study(
        host.cohorts.confirmations[0],
        outcome=outcome,
        effect=effect,
        sd=sd,
        reference=surveys[0].reference if outcome == "satisfaction" else goal.primary.reference,
        permissions=permissions,
        protocol=protocol,
        minimum_response=minimum_response,
        power=power,
        alpha=goal.alpha,
        precision=precision,
        strata=strata,
        looks=looks,
        comparisons=6 * len(goal.criteria) * (looks + 1),
    )
    details = {
        **study.details,
        "primary": goal.primary.root,
        "schedule": [c.root for c in gates],
        "census": host.census,
    }
    panels = _confirmation_panels(host)
    if panels:
        details["confirmation_panels"] = list(panels)
    if outcome == "satisfaction":
        details["survey_metrics"] = [metric.key for metric in surveys]
    required = study.required_groups
    if not host.census and goal.primary.bounds and goal.primary.aggregation != "p95":
        # The native bounded gate can need more data than the Student model.
        # For true paired gain d, the chance its lower bound is nonpositive
        # is <= 1-power if d exceeds both the CI radius and a one-sided
        # sampling-deviation allowance. This sizes this contrast alone.
        low, high = goal.primary.bounds
        width = 2 * (high - low)
        critical = math.sqrt(math.log(2 / study.details["per_look_alpha"]))
        slack = math.sqrt(-math.log1p(-power))
        need = width * (critical + slack) / effect
        if precision is not None:
            need = max(need, width * critical / precision)
        if not math.isfinite(need * need):
            raise ValueError("bounded gain requires more groups than can be represented")
        bounded = math.ceil(need * need / 2)
        details["bounded_gain_groups"] = bounded
        required = max(required, bounded)
    study = replace(study, required_groups=required, details=FrozenMap(details))
    if study.ready:
        questions = _gate_questions(study, gates, goal, host.census, tuple(panels.values()))
        study = replace(study, questions=tuple(questions))
    if scorer is None:
        return replace(host, study=study)
    if host.prepare is not None or host.development is not None:
        raise ValueError("scorer preparation cannot overwrite existing preparation or development")
    return replace(
        host,
        study=study,
        prepare=scorer.prepare,
        development=scorer,
        evaluate=scorer.evaluate,
        evaluator_id=scorer.version,
        exploratory=host.exploratory or scorer.exploratory,
    )
