"""Voluntary discovery metadata and local rescan of an authorized inventory."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import ClassVar

from ...identity import digest
from ..contracts import _expiry, _Message, _name, _names, _pin
from ..opportunities import _timestamp
from ._needs import Demand

_INTENTS = ("acquire", "commission", "contribute", "sponsor", "evaluate")


@dataclass(frozen=True, slots=True)
class Check:
    """Private callback input. The host checks current scope and every dependency."""

    demand: str
    action: str
    subject: str
    destination: str | None = None


type Permit = Callable[[Check], bool]


def _allowed(permit: Permit, request: Check) -> bool:
    try:
        return permit(request) is True
    except OSError:
        return False


@dataclass(frozen=True, slots=True, kw_only=True)
class Interest(_Message):
    """Only the explicitly approved fields may leave the recipient."""

    schema: ClassVar[str] = "librsi.interest/v1"
    intent: str
    topic: str | None
    requires: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.intent not in _INTENTS:
            raise ValueError("unknown intent")
        if self.topic is not None:
            _name(self.topic)
        object.__setattr__(self, "requires", tuple(sorted(_names(self.requires))))


def disclose(demand: Demand, interest: Interest, *, destination: str, permit: Permit) -> bytes:
    """Project an exact subset to one approved destination. No implicit sharing."""
    if type(interest) is not Interest or type(demand) is not Demand:
        raise TypeError("require an explicit interest and local demand")
    if interest.topic not in (None, demand.target.topic) or not set(interest.requires).issubset(
        demand.target.requires
    ):
        raise ValueError("interest is not a projection of this target")
    check = Check(demand.root, "disclose", interest.root, _name(destination))
    if not _allowed(permit, check):
        raise PermissionError("interest disclosure not authorized")
    return interest.encode()


@dataclass(frozen=True, slots=True, kw_only=True)
class Lead(_Message):
    """A released hint, with identities for the exact offer and terms."""

    schema: ClassVar[str] = "librsi.lead/v1"
    issuer: str
    item: str
    revision: str
    terms: str
    intent: str
    topics: tuple[str, ...]
    capabilities: tuple[str, ...]
    expires_at: int

    def __post_init__(self) -> None:
        _name(self.issuer)
        _name(self.item)
        _pin(self.revision)
        _pin(self.terms)
        _expiry(self.expires_at)
        if self.intent not in _INTENTS:
            raise ValueError("unknown intent")
        object.__setattr__(self, "topics", tuple(sorted(_names(self.topics))))
        object.__setattr__(self, "capabilities", tuple(sorted(_names(self.capabilities))))


@dataclass(frozen=True, slots=True)
class Match:
    lead: Lead
    topic: bool
    unconfirmed: tuple[str, ...]

    @property
    def exact(self) -> bool:
        return self.topic and not self.unconfirmed


@dataclass(frozen=True, slots=True)
class Scan:
    """A local result over a complete snapshot. A prior result is never authority."""

    demand: str
    matches: tuple[Match, ...]
    added: tuple[str, ...]
    removed: tuple[str, ...]

    @property
    def roots(self) -> tuple[str, ...]:
        return tuple(m.lead.root for m in self.matches)

    @property
    def root(self) -> str:
        return digest(["librsi.scan/v1", self.demand, self.roots, self.added, self.removed])


def scan(
    demand: Demand,
    leads: Sequence[Lead],
    *,
    permit: Permit,
    now: int,
    intents: tuple[str, ...] = ("acquire", "commission"),
    broad: bool = False,
    previous: Scan | None = None,
) -> Scan:
    """Keep input order and recheck the full snapshot, including earlier misses.

    Pass the host's complete, current authorized inventory, not one delta page.
    A broad scan includes untagged leads for measuring misses. Even a perfect
    metadata match is only a lead. Duplicate identical notices count once.
    """
    _timestamp(now)
    if type(demand) is not Demand or type(broad) is not bool:
        raise TypeError("use a private demand and explicit breadth")
    if not _names(intents) or not set(intents).issubset(_INTENTS):
        raise ValueError("invalid intents")
    pin = demand.root
    if previous is not None and previous.demand != pin:
        raise ValueError("do not mix recipients or questions")
    seen: dict[tuple[str, str, str], Lead] = {}
    matches = []
    for lead in leads:
        if type(lead) is not Lead:
            raise TypeError("supply released metadata")
        if lead.expires_at <= now or lead.intent not in intents:
            continue
        if not _allowed(permit, Check(pin, "inspect", lead.root)):
            continue
        key = (lead.issuer, lead.item, lead.intent)
        if key in seen:
            if seen[key] != lead:
                raise ValueError("conflicting current leads for the same item and intent")
            continue
        seen[key] = lead
        topic = demand.target.topic in lead.topics
        if topic or broad:
            missing = tuple(sorted(set(demand.target.requires) - set(lead.capabilities)))
            matches.append(Match(lead, topic, missing))
    roots = tuple(row.lead.root for row in matches)
    old = () if previous is None else previous.roots
    before, after = set(old), set(roots)
    return Scan(
        pin,
        tuple(matches),
        tuple(r for r in roots if r not in before),
        tuple(r for r in old if r not in after),
    )
