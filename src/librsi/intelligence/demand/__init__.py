"""Optional local opportunity discovery and comparison."""

from ._attention import Attention, Feedback, Preview, fit_attention, preview
from ._evidence import Assessment, Evidence, Request, assess, prepare, receive
from ._followup import Outcome, Realization, Window, episode, followup
from ._information import Information, Scenario, information
from ._leads import Check, Interest, Lead, Match, Permit, Scan, disclose, scan
from ._menu import Alternative, PriceLimit, commission, compare, price_limit
from ._needs import Demand, MeanWindow, Requirement, Target, derive

__all__ = [
    "Alternative",
    "Assessment",
    "Attention",
    "Check",
    "Demand",
    "Evidence",
    "Feedback",
    "Information",
    "Interest",
    "Lead",
    "Match",
    "MeanWindow",
    "Outcome",
    "Permit",
    "Preview",
    "PriceLimit",
    "Realization",
    "Request",
    "Requirement",
    "Scan",
    "Scenario",
    "Target",
    "Window",
    "assess",
    "commission",
    "compare",
    "derive",
    "disclose",
    "episode",
    "fit_attention",
    "followup",
    "information",
    "prepare",
    "preview",
    "price_limit",
    "receive",
    "scan",
]
