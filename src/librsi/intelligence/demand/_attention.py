"""Optional local notification advice. Every authorized lead stays visible."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ...discovery.records import number
from ...discovery.routing import Expert, Observation, Router, Trace, learn_router
from ...identity import digest
from ..contracts import _name, _pin
from ._leads import Check, Lead, Permit, Scan, _allowed, scan
from ._needs import Demand, Target


@dataclass(frozen=True, slots=True, kw_only=True)
class Feedback:
    """One explicitly reviewed development family. Exposure is not a label."""

    demand: Demand
    lead: Lead
    family: str
    evidence: str
    shown: bool
    wanted: bool | None
    role: str

    def __post_init__(self) -> None:
        if type(self.demand) is not Demand or type(self.lead) is not Lead:
            raise TypeError("supply the original private demand and released lead")
        _name(self.family)
        _pin(self.evidence)
        if self.role != "development" or type(self.shown) is not bool:
            raise ValueError("supply development feedback and observed exposure")
        if self.wanted is not None and type(self.wanted) is not bool:
            raise ValueError("wanted is a binary label or unknown")

    @property
    def root(self) -> str:
        return digest(
            [
                "librsi.attention-feedback/v1",
                self.demand.root,
                self.lead.root,
                self.family,
                self.evidence,
                self.shown,
                self.wanted,
                self.role,
            ]
        )


def _features(target: Target, lead: Lead) -> dict[str, str]:
    required = set(target.requires)
    covered = required.intersection(lead.capabilities)
    coverage = "complete" if covered == required else "partial" if covered else "absent"
    return dict(
        intent=lead.intent,
        topic="same" if target.topic in lead.topics else "other",
        coverage=coverage,
    )


def _key(lead: Lead) -> str:
    # Re-listing the same product on different terms does not make a fresh family.
    return digest([lead.issuer, lead.item])


@dataclass(frozen=True, slots=True)
class Attention:
    """Private fitted rule and the dependencies needed to recheck its use."""

    target: str
    policy: Router
    value: float
    cost: float
    checks: tuple[Check, ...]
    families: frozenset[str]
    items: frozenset[str]
    support: frozenset[tuple[str, ...]]
    unknown: int
    shown: int

    @property
    def root(self) -> str:
        return digest(
            [
                "librsi.attention/v1",
                self.target,
                self.policy.root,
                self.value,
                self.cost,
                [(c.demand, c.subject) for c in self.checks],
                sorted(self.families),
                sorted(self.items),
                sorted(self.support),
                self.unknown,
                self.shown,
            ]
        )


def _require(permit: Permit, checks: tuple[Check, ...]) -> None:
    if not all(_allowed(permit, check) for check in checks):
        raise PermissionError("no current authority to learn from or use this history")


def fit_attention(
    target: Target,
    history: Sequence[Feedback],
    *,
    value: float,
    cost: float,
    permit: Permit,
    min_support: int = 1,
) -> Attention:
    """Fit a shadow rule to explicit labels at one owner-declared attention price.

    An independent label can cover a lead the old rule never displayed.
    A useful alert is worth value, every alert costs cost. Suppression has
    zero utility. There is no inference of adoption from a click or a sale.
    """
    benefit = number(value, positive=True)
    price = number(cost, positive=True)
    if not benefit or type(min_support) is not int or min_support < 1:
        raise ValueError("supply positive value and support")
    target_pin = target.root
    batch = tuple(history)
    if any(type(f) is not Feedback or f.demand.target.root != target_pin for f in batch):
        raise ValueError("feedback belongs to a different target")
    rows = sorted(batch, key=lambda f: f.family)
    checks = tuple(Check(f.demand.root, "learn", f.root) for f in rows)
    _require(permit, checks)
    families = frozenset(f.family for f in rows)
    items = frozenset(_key(f.lead) for f in rows)
    if len(families) != len(rows) or len(items) != len(rows):
        raise ValueError("require independent development families and items")
    traces = []
    support = set()
    for row in rows:
        if row.wanted is None:
            continue
        features = _features(target, row.lead)
        support.add(tuple(features.values()))
        traces.append(
            Trace(
                row.root,
                features,
                {
                    "alert": Observation(benefit if row.wanted else 0, price, row.wanted),
                    "defer": Observation(0, 0, not row.wanted),
                },
                cluster=row.family,
            )
        )
    if len(traces) < min_support:
        raise ValueError("insufficient reviewed development families")
    router = learn_router(
        traces,
        features={"intent": 0, "topic": 0, "coverage": 0},
        routes=(Expert("alert"), Expert("defer")),
        fallback="alert",
        cost_weight=1,
        min_support=min_support,
    )
    _require(permit, checks)
    return Attention(
        target_pin,
        router,
        benefit,
        price,
        checks,
        families,
        items,
        frozenset(support),
        len(rows) - len(traces),
        sum(f.shown for f in rows),
    )


@dataclass(frozen=True, slots=True)
class Preview:
    """One shadow comparison. Ignore the proposal to retain the entire scan."""

    inventory: Scan
    policy: str
    alerts: tuple[str, ...]
    abstained: tuple[str, ...]
    deferred: tuple[str, ...]

    @property
    def ranked(self) -> tuple[str, ...]:
        """Suggested review order, preserving arrival order within each tier."""
        return self.alerts + self.abstained + self.deferred


def preview(
    demand: Demand,
    leads: Sequence[Lead],
    proposal: Attention,
    *,
    families: Mapping[str, str],
    permit: Permit,
    now: int,
    intents: tuple[str, ...] = ("acquire", "commission"),
) -> Preview:
    """Compare on fresh families. Recheck learning rights and all current leads.

    Unknown feature combinations abstain. This function sends no
    notifications and never changes the underlying chronological scan.
    """
    if type(proposal) is not Attention or proposal.target != demand.target.root:
        raise ValueError("different recipient or objective")
    pin = proposal.root
    checks = (Check(demand.root, "use-policy", pin), *proposal.checks)
    _require(permit, checks)
    inventory = scan(demand, leads, permit=permit, now=now, intents=intents, broad=True)
    alerts: list[str] = []
    abstained: list[str] = []
    deferred: list[str] = []
    for match in inventory.matches:
        lead = match.lead
        key = lead.root
        if (
            key not in families
            or _name(families[key]) in proposal.families
            or _key(lead) in proposal.items
        ):
            raise ValueError("supply fresh family identities for the complete authorized scan")
        features = _features(demand.target, lead)
        route, _, unknown = proposal.policy.select(features)
        if unknown or tuple(features.values()) not in proposal.support:
            abstained.append(key)
        elif route == "alert":
            alerts.append(key)
        else:
            deferred.append(key)
    _require(permit, checks)
    return Preview(inventory, pin, tuple(alerts), tuple(abstained), tuple(deferred))
