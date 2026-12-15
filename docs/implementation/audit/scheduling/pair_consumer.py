"""Use the installed pair screen on the frozen development sample, without target access."""

from __future__ import annotations

import json
import platform
import runpy
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import librsi
from librsi.resources import Budget, Ledger
from librsi.search.history import screen_pair

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent


def review() -> Row:
    replay = runpy.run_path(str(HERE / "history.py"))
    source = replay["read"]("source")
    _, sources = replay["development"](source)
    request = [{"rule": k} for k in source["order"]["proposal"]]
    # Prices per job, for a horizon of 50 jobs. The direct controls
    # already have the development table. Charge 13 cached extensions.
    call = Fraction(1, 10)
    cached = Fraction(1, 1000)
    setup = source["evaluations"] * call + source["compute_units"] * cached
    setup += Fraction(source["cpu_ns"], 10**9)
    prices = dict(
        leader=call,
        top_two=2 * call,
        complement=2 * call + 13 * cached / 50,
        proposal=2 * call + setup / 50,
    )
    allowance = Ledger(Budget(evaluations=2, model_calls=0, compute_units=0))
    report = screen_pair(
        sources,
        request,
        context=replay["CONTEXT"],
        maximize=replay["MAXIMIZE"],
        target="unseen-schedule",
        max_cells=112,
        costs=prices,
        ledger=allowance,
    )
    paths = {}
    for key in ("leader", "top_two", "complement"):
        part = getattr(report, key)
        paths[key] = dict(
            order=[c["rule"] for c in part.configs],
            gross=str(part.gross),
            net=str(part.net),
            same=part.same_actions,
            cost=str(part.cost),
            mean=str(part.mean),
        )
    # Host policy: decline the new pair when it only permutes a
    # cheaper direct control and the task satisfies the assumptions.
    decline = report.complement.same_actions and report.complement.net <= 0
    if not decline or report.complement.gross or report.complement.net >= 0:
        raise ValueError("expected the same actions at a greater cost")
    if allowance.remaining_evaluations != 2 or allowance.usage["compute_units"]:
        raise ValueError("unexpected target calls")
    return dict(
        groups=report.groups,
        cells=report.cells,
        pairs=report.pairs,
        proposed=source["order"]["proposal"],
        mean=str(report.proposal_mean),
        price=str(report.proposal_cost),
        controls=paths,
        root=report.root,
        method=report.method.root,
        decline=decline,
        available=allowance.remaining_evaluations,
        calls=allowance.usage["evaluations"],
    )


if __name__ == "__main__":
    if sys.prefix == sys.base_prefix or not Path(librsi.__file__).resolve().is_relative_to(
        Path(sys.prefix).resolve()
    ):
        raise ValueError("use an isolated wheel installation")
    print(json.dumps(dict(python=platform.python_version(), review=review()), sort_keys=True))
