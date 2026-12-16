"""How to read each first-party method, independent of any observed outcome.

These notes describe capabilities and design choices. A measurement, usage,
failure or claim of adoption must always come from the selected record.
"""

from __future__ import annotations

from typing import NamedTuple

from .contracts import Document


class Lesson(NamedTuple):
    source: str
    supplied: str
    decided: str
    inspect: str
    boundary: str


LESSONS = {
    "matching": Lesson(
        "Choosing a remedy from evidence",
        "The host generates invoice lines, an exact catalog lookup, a supplier table and a formatting rule. Only one follow-up trial fits each session.",
        "Run both development probes. Offer only methods that help, rank by measured gain, then check the chosen lookup on new invoice lines.",
        "Compare which probe recovered more prices, when a full supplier table was acquired, and whether the closing count supports the earlier result.",
        "The alias table is local and charges are simulated. No language model or external transaction. Exact lookup stays active.",
    ),
    "adaptive": Lesson(
        "Learning from feedback",
        "An in-memory SQLite writer, generated arrival times, a 6 ms deadline and one permitted retry. A local rule proposes settings and a separate rule reviews them.",
        "Try two batch sizes. If the results rule them out, use the observed gaps to propose timers. Compare on fresh streams and verify any change after applying it.",
        "Follow each proposed setting to the commits and late rows it caused. Compare the reopened policy with the original on one last stream.",
        "Only the scratch writer can change. Commits are real. Queue waits use simulated time. This cannot predict production disk latency.",
    ),
    "cartons": Lesson(
        "Constructing a solution",
        "Each carton holds six items. The baseline rounds down. A supplied formula competes with arithmetic building blocks, graph edits and a different way to solve the problem.",
        "Search for valid combinations, discard invalid edits and translate a reformulated solution back to carton counts. Judge every route on the original task.",
        "Compare rejected attempts, exact answers and total work, including construction. Check whether the reversible edit restores the previous graph.",
        "A local arithmetic oracle checks order sizes up to 29. No change to a shipping system.",
    ),
    "archive": Lesson(
        "Search over nine settings",
        "Generate 18 files of 8,000 fictional web requests each. Use the same files for each level of Python’s zlib compressor. Level 1 is the current setting.",
        "Rank levels 1–9 by mean compressed bytes on ten files. Compare the best eligible setting with level 1 on eight other files. Require byte-for-byte recovery.",
        "Open a point for the individual file sizes and decoding checks. Compare fresh files with fresh files. Lower bytes win. Encoding time is recorded separately.",
        "No personal logs are read. This tests compression levels only. It cannot install a new setting or predict the best level for your traffic.",
    ),
    "discovery": Lesson(
        "Testing supplied hypotheses",
        "A classifier scans rules for a matching tag. One alternative builds an index and another always sends a message to accounts.",
        "Count rule lookups, reject candidates that violate the accuracy requirement and compare the finalist on separate tags.",
        "Inspect the accuracy of the cheapest answer. Compare the development and fresh panels before interpreting the lookup savings.",
        "All messages are synthetic. Three fresh tags cannot establish an accuracy rate for a population.",
    ),
    "context": Lesson(
        "Learning when advice applies",
        "Choose between scanning a sorted list, binary search and building an index. A probe checks a position, inserts an ID or tests membership.",
        "Measure which approach saves probes. Try predicting when an index helps from query count or ID range. Test the resulting rule on 128 reserved batches.",
        "Compare one lookup with 32, including the cost of constructing the index. What evidence covers other batch sizes?",
        "Generated lists and a simulated clock. Probe counts measure work, separate from elapsed time. No publication.",
    ),
    "economics": Lesson(
        "Cost and stopping",
        "Generated record requests, two page sizes and two future demand estimates. One saved read is worth one unit and each call costs half a unit.",
        "Count reads, check results and calculate when savings might repay investigation. Compare the recommendation with a fixed four-record page.",
        "Inspect low and high reuse assumptions separately. Check which setting remains in use after the direct comparison.",
        "Read counts come from the workload. Prices and projected demand are illustrative. No financial transaction.",
    ),
    "network": Lesson(
        "Knowledge transfer",
        "Two local applications compare packing rules. The host sets up generated orders, a private loopback registry, simulated prices and a later change in demand.",
        "Publish a reviewed aggregate, recheck it on the recipient’s own orders, use admitted advice in search and monitor whether it should be withdrawn.",
        "Follow the source claim to its local test, then compare the recipient’s later scores. Check what remains authorized after monitoring.",
        "This demonstration starts a temporary HTTP server on this machine. No connection to an operator registry or an external model.",
    ),
    "recursion": Lesson(
        "Learning how to search",
        "A delivery slot problem, allowed search policies, a direct check of the first slot and a scheduled shift in availability.",
        "Use eight prior searches to propose a way to choose experiments. Compare it with simpler rivals on fresh tasks and after the shift.",
        "Compare utility after paying for the search itself. Check which method gets credit for the result when a simple probe also works.",
        "A generated scheduling problem. The decision applies to the observed tasks and their declared costs.",
    ),
    "reuse": Lesson(
        "Recalculating archived evidence",
        "Saved cache simulations from 24 independent history streams, with ordinary and shifted traffic. Both setups include the cost of declined attempts.",
        "Recalculate paired net gains at two prices. Compare choosing probes recursively with spending directly or remembering a useful past choice.",
        "Inspect the comparisons with the strongest cheap control, the uncertainty bounds and any restorations. Distinguish the historic bills from this calculation.",
        "Local arithmetic on saved observations. No new cache jobs, model calls or changes to a running cache.",
    ),
    "recovery": Lesson(
        "Recovery and rollback",
        "Generated meal orders, a rule for proposing extras from a shortfall, a planned interruption and a later demand shift.",
        "Compute proposals from the shortfall, resume from saved state and check when excess meals justify restoring the old plan.",
        "Follow the saved charges across the interruption. Compare today’s error with the rollback rule and check the retained setting.",
        "The interruption is staged. Recovery and the local state transitions use genuine records in a temporary workspace.",
    ),
    "routing": Lesson(
        "Reader selection",
        "A parser and two deterministic Python functions stand in for receipt readers. Prices, token counts and a format change are part of the exercise.",
        "Learn which reader to use, compare exact receipt totals with simpler routes and monitor performance after the format changes.",
        "Inspect coverage, failures and the fallback. Compare work prices with accuracy on the same receipts.",
        "The reader calls are simulations. No language model runs. These results cannot establish the quality or price of any real model.",
    ),
}


def guidance() -> Document:
    """Fresh copies to be rendered only with the matching first-party plans."""
    return {name: note._asdict() for name, note in LESSONS.items()}


def for_record(run: Document) -> Lesson | None:
    """Match the advertised method. A historical key alone cannot identify it."""
    if (
        run["mode"] not in {"example", "demo"}
        or run.get("unconfirmed_model_use")
        or run["usage"].get("model_calls", 0) != 0
    ):
        return None
    plan = run["plan"]
    key = plan["key"]
    if key not in LESSONS:
        return None
    from .catalog import demo

    current = demo(key).describe()
    fields = ("title", "objective", "method", "constraints", "workload", "limits")
    if any(plan.get(k) != current[k] for k in fields):
        return None
    return LESSONS[key]
