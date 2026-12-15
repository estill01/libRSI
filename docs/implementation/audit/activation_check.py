"""Reconcile the measured callback traces, invoices, pair order and example timings."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "evidence/adoption-b28c087.json"
A, B = "2eea04e", "b28c087"
BILLS = {
    "compute_units": 24.0,
    "evaluations": 12,
    "tokens": 0,
    "model_calls": 0,
    "cost_usd": 0.0,
    "memory_mb": 0.0,
}
PINS = {
    A: "6ad9ea6f8bef1deb21b81d811f571bbd771629b70389889236b7d7b82218175f",
    B: "08a7215309e102164e2b98338ec33fdbb592977d72c3fac8c9e84f78df277eea",
}
ROOT = "5864706c9ed43dc425f3f2a9048c135f9ff61af949c2bde36857ba92a51fb07a"
DIGEST = "9f6790fdba59eb6f6a352df9fa3bbab1bff2e17af03c16fceb330017c2869636"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, allow_nan=False)


def require(ok: object, message: str) -> None:
    if not ok:
        raise ValueError(message)


def compare(doc: Row) -> Row:
    require(
        doc["schema"] == "librsi.adoption-comparison.v1" and doc["python"] == "3.12.14", "format"
    )
    require(doc["observer"] == sha(HERE / "activation.py"), "different observer")
    require(doc["protocol"] == sha(HERE / "activation-protocol.md"), "different protocol")
    revisions = {}
    for revision, pin in PINS.items():
        source = HERE / f"evidence/build-{revision}.json"
        require(sha(source) == pin, "changed build receipt")
        revisions[revision] = json.loads(source.read_bytes())["revision"]

    expected: Counter[tuple[int, int, int]] = Counter()
    for reading in (0, 1):
        for offset, count in enumerate((3, 2, 3)):
            expected[(reading, offset, reading + offset)] += count
    for reading in (20, 21, 30, 31):
        for offset in (0, 2):
            expected[(reading, offset, reading + offset)] += 1

    require(len(doc["rows"]) == 8, "incomplete comparison")
    pairs: dict[int, dict[str, Row]] = {}
    histories: set[str] = set()
    reference = doc["rows"][0]["write"]["calls"]
    for i, row in enumerate(doc["rows"]):
        pair = i // 2 + 1
        version = (A, B, B, A, B, A, A, B)[i]
        require(type(row["pair"]) is int and row["pair"] == pair, "different pair")
        write, read = row["write"], row["read"]
        for observation, letter in ((write, version), (read, B if version == A else A)):
            require(
                observation["revision"] == revisions[letter]
                and observation["build"] == PINS[letter]
                and observation["files"] == 393
                and observation["versions"]
                == "fa2f119499c6f42122e768734bf8694cd5a926322d3a9928e7c4e0617218bb50",
                "different installation or order",
            )
            for field in ("cpu_ns", "wall_ns", "peak_kib"):
                require(
                    type(observation[field]) is int and observation[field] > 0,
                    "invalid clock or memory",
                )
        require(read["calls"] == read["scores"] == [], "new callback after restart")
        require(canon(write["calls"]) == canon(reference), "different measurement order")
        require(
            all(len(line) == 3 and all(type(v) is int for v in line) for line in write["calls"])
            and Counter(tuple(line) for line in write["calls"]) == expected,
            "incorrect readings, offsets or sample counts",
        )
        require(
            canon(write["scores"])
            == canon([[v, output, v + 2] for v, _, output in write["calls"]]),
            "independent score mismatch",
        )
        outcome = write["outcome"]
        require(canon(outcome) == canon(read["outcome"]), "different result on restart")
        require(
            outcome["history"] == outcome["result"]
            and re.fullmatch("[a-f0-9]{64}", outcome["history"])
            and outcome["history"] not in histories,
            "missing or repeated result",
        )
        histories.add(outcome["history"])
        bill = dict(outcome["resources"])
        seconds = bill.pop("seconds")
        require(
            type(seconds) is float
            and math.isfinite(seconds)
            and 0 < seconds <= write["wall_ns"] / 1e9,
            "invalid framework clock",
        )
        require(canon(bill) == canon(BILLS), "different bill")
        require(
            canon({k: v for k, v in outcome.items() if k not in ("resources", "result", "history")})
            == canon(
                dict(
                    receipt=ROOT,
                    decision="verified",
                    offset=2,
                    verification="verified",
                    repeats=0,
                    served=42,
                )
            ),
            "decision, verification or native receipt changed",
        )
        pairs.setdefault(pair, {})[version] = write

    def value(sample: Row, field: str) -> float:
        if field == "seconds":
            return float(sample["outcome"]["resources"]["seconds"])
        return float(sample[field])

    result = {}
    for field in ("cpu_ns", "wall_ns", "peak_kib", "seconds"):
        samples = [[value(pair[v], field) for v in (A, B)] for pair in pairs.values()]
        changes = [1 - b / a for a, b in samples]
        result[field] = dict(
            pairs=samples,
            medians=[median(col) for col in zip(*samples, strict=True)],
            reduction=dict(low=min(changes), median=median(changes), high=max(changes)),
        )
    return result


def verified() -> Row:
    require(sha(ARCHIVE) == DIGEST, "unreviewed timing record")
    return compare(json.loads(ARCHIVE.read_bytes()))


if __name__ == "__main__":
    print(json.dumps(verified(), indent=2, sort_keys=True))
