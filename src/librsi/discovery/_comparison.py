"""Matched, metered recipient tests shared by transfer and research revisions."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from statistics import fmean

from ..resources import Budget, BudgetExceeded, Ledger
from ._journal import Row
from .records import label, number


def preflight(
    ledger: Ledger,
    quotes: Sequence[Mapping[str, float]],
    setup: float,
    *,
    alpha: float,
    horizon: int,
    price: float,
    margin: float,
) -> None:
    if not 0 < number(alpha) < 1 or type(horizon) is not int or horizon < 1:
        raise ValueError("invalid test size or benefit horizon")
    for n in (setup, price, margin):
        number(n, positive=True)
    if not quotes or any(row.keys() != quotes[0].keys() for row in quotes):
        raise ValueError("every matched problem needs all registered arms")
    count = sum(map(len, quotes))
    required = math.fsum(
        [setup, *(number(q, positive=True) for row in quotes for q in row.values())]
    )
    available = ledger.remaining_compute_units
    ledger.check()
    if count > ledger.remaining_evaluations or (available is not None and required > available):
        raise BudgetExceeded("cannot fund a complete independent comparison")


def _sign(wins: int, n: int) -> float:
    """Upper tail under a half-win null, counting ties as nonwins."""
    return sum(math.comb(n, k) for k in range(wins, n + 1)) / (1 << n)


def compare(
    name: str,
    ledger: Ledger,
    quotes: Sequence[Mapping[str, float]],
    invoke: Callable[[int, str, Ledger], float],
    *,
    setup: float,
    prior_cost: float,
    alpha: float,
    price: float,
    horizon: int,
    margin: float,
) -> Row:
    """Counterbalance order and charge each declared inclusive quote exactly once."""
    arms = list(quotes[0])
    branch = ledger.child(label(name))
    branch.charge(compute_units=setup)
    scores: list[Row] = []
    for i, quote in enumerate(quotes):
        row: Row = {}
        for arm in arms[i % len(arms) :] + arms[: i % len(arms)]:
            # A callback can consume its quote itself. Charge only the balance.
            limit = quote[arm]
            test = branch.child(
                f"{i}:{arm}",
                Budget(evaluations=1, compute_units=limit, model_calls=0, tokens=0, max_cost_usd=0),
            )
            test.charge(evaluations=1)
            try:
                row[arm] = number(invoke(i, arm, test))
                test.check()
            except BudgetExceeded:
                raise
            except Exception:
                row[arm] = None
            finally:
                used = test.usage["compute_units"]
                if used < limit:
                    test.charge(compute_units=float(Decimal(str(limit)) - Decimal(str(used))))
        scores.append(row)
    cost = math.fsum([setup, *(q for row in quotes for q in row.values())])
    valid = all(None not in row.values() for row in scores)
    effects: Row = {}
    controls = [a for a in arms if a != "candidate"]
    if valid:
        for arm in controls:
            deltas = [row["candidate"] - row[arm] for row in scores]
            future = [
                gain - price * (q["candidate"] - q[arm])
                for gain, q in zip(deltas, quotes, strict=True)
            ]
            net = [gain - price * (cost + prior_cost) / horizon for gain in future]
            value = fmean(future)
            p = min(1.0, len(controls) * _sign(sum(x > margin for x in net), len(net)))
            effects[arm] = dict(
                gross=fmean(deltas),
                value_per_use=value,
                net_from_now=value - price * cost / horizon,
                net=fmean(net),
                break_even_uses=math.ceil(price * (cost + prior_cost) / value)
                if value > 0 and price > 0
                else None,
                corrected_p=p,
                harm=sum(x < 0 for x in net),
                qualified=p <= alpha and fmean(net) > margin,
            )
    passed = valid and all(e["qualified"] for e in effects.values())
    return dict(
        valid=valid,
        qualified=passed,
        effects=effects,
        cost=cost,
        prior_cost=prior_cost,
        total_cost=prior_cost + cost,
        price=price,
        horizon=horizon,
        margin=margin,
        alpha=alpha,
        n=len(scores),
        scores=scores,
        quotes=quotes,
        setup=setup,
        method="paired one-sided exact sign test with Bonferroni adjustment",
    )
