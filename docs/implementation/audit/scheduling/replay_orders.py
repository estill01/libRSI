"""Replay every adaptive search against the frozen scores using an installed wheel."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

from librsi.resources import Budget, Ledger
from librsi.search import Space, search

EVIDENCE = Path(__file__).resolve().parent.parent / "evidence"
FILES = {
    "source": "e08b92d2bccd2490ca2086a36f429b6a85b3100532fc4f58bfa4a51c18f49ef8",
    "target": "7b73a52af5458e04c17e950bc1491203321ecfac9a7a946ab5a11d4f13bc7a0a",
}


def read(key: str) -> dict[str, Any]:
    data = (EVIDENCE / f"dispatch-{key}-1a9b21a.json.gz").read_bytes()
    if hashlib.sha256(data).hexdigest() != FILES[key]:
        raise ValueError("Changed observation")
    return json.loads(gzip.decompress(data))


def arm(rules: list[str], name: str, job: dict[str, Any], label: str, n: int) -> None:
    expected = job["arms"][label]["calls"]
    cursor = 0

    def recorded(candidate: Any) -> tuple[float]:
        nonlocal cursor
        row = expected[cursor]
        cursor += 1
        if candidate["rule"] != row["rule"]:
            raise ValueError("Changed adaptive trial")
        return (row["score"],)

    ledger = Ledger(Budget(evaluations=n))
    result = search(
        Space({"rule": rules}),
        recorded,
        baseline=(job["baseline"]["score"],),
        ledger=ledger,
        seed=int(hashlib.sha256(name.encode()).hexdigest()[:8], 16),
        max_trials=n,
    )
    if cursor != n or ledger.remaining_evaluations:
        raise ValueError("Changed resource charge")
    for actual, prior in zip(result.trials, expected, strict=True):
        if (actual.strategy, actual.seed, actual.scores) != (
            prior["strategy"],
            prior["seed"],
            (prior["score"],),
        ):
            raise ValueError("Changed trial identity")


def check() -> tuple[int, int]:
    traces = count = 0
    for key, groups in [("source", ("qualification", "confirmation")), ("target", ("terminal",))]:
        records = read(key)
        for group in groups:
            for name, job in records[group].items():
                arms = {"original": 2}
                if group == "terminal":
                    arms.update(direct3=3, direct8=8)
                for label, n in arms.items():
                    arm(records["provenance"]["rules"], name, job, label, n)
                    traces += 1
                    count += n
    return traces, count


if __name__ == "__main__":
    traces, count = check()
    print(f"Replayed {traces} adaptive searches and {count} trials from recorded scores.")
