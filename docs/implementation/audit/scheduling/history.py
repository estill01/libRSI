"""Recreate the direct history arm with the public proposer and retained observations."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

from librsi.identity import digest
from librsi.resources import Budget, Ledger
from librsi.search import SearchResult, Space, search
from librsi.search.history import Development, shortlist

type Row = dict[str, Any]

EVIDENCE = Path(__file__).resolve().parent.parent / "evidence"
FILES = {
    "source": "e08b92d2bccd2490ca2086a36f429b6a85b3100532fc4f58bfa4a51c18f49ef8",
    "target": "7b73a52af5458e04c17e950bc1491203321ecfac9a7a946ab5a11d4f13bc7a0a",
}
CONTEXT = "dispatch-1a9b21a-ready-short/v1"
MAXIMIZE = "100 * published lower bound / makespan"


def read(key: str) -> Row:
    data = (EVIDENCE / f"dispatch-{key}-1a9b21a.json.gz").read_bytes()
    if hashlib.sha256(data).hexdigest() != FILES[key]:
        raise ValueError("Changed scheduling data")
    return json.loads(gzip.decompress(data))


def replay(
    space: Space, name: str, job: Row, sources: tuple[Development, ...] = ()
) -> SearchResult:
    """Take no scores from a target until the proposed rule agrees."""
    n = 2 if sources else 14
    method = (
        shortlist(sources, target=name, limit=n, context=CONTEXT, maximize=MAXIMIZE)
        if sources
        else None
    )
    recorded = job["arms"]["memory" if sources else "matrix"]
    calls = iter(recorded["calls"])
    baseline: float = job["baseline"]["score"]
    charges = Ledger(Budget(evaluations=n, model_calls=0))

    def evaluate(config: Any) -> tuple[float]:
        prior = next(calls, None)
        if prior is None or config["rule"] != prior["rule"]:
            raise ValueError("Proposed rule differs before observing its score")
        return (prior["score"],)

    result = search(
        space,
        evaluate,
        ledger=charges,
        strategy=method.name if method else "grid",
        strategies={method.name: method} if method else {},
        seed=int(hashlib.sha256(name.encode()).hexdigest()[:8], 16),
        baseline=(baseline,),
        max_trials=n,
    )
    if (
        len(result.trials) != n
        or len(recorded["calls"]) != n
        or charges.remaining_evaluations
        or charges.usage["model_calls"]
    ):
        raise ValueError("Different replay bill")
    for rank, (trial, prior) in enumerate(zip(result.trials, recorded["calls"], strict=True), 1):
        if (trial.config["rule"], trial.scores, trial.seed) != (
            prior["rule"],
            (prior["score"],),
            prior["seed"],
        ) or prior["strategy"] != "grid":
            raise ValueError("Unmatched observation or trial identity")
        if method is not None and (
            trial.provenance["rank"] != rank
            or trial.provenance["root"] != method.root
            or trial.strategy != method.name
        ):
            raise ValueError("Missing history evidence")
    if result.best is None or max(baseline, *result.best.scores) != recorded["score"]:
        raise ValueError("Changed fallback or best result")
    return result


def development(source: Row) -> tuple[Space, tuple[Development, ...]]:
    groups = source["provenance"]["groups"]
    if (
        len(set(groups["development"])) != 8
        or len(groups["development"]) != 8
        or set(source["development"]) != set(groups["development"])
    ):
        raise ValueError("Changed development set")
    space = Space({"rule": source["provenance"]["rules"]})
    sources = []
    for name, job in source["development"].items():
        result = replay(space, name, job)
        sources.append(
            Development(
                name, result, context=CONTEXT, maximize=MAXIMIZE, fallback=job["baseline"]["score"]
            )
        )
    return space, tuple(sources)


def check(source: Row, target: Row) -> Row:
    space, sources = development(source)
    groups = source["provenance"]["groups"]
    if (
        groups != target["provenance"]["groups"]
        or target["provenance"]["rules"] != source["provenance"]["rules"]
        or set(target["terminal"]) != set(groups["terminal"])
        or len(groups["terminal"]) != 50
        or len(set().union(*groups.values())) != 78
    ):
        raise ValueError("Changed or overlapping target tasks")
    roots = {}
    for name, job in target["terminal"].items():
        result = replay(space, name, job, sources)
        if [t.config["rule"] for t in result.trials] != source["order"]["memory"]:
            raise ValueError("The development decision differs")
        roots[name] = result.root
    return dict(
        development=len(sources),
        terminal=len(roots),
        evaluations=14 * len(sources) + 2 * len(roots),
        order=source["order"]["memory"],
        root=digest(roots),
    )


if __name__ == "__main__":
    print(json.dumps(check(read("source"), read("target")), sort_keys=True))
