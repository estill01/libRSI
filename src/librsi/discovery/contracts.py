"""Versioned discovery grants and the development-only view of a session.

Bindings are installed by a trusted host, never reconstructed from caller JSON.
The revision must change whenever an executor or pure proposal function changes.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import KW_ONLY, asdict, dataclass, field, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, digest
from ..sessions.host import Host, Route, _name, amounts
from ._journal import context
from .acquisition import Inquiry
from .diagnosis import Probe
from .lineage import development, projection_root
from .records import labels

if TYPE_CHECKING:
    from .knowledge import Catalog
    from .learning import ResearchMemory


@dataclass(frozen=True)
class Action:
    """A route's permitted operation and development prerequisites."""

    kind: str
    _: KW_ONLY
    stage: str = "generation"
    requires: tuple[str, ...] = ()
    source: str | None = None
    diagnostic: bool = False
    level: str = "parameter"
    impact: str | None = None
    info: Mapping[str, float] = field(default_factory=FrozenMap)
    review_risks: tuple[str, ...] = ()
    review_checks: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _name(self.kind)
        if self.stage not in {"diagnosis", "experiment", "generation", "persistence"}:
            raise ValueError("unknown research stage")
        if self.level not in {"parameter", "implementation", "architecture", "reformulation"}:
            raise ValueError("unknown change level")
        if isinstance(self.requires, str) or type(self.diagnostic) is not bool:
            raise ValueError("invalid discovery prerequisites")
        for key in (self.source, self.impact):
            if key is not None:
                _name(key)
        object.__setattr__(self, "requires", tuple(dict.fromkeys(_name(k) for k in self.requires)))
        object.__setattr__(self, "info", amounts(self.info))
        object.__setattr__(self, "review_risks", labels(self.review_risks))
        object.__setattr__(self, "review_checks", labels(self.review_checks))
        if bool(self.review_risks) != bool(self.review_checks):
            raise ValueError("a scope review needs both risks and required checks")
        if self.info and set(self.info) != {"prior", "posterior"}:
            raise ValueError("specify present and expected best downstream values")

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap(
            {k: v for k, v in vars(self).items() if v or k not in ("review_risks", "review_checks")}
        ).to_dict()


@dataclass(frozen=True)
class Development:
    """The only inputs made available to a discovery generator."""

    baseline: FrozenMap
    history: tuple[FrozenMap, ...]
    features: FrozenMap
    diagnosis: FrozenMap = field(default_factory=FrozenMap)


@dataclass(frozen=True)
class Proposal:
    config: Mapping[str, Any]
    route: Route

    def __post_init__(self) -> None:
        object.__setattr__(self, "config", FrozenMap(self.config))
        if not isinstance(self.route, Route):
            raise TypeError("expected a registered route")


@dataclass(frozen=True, kw_only=True)
class MethodAdvice:
    """A locally approved ordering hint for one registered baseline comparison.

    The host installs the permission callback. No caller-supplied document can
    instantiate it. History stores only stable references to this approval.
    """

    root: str
    package: str
    host: str
    metric: str
    stage: str
    baseline: str
    method: str
    permitted: Callable[[], bool] = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        for value in (self.root, self.package, self.host, self.metric):
            if (
                not isinstance(value, str)
                or len(value) != 64
                or set(value) - set("0123456789abcdef")
            ):
                raise ValueError("advice requires exact release, host and approval digests")
        if not callable(self.permitted) or _name(self.method) == _name(self.baseline):
            raise ValueError("bind two distinct methods and a local permission check")

    @staticmethod
    def comparison(*, metric: str, baseline: str, stage: str) -> dict[str, str]:
        """The extra context on findings prepared for this one comparison."""
        return dict(exchange_stage=stage, exchange_baseline=baseline, exchange_metric=metric)

    def to_dict(self) -> dict[str, str]:
        return {k: v for k, v in vars(self).items() if k != "permitted"}


