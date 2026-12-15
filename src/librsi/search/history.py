"""Local proposal order from complete, equally weighted development searches."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import InitVar, dataclass, field
from fractions import Fraction
from itertools import islice
from typing import Any

from .._reuse_ceiling import _Amount, _exact
from ..identity import FrozenMap, digest
from ..objectives import _units
from ..resources import Ledger
from .records import Proposal, SearchContext, SearchResult, Trial
from .space import Choice, Integer, Space


def _identity(value: str) -> None:
    if type(value) is not str or not value or value.strip() != value:
        raise ValueError("supply a nonempty identity without surrounding whitespace")


def _check(ledger: Ledger | None) -> None:
    if ledger is not None:
        ledger.check()


def _finite(space: Space) -> None:
    if type(space) is not Space or any(type(d) not in (Choice, Integer) for d in space.values()):
        raise ValueError("history requires a finite Choice or Integer space")


def _value(value: float) -> Fraction:
    # Beyond the exact integer range every finite binary64 value is
    # integral. Its short decimal rendering can differ by many counts
    # and reverse a mixed float/int comparison from the source search.
    if type(value) is float and abs(value) >= 2**53 and value.is_integer():
        return Fraction(value)
    return _units(value)


def _score(trial: Trial) -> Fraction:
    if (
        not isinstance(trial, Trial)
        or not isinstance(trial.config, FrozenMap)
        or type(trial.seed) is not int
        or trial.dimensions
        or not isinstance(trial.scores, tuple)
        or len(trial.scores) != 1
    ):
        raise ValueError("expected fixed-space trials with one maximized score")
    return _value(trial.scores[0])


@dataclass(frozen=True, slots=True)
class Development:
    """Snapshot one complete development search and its measured fallback.

    The caller identifies an independent group, versioned context and scalar
    objective. Fallback is always available in this group, on the same scale.
    The snapshot keeps the finite table locally and retains no search object.
    """

    group: str = field(repr=False)
    result: InitVar[SearchResult]
    context: str = field(kw_only=True, repr=False)
    maximize: str = field(kw_only=True, repr=False)
    fallback: float = field(kw_only=True, repr=False)
    ledger: InitVar[Ledger | None] = field(kw_only=True, default=None)
    root: str = field(init=False)
    space_root: str = field(init=False)
    _trace: str = field(init=False, repr=False)
    _rows: tuple[tuple[FrozenMap, Fraction], ...] = field(init=False, repr=False)

    def __post_init__(self, result: SearchResult, ledger: Ledger | None) -> None:
        _check(ledger)
        for name in (self.group, self.context, self.maximize):
            _identity(name)
        floor = _value(self.fallback)
        if (
            not isinstance(result, SearchResult)
            or result.stop_reason not in ("limit", "budget", "exhausted", "abstained", "stagnation")
            or not result.trials
        ):
            raise ValueError("expected a completed development search")
        _finite(result.space)
        observed: dict[str, tuple[int, Fraction]] = {}
        for trial in result.trials:
            _check(ledger)
            value = _score(trial)
            key = digest(trial.config)
            if key in observed:
                raise ValueError("duplicate configuration in development group")
            observed[key] = trial.seed, value

        rows = []
        trace = []
        # Bound traversal even when the first trial names a huge integer domain.
        for config in islice(result.space.grid(), len(observed) + 1):
            _check(ledger)
            key = digest(config)
            if key not in observed:
                raise ValueError("each group needs the complete finite configuration set")
            seed, value = observed.pop(key)
            trace.append((key, seed, str(value)))
            rows.append((config, max(floor, value)))
        if observed:
            raise ValueError("configuration outside the declared finite space")

        root = digest(
            ["development/v1", self.group, self.context, self.maximize, self.fallback, result.root]
        )
        object.__setattr__(self, "root", root)
        object.__setattr__(self, "space_root", result.space.root)
        object.__setattr__(self, "_rows", tuple(rows))
        # Labels, metadata clocks, traversal order and fallback cannot turn
        # one recorded set of measurements into two independent groups.
        object.__setattr__(self, "_trace", digest(trace))
        _check(ledger)


@dataclass(frozen=True, slots=True)
class _Shortlist:
    configs: tuple[FrozenMap, ...]
    means: tuple[Fraction, ...] = field(repr=False)
    _binding: FrozenMap
    _statistics: str = field(repr=False)

    def __post_init__(self) -> None:
        if (
            not isinstance(self._binding, FrozenMap)
            or not isinstance(self.configs, tuple)
            or not all(isinstance(c, FrozenMap) for c in self.configs)
            or self._binding["order"] != digest(self.configs)
            or self._binding["limit"] != len(self.configs)
            or not isinstance(self.means, tuple)
            or not all(isinstance(x, Fraction) for x in self.means)
            or self._statistics != digest([str(x) for x in self.means])
            or len(self.configs) != len(self.means)
        ):
            raise ValueError("history order or scores differ from the binding")

    @property
    def root(self) -> str:
        return digest(self._binding)

    @property
    def name(self) -> str:
        """Use this identity as the registered strategy name, including for resume."""
        return "history-" + self.root

    def propose(self, context: SearchContext) -> Proposal | None:
        """Skip exclusions and pending or observed points without extending the list."""
        return self.first_eligible(context, lambda point: True)

    def first_eligible(
        self, context: SearchContext, eligible: Callable[[FrozenMap], bool]
    ) -> Proposal | None:
        """Apply host filters only within the fixed selection."""
        context.ledger.check()
        _finite(context.space)
        if context.space.root != self._binding["space"]:
            raise ValueError("target space differs from the development space")
        if context.remaining <= 0:
            return None
        seen: set[str] = set()
        for config in context.excluded:
            context.ledger.check()
            seen.add(digest(config))
        for trial in context.trials:
            context.ledger.check()
            _score(trial)
            seen.add(digest(trial.config))
        for rank, config in enumerate(self.configs, 1):
            context.ledger.check()
            if digest(config) not in seen and eligible(config):
                context.ledger.check()
                provenance = FrozenMap({**self._binding, "root": self.root, "rank": rank})
                return Proposal(config, dimensions=FrozenMap(), provenance=provenance)
        return None


def _check_names(strategies: Mapping[str, object]) -> None:
    # Search checkpoints bind custom strategies by name and can return
    # before propose() is called. Preserve that identity through wrappers.
    for name, method in strategies.items():
        if isinstance(method, _Shortlist) and name != method.name:
            raise ValueError("register a history shortlist under its generated name")


@dataclass(frozen=True, slots=True)
class _Table:
    sources: tuple[Development, ...]
    totals: tuple[Fraction, ...]
    evidence: str
    context: str

    def strategy(self, order: Sequence[int], schema: str, ledger: Ledger | None) -> _Shortlist:
        first = self.sources[0]
        configs = tuple(first._rows[i][0] for i in order)
        means = tuple(self.totals[i] / len(self.sources) for i in order)
        binding = FrozenMap(
            {
                "schema": schema,
                "evidence": self.evidence,
                "context": self.context,
                "space": first.space_root,
                "limit": len(order),
                "order": digest(configs),
            }
        )
        result = _Shortlist(configs, means, binding, digest([str(x) for x in means]))
        _check(ledger)
        return result

    def pair_mean(self, left: int, right: int, ledger: Ledger | None) -> Fraction:
        total = Fraction()
        for group in self.sources:
            _check(ledger)
            total += max(group._rows[left][1], group._rows[right][1])
        return total / len(self.sources)


def _table(
    sources: Sequence[Development],
    context: str,
    maximize: str,
    target: str,
    limit: int,
    ledger: Ledger | None,
    max_cells: int | None = None,
) -> _Table:
    _check(ledger)
    for name in (context, maximize, target):
        _identity(name)
    if not isinstance(sources, Sequence):
        raise ValueError("supply a sequence of Development snapshots")
    count = len(sources)
    if count < 2:
        raise ValueError("supply at least two independent development groups")
    first = sources[0]
    if not isinstance(first, Development):
        raise ValueError("expected Development snapshots")
    if max_cells is not None and len(first._rows) < 2:
        raise ValueError("the comparison requires at least two configurations")
    if type(limit) is not int or not 1 <= limit <= len(first._rows):
        raise ValueError("limit must be a positive integer within the finite set")
    if max_cells is not None and count * len(first._rows) > max_cells:
        raise ValueError("development table exceeds max_cells")
    groups = {target}
    traces: set[str] = set()
    roots = []
    snapshots: list[Development] = []
    totals = [Fraction()] * len(first._rows)
    for source in islice(sources, count + 1):
        _check(ledger)
        if len(snapshots) == count:
            raise ValueError("development group count changed")
        if not isinstance(source, Development):
            raise ValueError("expected Development snapshots")
        if source.context != context or source.maximize != maximize:
            raise ValueError("development context and maximized score must match the target")
        if source.space_root != first.space_root or len(source._rows) != len(totals):
            raise ValueError("development spaces must match exactly")
        if source.group in groups or source._trace in traces:
            raise ValueError("reused group identity or development measurements")
        groups.add(source.group)
        traces.add(source._trace)
        roots.append(source.root)
        snapshots.append(source)
        for index, (_, value) in enumerate(source._rows):
            _check(ledger)
            totals[index] += value

    if len(snapshots) != count:
        raise ValueError("development group count changed")
    return _Table(
        tuple(snapshots), tuple(totals), digest(sorted(roots)), digest([context, maximize, target])
    )


def shortlist(
    sources: Sequence[Development],
    *,
    context: str,
    maximize: str,
    target: str,
    limit: int,
    ledger: Ledger | None = None,
) -> _Shortlist:
    """Rank configurations by exact mean score after per-group fallback.

    Declare a fresh target group and the same context and objective as the
    sources. Equal means retain space grid order. Register the returned strategy
    under its name. A proposal conveys no score, approval or access to a source.
    """
    table = _table(sources, context, maximize, target, limit, ledger)
    order = sorted(range(len(table.totals)), key=table.totals.__getitem__, reverse=True)[:limit]
    return table.strategy(order, "librsi.search.history/v1", ledger)


@dataclass(frozen=True, slots=True)
class _Direct:
    table: _Table
    method: _Shortlist
    first: int
    second: int
    addition: int
    with_leader: tuple[Fraction, ...]


def _direct(
    sources: Sequence[Development],
    context: str,
    maximize: str,
    target: str,
    max_cells: int,
    ledger: Ledger | None,
) -> _Direct:
    """Find the two individual leaders and best addition without enumerating pairs."""
    if type(max_cells) is not int or max_cells < 1:
        raise ValueError("max_cells must be a positive integer")
    table = _table(sources, context, maximize, target, 2, ledger, max_cells)
    totals = table.totals
    first, second = (1, 0) if totals[1] > totals[0] else (0, 1)
    for index in range(2, len(totals)):
        _check(ledger)
        if totals[index] > totals[first]:
            first, second = index, first
        elif totals[index] > totals[second]:
            second = index

    # Maximizing the pair mean also maximizes gain over this fixed leader.
    # Visit in grid order, retaining the earliest maximizer even on a zero gain.
    addition = second
    best = None
    means = []
    for index in range(len(totals)):
        if index == first:
            means.append(totals[first] / len(table.sources))
            continue
        value = table.pair_mean(first, index, ledger)
        means.append(value)
        if best is None or value > best:
            addition, best = index, value
    method = table.strategy((first, addition), "librsi.search.history.complement/v1", ledger)
    return _Direct(table, method, first, second, addition, tuple(means))


def complement(
    sources: Sequence[Development],
    *,
    context: str,
    maximize: str,
    target: str,
    max_cells: int,
    ledger: Ledger | None = None,
) -> _Shortlist:
    """Try the leading individual and then its best addition at a fixed depth of two.

    Each group keeps its fallback. Equal gains retain grid order. The strategy's
    means remain individual means. Bound groups times configurations by max_cells.
    The ledger checks cancellation and time. No evaluator or meter is invoked.
    """
    return _direct(sources, context, maximize, target, max_cells, ledger).method


@dataclass(frozen=True, slots=True)
class PairContrast:
    """A control's fitted mean and cost, with differences favoring the proposal."""

    configs: tuple[FrozenMap, ...]
    mean: Fraction
    cost: Fraction
    gross: Fraction
    net: Fraction
    same_actions: bool


