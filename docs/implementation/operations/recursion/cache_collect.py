"""Collect prospectively gated, matched cache trial receipts.

Run as a module from the repository root. Closing a partial archive on
an exception preserves all completed records, without a completion row.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from argparse import ArgumentParser
from pathlib import Path

from docs.implementation.operations.recursion import cache_screen as c

HERE = Path(__file__).resolve().parent
SCREEN_ROOT = "eb133478df88c6cabd0ad7c7379463f8f6f5fe61b16520bd1d2351efb12d8be7"
ARMS = ("challenger", "original", "reinvest", *c.DIRECT)
REGIMES = ("ordinary", "shifted")
PANELS = ("qualification", "confirmation")


def prerequisite():
    dataset = c.read(HERE / "screen.json.gz", SCREEN_ROOT)
    checked = c.estimate(dataset["streams"])
    c.insist(checked == dataset["result"] and checked["eligible"], "development screen closed")


def tune(label, arm, requests, baseline, history, orders, meta):
    start = c.now()
    if arm in ("original", "reinvest"):
        order = None
        trials = 2 if arm == "original" else 3
    else:
        context = (
            c.features(requests)
            if arm in ("challenger", "nearest", "neighbors", "neighbors3")
            else None
        )
        order = c.proposals(arm, history, context, orders, meta)
        trials = len(order)
    _, trace = c.search_task(label, requests, baseline, trials, order)
    name, score = max(trace, key=lambda step: step[1])
    return {
        "trials": trace,
        "action": name if score > baseline else "lru",
        "clocks_ns": c.duration(start),
    }


def sequence(label, arms):
    return sorted(arms, key=lambda arm: c.seed("order/" + label + "/" + arm))


def prepare(stream):
    start = c.now()
    history, observations = c.training(stream)
    meta = c.revision(stream, history)
    panels = {}
    advantages = {}
    for phase in PANELS:
        rows = []
        total = 0
        for i in range(c.PANEL):
            label = f"{stream}/{phase}/{i}"
            requests = c.trace(label, 0)
            baseline = c.hits("lru", requests)
            arms = {
                k: tune(label, k, requests, baseline, history, {}, meta)
                for k in sequence(label, ["original", "challenger"])
            }
            gains = {
                k: max([0, *(value - baseline for _, value in row["trials"])])
                for k, row in arms.items()
            }
            total += gains["challenger"] - gains["original"]
            rows.append(dict(label=label, baseline=baseline, arms=arms))
        panels[phase] = rows
        advantages[phase] = total
    accepted = all(a > 0 for a in advantages.values())
    clocks = {"recursive": c.duration(start)}
    orders = {}
    for arm in ("pair", "cover"):
        started = c.now()
        orders[arm] = c.fixed(observations, stream, arm == "cover")
        clocks[arm] = c.duration(started)
    return dict(
        stream=stream,
        history=history,
        meta=meta,
        panels=panels,
        advantages=advantages,
        accepted=accepted,
        orders=orders,
        clocks_ns=clocks,
    )


def serve(action, first, second):
    """Never credit the incumbent with a counterfactual second gain after rollback."""
    if action == "lru":
        return dict(observed=[], rollback=False, clocks_ns=[0, 0])
    start = c.now()
    candidate = c.hits(action, first)
    reference = c.hits("lru", first)
    rollback = candidate <= reference
    scores = [candidate]
    if not rollback:
        scores.append(c.hits(action, second))
    return dict(observed=scores, rollback=rollback, clocks_ns=c.duration(start))


def job(setup, j):
    label = f"{setup['stream']}/job/{j}"
    requests = c.trace(label, 0)
    baseline = c.hits("lru", requests)
    arms = {
        arm: tune(label, arm, requests, baseline, setup["history"], setup["orders"], setup["meta"])
        for arm in sequence(label, ARMS)
    }
    # No service information exists when the proposals and decisions are made.
    reference = {}
    for regime in REGIMES:
        windows = [c.trace(label, p, drift=regime == "shifted") for p in (1, 2)]
        reference[regime] = [c.hits("lru", window) for window in windows]
        for row in arms.values():
            row[regime] = serve(row["action"], *windows)
    return dict(label=label, baseline=baseline, reference=reference, arms=arms)


def emit(file, item):
    file.write(json.dumps(item, separators=(",", ":")) + "\n")


def load(path, root, role, source):
    c.insist(hashlib.sha256(path.read_bytes()).hexdigest() == root, "wrong archive")
    with gzip.open(path, "rt", encoding="utf-8") as f:
        header, *rows, clocks = (json.loads(line) for line in f)
    c.insist(header == dict(schema="cache/v1", role=role, source=source), "wrong source")
    c.insist(clocks.keys() == {"total_ns"} and len(clocks["total_ns"]) == 2, "incomplete run")
    if role == "setup":
        expected = [f"trial/{i}" for i in range(c.STREAMS)]
        c.insist([r["stream"] for r in rows] == expected, "incorrect stream roster")
    else:
        expected = [f"trial/{i}/job/{j}" for i in range(c.STREAMS) for j in range(c.HORIZON)]
        c.insist([r["label"] for r in rows] == expected, "incorrect job roster")
    return rows, clocks["total_ns"]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("setup", "terminal"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--setup", type=Path)
    parser.add_argument("--expect")
    args = parser.parse_args()
    c.insist(not args.output.exists(), "use a new archive")
    prerequisite()
    start = c.now()
    if args.role == "terminal":
        c.insist(args.setup and args.expect, "supply the frozen setup and digest")
        source = args.expect
        setups, _ = load(args.setup, source, "setup", SCREEN_ROOT)
    else:
        source = SCREEN_ROOT
        c.insist(args.setup is None and args.expect is None, "unexpected input")
    with gzip.open(args.output, "xt", encoding="utf-8") as archive:
        emit(archive, dict(schema="cache/v1", role=args.role, source=source))
        for i in range(c.STREAMS):
            if args.role == "setup":
                emit(archive, prepare(f"trial/{i}"))
            else:
                for j in range(c.HORIZON):
                    emit(archive, job(setups[i], j))
            archive.flush()
        emit(archive, dict(total_ns=c.duration(start)))
    print(args.output.name, hashlib.sha256(args.output.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
