"""Three private libRSI applications sharing and testing a packing heuristic.

Run python -I examples/shared_learning.py or add --http to exercise four
separate clients through a temporary loopback server with the server extra.
Every invocation uses an isolated temporary directory. The problems and the USD price schedule are
synthetic. Scores come from executing both heuristics and an exact solver.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import tempfile
import time
from collections.abc import Mapping
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from librsi.discovery import DiscoveryClient
from librsi.discovery.knowledge import Catalog
from librsi.exchange import (
    Access,
    Client,
    Evidence,
    Recipient,
    Registry,
    assess,
    interval,
    shortlist,
)
from librsi.observatory._packing import (
    COST,
    GROUPS,
    METRIC,
    SETTINGS,
    TASK,
    _loopback,
    contribute,
    execute,
    observe,
    optimum,
    panel,
    register,
)
from librsi.resources import Budget, Ledger
from librsi.sessions import Host, Request

# Retain the original worked example's reusable helpers.
__all__ = [
    "COST",
    "GROUPS",
    "METRIC",
    "SETTINGS",
    "TASK",
    "compare_recommendations",
    "contribute",
    "demonstrate",
    "execute",
    "investigate",
    "observe",
    "optimum",
    "panel",
    "register",
    "run",
]


def run(path: Path, host: Host) -> dict[str, Any]:
    client = DiscoveryClient(path, {"packing": host})
    plan = client.preview("packing", Request())
    result = client.run("packing", Request(), plan_root=plan["root"], request_id="demo")
    journal = client.replay("packing", "demo")
    return dict(
        first=result["rounds"][0]["method"],
        spent=result["spent"],
        audited_quality=result["audit"]["candidate"],
        recommendation=result["recommended"],
        exchange_attribution=any(
            (decision.get("policy") or {}).get("source") == "exchange"
            for decision in journal["decisions"]
        ),
    )


def compare_recommendations(
    ordinary: Mapping[str, Any], approved: Mapping[str, Any]
) -> dict[str, Any]:
    """Compare the two frozen choices on common cases outside both applications.

    These observations are final evaluation only. The second population tests
    what *would* happen if a recipient ignored the warning from the east.
    """
    panels = (("uniform", False), ("one_large_item", True))
    arms = (ordinary["recommendation"], approved["recommendation"])
    if not all(isinstance(config, Mapping) for config in arms):
        raise ValueError("both searches must produce a recommendation")
    results: dict[str, Any] = {}
    for population, skew in panels:
        batch = panel("paired-final-" + population, skew=skew)
        # Balance positions independently of the item generators. The
        # measurement includes heuristic execution and excludes oracle time.
        order = [i % 2 for i in range(GROUPS)]
        random.Random("order-" + population).shuffle(order)
        pairs, price, latency = [], [], []
        breaches, wins, losses = 0, 0, 0
        for index, case in zip(order, batch.cases, strict=True):
            reads = {arm: observe(arms[arm], case) for arm in (index, 1 - index)}
            a, b = reads[0], reads[1]
            pairs.append((case.group, a.value, b.value))
            price.append(a.cost_usd + b.cost_usd)
            latency.append(b.latency_ms - a.latency_ms)
            breaches += int(a.breach or b.breach)
            wins += int(b.value > a.value)
            losses += int(b.value < a.value)
        study = Evidence.from_pairs(
            TASK,
            pairs,
            basis="generated",
            measured_at=int(time.time()),
            cost=math.fsum(price),
            extra_cost=0,
            latency_ms=statistics.mean(latency),
            failures=0,
            breaches=breaches,
        )
        lower, upper = interval(study, TASK.span, comparisons=len(panels))
        results[population] = dict(
            groups=study.groups,
            gain=study.gain,
            lower=lower,
            upper=upper,
            wins=wins,
            ties=GROUPS - wins - losses,
            losses=losses,
            breaches=study.breaches,
            comparison_cost_usd=study.cost,
            cohort=study.cohort,
        )
    return results


def investigate(
    directory: Path,
    writer: Access | Client,
    reviewer: Access | Client,
    consumer: Access | Client,
    observer: Access | Client,
) -> dict[str, Any]:
    """The controller grants publication, moderation and local use separately."""
    now = int(time.time())
    with Catalog(profile="origin") as catalog:
        contribution = contribute(catalog, writer, now)
        root = contribution.submit(catalog, writer, disclose=True).root
        assert consumer.browse().total == 0
        reviewer.review(root, approve=True, reason="Permission and matched study checked")
        recommendation = shortlist(consumer, SETTINGS)[0]
        assert recommendation.root == root and recommendation.decision == "trial"

        path = directory / "north.db"
        host = register(path, "north")
        recipient = Recipient(path, profile="north")
        local = recipient.trial(
            consumer,
            root,
            host,
            SETTINGS,
            trial_id="local",
            panel=panel("north-trial"),
            measure=observe,
            basis="generated",
            ledger=Ledger(Budget(evaluations=2 * GROUPS, max_cost_usd=SETTINGS.trial_cost)),
        )
        # Upload is a separate decision. This same report cannot corroborate itself locally.
        consumer.replicate(root, local, disclose=True)
        verdict = recipient.review(consumer, host, SETTINGS, trial_id="local")
        assert verdict.decision == "eligible"
        recipient.approve(consumer, host, SETTINGS, trial_id="local", expires_at=now + 3600)
        approved = recipient.bind(consumer, host, SETTINGS, trial_id="local")
        improved = run(directory / "approved", approved)
        assert improved["first"] == "density" and improved["exchange_attribution"]

        east = directory / "east.db"
        other = Recipient(east, profile="east")
        shifted = register(east, "east")
        failed = other.trial(
            observer,
            root,
            shifted,
            SETTINGS,
            trial_id="counterexample",
            panel=panel("east-trial", skew=True),
            measure=observe,
            basis="generated",
            ledger=Ledger(Budget(evaluations=2 * GROUPS, max_cost_usd=SETTINGS.trial_cost)),
        )
        assert (
            other.review(observer, shifted, SETTINGS, trial_id="counterexample").decision == "hold"
        )
        observer.replicate(root, failed, disclose=True)
        caution = assess(consumer.get(root), SETTINGS)
        assert caution.decision == "hold"
        refreshed = recipient.bind(consumer, host, SETTINGS, trial_id="local")
        assert refreshed.discovery and refreshed.discovery.advice
        assert not refreshed.discovery.advice.permitted()
        # A fresh, ordinary registration gets its own audit panels.
        ordinary = run(directory / "unassisted", register(directory / "sibling.db", "sibling"))
        assert ordinary["first"] == "value" and not ordinary["exchange_attribution"]
        catalog.revoke(contribution.roots[0], destination=contribution.package.destination)
        retired = contribution.reconcile(catalog, writer, root=root)
        assert retired and retired.state == "withdrawn"
        comparison = compare_recommendations(ordinary, improved)
        return {
            "scope": "Synthetic packing instances and simulated prices. Exact local scores.",
            "groups_per_study": GROUPS,
            "publisher_gain": contribution.package.evidence.gain,
            "north_gain": local.gain,
            "east_gain": failed.gain,
            "net_scenario_usd": verdict.conservative_net,
            "ordinary_run": ordinary,
            "approved_run": improved,
            "paired_final": comparison,
            "study_costs_usd": {
                "publisher": contribution.package.evidence.cost,
                "north": local.cost,
                "east": failed.cost,
                "paired_final": sum(row["comparison_cost_usd"] for row in comparison.values()),
            },
            "after_disagreement": caution.decision,
            "internal_reports": caution.internal_reports,
            "external_reports": caution.external_reports,
            "reasons": list(caution.reasons),
            "publisher_revoked": retired.state,
            "remaining": consumer.browse().total,
        }


def demonstrate(directory: Path, *, http: bool = False) -> dict[str, Any]:
    registry = Registry.create(directory / "private.db", name="Packing lab")
    with _loopback(registry) if http else nullcontext(None) as origin:

        def member(actor: str, role: str = "contributor") -> Access | Client:
            key = registry.grant(actor, organization="packing-lab", role=role)
            if origin:
                return Client(origin, token=key, destination=registry.info.destination)
            return registry.connect(key)

        result = investigate(
            directory,
            member("origin"),
            member("editor", "curator"),
            member("north"),
            member("east"),
        )
        registry.verify_log()
        return {"transport": "loopback" if http else "embedded", **result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", action="store_true", help="Exercise the optional local web API")
    with tempfile.TemporaryDirectory() as storage:
        print(json.dumps(demonstrate(Path(storage), http=parser.parse_args().http), indent=2))
