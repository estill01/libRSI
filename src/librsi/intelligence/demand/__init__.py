"""Optional local opportunity discovery and comparison."""

from ._evidence import Assessment, Evidence, Request, assess, prepare, receive
from ._followup import Outcome, Window, followup
from ._leads import Check, Interest, Lead, Match, Permit, Scan, disclose, scan
from ._menu import Alternative, commission, compare
from ._needs import Demand, Target, derive

__all__ = [
    "Alternative",
    "Assessment",
    "Check",
    "Demand",
    "Evidence",
    "Interest",
    "Lead",
    "Match",
    "Outcome",
    "Permit",
    "Request",
    "Scan",
    "Target",
    "Window",
    "assess",
    "commission",
    "compare",
    "derive",
    "disclose",
    "followup",
    "prepare",
    "receive",
    "scan",
]
