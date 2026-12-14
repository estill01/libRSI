"""One prespecified split, selected on training families and checked on a locked holdout."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import count, product
from typing import NamedTuple

from ...identity import FrozenMap, digest
from ..contracts import Data, Record, Row, fingerprint
from ..portable import Fact, Knowledge
from ._records import Feature, Outcome, Plan

type Context = tuple[int | bool, ...]


@dataclass(frozen=True, slots=True)
class Stats(Record):
    families: int
    unmeasured: int
    negative: int
    failures: int
    breaches: int
    cost: int
    best_local: int
    signed_total: int
    lower: int
    upper: int

    @property
    def mean(self) -> float | None:
        if self.unmeasured or not self.families:
            return None
        return self.signed_total / self.families


@dataclass(frozen=True, slots=True)
class Cell(Record):
    values: Context
    stats: Stats


@dataclass(frozen=True, slots=True)
class Advantage(Record):
    """Policy gain relative to a simpler policy at this phase's fixed context mix."""

    families: int
    total: int | None
    lower_total: int
    upper_total: int

    @property
    def mean(self) -> float | None:
        return None if self.total is None else self.total / self.families


@dataclass(frozen=True, slots=True)
class Split(Record):
    feature: str
    upper: bool
    inside: Stats
    outside: Stats
    vs_local: Advantage
    vs_blanket: Advantage
    margin: int
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Phase(Record):
    plan: str
    evidence: str
    overall: Stats
    unmapped: Stats
    issues: Data
    cells: tuple[Cell, ...]
    splits: tuple[Split, ...]


def _radius(plan: Plan, n: int) -> int:
    # Union across both phases, both arms of every split, all joint
    # contexts and both summary rows. Arms are shared by both directions.
    cells = math.prod(len(f.values) for f in plan.features)
    looks = 2 * (2 * len(plan.features) + cells + 2)
    width = plan.bound * math.sqrt(2 * math.log(2 * looks / plan.alpha) / n)
    return math.ceil(math.nextafter(width, math.inf))


