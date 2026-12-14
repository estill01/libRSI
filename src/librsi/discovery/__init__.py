"""Procedural knowledge and the opt-in autonomous discovery workflow.

Discovery remains the historical record type. DiscoveryClient is the short
owner API. Import the client and session bindings only when requested, so
reading a record does not initialize optional services or adapter code.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .library import DiscoveryLibrary
from .records import Discovery
from .retrieval import Generalization

if TYPE_CHECKING:
    from .acquisition import Answer, Inquiry, Snapshot
    from .client import Discovery as DiscoveryClient
    from .contracts import Action, Development, DiscoverySpec, Proposal

__all__ = [
    "Action",
    "Answer",
    "Development",
    "Discovery",
    "DiscoveryClient",
    "DiscoveryLibrary",
    "DiscoverySpec",
    "Generalization",
    "Inquiry",
    "Proposal",
    "Snapshot",
]


def __getattr__(name: str) -> Any:
    if name == "DiscoveryClient":
        from .client import Discovery as Client

        return Client
    if name in {"Action", "Development", "DiscoverySpec", "Proposal"}:
        from . import contracts

        return getattr(contracts, name)
    if name in {"Inquiry", "Answer", "Snapshot"}:
        from . import acquisition

        return getattr(acquisition, name)
    raise AttributeError(name)
