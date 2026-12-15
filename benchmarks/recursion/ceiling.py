"""A finite upper bound on paying to learn a checkpoint search policy."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import lcm
from pathlib import Path
from typing import Any

type Row = dict[str, Any]

VERSION = "checkpoint-selector-ceiling-v1"
BATCHES = range(1, 33)
LAWS = ("ordinary", "interruptions")
HORIZONS = (1, 2048)
PROBES = 3
SOURCE = 6
TERMINAL = 32


def _wire(data: Any) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _root(data: Any) -> str:
    return hashlib.sha256(_wire(data)).hexdigest()


def _lines(group: str) -> list[str]:
    """Same public payload generator as the batching study, independent fault draws."""
    rng = random.Random(int(group, 16))
    count = rng.randint(128, 192)
    meters = [f"{group[:8]}-{i:02}" for i in range(rng.randint(6, 12))]
    return [
        _wire([rng.choice(meters), rng.randint(-500, 500)]).decode() + "\n" for _ in range(count)
    ]


def _faults(group: str, n: int, law: str) -> list[int]:
    rng = random.Random(int(_root([group, law]), 16))
    if law == "ordinary":
        return sorted(rng.sample(range(1, n + 1), rng.randint(1, 3)))
    faults = []
    position = 0
    while (position := position + rng.randint(3, 9)) <= n:
        faults.append(position)
    return faults


def _probabilities(n: int, law: str) -> list[Fraction]:
    """Marginal probability of a fault at each one-based offset."""
    if law == "ordinary":
        return [Fraction(2, n)] * n
    if law != "interruptions":
        raise ValueError("unknown fault law")
    p = [Fraction(1)]
    for i in range(1, n + 1):
        p.append(sum((p[i - gap] for gap in range(3, 10) if i >= gap), Fraction()) / 7)
    return p[1:]


@dataclass(frozen=True)
class _Index:
    ends: list[int]
    sizes: list[int]
    checkpoint_root: str

    @classmethod
    def build(cls, lines: list[str]) -> _Index:
        ends = [0]
        sizes = [len(_wire([0, {}]))]
        readings: dict[str, list[int]] = defaultdict(list)
        for i, line in enumerate(lines, 1):
            ends.append(ends[-1] + len(line.encode()))
            meter, value = json.loads(line)
            readings[meter].append(value)
            stats = {k: [len(v), sum(v), min(v), max(v)] for k, v in readings.items()}
            checkpoint = _wire([i, stats])
            sizes.append(len(checkpoint))
        return cls(ends, sizes, _root(checkpoint.decode()))

    def receipt(self, batch: int, faults: list[int]) -> Row:
        """Reconcile byte counts from prefixes without running a recovery loop."""
        n = len(self.ends) - 1
        previous = [(f, (f - 1) // batch * batch) for f in faults]
        reads = self.ends[-1] + sum(self.ends[f] - self.ends[k] for f, k in previous)
        restores = sum(self.sizes[k] for _, k in previous)
        writes = sum(self.sizes[::batch]) + (self.sizes[-1] if n % batch else 0)
        return dict(
            batch=batch,
            checkpoint_root=self.checkpoint_root,
            replayed_rows=sum(f - k for f, k in previous),
            reads=reads,
            restores=restores,
            writes=writes,
            work=reads + restores + writes,
            peak_uncommitted=min(batch, n),
            verification=self.ends[-1] + self.sizes[-1],
            errors=0,
        )

    def expected(self, batch: int, weights: list[int], denominator: int) -> Fraction:
        # Linearity holds for dependent fault indicators too. A fault at a
        # checkpoint boundary is handled before the write, hence f - 1.
        extra = 0
        for f, weight in enumerate(weights, 1):
            previous = (f - 1) // batch * batch
            extra += weight * (self.ends[f] - self.ends[previous] + self.sizes[previous])
        return self.receipt(batch, [])["work"] + Fraction(extra, denominator)


def _measure(group: str, value: Row, batch: int) -> Row:
    from benchmarks.applications.batching import _receipt, process
    from librsi.tuning import Case

    result = process(value, batch=batch)
    record = _receipt(result, Case(value, group=group))
    if record.pop("group") != group:
        raise ValueError("tenant changed during measurement")
    return record


def _trace(group: str, lines: list[str], law: str, *, measure: bool) -> Row:
    index = _Index.build(lines)
    faults = _faults(group, len(lines), law)
    value = dict(lines=lines, faults=faults)
    root = _root(value)
    p = _probabilities(len(lines), law)
    denominator = lcm(*(v.denominator for v in p))
    weights = [int(v * denominator) for v in p]
    calls = []
    for batch in BATCHES:
        bill = index.receipt(batch, faults)
        if measure:
            observed = _measure(group, value, batch)
            if _wire(observed) != _wire(bill) or _root(value) != root:
                raise ValueError(f"input, correctness or cost mismatch on {group} at {batch}")
            bill = observed
        calls.append(dict(**bill, expected=str(index.expected(batch, weights, denominator))))
    return dict(group=group, input_root=root, faults=faults, calls=calls)


def _setup(source: list[Row]) -> Row:
    """A floor for a complete selector comparison and actual direct search bills."""

    def cost(call: Row) -> int:
        return call["work"] + call["verification"]

    floor = 2 * sum(sum(sorted(map(cost, row["calls"]))[:PROBES]) for row in source)
    controls: Row = {
        "fixed8": dict(batch=8, setup=0, calls=0),
        "fixed32": dict(batch=32, setup=0, calls=0),
    }
    for name, tasks, choices in (
        ("small", source[:2], (8, 16, 32)),
        ("reinvest", source, (1, 4, 8, 16, 24, 32)),
    ):
        totals = {b: sum(row["calls"][b - 1]["work"] for row in tasks) for b in choices}
        selected = min(choices, key=lambda b: (totals[b], b))
        paid = sum(cost(row["calls"][b - 1]) for row in tasks for b in choices)
        controls[name] = dict(batch=selected, setup=paid, calls=len(tasks) * len(choices))
    return dict(selector_floor=floor, controls=controls)


def _margin(saving: Fraction, incremental: int) -> Row:
    """Necessary volume for a strictly positive margin under optimistic assumptions."""
    if saving < 0:
        raise ValueError("an unrestricted minimum cannot lose to a fixed choice")
    first = max(1, incremental // saving + 1) if saving else (1 if incremental < 0 else None)
    values = {str(n): n * saving - incremental for n in HORIZONS}
    return dict(
        saving=str(saving),
        incremental=incremental,
        first_possible=first,
        upper={k: str(v) for k, v in values.items()},
        ruled_out=[int(k) for k, v in values.items() if v <= 0],
    )


def _summary(setup: Row, rows: list[Row], field: str) -> Row:
    costs = [[Fraction(call[field]) for call in row["calls"]] for row in rows]
    bound = {}
    for name, direct in setup["controls"].items():
        advantages = [v[direct["batch"] - 1] - min(v) for v in costs]
        saving = sum(advantages, Fraction()) / len(advantages)
        bound[name] = _margin(saving, setup["selector_floor"] - direct["setup"])
    return bound


def _experiment(*, measure: bool) -> Row:
    seen: set[str] = set()

    def payload(role: str, i: int) -> tuple[str, list[str]]:
        group = _root([VERSION, role, i])
        lines = _lines(group)
        keys = (group[:8], _root(lines))
        if seen.intersection(keys):
            raise ValueError("repeated tenant or log")
        seen.update(keys)
        return group, lines

    source = [_trace(*payload("source", i), "ordinary", measure=measure) for i in range(SOURCE)]
    setup = _setup(source)
    terminal: dict[str, list[Row]] = {law: [] for law in LAWS}
    for i in range(TERMINAL):
        group, lines = payload("terminal", i)
        for law in LAWS:
            terminal[law].append(_trace(group, lines, law, measure=measure))
    summary = {
        law: dict(
            before_faults=_summary(setup, rows, "expected"),
            clairvoyant=_summary(setup, rows, "work"),
        )
        for law, rows in terminal.items()
    }
    traces = [*source, *(row for rows in terminal.values() for row in rows)]
    measured = [call for row in traces for call in row["calls"]]
    if len(measured) != (SOURCE + len(LAWS) * TERMINAL) * len(BATCHES):
        raise ValueError("missing checkpoint measurements")
    return dict(
        protocol=VERSION,
        calls=len(measured),
        study_bytes={k: sum(r[k] for r in measured) for k in ("work", "verification")},
        source=source,
        setup=setup,
        terminal=terminal,
        summary=summary,
    )


def _check(data: bytes, pin: str) -> Row:
    if hashlib.sha256(data).hexdigest() != pin:
        raise ValueError("archive digest differs from the supplied digest")
    reconstructed = _experiment(measure=False)
    if gzip.decompress(data) != _wire(reconstructed):
        raise ValueError("archive differs from the independently reconstructed receipts")
    return reconstructed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--run", type=Path, metavar="NEW_ARCHIVE")
    action.add_argument("--check", type=Path, metavar="ARCHIVE")
    parser.add_argument("--sha256", help="retained compressed archive digest for --check")
    args = parser.parse_args()
    if args.run:
        if args.sha256 is not None:
            parser.error("supply a digest only for --check")
        with args.run.open("xb") as sink:
            report = _experiment(measure=True)
            data = gzip.compress(_wire(report), mtime=0)
            sink.write(data)
        pin = hashlib.sha256(data).hexdigest()
    else:
        if not args.sha256:
            parser.error("supply the retained --sha256 for --check")
        pin = args.sha256
        report = _check(args.check.read_bytes(), pin)
    print(
        json.dumps(
            dict(
                sha256=pin,
                **{k: report[k] for k in ("protocol", "calls", "study_bytes", "setup", "summary")},
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