def _stats(plan: Plan, rows: Sequence[Outcome]) -> Stats:
    n = len(rows)
    increments = [r.increment for r in rows]
    missing = increments.count(None)
    known = [v for v in increments if v is not None]
    total = sum(known)
    bound = plan.bound
    lower, upper = -bound, bound
    if n:
        radius = _radius(plan, n)
        # Unknown increments take their least favorable endpoints. Keep
        # endpoints integral and round each bound outwards.
        lower = max(-bound, (total - missing * bound) // n - radius)
        upper = min(bound, -((-total - missing * bound) // n) + radius)
    return Stats(
        families=n,
        unmeasured=missing,
        negative=sum(v < 0 for v in known),
        failures=sum(r.failures for r in rows),
        breaches=sum(r.breaches for r in rows),
        cost=sum(r.cost for r in rows),
        best_local=sum(r.best_local or 0 for r in rows),
        signed_total=total,
        lower=lower,
        upper=upper,
    )


def _context(plan: Plan, row: Outcome, issues: Counter[str]) -> Context | None:
    if not row.facts.keys() <= {f.name for f in plan.features}:
        raise ValueError("undeclared context field")
    values: list[bool | int] = []
    for feature in plan.features:
        name, contract = feature.name, feature.contract
        if name not in row.facts:
            issues["missing"] += 1
            continue
        fact = Fact.from_dict(row.facts[name])
        value = fact.value
        if fact.status != "observed":
            issues[fact.status] += 1
        elif fact.expires_at is not None and fact.expires_at <= row.started_at:
            issues["expired"] += 1
        elif (
            type(value) is not type(feature.values[0])
            or fact.unit != contract.unit
            or fact.definition != contract.definition
        ):
            issues["contract"] += 1
        elif value is None or value not in feature.values:
            issues["outside_domain"] += 1
        else:
            values.append(value)
    return tuple(values) if len(values) == len(plan.features) else None


def _split(
    plan: Plan,
    feature: Feature,
    upper: bool,
    cells: tuple[Cell, ...],
    groups: dict[Context, list[Outcome]],
    unmapped: Stats,
) -> Split:
    index = plan.features.index(feature)
    inside: list[Outcome] = []
    outside: list[Outcome] = []
    supported = []
    for cell in cells:
        if feature.upper(cell.values[index]) == upper:
            inside.extend(groups[cell.values])
            supported.append(cell.stats)
        else:
            outside.extend(groups[cell.values])
    chosen = _stats(plan, inside)
    other = _stats(plan, outside)
    # At the observed mix, selective transfer adds the chosen increments
    # relative to always-local, and avoids the rest relative to blanket use.
    # Reuse simultaneous arm bounds. Charge screening even on abstentions.
    n = chosen.families + other.families + unmapped.families
    cost = n * plan.screen_cost
    local = Advantage(
        families=n,
        total=None if chosen.unmeasured else chosen.signed_total - cost,
        lower_total=chosen.lower * chosen.families - cost,
        upper_total=chosen.upper * chosen.families - cost,
    )
    blanket = Advantage(
        families=n,
        total=None
        if other.unmeasured or unmapped.unmeasured
        else -other.signed_total - unmapped.signed_total - cost,
        lower_total=-other.upper * other.families - unmapped.upper * unmapped.families - cost,
        upper_total=-other.lower * other.families - unmapped.lower * unmapped.families - cost,
    )
    floor = min(c.lower for c in supported) - plan.screen_cost
    margin = min(floor - plan.minimum, chosen.lower - other.upper)
    reasons = tuple(
        code
        for code, blocked in (
            ("unmapped", unmapped.families > plan.max_unmapped),
            (
                "unmapped_adverse",
                unmapped.negative or unmapped.failures or unmapped.breaches or unmapped.unmeasured,
            ),
            (
                "sparse",
                any(c.stats.families - c.stats.unmeasured < plan.min_families for c in cells),
            ),
            ("unmeasured", chosen.unmeasured),
            ("failures", chosen.failures),
            ("breaches", chosen.breaches),
            ("uncertain_benefit", floor <= plan.minimum),
            ("uncertain_contrast", chosen.lower <= other.upper),
            ("uncertain_local", local.lower_total <= 0),
            ("uncertain_blanket", blanket.lower_total <= 0),
        )
        if blocked
    )
    return Split(feature.name, upper, chosen, other, local, blanket, margin, reasons)


def _phase(
    plan: Plan, rows: Sequence[Outcome], training: Fit | None
) -> tuple[Phase, frozenset[str]]:
    roster = plan.training if training is None else plan.validation
    if len(rows) != len(roster) or any(not isinstance(row, Outcome) for row in rows):
        raise ValueError("supply one outcome for every prespecified family")
    ordered = sorted(rows, key=lambda row: row.family)
    if tuple(row.family for row in ordered) != roster:
        raise ValueError("outcome roster does not match the plan")
    seen = set(training._identities) if training else set()
    pin = plan.root
    issues: Counter[str] = Counter()
    unmapped: list[Outcome] = []
    groups: dict[Context, list[Outcome]] = {
        values: [] for values in product(*(feature.values for feature in plan.features))
    }
    for row in ordered:
        if row.plan != pin:
            raise ValueError("outcome belongs to another plan")
        identities = {row.family, *row.lineage}
        if seen & identities:
            raise ValueError("project families and their lineage must be disjoint")
        seen.update(identities)
        if row.increment is not None and abs(row.increment) > plan.bound:
            raise ValueError("signed benefit exceeds the prespecified bound")
        context = _context(plan, row, issues)
        if context is None:
            unmapped.append(row)
        else:
            groups[context].append(row)
    cells = tuple(Cell(values, _stats(plan, members)) for values, members in groups.items())
    missing = _stats(plan, unmapped)
    # Holdout outcomes never choose a different cut or orientation.
    chosen = training.selected if training else None
    splits = tuple(
        _split(plan, feature, upper, cells, groups, missing)
        for feature in plan.features
        for upper in (False, True)
        if chosen is None or (feature.name, upper) == (chosen.feature, chosen.upper)
    )
    evidence = digest(
        ["librsi.exchange.conditions.rows.v1", [digest(r.to_dict()) for r in ordered]]
    )
    return (
        Phase(pin, evidence, _stats(plan, ordered), missing, FrozenMap(issues), cells, splits),
        frozenset(seen),
    )


def _shift(a: Phase, b: Phase) -> int:
    """Total variation across all declared cells and the unmapped bucket, rounded up."""
    n, m = a.overall.families, b.overall.families
    first = [a.unmapped, *(c.stats for c in a.cells)]
    second = [b.unmapped, *(c.stats for c in b.cells)]
    distance = sum(abs(x.families * m - y.families * n) for x, y in zip(first, second, strict=True))
    return -((-distance * 1_000_000) // (2 * n * m))


@dataclass(frozen=True, slots=True)
class Fit:
    plan: Plan
    training: Phase
    _identities: frozenset[str] = field(repr=False)

    def __post_init__(self) -> None:
        if self.training.plan != self.plan.root:
            raise ValueError("training summary belongs to another plan")

    @property
    def selected(self) -> Split | None:
        return max(
            (s for s in self.training.splits if not s.reasons),
            key=lambda s: s.margin,
            default=None,
        )

    def validate(self, rows: Sequence[Outcome]) -> Report:
        """Evaluate the frozen split once on the reserved families."""
        if self.selected is None:
            raise ValueError("no split qualified on training data, preserve the holdout")
        validation, _ = _phase(self.plan, rows, self)
        return Report(self, validation)


@dataclass(frozen=True, slots=True)
class Report:
    fit: Fit
    validation: Phase

    def __post_init__(self) -> None:
        split = self.fit.selected
        if (
            not split
            or self.validation.plan != self.fit.training.plan
            or self.validation.evidence == self.fit.training.evidence
            or len(self.validation.splits) != 1
            or self.validation.splits[0].feature != split.feature
            or self.validation.splits[0].upper != split.upper
        ):
            raise ValueError("validation must check the selected branch")

    @property
    def shift_ppm(self) -> int:
        return _shift(self.fit.training, self.validation)

    @property
    def reasons(self) -> tuple[str, ...]:
        reasons = self.validation.splits[0].reasons
        if self.shift_ppm > self.fit.plan.max_shift_ppm:
            reasons += ("context_shift",)
        return reasons

    @property
    def qualified(self) -> bool:
        return not self.reasons

    def to_dict(self) -> Row:
        """A local audit summary. Keep these sensitive aggregates private."""
        return {
            "schema": 1,
            "plan": self.fit.plan.root,
            "training": self.fit.training.to_dict(),
            "validation": self.validation.to_dict(),
            "shift_ppm": self.shift_ppm,
            "reasons": list(self.reasons),
        }

    @property
    def root(self) -> str:
        return digest(["librsi.exchange.conditions.report.v1", self.to_dict()])

    def compile(self, *, base: Knowledge | None = None, version: int | None = None) -> Knowledge:
        """Emit a membership test, without outcome aggregates or family identifiers."""
        split = self.fit.selected
        if not self.qualified or split is None:
            raise PermissionError("a portable condition requires independent validation")
        return _compile(self.fit.plan, Branch(split.feature, split.upper), base, version)


class Branch(NamedTuple):
    """Shape of a compiled condition. This carries no evidence of qualification."""

    feature: str
    upper: bool


def _compile(plan: Plan, branch: Branch, base: Knowledge | None, version: int | None) -> Knowledge:
    if (base.root if base else None) != plan.base_root:
        raise ValueError("preserve the pinned original graph")
    if version is None:
        version = base.version + 1 if base else 1
    if base and (
        base.package != plan.package or type(version) is not int or version <= base.version
    ):
        raise ValueError("use a newer graph version for the same release")
    original = base.to_dict() if base else {}
    inputs: Row = original.get("inputs", {})
    nodes: Row = original.get("nodes", {})
    claims: list[Row] = original.get("claims", [])
    for feature in plan.features:
        contract = feature.contract.to_dict()
        if feature.name in nodes or inputs.setdefault(feature.name, contract) != contract:
            raise ValueError("study feature conflicts with the original graph")
    ids = count()

    def claim_id(name: str) -> str:
        used = {c["id"] for c in claims}
        suffixes = count(1)
        candidate = name
        while candidate in used:
            candidate = f"{name}.{next(suffixes)}"
        return candidate

    def node(op: str, left: str, right: str | int | bool) -> str:
        key = f"condition{next(ids)}"
        while key in inputs or key in nodes:
            key = f"condition{next(ids)}"
        nodes[key] = [op, left, right]
        return key

    for i, feature in enumerate(plan.features):
        allowed = node("eq", feature.name, feature.values[0])
        for value in feature.values[1:]:
            allowed = node("or", allowed, node("eq", feature.name, value))
        claims.append(
            dict(
                id=claim_id(f"scope{i}"),
                kind="assumption",
                node=allowed,
                statement=f"{feature.name} is in the independently checked context domain",
            )
        )
    selected = next(f for f in plan.features if f.name == branch.feature)
    if selected.cut is None:
        gate = node("eq", selected.name, branch.upper)
    else:
        gate = node("ge" if branch.upper else "lt", selected.name, selected.cut)
    claims.append(
        dict(
            id=claim_id("applicability"),
            kind="requirement",
            node=gate,
            statement=f"Context matches the validated branch for {plan.valuation.definition} ({plan.valuation.unit})",
        )
    )
    return Knowledge.from_dict(
        dict(
            schema=1,
            package=plan.package,
            version=version,
            inputs=inputs,
            nodes=nodes,
            claims=claims,
        )
    )


def inspect_condition(
    plan: Plan,
    graph: Knowledge,
    *,
    base: Knowledge | None = None,
    version: int | None = None,
) -> Branch:
    """Recognize only an exact compiler output under a locally approved contract.

    Check the expected version independently of the incoming graph. This checks
    the finite domain, branch and all original claims. Several studies can emit
    the same graph. Only a separate evidence replay can establish which branch
    was selected and whether it qualified.
    """
    if not isinstance(plan, Plan) or not isinstance(graph, Knowledge):
        raise ValueError("supply a plan and a typed knowledge graph")
    if base is not None and not isinstance(base, Knowledge):
        raise ValueError("supply the typed original graph")
    # Read a candidate from the final gate, then reconstruct the entire graph.
    # Trying every branch can hit the byte limit on a different, longer branch.
    gate = graph.nodes.get(graph.claims[-1].node)
    if gate is not None and len(gate) == 3:
        for feature in plan.features:
            if feature.name == gate[1]:
                upper = gate[2] is True if feature.cut is None else gate[0] == "ge"
                branch = Branch(feature.name, upper)
                if _compile(plan, branch, base, version).root == graph.root:
                    return branch
    raise ValueError("expected the complete original graph and one exact condition")


def replay_study(
    plan: Plan,
    training: Sequence[Outcome],
    validation: Sequence[Outcome],
    *,
    expected_root: str,
) -> Report:
    """Recompute a committed report from both complete, private family rosters.

    A reproduced hold remains a hold. Use Report.compile and compare the output
    root to verify a particular delivered graph against a qualified result.
    """
    fingerprint(expected_root)
    report = fit(plan, training).validate(validation)
    if report.root != expected_root:
        raise ValueError("study does not reproduce the expected report")
    return report


def fit(plan: Plan, rows: Sequence[Outcome]) -> Fit:
    """Choose the largest conservative margin. Deterministic ties use name then side."""
    training, seen = _phase(plan, rows, None)
    return Fit(plan, training, seen)
