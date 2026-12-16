"""Optional local opportunity discovery and comparison."""

from ._attention import Attention, Feedback, Preview, fit_attention, preview
from ._evidence import Assessment, Evidence, Request, assess, prepare, receive
from ._followup import Outcome, Window, followup
from ._leads import Check, Interest, Lead, Match, Permit, Scan, disclose, scan
from ._menu import Alternative, commission, compare
from ._needs import Demand, Requirement, Target, derive

__all__ = [
    "Alternative",
    "Assessment",
    "Attention",
    "Check",
    "Demand",
    "Evidence",
    "Feedback",
    "Interest",
    "Lead",
    "Match",
    "Outcome",
    "Permit",
    "Preview",
    "Request",
    "Requirement",
    "Scan",
    "Target",
    "Window",
    "assess",
    "commission",
    "compare",
    "derive",
    "disclose",
    "fit_attention",
    "followup",
    "prepare",
    "preview",
    "receive",
    "scan",
]
