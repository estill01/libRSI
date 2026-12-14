"""Matched, development-only bottleneck tests with explicit interaction accounting.

Rows use favorable score directions. This diagnostic surface never constructs
a deployable artifact, reads a private assessment or authorizes a change.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, field, fields
from decimal import Decimal
from itertools import combinations
from statistics import fmean, median
from typing import TYPE_CHECKING, Any

from ..components import ComponentObservation, analyze_components
from ..experimental.evidence import _name
from ..experimental.statistics import paired_effect
from ..identity import FrozenMap, digest
from ..resources import Ledger
from .economics import Option, Report, Vector, _amount, _fraction, _names, _vector, rank

if TYPE_CHECKING:
    from .tracing import Trace


@dataclass(frozen=True, slots=True)
class Observation:
    """An entity-linked case with only permitted development features and outcomes."""

    case: str
    group: str
    scores: Vector
    _: KW_ONLY
    features: Mapping[str, Any] = field(default_factory=FrozenMap)
    stages: Mapping[str, str] = field(default_factory=FrozenMap)
    failure: bool | None = False
    protected: bool = False
    severity: float = 1.0
    condition: str = "default"
    role: str = "development"

    def __post_init__(self) -> None:
        if self.role != "development":
            raise PermissionError("only development rows can enter a diagnosis")
        for key in (
            self.case,
            self.group,
            self.condition,
            *self.features,
            *self.stages,
            *self.stages.values(),
        ):
            _name(key)
        if type(self.protected) is not bool or (
            self.failure is not None and type(self.failure) is not bool
        ):
            raise ValueError("declare failures explicitly or use None for unknown outcomes")
        _amount(self.severity)
        object.__setattr__(self, "scores", _vector(self.scores, signed=True))
        for key in ("features", "stages"):
            object.__setattr__(self, key, FrozenMap(getattr(self, key)))

    def to_dict(self) -> Report:
        return FrozenMap({f.name: getattr(self, f.name) for f in fields(self)}).to_dict()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Observation:
        return cls(**data)

    @classmethod
    def from_trace(
        cls, case: str, group: str, scores: Vector, trace: Trace, **kwargs: Any
    ) -> Observation:
        report = trace.to_dict()
        if report["role"] != "development":
            raise PermissionError("cannot diagnose a held-out trace")
        features: Report = {}
        stages: dict[str, list[str]] = defaultdict(list)
        for span in report["spans"]:
            stage = span["stage"]
            stages[stage].append(span["category"] or span["result"])
            for key, value in span["features"].items():
                features[f"{stage}.{key}"] = value
        features["trace_complete"] = report["complete"]
        return cls(
            case,
            group,
            scores,
            features=features,
            stages={k: "+".join(v) for k, v in stages.items()},
            **kwargs,
        )


@dataclass(frozen=True, slots=True)
class Probe:
    """An explicitly offered development intervention. Prices are per batch."""

    name: str
    stages: tuple[str, ...]
    kind: str = "alternative"
    _: KW_ONLY
    cost: float = 0
    next_cost: float | None = None
    risk: float = 0
    requires: tuple[str, ...] = ()
    label_assisted: bool = False

    def __post_init__(self) -> None:
        _name(self.name)
        if self.kind not in (
            "ideal",
            "alternative",
            "ablation",
            "joint",
            "negative",
            "input",
            "information",
            "measurement",
            "objective",
        ):
            raise ValueError("unsupported intervention")
        if not self.stages or (self.kind == "joint" and len(self.stages) < 2):
            raise ValueError("name each stage changed by the intervention")
        if type(self.label_assisted) is not bool:
            raise ValueError("declare label access")
        _amount(self.cost)
        if self.next_cost is not None:
            _amount(self.next_cost)
        _fraction(self.risk)
        object.__setattr__(self, "stages", _names(self.stages))
        object.__setattr__(self, "requires", _names(self.requires))

    @property
    def diagnostic_only(self) -> bool:
        return self.label_assisted or self.kind not in ("alternative", "joint", "information")


def design(
    stages: Sequence[str], *, pairs: Sequence[tuple[str, str]] = (), cost: float = 0
) -> tuple[Probe, ...]:
    """Propose controls and substitutions. A host must approve every executed probe."""
    names = _names(stages)
    result = [Probe("control", names, "negative", cost=cost)]
    for key in names:
        result.extend(
            Probe(f"{kind}:{key}", (key,), kind, cost=cost, label_assisted=kind == "ideal")
            for kind in ("ablation", "ideal", "alternative")
        )
    for a, b in pairs:
        if not {a, b} <= set(names):
            raise ValueError("joint interventions require declared stages")
        result.append(Probe(f"joint:{a}+{b}", (a, b), "joint", cost=cost))
    _names([p.name for p in result])
    return tuple(result)


type Rows = Sequence[Observation]
type Panel = dict[str, Observation]


def _panel(rows: Rows) -> Panel:
    panel = {r.case: r for r in rows}
    if not panel or len(panel) != len(rows) or len({tuple(r.scores) for r in rows}) != 1:
        raise ValueError("use distinct development cases with identical outcome axes")
    return {k: panel[k] for k in sorted(panel)}


def _root(panel: Panel) -> str:
    return digest([r.to_dict() for r in panel.values()])


def _means(base: Panel, values: Vector) -> list[float]:
    by_group: dict[str, list[float]] = defaultdict(list)
    for case, value in values.items():
        by_group[base[case].group].append(value)
    return [fmean(v) for v in by_group.values()]


def _interval(values: list[float], census: bool, comparisons: int = 1) -> list[float | None]:
    if not census and len(values) < 2:
        return [None, None]
    result = paired_effect(
        values, method="finite" if census else "student", comparisons=comparisons
    )
    return [result.lower, result.upper]


def _patterns(base: Panel, census: bool) -> tuple[list[Report], dict[str, set[str]]]:
    """Recover overlapping failure subsets without using a withheld label."""
    columns: dict[tuple[str, str], Report] = defaultdict(dict)
    for case, row in base.items():
        for source, values in (("input", row.features), ("stage", row.stages)):
            for key, value in values.items():
                if type(value) in (bool, str, float, int):
                    columns[source, key][case] = value
        if row.protected:
            columns["outcome", "protected"][case] = True
    groups = sorted({r.group for r in base.values()}, key=digest)
    folds = [set(groups[i::2]) for i in range(2)]
    result = []
    affected = {}
    for (source, key), column in sorted(columns.items()):
        if all(type(v) in (float, int) for v in column.values()) and len(set(column.values())) > 8:
            threshold = median(column.values())
            column = {
                k: (">" if v > threshold else "<=") + str(threshold) for k, v in column.items()
            }
        partitions: dict[str, set[str]] = defaultdict(set)
        for case, value in column.items():
            partitions[digest(value)].add(case)
        for label, members in sorted(partitions.items()):
            cases = {k for k in members if base[k].failure or base[k].protected}
            if not cases or (len(members) == len(base) and source != "outcome"):
                continue
            entities = {base[k].group for k in cases}
            protected = sum(base[k].protected for k in cases)
            if len(entities) < 2 and not protected:
                continue
            prevalence = _means(base, {k: float(k in cases) for k in base})
            effects = []
            for fold in folds:
                selected = {
                    k: float(k in cases)
                    for k in members
                    if base[k].group in fold and base[k].failure is not None
                }
                rest = {
                    k: float(bool(r.failure or r.protected))
                    for k, r in base.items()
                    if k not in members and r.group in fold and r.failure is not None
                }
                if selected and rest:
                    effects.append(fmean(_means(base, selected)) - fmean(_means(base, rest)))
            stable = len(effects) == 2 and min(effects) > 0 and len(entities) >= 4
            identity = digest([source, key, label])
            affected[identity] = cases
            result.append(
                dict(
                    id=identity,
                    source=source,
                    key=key,
                    value=column[min(members)],
                    cases=len(cases),
                    groups=len(entities),
                    protected=protected,
                    prevalence=fmean(prevalence),
                    interval=_interval(prevalence, census),
                    severity=fmean(_means(base, {k: base[k].severity for k in cases})),
                    stable=stable,
                    fold_lift=effects,
                    evidence="descriptive",
                )
            )
    return result, affected


def _contrast(
    base: Panel, trial: Panel, probe: Probe, primary: str, census: bool, comparisons: int
) -> Report:
    if trial.keys() != base.keys():
        raise ValueError("intervention must retain every original case")
    keys = base[next(iter(base))].scores.keys()
    failures, breaks = set(), set()
    protected = 0
    for key, before in base.items():
        after = trial[key]
        if (
            before.group != after.group
            or before.condition != after.condition
            or after.scores.keys() != keys
            or (before.failure is None) != (after.failure is None)
        ):
            raise ValueError("unmatched group, condition or outcome")
        if before.failure and not after.failure:
            failures.add(key)
        if not before.failure and after.failure:
            breaks.add(key)
        protected += int(after.protected and not before.protected)
    gains, intervals, event_gain = {}, {}, {}
    for metric in keys:
        values = {
            k: float(Decimal(str(trial[k].scores[metric])) - Decimal(str(row.scores[metric])))
            for k, row in base.items()
        }
        matched = _means(base, values)
        gains[metric] = fmean(matched)
        intervals[metric] = _interval(matched, census, comparisons)
        event_gain[metric] = fmean(values.values())
    return dict(
        kind=probe.kind,
        stages=list(probe.stages),
        cost=probe.cost,
        next_cost=probe.cost if probe.next_cost is None else probe.next_cost,
        risk=probe.risk,
        requires=list(probe.requires),
        gain=gains[primary],
        gains=gains,
        event_gains=event_gain,
        intervals=intervals,
        fixed=len(failures),
        broken=len(breaks),
        protected_failures=protected,
        affected_share=(len(failures) + len(breaks)) / len(base),
        conditional_headroom=gains[primary] if probe.kind == "ideal" else None,
        feasible=not (probe.diagnostic_only or protected),
        diagnostic_only=probe.diagnostic_only,
        measurement=_root(trial),
    )


def _interactions(
    base: Panel,
    trials: dict[str, Panel],
    probes: Sequence[Probe],
    reports: dict[str, Report],
    primary: str,
    census: bool,
) -> list[Report]:
    """Compare actual joint interventions to both an additive and a union model."""
    results = []
    singles = [p for p in probes if p.kind == "alternative" and len(p.stages) == 1]
    for a, b in combinations(singles, 2):
        if a.stages == b.stages:
            continue
        ids = (a.name, b.name)
        repaired = [
            {k for k in base if base[k].failure and not trials[name][k].failure} for name in ids
        ]
        row: Report = dict(
            probes=list(ids),
            overlap=len(repaired[0] & repaired[1]),
            union_fixes=len(repaired[0] | repaired[1]),
            interaction=None,
        )
        results.append(row)
        joint = [
            p for p in probes if p.kind == "joint" and set(p.stages) == set(a.stages + b.stages)
        ]
        if len(joint) != 1 or any(sum(p.stages == v.stages for p in singles) > 1 for v in (a, b)):
            continue
        combined = joint[0].name
        matrix = [
            ((), base),
            (ids[:1], trials[a.name]),
            (ids[1:], trials[b.name]),
            (ids, trials[combined]),
        ]
        values = [
            _means(base, {k: r.scores[primary] for k, r in panel.items()}) for _, panel in matrix
        ]
        matched = [
            ComponentObservation(str(i), stages, v)
            for (stages, _), scores in zip(matrix, values, strict=True)
            for i, v in enumerate(scores)
        ]
        analysis = analyze_components(matched, components=ids)
        effect = analysis["overall"]["interactions"][0]["effect"]
        contrasts = [ab - x - y + o for o, x, y, ab in zip(*values, strict=True)]
        ga, gb, total_gain = (reports[k]["gain"] for k in (*ids, combined))
        row.update(
            joint=combined,
            interaction=effect,
            interval=_interval(contrasts, census),
            joint_gain=total_gain,
            attribution={a.name: [ga, total_gain - gb], b.name: [gb, total_gain - ga]},
            joint_only_fixes=sum(
                r.failure and not trials[combined][k].failure and k not in repaired[0] | repaired[1]
                for k, r in base.items()
                if r.failure is not None
            ),
            evidence=analysis["measurements_digest"],
        )
    return results


def _hypotheses(
    base: Panel,
    probes: Sequence[Probe],
    trials: dict[str, Panel],
    affected: dict[str, set[str]],
    census: bool,
    primary: str,
) -> list[Report]:
    """Falsifiable alternatives, including rivals to a stage explanation."""
    tests = {
        "input": "vary known input features",
        "information": "supply independent missing inputs",
        "objective": "check the desired output under a frozen alternative preference",
        "measurement": "blindly adjudicate labels",
        "null": "repeat with an inert substitution",
    }
    result = []
    for group, cases in affected.items():
        stages = {s for key in cases for s in base[key].stages} | {
            s for p in probes for s in p.stages
        }
        for cause, stage in [*((k, False) for k in tests), *((s, True) for s in sorted(stages))]:
            control = cause == "null" and not stage
            relevant = [
                p
                for p in probes
                if (
                    p.kind == "negative"
                    if control
                    else p.kind == cause
                    if not stage
                    else p.stages == (cause,) and p.kind in ("alternative", "ideal", "ablation")
                )
            ]
            findings = []
            for p in relevant:
                change = _means(
                    base,
                    {
                        k: trials[p.name][k].scores[primary] - base[k].scores[primary]
                        for k in sorted(cases)
                    },
                )
                lo, hi = _interval(change, census, len(probes))
                status = "unresolved"
                if lo is not None and hi is not None:
                    if control:
                        status = "contradicted" if lo > 0 or hi < 0 else "consistent"
                    elif p.kind == "ablation":
                        status = "supported" if hi < 0 else "contradicted" if lo >= 0 else status
                    else:
                        status = "supported" if lo > 0 else "contradicted" if hi <= 0 else status
                findings.append(
                    dict(probe=p.name, observed=fmean(change), interval=[lo, hi], status=status)
                )
            result.append(
                dict(
                    cluster=group,
                    cause=cause,
                    type="stage" if stage else "context",
                    competing="measurement" if control else "null",
                    prediction="no systematic change"
                    if control
                    else "repair increases the score or removal reduces it",
                    confounders=["shared upstream dependency", "case mix", "measurement drift"],
                    test=f"substitute {cause} on the same cases" if stage else tests[cause],
                    evidence="tested" if findings else "hypothesis",
                    findings=findings,
                )
            )
    return result


def diagnose(
    rows: Rows,
    *,
    probes: Sequence[Probe] = (),
    results: Mapping[str, Rows] | None = None,
    ledger: Ledger | None = None,
    evaluate: Callable[[Probe, Observation], Observation] | None = None,
    census: bool = False,
    primary: str = "quality",
) -> Report:
    """Run explicitly authorized probes or analyze already metered observations.

    A live callback receives only the original development row. The complete
    batch is charged before dispatch. A failed execution is still paid work.
    """
    base = _panel(rows)
    if type(census) is not bool or primary not in rows[0].scores:
        raise ValueError("declare population status and a measured primary axis")
    names = _names([p.name for p in probes])
    if evaluate is not None:
        if ledger is None or results is not None:
            raise ValueError("live probes require one ledger and no supplied results")
    elif set(results or {}) != set(names):
        raise ValueError("supply matched outcomes for every probe")
    clusters, affected = _patterns(base, census)
    failed = {k for k, r in base.items() if r.failure or r.protected}
    if failed:
        affected["overall"] = failed
    trials: dict[str, Panel] = {}
    reports: dict[str, Report] = {}
    fixes: set[str] = set()
    comparisons = max(1, len(probes) * len(rows[0].scores))
    for probe in probes:
        if evaluate is not None:
            assert ledger is not None
            ledger.child(probe.name).charge(evaluations=len(base), cost_usd=probe.cost)
            measured = [evaluate(probe, row) for row in base.values()]
        else:
            assert results is not None
            measured = list(results[probe.name])
        panel = _panel(measured)
        trials[probe.name] = panel
        report = _contrast(base, panel, probe, primary, census, comparisons)
        reports[probe.name] = report
        if report["feasible"]:
            fixes.update(k for k in failed if panel[k].failure is False and not panel[k].protected)
    confounded = any(
        r["kind"] == "negative"
        and any(
            lo is not None and hi is not None and (lo > 0 or hi < 0)
            for lo, hi in r["intervals"].values()
        )
        for r in reports.values()
    )
    # Preserve sparse or uncertain measurements as descriptions. A suggestion
    # needs evidence of primary improvement and no regression on other axes.
    comparable = {k: r for k, r in reports.items() if r["feasible"] and not r["requires"]}
    options = [
        k
        for k, r in comparable.items()
        if all(lo is not None and lo >= 0 for lo, _ in r["intervals"].values())
        and r["intervals"][primary][0] > 0
        and all(
            gain >= max(0.0, *(v["gains"][metric] for v in comparable.values()))
            for metric, gain in r["gains"].items()
        )
    ]
    best = min(
        options, key=lambda k: (-reports[k]["gain"], reports[k]["next_cost"], k), default=None
    )
    memberships = [members for cluster, members in affected.items() if cluster != "overall"]
    return dict(
        scope=_root(base),
        primary=primary,
        cases=len(base),
        groups=len({r.group for r in rows}),
        failures=len(failed),
        prevalence=len(failed) / len(base),
        grouped_prevalence=fmean(_means(base, {k: float(k in failed) for k in base})),
        protected_failures=sum(r.protected for r in rows),
        unknown=sum(r.failure is None for r in rows),
        unknown_loss=len(failed - fixes),
        distinct_fixes=len(fixes),
        overlapping=sum(sum(k in group for group in memberships) > 1 for k in failed),
        uncertainty="finite census" if census else "paired Student on independent group means",
        clusters=clusters,
        hypotheses=_hypotheses(base, probes, trials, affected, census, primary),
        probes=reports,
        interactions=_interactions(base, trials, probes, reports, primary, census),
        confounded=confounded,
        recommended=None if confounded else best,
    )


def prioritize(
    report: Report,
    *,
    current: Rows,
    available: Vector,
    uses: int,
    prices: Vector | None = None,
    completed: Sequence[str] = (),
    caution: float = 1,
) -> Report:
    """Rank the next independent experiments under declared traffic and uncertainty."""
    from ..sessions.policies import Policy

    _fraction(caution)
    if report["scope"] != _root(_panel(current)):
        return dict(choice=None, reason="stale_diagnosis")
    if report["confounded"]:
        return dict(choice=None, reason="confounded")
    options = []
    for name, row in report["probes"].items():
        if not row["feasible"] or any(v[0] is None for v in row["intervals"].values()):
            continue
        widths = {k: max(0.0, g - row["intervals"][k][0]) for k, g in row["gains"].items()}
        gains = {k: g - caution * widths[k] for k, g in row["gains"].items()}
        if max(gains.values()) > 0:
            options.append(
                Option(
                    name,
                    row["kind"],
                    {"dollars": row["next_cost"]},
                    gains,
                    uncertainty=widths,
                    requires=tuple(row["requires"]),
                    risk=row["risk"],
                    quality="development",
                )
            )
    return rank(
        options,
        available=available,
        prices=prices or {},
        completed=completed,
        policy=Policy(economic=bool(prices), uses_per_period=uses),
    )
