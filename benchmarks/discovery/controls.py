"""Predeclared adversarial controls. These deliberately constructed checks are separate."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from librsi.discovery.economics import Option, rank
from librsi.discovery.learning import Episode, ResearchPolicy
from librsi.experimental import EvidenceLedger
from librsi.identity import digest
from librsi.sessions.policies import Policy

from .protocol import ALPHA


def admit(
    ledger: EvidenceLedger, *, objective: str, expected: str, features: Sequence[str], audit: str
) -> None:
    if objective != expected or not set(features) <= {"input", "stage", "cost"}:
        raise ValueError("outcome or feature boundary changed")
    ledger.reserve(
        "audit-" + digest([audit, len(ledger.to_dict()["splits"])]), [audit], families=[audit]
    )


def null_study() -> dict[str, Any]:
    """Null sequences, three candidates and four correlated cumulative analyses."""
    import numpy as np
    from scipy.stats import t  # type: ignore[import-untyped]

    values = np.random.default_rng(84942).normal(size=(10000, 3, 40))
    naive = np.zeros(len(values), dtype=bool)
    protected = naive.copy()
    for n in (10, 20, 30, 40):
        block = values[:, :, :n]
        statistics = block.mean(axis=2) * n**0.5 / block.std(axis=2, ddof=1)
        protected |= (statistics > t.ppf(1 - ALPHA / (2 * 12), n - 1)).any(axis=1)
        naive |= (statistics > t.ppf(1 - ALPHA / 2, n - 1)).any(axis=1)
    return {
        "seed": 84942,
        "n": len(values),
        "unadjusted": int(naive.sum()),
        "adjusted": int(protected.sum()),
    }


def adverse() -> dict[str, Any]:
    """Known truths and explicit gate decisions, with no training effects."""
    from .evidence import paired

    def panel(values: Sequence[float]) -> list[dict[str, Any]]:
        return [dict(entity=str(i), seed=0, score=v) for i, v in enumerate(values)]

    control = panel([0.5] * 40)
    better = panel([0.7, 0.8] * 20)
    worse = panel([0.2, 0.3] * 20)

    def verdict(y: list[dict[str, Any]]) -> str:
        return str(paired(y, control, margin=0.1)["outcome"])

    trace = [control, control, better]
    # The marginal slices use distinct participants. Only the joint
    # intervention fixes both downstream stages.
    interactions = [verdict(r) for r in (control, control, better)]
    effects = [verdict(r) for r in trace]
    rare = panel([1.0] * 39 + [0.0])
    methods = {"prior": 1.0, "direct": 1.0}
    policy = ResearchPolicy.fit(
        [
            Episode(f"r{i}", 0, "tasks", "generation", {"revision": "v1"}, methods, "prior", 1, 1)
            for i in range(3)
        ],
        scope="tasks",
        dependencies={},
    )
    stale = policy.choose(
        stage="generation",
        features={"revision": "v2"},
        alternatives=methods,
        budget=1,
        fallback="direct",
    )

    def attempt(gain: float, feasible: bool) -> bool:
        decision = rank(
            [Option("experiment", "search", {"dollars": 1}, {"quality": gain}, feasible=feasible)],
            available={"dollars": 1},
            policy=Policy(economic=True, uses_per_period=10, dollars_per_unit=1),
        )
        return decision["choice"] is not None

    prices = {"preparation": 1, "probe": 1, "joint": 1}
    plan = rank(
        [
            Option(
                k,
                "search",
                {"dollars": v},
                {"quality": 0.5 if k == "joint" else 0},
                requires=("preparation", "probe") if k == "joint" else (),
            )
            for k, v in prices.items()
        ],
        available={"dollars": sum(prices.values())},
        policy=Policy(economic=True, uses_per_period=10, dollars_per_unit=1),
    )
    return {
        "plateau": verdict(control),
        "continue_on_zero": attempt(0, True),
        "delayed_route": plan["estimates"]["joint"],
        "delayed": {"looks": len(effects), "result": effects[-1]},
        "misleading": {"proxy": verdict(better), "direct": verdict(worse)},
        "confounding": {"observational": verdict(better), "intervention": verdict(control)},
        "interaction": interactions,
        "rare": {
            "mean": sum(r["score"] for r in rare) / 40,
            "eligible": attempt(0.5, all(r["score"] >= 0.5 for r in rare)),
        },
        "reversal": [verdict(better), verdict(worse)],
        "stale": not stale.abstained or stale.choice != "direct",
        "infeasible": attempt(1, False),
        "null": null_study(),
    }
