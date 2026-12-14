"""Try one routing hypothesis in two domains, offline with illustrative inputs."""

from __future__ import annotations

from dataclasses import replace

from librsi.exchange.portable import (
    Evaluator,
    Fact,
    Knowledge,
    counterexample,
    replay,
)

# These contracts are defined and checked by the hosts in this example. A
# recipient must have its own measurement definitions before reading a graph.
CONTRACTS = {
    "jobs": ("job", "Eligible jobs in a single 24 hour window"),
    "avoided": ("job", "Eligible jobs skipping exactly one full check in that window"),
    "full": ("ms/job", "Mean CPU ms of the full check for those skipped jobs"),
    "scan": ("ms/job", "Mean additional CPU ms for screening each eligible job"),
    "setup": ("ms", "One time CPU ms for setup charged to the same window"),
    "verified": ("bool", "Independent outcome audit passed after the full observation window"),
    "protected": ("bool", "Any protected case could bypass its required full check"),
}


def screen(package: str | None = None) -> Knowledge:
    """Compare a quick first pass plus selective review with reviewing every job."""
    return Knowledge.from_dict(
        {
            "schema": 1,
            "version": 1,
            "package": package,
            "inputs": {
                name: {
                    "type": "bool" if unit == "bool" else "int",
                    "definition": definition,
                    "unit": unit,
                }
                for name, (unit, definition) in CONTRACTS.items()
            },
            "nodes": {
                "positive_volume": ["gt", "jobs", 0],
                "subset": ["le", "avoided", "jobs"],
                "nonnegative": ["ge", "avoided", 0],
                "valid_subset": ["and", "subset", "nonnegative"],
                "valid_counts": ["and", "positive_volume", "valid_subset"],
                "check_cost": ["ge", "full", 0],
                "scan_cost": ["ge", "scan", 0],
                "rates": ["and", "check_cost", "scan_cost"],
                "fixed_cost": ["ge", "setup", 0],
                "valid_costs": ["and", "rates", "fixed_cost"],
                "saved": ["mul", "avoided", "full"],
                "added": ["mul", "jobs", "scan"],
                "total": ["add", "added", "setup"],
                "net": ["sub", "saved", "total"],
                "worth_testing": ["gt", "net", 0],
            },
            "claims": [
                dict(id="counts", kind="assumption", node="valid_counts", statement="Valid counts"),
                dict(id="times", kind="assumption", node="valid_costs", statement="Valid times"),
                dict(id="quality", kind="assumption", node="verified", statement="Audit passed"),
                dict(id="sensitive", kind="exception", node="protected", statement="Bypass risk"),
                dict(id="savings", kind="effect", node="net", statement="Net CPU time saved"),
                dict(
                    id="candidate",
                    kind="requirement",
                    node="worth_testing",
                    statement="Estimated CPU time saved exceeds all added CPU time",
                ),
            ],
        }
    )


def observations(*, jobs: int, avoided: int, full: int, scan: int, setup: int) -> dict[str, Fact]:
    """Two local integrations produce the same units and agreed semantics."""
    values = dict(
        jobs=jobs,
        avoided=avoided,
        full=full,
        scan=scan,
        setup=setup,
        verified=True,
        protected=False,
    )
    return {
        name: Fact(
            unit=unit,
            definition=definition,
            value=values[name],
            status="forecast" if name == "avoided" else "observed",
            revision="window-1",
        )
        for name, (unit, definition) in CONTRACTS.items()
    }


def main() -> None:
    graph = Knowledge.from_bytes(screen().to_bytes())
    # Receipt replay fixes the arithmetic conditional on these local inputs.
    # Triage quality includes resolution and no reopen during seven days.
    requests = observations(jobs=1000, avoided=600, full=50, scan=8, setup=2000)
    triage = Evaluator()
    first = triage.evaluate(graph, requests)
    assert replay(graph, requests, first) and first.has_forecast
    print("Request routing", first.verdict, first.findings[-2].value, "ms forecast")

    # A second host checks transcripts against manually corrected text. A
    # smaller avoided fraction makes the same optimization counterproductive.
    pages = observations(jobs=250, avoided=40, full=70, scan=8, setup=4000)
    second = Evaluator().evaluate(graph, pages)
    assert counterexample(graph, pages, second, claim="candidate")["avoided"].value == 40
    print("Page transcription", second.verdict, second.findings[-2].value, "ms forecast")

    # A closed ticket count cannot substitute for a mature outcome audit.
    requests["verified"] = replace(requests["verified"], definition="Ticket marked closed")
    third = triage.evaluate(graph, requests)
    assert third.findings[-2].value is None
    print("Changed definition", third.verdict, third.changed(first))


if __name__ == "__main__":
    main()