@dataclass(frozen=True, slots=True)
class PairScreen:
    """Local development diagnostics only. No fresh qualification or permission."""

    method: _Shortlist
    groups: int
    cells: int
    pairs: int
    proposal: tuple[FrozenMap, FrozenMap]
    proposal_mean: Fraction
    proposal_cost: Fraction
    leader: PairContrast
    top_two: PairContrast
    complement: PairContrast

    @property
    def root(self) -> str:
        return digest(
            [
                "librsi.search.history.screen/v1",
                self.method.root,
                self.groups,
                self.cells,
                self.pairs,
                self.proposal,
                str(self.proposal_mean),
                str(self.proposal_cost),
                [
                    [r.configs, str(r.mean), str(r.cost), str(r.gross), str(r.net), r.same_actions]
                    for r in (self.leader, self.top_two, self.complement)
                ],
            ]
        )


def screen_pair(
    sources: Sequence[Development],
    proposed: Sequence[Mapping[str, Any]],
    *,
    costs: Mapping[str, _Amount],
    context: str,
    maximize: str,
    target: str,
    max_cells: int,
    ledger: Ledger | None = None,
) -> PairScreen:
    """Compare a fixed pair on the development table using all-in costs per job.

    Every selected probe must run independently of order, with the same fallback
    and the best score retained. Matching actions then imply equal gross quality.
    Matching development scores alone have no such implication. No target data
    are read or charges incurred. Include amortized setup in each submitted cost.
    """
    _check(ledger)
    names = ("proposal", "leader", "top_two", "complement")
    if not isinstance(costs, Mapping) or costs.keys() != set(names):
        raise ValueError("supply costs for proposal, leader, top_two and complement")
    prices = {name: _exact(costs[name]) for name in names}
    if min(prices.values()) < 0:
        raise ValueError("costs must be nonnegative")
    if not isinstance(proposed, Sequence) or len(proposed) != 2:
        raise ValueError("supply two configuration mappings")
    pair = proposed[0], proposed[1]
    if not all(isinstance(config, Mapping) for config in pair):
        raise ValueError("supply two configuration mappings")
    keys = tuple(digest(config) for config in pair)
    if keys[0] == keys[1]:
        raise ValueError("supply two distinct configurations")
    direct = _direct(sources, context, maximize, target, max_cells, ledger)
    table, first = direct.table, direct.first
    rows = table.sources[0]._rows
    positions = {}
    for i, (config, _) in enumerate(rows):
        _check(ledger)
        key = digest(config)
        if key in keys:
            positions[key] = i
    if len(positions) != 2:
        raise ValueError("proposed configurations must match the development grid")
    left, right = positions[keys[0]], positions[keys[1]]
    pairs = len(rows) - 1
    if first in (left, right):
        score = direct.with_leader[right if first == left else left]
    else:
        score = table.pair_mean(left, right, ledger)
        pairs += 1

    def contrast(name: str, other: int | None = None) -> PairContrast:
        indices = (first,) if other is None else (first, other)
        value = direct.with_leader[indices[-1]]
        gross = score - value
        return PairContrast(
            tuple(rows[i][0] for i in indices),
            value,
            prices[name],
            gross,
            gross - prices["proposal"] + prices[name],
            set(indices) == {left, right},
        )

    result = PairScreen(
        direct.method,
        len(table.sources),
        len(table.sources) * len(rows),
        pairs,
        (rows[left][0], rows[right][0]),
        score,
        prices["proposal"],
        contrast("leader"),
        contrast("top_two", direct.second),
        contrast("complement", direct.addition),
    )
    _check(ledger)
    return result
