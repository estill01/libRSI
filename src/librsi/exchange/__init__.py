"""Share non-executable research lessons. Importing this package needs no HTTP server."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ._database import ExchangeError, Unavailable
from .contracts import Evidence, Package, RegistryInfo, Release, Replication, Workload
from .registry import Access, Batch, Identity, Listing, Page, Receipt, Registry, Source
from .scoring import Assessment, Profile, assess, interval

if TYPE_CHECKING:
    from .bridge import Observation, Recipient, Selection, shortlist
    from .client import Client
    from .contributions import Contribution, requirements

__all__ = [
    "Access",
    "Assessment",
    "Batch",
    "Client",
    "Contribution",
    "Evidence",
    "ExchangeError",
    "Identity",
    "Listing",
    "Observation",
    "Package",
    "Page",
    "Profile",
    "Receipt",
    "Recipient",
    "Registry",
    "RegistryInfo",
    "Release",
    "Replication",
    "Source",
    "Selection",
    "Unavailable",
    "Workload",
    "assess",
    "interval",
    "requirements",
    "shortlist",
]


def __getattr__(name: str) -> Any:
    if name == "Client":
        from .client import Client

        return Client
    if name in {"Contribution", "requirements"}:
        from . import contributions

        return getattr(contributions, name)
    if name in {"Observation", "Recipient", "shortlist", "Selection"}:
        from . import bridge

        return getattr(bridge, name)
    raise AttributeError(name)
