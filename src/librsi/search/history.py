"""Local proposal order from complete, equally weighted development searches."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import InitVar, dataclass, field
from fractions import Fraction
from itertools import islice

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
    _check(ledger)
    for name in (context, maximize, target):
        _identity(name)
    if not isinstance(sources, Sequence):
        raise ValueError("supply a sequence of Development snapshots")
    sources = tuple(sources)
    if len(sources) < 2:
        raise ValueError("supply at least two independent development groups")
    if any(not isinstance(source, Development) for source in sources):
        raise ValueError("expected Development snapshots")
    first = sources[0]
    if type(limit) is not int or not 1 <= limit <= len(first._rows):
        raise ValueError("limit must be a positive integer within the finite set")
    groups = {target}
    traces: set[str] = set()
    roots = []
    totals = [Fraction()] * len(first._rows)
    for source in sources:
        _check(ledger)
        if source.context != context or source.maximize != maximize:
            raise ValueError("development context and maximized score must match the target")
        if source.space_root != first.space_root:
            raise ValueError("development spaces must match exactly")
        if source.group in groups or source._trace in traces:
            raise ValueError("reused group identity or development measurements")
        groups.add(source.group)
        traces.add(source._trace)
        roots.append(source.root)
        for index, (_, value) in enumerate(source._rows):
            _check(ledger)
            totals[index] += value

    order = sorted(range(len(totals)), key=totals.__getitem__, reverse=True)[:limit]
    configs = tuple(first._rows[i][0] for i in order)
    means = tuple(totals[i] / len(sources) for i in order)
    binding = FrozenMap(
        {
            "schema": "librsi.search.history/v1",
            "evidence": digest(sorted(roots)),
            "context": digest([context, maximize, target]),
            "space": first.space_root,
            "limit": limit,
            "order": digest(configs),
        }
    )
    _check(ledger)
    return _Shortlist(configs, means, binding, digest([str(x) for x in means]))
