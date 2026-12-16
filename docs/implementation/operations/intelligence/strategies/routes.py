"""Source-specific projections for the six-route study. No protected panels enter here."""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

from librsi.discovery.knowledge import Catalog
from librsi.distributed import ExperimentQueue
from librsi.exchange.portable import Receipt
from librsi.identity import digest
from librsi.intelligence.delegation import Commission
from librsi.intelligence.dispatch import Advisor, Consent, Route
from librsi.intelligence.production import Product
from librsi.intelligence.selection import Offer
from librsi.intelligence.understanding import review
from librsi.resources import Budget, Ledger

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from transfer.experiment import (  # noqa: E402
    EXPIRES,
    PEER,
    WORK,
    capture,
    check,
    clock,
    deliver,
    measure,
    meter,
)


def forecast(graph, hint: int, cutoff: int) -> bool:
    """Only the host's prospective facts. The solver receives no batch evidence."""
    values = meter.facts("recipient")
    for key, value in (("forwarded", cutoff), ("correct", 1000 - max(hint - cutoff, 0))):
        values[key] = replace(values[key], value=value, status="forecast", revision="forecast-v1")
    judged = review(
        graph, values, expected_root=meter.graph().root, now=clock(), dependencies=WORK.dependencies
    )
    # A conditional forecast can justify trying a cutoff, never accepting it.
    return (
        isinstance(judged.receipt, Receipt)
        and judged.verdict == "forecast"
        and judged.receipt.verdict == "clear"
    )


def original(owner: Catalog) -> Product:
    """Recreate the L12 product under a new local grant and compare the independent pin."""
    pins = json.loads((HERE.parent / "transfer/pins-v1.json").read_bytes())[owner.profile]
    source = capture(owner, measure(owner.profile, forwarded=600, correct=960, size=8))
    return Product.from_bytes(deliver(owner, source), expected_root=pins["product"])


def retrieve(owner: Catalog, product: Product, hint: int) -> int | None:
    (active,) = owner.shared((product.finding.root,), destination=PEER)
    check(active == product.finding and product.workload == WORK, "Changed source authority")
    facts = product.observations
    if not isinstance(facts, dict):
        raise ValueError("Expected original tariff facts")
    cutoff = facts["forwarded"].value
    if type(cutoff) is not int:
        raise ValueError("Unusable source cutoff")
    return cutoff if forecast(product.document, hint, cutoff) else None


def search(samples: list[int], menu: list[int], floor: int) -> int | None:
    return next((k for k in menu if all(1000 - max(d - k, 0) >= floor for d in samples)), None)


def delegate(
    queue: ExperimentQueue, samples: list[int], design: dict, operation: str
) -> int | None:
    """Pay once through Advisor. The Commission receipt substantiates that charge."""
    menu = design["cutoffs"]
    fee = design["routes"]["delegate"]["fee"] / meter.MICRO
    work = len(samples) * len(menu)

    def fit(job, ledger):
        fields = job.inputs["fields"]
        check(set(fields) == {"samples"}, "Unexpected worker input")
        ledger.charge(compute_units=work, cost_usd=fee)
        scores = {k: min(1000 - max(0, d - k) for d in fields["samples"]) for k in menu}
        return {"cutoff": min((k for k in menu if scores[k] >= design["floor"]), default=0)}

    worker = Commission(
        queue, contract="metered/v1", environment="grid/v1", evaluate=fit, clock=clock
    )
    route = Route(
        offer=Offer("delegate", "research", ("grid/v1",), benefit=1, cost=fee),
        send=worker,
        contract=worker.contract,
        stages=("research",),
        fields=("samples",),
        limits={"evaluations": 1, "compute_units": work},
        external=False,
        expires_at=EXPIRES,
        terms=digest(["grid/v1", fee]),
    )
    grant = Consent(
        route.root, operation, EXPIRES, ("observe", "consult", "commission", "experiment", "spend")
    )
    ledger = Ledger(Budget(evaluations=1, compute_units=work, max_cost_usd=fee))
    advisor = Advisor([route], ledger=ledger, authorize=lambda r, s: grant, clock=clock)
    result = advisor.consult(
        "research",
        {"samples": samples},
        context={"task": "metered"},
        operation_id=operation,
        check=lambda data: (
            set(data) == {"cutoff"} and type(data["cutoff"]) is int and data["cutoff"] in (0, *menu)
        ),
    )
    value = result.read()["cutoff"]
    check(
        result.receipt.actual == {"evaluations": 1, "compute_units": work, "cost_usd": fee}
        and ledger.usage["cost_usd"] == fee,
        "Commission did not reconcile",
    )
    return value or None


class Sources:
    def __init__(self, directory: Path, design: dict, model: list[int], owner: Catalog):
        self.design = design
        self.owner = owner
        self.product = original(owner)
        self.queue = ExperimentQueue(directory / "jobs.db", clock=clock)
        self.model = dict(zip(design["hints"], model, strict=True))

    def acquire(self, method: str, hint: int, samples: list[int], operation: str) -> int | None:
        expected = {"local": 1, "delegate": 8}.get(method, 0)
        check(
            len(samples) == expected and all(type(n) is int and 0 <= n <= 1000 for n in samples),
            "Unexpected probe projection",
        )
        menu = self.design["cutoffs"]
        match method:
            case "local":
                return search(samples, menu, self.design["floor"]) or max(menu)
            case "model":
                return self.model[hint]
            case "compute":
                return next((k for k in menu if forecast(meter.graph(), hint + 10, k)), None)
            case "retrieve":
                return retrieve(self.owner, self.product, hint)
            case "delegate":
                return delegate(self.queue, samples, self.design, operation)
            case _:
                raise ValueError("Unknown route")
