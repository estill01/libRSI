"""Optional goal intake for registered service adapters."""

from .agent import IntakeAgent
from .comparison import IntakeComparison
from .grounding import GroundedIntake
from .records import (
    IntakeAdapter,
    IntakeContext,
    IntakeMetric,
    IntakeNeedsInformation,
    IntakeRequest,
)
from .store import IntakeStore, SQLiteIntakeStore

__all__ = [
    "GroundedIntake",
    "IntakeAdapter",
    "IntakeAgent",
    "IntakeComparison",
    "IntakeContext",
    "IntakeMetric",
    "IntakeNeedsInformation",
    "IntakeRequest",
    "IntakeStore",
    "SQLiteIntakeStore",
]
