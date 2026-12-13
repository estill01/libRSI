"""Bounded investigations on a finite simulated support service.

Measure new simulated surveys and tail latency, improve routing accuracy,
or combine both requests with a host-approved ranking. No experiment observes
live customer satisfaction or incurs a real charge.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from librsi.identity import digest
from librsi.service import LibRSIService, ServiceLimits
from librsi.sessions import Batch, Host, Request, Sessions
from librsi.sessions.inputs import Case, Cohort, Cohorts, Scope
from librsi.sessions.metrics import Criterion, Goal, Metric
from librsi.sessions.policies import Policy

SUPPORT = (
    "Here is my support agent, ticket history and a $100 limit. "
    "Improve customer satisfaction without increasing response latency."
)
ACCURACY = (
    "Increase accuracy by at least 10% relative to the current system. "
    "Keep improving while the gains are worthwhile. When further progress becomes small, "
    "show what changed, how far we might get and what another round would cost. "
    "Wait for my decision."
)
COMBINED = f"{SUPPORT} {ACCURACY}"
_POPULATION = "All eligible tickets in this finite simulation, one per customer"
_SATISFACTION = Metric(
    "satisfaction",
    "fraction",
    "maximize",
    "Positive replies to a fresh simulated post-response survey / eligible tickets",
    _POPULATION,
    "answer-survey-v1",
    "Simulated customer responses, complete follow-up",
    aggregation="rate",
)
_LATENCY = Metric(
    "latency",
    "ms",
    "minimize",
    "Nearest-rank p95 of last byte minus arrival on simulated node A, one worker, 2 requests/s",
    _POPULATION,
    "simulated-service-clock-v1",
    "Recorded simulated request boundaries",
    aggregation="p95",
    bounds=(0, 500),
)
_ACCURACY = Metric(
    "accuracy",
    "fraction",
    "maximize",
    "Correct routes / eligible tickets, including abstentions as errors",
    _POPULATION,
    "ticket-routing-v1",
    "Private independently assigned destinations",
    aggregation="rate",
    missing="zero",
)

_DESTINATIONS = ("billing", "delivery", "account")
_DICTIONARIES = (
    ("invoice", "parcel", "password"),
    ("charge", "shipment", "login"),
    ("receipt", "courier", "signin"),
    ("overpayment", "dispatch", "authentication"),
    ("overcharge", "shipment-id", "access"),
    ("payment", "shipping", "profile"),
    ("balance", "pickup", "security"),
    ("refund", "return", "reset"),
    ("pricing", "tracking", "locked"),
    ("fee", "address", "credentials"),
    ("credit", "package", "username"),
    ("tax", "warehouse", "registration"),
    ("debit", "order", "verification"),
)


def route(message: str, depth: int) -> str | None:
    """The agent sees the message only. More depth enables additional synonyms."""
    for words in _DICTIONARIES[: depth + 1]:
        for word, department in zip(words, _DESTINATIONS, strict=True):
            if word in message.split():
                return department
    return None


def _survey(
    subject: str, reply: str | None, expected: str, elapsed: int, customer: int
) -> dict[str, Any]:
    """Observe this reply. Some customers remain unhappy even with a correct route."""
    positive = int(reply == expected and elapsed <= 350 and customer % 13 != 0)
    return {"_survey": digest([subject, positive]), "satisfaction": positive}


class _SurveyPanel:
    """Check simulated survey attribution without assuming a live trial or sample."""

    questions: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"method": "simulated-survey-census-v1", "live_claim": False}

    def validate(
        self, config: Mapping[str, Any], cohort: Cohort, measurements: Sequence[Mapping[str, Any]]
    ) -> list[dict[str, Any]]:
        rows = cohort.rows(measurements)
        panel = cohort.root
        for row in rows:
            # In this deterministic service a ticket and executed configuration
            # identify the reply. Bind its service time and observation panel too.
            subject = digest([panel, row["_id"], config, row["latency"]])
            outcome = row.get("satisfaction")
            if outcome is None or row.pop("_survey", None) != digest([subject, outcome]):
                raise ValueError("missing fresh survey for this response")
        return rows


def registration(
    *,
    accuracy: bool = False,
    combined: bool = False,
    surveys: bool = True,
    slow_tail: bool = False,
    allow_adoption: bool = False,
    monitor_drift: bool = False,
) -> Host:
    """Register the adapter once with hidden outcomes and a finite search scope."""
    # The accuracy task has 40 ordinary, 4 first-tier, 1 second-tier and 5
    # unrecognizable tickets per 50. The survey task has a different workload.
    routing = accuracy or combined
    support = not accuracy or combined
    collect = surveys and support
    if combined:
        target = "combined-simulator"
        evaluator = "combined-ticket-v1" if collect else "combined-without-survey-v1"
    elif accuracy:
        target, evaluator = "routing-simulator", "ticket-route-v1"
    else:
        target = "support-simulator"
        evaluator = "ticket-survey-v1" if surveys else "latency-only-v1"
    tiers = [0] * 40 + [1] * 4 + [2] + [None] * 5 if routing else [0] * 8 + [1] * 10 + [None] * 2
    records: dict[str, tuple[str, int]] = {}

    def population(name: str, epoch: int) -> Cohort:
        cases = []
        for index, tier in enumerate(tiers):
            key = f"{name}-{index}"
            destination = (epoch + index) % len(_DESTINATIONS)
            word = "assistance" if tier is None else _DICTIONARIES[tier][destination]
            records[key] = (_DESTINATIONS[destination], index)
            cases.append(
                Case(key, {"message": f"Please help with {word} for reference {key}"}, time=epoch)
            )
        return Cohort(name, cases)

    count = len(_DICTIONARIES) - 1 if routing else 1
    # The automated comparison also checks a manual escalation route.
    # Depth -1 disables automatic replies and sends each ticket to the queue.
    depths = [-1, 1] if allow_adoption and not routing else list(range(1, count + 1))
    cohorts = Cohorts(
        population("history", 0),
        [population(f"trial-{i}", 2 * i + 1) for i in range(count)],
        [population(f"verify-{i}", 2 * i + 2) for i in range(count)],
        [population(f"audit-{i}", 100 + i) for i in range(3 if routing else 1)],
        monitoring=[population("monitoring", 200)] if allow_adoption else [],
        source="simulated-ticket-population-v1",
        provenance={"simulated": True},
    )

    panel = _SurveyPanel()

    def evaluate(config: Mapping[str, Any], cohort: Cohort) -> Batch:
        rows: list[dict[str, Any]] = []
        depth = config["dictionary_depth"]
        cohort_id = cohort.root
        for ticket in cohort.cases:
            reply = route(ticket.payload["message"], depth)
            expected, index = records[ticket.case_id]
            row: dict[str, Any] = {}
            rows.append(row)
            if routing:
                row["accuracy"] = int(reply == expected)
            if not support:
                continue
            arrival = index * 500
            stress = slow_tail or (monitor_drift and cohort.name == "monitoring")
            delay = 120 if depth > 0 and stress and index % 10 == 9 else 0
            last_byte = arrival + 200 + index % 5 - (35 if depth > 0 else 0) + delay
            elapsed = last_byte - arrival
            row["latency"] = float(elapsed)
            if collect:
                subject = digest([cohort_id, ticket.case_id, config, row["latency"]])
                row.update(_survey(subject, reply, expected, elapsed, index))
        # The original support binding validates its own observations. The
        # combined study delegates validation of protected panels to the host.
        if collect and (not combined or cohort.name == cohorts.development.name):
            panel.validate(config, cohort, rows)
            for row in rows:
                del row["_survey"]
        return Batch(
            rows,
            evidence={
                "source": "finite support simulator",
                "live_claim": False,
                "population": len(rows),
                "new_simulated_surveys": len(rows) if collect else 0,
            },
        )

    metrics = {"accuracy": _ACCURACY} if routing else {}
    if support:
        metrics["latency"] = _LATENCY
    if collect:
        metrics["satisfaction"] = _SATISFACTION
    goal = None
    if combined and collect:
        goal = Goal(
            (
                Criterion(_SATISFACTION),
                Criterion(_ACCURACY, kind="relative", target=0.10),
                Criterion(_LATENCY, role="constraint"),
            ),
            priorities=("satisfaction", "accuracy"),
        )
    return Host(
        target,
        {"dictionary_depth": 0},
        Scope({"dictionary_depth": [0, *depths]}),
        cohorts,
        evaluate,
        metrics,
        {"dollars": 100},
        {
            stage: {"dollars": price}
            for stage, price in (
                ("search", 4),
                ("confirmation", 3),
                ("verification", 3),
                ("audit", 3),
                ("adoption", 3),
                ("monitoring", 3),
            )
        },
        candidates=tuple({"dictionary_depth": n} for n in depths),
        evaluator_id=evaluator,
        cases_id=cohorts.source,
        version="tail-stress-v1" if slow_tail else "drift-v1" if monitor_drift else "indexed-v1",
        goal=goal,
        study=panel if combined and collect else None,
        policy=Policy(increment=10, min_gain=0.003, bound=0.28 if combined else 0.2)
        if routing
        else Policy(),
        census=True,
        allow_adoption=allow_adoption,
    )


def service_factory(*, data_directory: str, limits: ServiceLimits) -> LibRSIService:
    """Expose only these registered, recommendation-only simulators to clients."""
    return LibRSIService.local(
        data_directory,
        limits=limits,
        session_hosts={
            "routing": registration(accuracy=True),
            "support": registration(),
            "combined": registration(combined=True),
        },
    )


def demonstrate(
    directory: Path,
    *,
    accuracy: bool = False,
    combined: bool = False,
    slow_tail: bool = False,
    surveys: bool = True,
) -> dict[str, Any]:
    name = "combined" if combined else "accuracy" if accuracy else "support"
    objective = COMBINED if combined else ACCURACY if accuracy else SUPPORT
    host = registration(accuracy=accuracy, combined=combined, slow_tail=slow_tail, surveys=surveys)
    with Sessions(directory, host) as sessions:
        report = sessions.start(name, Request(objective))
    return {
        "setting": "Finite simulator with simulated USD, no live customer evidence",
        "request": objective,
        "report": report,
    }


def summary(result: dict[str, Any]) -> dict[str, Any]:
    """Compact display. The durable report retains intervals and all action receipts."""
    report = result["report"]
    if report["status"] == "needs-information":
        return {
            **result,
            "report": {key: report[key] for key in ("status", "questions", "ready")},
        }
    audit = report.get("audit") or {}
    compact = {
        key: report[key]
        for key in (
            "status",
            "reason",
            "target_met",
            "audit_supported",
            "active",
            "recommended",
            "diff",
            "spent",
            "remaining",
            "first_hit_cost",
        )
    }
    stage = "audit"
    measured = audit
    if not audit and report["rounds"]:
        stage = "development"
        measured = report["rounds"][-1]["search"]
    compact[stage] = {
        name: {
            key: row[key]
            for key in (
                "unit",
                "n",
                "baseline",
                "candidate",
                "method",
                "lower",
                "upper",
                "hard_failed",
            )
        }
        for name, row in measured.get("metrics", {}).items()
    }
    if report["status"] == "paused":
        forecast = report.get("forecast") or {}
        compact.update(
            checkpoint=report["checkpoint"],
            ceiling=forecast.get("ceiling_message"),
            primary_metric=Goal.from_dict(report["plan"]["goal"]).primary.key,
            options=[
                {
                    key: quote[key]
                    for key in ("price", "total_to_authorize", "funded", "gain", "lower", "upper")
                }
                for quote in report["options"]
            ],
        )
    return {**result, "report": compact}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("support-study"))
    scenario = parser.add_mutually_exclusive_group()
    scenario.add_argument(
        "--accuracy", action="store_true", help="Run the accuracy milestone study"
    )
    scenario.add_argument(
        "--combined", action="store_true", help="Require both objectives and the latency guard"
    )
    scenario.add_argument(
        "--slow-tail", action="store_true", help="Inject a tail latency regression"
    )
    scenario.add_argument("--without-surveys", action="store_true", help="Remove the survey source")
    parser.add_argument("--summary", action="store_true", help="Show only the decision and audit")
    args = parser.parse_args()
    result = demonstrate(
        args.directory,
        accuracy=args.accuracy,
        combined=args.combined,
        slow_tail=args.slow_tail,
        surveys=not args.without_surveys,
    )
    print(json.dumps(summary(result) if args.summary else result, indent=2))
