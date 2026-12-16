"""Optional local opportunity discovery and comparison."""

from ._attention import Attention, Feedback, Preview, fit_attention, preview
from ._evidence import Assessment, Evidence, Request, assess, prepare, receive
from ._followup import Outcome, Realization, Window, episode, followup
from ._leads import Check, Interest, Lead, Match, Permit, Scan, disclose, scan
from ._menu import Alternative, PriceLimit, commission, compare, price_limit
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
    "PriceLimit",
    "Realization",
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
    "episode",
    "fit_attention",
    "followup",
    "prepare",
    "preview",
    "price_limit",
    "receive",
    "scan",
]
