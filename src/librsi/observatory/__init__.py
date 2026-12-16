"""Local, opt-in supervision of bounded libRSI investigations."""

from .comparisons import record_comparison, verify_comparison
from .contracts import Context, Demo, Investigation, Outcome
from .supervisor import Observatory

__all__ = [
    "Context",
    "Demo",
    "Investigation",
    "Observatory",
    "Outcome",
    "record_comparison",
    "verify_comparison",
]
