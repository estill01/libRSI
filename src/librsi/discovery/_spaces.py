"""Pure scope advice and checkpoint-bound changes to delegated search authority."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal
from typing import Any, Self

from ..identity import FrozenMap, digest
from .records import label, labels, number

LEVELS = ("parameter", "implementation", "architecture", "reformulation")
type Row = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class ChangeSpace:
    """Prices are incremental in a single host-declared unit."""

    level: str
    version: str = "1"
    size: int | None = None
    entry: float = 0
    exit: float = 0
    requires: tuple[str, ...] = ()
    gain: float | None = None

    def __post_init__(self) -> None:
        if (
            self.level not in LEVELS
            or self.size is not None
            and (type(self.size) is not int or self.size < 1)
        ):
            raise ValueError("unknown change space or invalid size")
        label(self.version)
        object.__setattr__(self, "requires", labels(self.requires))
        for value in (self.entry, self.exit):
            number(value, positive=True)
        if self.gain is not None:
            number(self.gain)

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap(dict(schema=1, **asdict(self))).to_dict()

    @property
    def root(self) -> str:
        return digest(self.to_dict())


def recommend_space(
    spaces: Sequence[ChangeSpace],
    *,
    permitted: Sequence[str] | Authority,
    history: Sequence[Row] = (),
    plateau: bool = False,
    current: str = "parameter",
    available: float | None = None,
    capabilities: Sequence[str] = (),
) -> dict[str, Any]:
    """Rank eligible levels without discarding previous observations or editing a grant."""
    registered = {s.level: s for s in spaces}
    allowed = set(permitted.permitted if isinstance(permitted, Authority) else labels(permitted))
    bindings = set(labels(capabilities))
    if (
        type(plateau) is not bool
        or current not in registered
        or len(registered) != len(spaces)
        or not allowed <= set(LEVELS)
    ):
        raise ValueError("register each level once and specify the current space")
    if isinstance(permitted, Authority) and not permitted.allows(registered[current]):
        raise ValueError("transition pricing requires the approved current space")
    capacity = None if available is None else Decimal(str(number(available, positive=True)))
    explored: dict[str, set[str]] = {k: set() for k in registered}
    for trial in history:
        if (
            trial.get("source", "development") != "development"
            or trial.get("search", {}).get("source", "development") != "development"
        ):
            raise ValueError("space coverage requires development observations")
        level = trial["level"]
        if level in registered and trial.get("version", "1") == registered[level].version:
            explored[level].add(digest(trial["config"]))
    coverage = {}
    exclusions = {}
    costs = {}
    return_costs = {}
    candidates = []
    for name, space in registered.items():
        visited = len(explored[name])
        coverage[name] = dict(
            tested=visited,
            size=space.size,
            space=space.root,
            version=space.version,
            exhausted=space.size is not None and visited >= space.size,
        )
        cost = (
            Decimal(0)
            if name == current
            else Decimal(str(registered[current].exit)) + Decimal(str(space.entry))
        )
        costs[name] = number(float(cost))
        return_costs[name] = (
            0.0
            if name == current
            else number(float(Decimal(str(space.exit)) + Decimal(str(registered[current].entry))))
        )
        if name not in allowed:
            exclusions[name] = "permission"
        elif isinstance(permitted, Authority) and not permitted.allows(space):
            exclusions[name] = "changed-space"
        elif not set(space.requires) <= bindings:
            exclusions[name] = "capability"
        elif coverage[name]["exhausted"]:
            exclusions[name] = "exhausted"
        elif plateau and name == current:
            exclusions[name] = "plateau"
        elif capacity is not None and cost > capacity:
            exclusions[name] = "price"
        elif space.gain is not None and Decimal(str(space.gain)) <= cost:
            exclusions[name] = "no-positive-net"
        else:
            # Without a common price of gain, first prefer continuing in
            # scope, then the least expensive available change.
            rank = (0, cost - Decimal(str(space.gain))) if space.gain is not None else (1, cost)
            candidates.append((*rank, name != current, LEVELS.index(name), name))
    choice = min(candidates)[-1] if candidates else None
    return dict(
        choice=choice,
        current=current,
        costs=costs,
        return_costs=return_costs,
        coverage=coverage,
        exclusions=exclusions,
        trigger="plateau" if plateau else "coverage" if coverage[current]["exhausted"] else "value",
        history_root=digest(history),
    )


@dataclass(frozen=True, slots=True)
class Authority:
    """Scope-only consent. Budgets, the journal and protected checks remain host-owned."""

    plan: str
    goal: str
    evaluator: str
    checkpoint: str
    ledger_root: str
    permitted: tuple[str, ...] = ("parameter",)
    incumbent: str | None = None
    protected: tuple[str, ...] = ()
    decisions: FrozenMap = field(default_factory=FrozenMap)
    grants: FrozenMap = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        for key in (self.plan, self.goal, self.evaluator, self.checkpoint, self.ledger_root):
            label(key)
        if self.incumbent is not None:
            label(self.incumbent)
        object.__setattr__(self, "decisions", FrozenMap(self.decisions))
        object.__setattr__(self, "grants", FrozenMap(self.grants))
        object.__setattr__(self, "protected", labels(self.protected))
        object.__setattr__(self, "permitted", labels(self.permitted))
        if not set(self.permitted) <= set(LEVELS):
            raise ValueError("unknown scope")
        for name, grant in self.grants.items():
            if (
                name not in self.permitted
                or name != grant["space"]["level"]
                or grant["contract"] != digest([self.goal, self.evaluator, self.protected])
            ):
                raise ValueError("changed grant requires fresh qualification")

    def allows(self, space: ChangeSpace) -> bool:
        """Initial host permissions are level-wide. Each expansion pins one exact space."""
        return space.level in self.permitted and (
            space.level not in self.grants
            or digest(self.grants[space.level]["space"]) == space.root
        )

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap({"schema": 1, **{k: getattr(self, k) for k in self.__slots__}}).to_dict()

    @classmethod
    def from_dict(cls, data: Row) -> Self:
        state = cls(**{k: v for k, v in data.items() if k != "schema"})
        if state.root != digest(data):
            raise ValueError("unknown scope checkpoint format")
        return state

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def request(
        self,
        space: ChangeSpace,
        *,
        risks: Sequence[str],
        checks: Sequence[str],
        alternatives: Sequence[str] = ("retain-incumbent",),
    ) -> FrozenMap:
        if not risks or not checks or not alternatives or space.level in self.permitted:
            raise ValueError("request one new level with risks, checks and alternatives")
        change = {
            "parent": self.root,
            "contract": digest([self.goal, self.evaluator, self.protected]),
            "space": space.to_dict(),
            "risks": labels(risks),
            "checks": labels(checks),
            "alternatives": labels(alternatives),
        }
        return FrozenMap({**change, "plan": digest(change)})

    def decide(self, request: Row, *, approval_id: str, plan: str, accept: bool) -> Self:
        """Return a state for atomic storage alongside the existing journal checkpoint."""
        label(approval_id)
        if type(accept) is not bool or plan != request.get("plan"):
            raise ValueError("consent must identify the exact changed plan")
        choice = digest(
            [
                request,
                plan,
                accept,
                self.goal,
                self.evaluator,
                self.checkpoint,
                self.ledger_root,
                self.protected,
                self.incumbent,
            ]
        )
        if approval_id in self.decisions:
            if self.decisions[approval_id] != choice:
                raise ValueError("conflicting approval")
            return self
        description = dict(request["space"])
        description.pop("schema", None)
        space = ChangeSpace(**description)
        expected = self.request(
            space,
            risks=request["risks"],
            checks=request["checks"],
            alternatives=request["alternatives"],
        )
        if digest(request) != digest(expected):
            raise ValueError(
                "stale approval, changed objective or evaluator requires fresh qualification"
            )
        return replace(
            self,
            plan=plan if accept else self.plan,
            permitted=(*self.permitted, space.level) if accept else self.permitted,
            decisions=FrozenMap({**self.decisions, approval_id: choice}),
            grants=FrozenMap({**self.grants, space.level: request}) if accept else self.grants,
        )
