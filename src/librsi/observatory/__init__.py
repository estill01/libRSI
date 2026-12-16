"""Local, opt-in supervision of bounded libRSI investigations."""

from .comparisons import record_comparison, verify_comparison
from .composition import record_composition, verify_composition
from .contracts import Context, Demo, Investigation, Outcome
from .intelligence import record_intelligence, verify_intelligence
from .reuse import record_reuse, verify_reuse
from .supervisor import Observatory
from .verification import verify_export

__all__ = [
    "Context",
    "Demo",
    "Investigation",
    "Observatory",
    "Outcome",
    "record_comparison",
    "record_composition",
    "record_intelligence",
    "record_reuse",
    "verify_comparison",
    "verify_composition",
    "verify_export",
    "verify_intelligence",
    "verify_reuse",
]