@dataclass(frozen=True)
class DiscoverySpec:
    """An opt-in registration extending the existing host's scope and meters."""

    environment: str
    actor: str
    _: KW_ONLY
    profile: str = "default"
    revision: str = "1"
    parallelism: int = 1
    actions: Mapping[str, Action] = field(default_factory=dict)
    sources: Mapping[str, str] = field(default_factory=FrozenMap)
    probes: Mapping[str, Probe] = field(default_factory=dict)
    inquiries: Mapping[str, Inquiry] = field(default_factory=dict)
    prices: Mapping[str, float] = field(default_factory=FrozenMap)
    propose: Callable[[Development], Sequence[Proposal]] | None = None
    memory: ResearchMemory | None = None
    catalog: Catalog | None = None
    family: str = "default"
    features: Mapping[str, Any] = field(default_factory=FrozenMap)
    policy_root: str | None = None
    dependencies: Mapping[str, str] = field(default_factory=FrozenMap)
    advice: MethodAdvice | None = None

    def __post_init__(self) -> None:
        for key in (self.environment, self.actor, self.profile, self.revision, self.family):
            _name(key)
        if type(self.parallelism) is not int or self.parallelism not in (1, 2):
            raise ValueError("development parallelism must be one or two")
        for field_name in ("sources", "dependencies"):
            bindings = {_name(k): _name(v) for k, v in getattr(self, field_name).items()}
            object.__setattr__(self, field_name, FrozenMap(bindings))
        object.__setattr__(self, "prices", amounts(self.prices))
        object.__setattr__(self, "features", context(self.features))
        if self.propose is not None and not callable(self.propose):
            raise TypeError("register a pure proposal callback")
        if self.policy_root is not None:
            _name(self.policy_root)
            if self.memory is None:
                raise ValueError("a research revision needs a memory binding")
        for library in (self.memory, self.catalog):
            if library is not None and library.profile != self.profile:
                raise PermissionError("research profile mismatch")
        actions = {_name(key): value for key, value in self.actions.items()}
        for name, action in actions.items():
            if name == "stop" or not isinstance(action, Action):
                raise ValueError("expected a named discovery action")
            if action.source is not None and action.source not in self.sources:
                raise PermissionError("information source is outside this grant")
        for method, probe in self.probes.items():
            if not isinstance(probe, Probe) or method not in actions or probe.name != method:
                raise ValueError("bind a probe to its exact host operation")
            if probe.diagnostic_only and not actions[method].diagnostic:
                raise PermissionError("assisted controls cannot become deployable actions")
        object.__setattr__(self, "probes", MappingProxyType(dict(self.probes)))
        inquiries = dict(self.inquiries)
        for method, inquiry in inquiries.items():
            if (
                not isinstance(inquiry, Inquiry)
                or method not in actions
                or actions[method].source != inquiry.source
                or self.sources.get(inquiry.source) != inquiry.version
            ):
                raise PermissionError("inquiry requires a versioned action and source")
            if not inquiry.operational and not actions[method].diagnostic:
                raise ValueError("development-only inquiries cannot be deployed")
        object.__setattr__(self, "inquiries", MappingProxyType(inquiries))
        pending = set(actions)
        while pending:
            ready = {k for k in pending if set(actions[k].requires) <= actions.keys() - pending}
            if not ready:
                raise ValueError("unknown or circular discovery prerequisites")
            pending -= ready
        if self.advice is not None and (
            not isinstance(self.advice, MethodAdvice)
            or any(
                key not in actions
                or actions[key].stage != self.advice.stage
                or actions[key].diagnostic
                or actions[key].source is not None
                or key in self.probes
                or key in self.inquiries
                for key in (self.advice.method, self.advice.baseline)
            )
        ):
            raise PermissionError("advice needs two registered peer methods")
        object.__setattr__(self, "actions", MappingProxyType(actions))

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap(
            dict(
                schema=1,
                environment=self.environment,
                actor=self.actor,
                profile=self.profile,
                revision=self.revision,
                actions={k: v.to_dict() for k, v in self.actions.items()},
                sources=self.sources,
                probes={k: asdict(v) for k, v in self.probes.items()},
                inquiries={k: v.to_dict() for k, v in self.inquiries.items()},
                prices=self.prices,
                propose=self.propose is not None,
                memory=self.memory is not None,
                catalog=self.catalog is not None,
                family=self.family,
                features=self.features,
                policy_root=self.policy_root,
                dependencies=self.dependencies,
                **({"advice": self.advice.to_dict()} if self.advice is not None else {}),
                **({"parallelism": self.parallelism} if self.parallelism != 1 else {}),
            )
        ).to_dict()

    def contract(self, host: Host) -> FrozenMap:
        if self.advice is not None:
            unassisted = replace(host, discovery=replace(self, advice=None))
            if unassisted.root != self.advice.host:
                raise PermissionError("this approval belongs to a different host")
        if self.parallelism == 2:
            # Reject inexact funding before setup or acquisition can run.
            from .parallel import _split

            _split(host.costs.get("search", {}))
            for route in host.routes:
                if route.search_cost is not None:
                    _split(route.search_cost)
        groups = host.cohorts
        roles = {
            "development": [groups.development],
            "confirmation": groups.confirmations,
            "verification": groups.verifications,
            "audit": groups.audits,
            "monitoring": groups.monitoring,
            "stress": groups.stress,
        }
        return FrozenMap(
            {
                **self.to_dict(),
                "target_root": host.target_root,
                "evaluator": host.evaluator_id,
                "data": host.cases_id,
                "population": groups.root,
                "roles": {k: [c.to_dict() for c in batches] for k, batches in roles.items()},
                "as_of": groups.as_of,
                "sampling": "census" if host.census else "groups",
                "routes": [r.to_dict() for r in host.routes],
                "limits": host.caps,
                "expires_at": host.schedule.expires_at if host.schedule else host.expires_at,
                "can_apply": host.allow_adoption,
                "max_rounds": host.max_rounds,
                "scope_root": host.scope.root,
            }
        )

    def project(self, state: Mapping[str, Any], *, profile: str) -> Development:
        """Read sealed development results. Never project gate or serving fields."""
        if profile != self.profile or state.get("registration") != digest(self.to_dict()):
            raise PermissionError("discovery registration mismatch")
        rows = tuple(development(row) for row in state["rounds"])
        if state.get("projection_root") != projection_root(state):
            raise PermissionError("development projection was replaced")
        return Development(
            FrozenMap(state["baseline"]),
            rows,
            FrozenMap(self.features),
            FrozenMap(state.get("diagnosis", {})),
        )
