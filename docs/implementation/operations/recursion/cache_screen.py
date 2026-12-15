"""Development-only screen for an E2E-009 cache search comparison.

The development receipt contains complete counterfactual tables. Only the
training histories and request summaries enter the individual proposals.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
from random import Random
from time import perf_counter_ns, process_time_ns

from librsi.resources import Budget, Ledger
from librsi.reuse import ReuseBounds, screen_reuse
from librsi.search import search
from librsi.search.history import Development, complement, shortlist

WIDTH = 12
SIZE = 192
MENU = ("fifo", "mru", "lfu", "seen2", "seen3", "clock", "bottom", "alternate")
SPACE = {"policy": MENU}
RULES = tuple(product(("all", "popularity", "gaps"), (1, 3, 6), ("rank", "add")))
CONTEXT = dict(context="isolated-cache/v1", maximize="hits")
DIRECT = ("expert", "leader", "pair", "cover", "nearest", "neighbors", "neighbors3")
HISTORY = 12
PANEL = 6
SETUP = HISTORY * (len(MENU) + 1) + 2 * PANEL * 5
HORIZON = 168
STREAMS = 24
SCREEN = 4
SCREEN_JOBS = 24
MARGIN = Fraction(1, 4)
PRICE = Fraction(1, 8)
REVISION = Fraction(1, 1000)


def insist(ok, why):
    if not ok:
        raise ValueError(why)


def now():
    return (process_time_ns(), perf_counter_ns())


def duration(start):
    return [a - b for a, b in zip(now(), start, strict=True)]


def seed(label):
    return int.from_bytes(hashlib.sha256(("cache/v1/" + label).encode()).digest()[:8])


def trace(label, part, *, drift=False):
    """Generate one isolated, empty-cache window. Hide generator parameters."""
    scenario = Random(seed(label + ("/shift" if drift and part else "/stable")))
    family = scenario.randrange(5)
    count = scenario.randint(13, 34)
    hot = scenario.randint(3, 11)
    level = scenario.randint(4, 9)
    r = Random(seed(f"{label}/window/{part}"))
    phase = r.randrange(count)
    output = []
    for i in range(SIZE):
        if family == 0:
            # Repeated pass just beyond capacity, interrupted by occasional reads.
            x = (phase + i) % count if r.randrange(10) < level else r.randrange(count)
        elif family == 1:
            # Stable hot objects alongside a read-once scan.
            x = r.randrange(hot) if r.randrange(10) < level else i + count
        elif family == 2:
            # Working set changes four times.
            x = (i // 48) * count + (
                r.randrange(hot) if r.randrange(10) < level else r.randrange(count)
            )
        elif family == 3:
            # Popular objects, but repeated directed sweeps through cold ones.
            x = r.randrange(hot) if r.randrange(10) < level else (phase + i) % count
        else:
            # Alternating sequential scans and bursts of local repeated reads.
            x = (phase + i) % count if (i // count) % 2 == 0 else r.randrange(hot)
        output.append(x)
    return output


def hits(policy, requests):
    """Model twelve equal-sized slots. Metadata belongs to the policy."""
    insist(policy in ("lru", *MENU), "unknown policy")
    slots = []
    counts = Counter()
    references = set()
    misses = 0
    for key in requests:
        counts[key] += 1
        if key in slots:
            if policy == "clock":
                references.add(key)
            elif policy != "fifo":
                slots.remove(key)
                slots.append(key)
            continue
        misses += 1
        if (
            policy == "seen2"
            and counts[key] < 2
            or policy == "seen3"
            and counts[key] < 3
            or policy == "alternate"
            and misses % 2 == 0
        ):
            continue
        if len(slots) == WIDTH:
            if policy == "clock":
                while slots[0] in references:
                    references.remove(slots[0])
                    slots.append(slots.pop(0))
            if policy == "lfu":
                # Historical counts, including prior evictions, LRU tie break.
                slots.remove(min(slots, key=counts.__getitem__))
            else:
                slots.pop(-1 if policy == "mru" else 0)
        if policy == "clock":
            references.add(key)
        slots.insert(0 if policy == "bottom" else len(slots), key)
    return len(requests) - misses


def features(requests):
    histogram = Counter(requests)
    previous = {}
    gaps = [0] * 4
    for i, key in enumerate(requests):
        if key in previous:
            gap = i - previous[key]
            gaps[(gap > 4) + (gap > 12) + (gap > 24)] += 1
        previous[key] = i
    return [
        len(histogram),
        sum(x == 1 for x in histogram.values()),
        sum(x for _, x in histogram.most_common(3)),
        sum(x for _, x in histogram.most_common(12)),
        *gaps,
    ]


def search_task(label, requests, baseline, trials, order=None, *, full=False):
    """Use the native grid, adaptive portfolio or a supplied fixed proposal order."""
    ledger = Ledger(Budget(evaluations=trials, model_calls=0))
    strategy = "grid" if full else "adaptive"
    strategies = {}
    if order is not None:
        strategy = "registered"
        strategies[strategy] = Order(order)
    result = search(
        SPACE,
        lambda c: (hits(c["policy"], requests),),
        baseline=(baseline,),
        ledger=ledger,
        seed=seed(label),
        strategy=strategy,
        strategies=strategies,
    )
    invoice = [[t.config["policy"], int(t.scores[0])] for t in result.trials]
    names = [name for name, _ in invoice]
    insist(len(set(names)) == trials == ledger.usage["evaluations"], "incomplete search")
    if order is not None or full:
        insist(names == list(order if order is not None else MENU), "changed order")
    return result, invoice


class Order:
    """An experimental host's Strategy plug-in for serial bounded proposals."""

    def __init__(self, order):
        self.order = order

    def propose(self, context):
        return {"policy": self.order[len(context.trials)]}


def table(label):
    requests = trace(label, 0)
    baseline = hits("lru", requests)
    result, trials = search_task(label, requests, baseline, len(MENU), full=True)
    return dict(label=label, features=features(requests), baseline=baseline, trials=trials), result


def training(stream):
    history = []
    observations = []
    for i in range(HISTORY):
        row, result = table(f"{stream}/history/{i}")
        history.append(row)
        observations.append(Development(row["label"], result, fallback=row["baseline"], **CONTEXT))
    return history, observations


def fixed(observations, stream, cover):
    target = stream + "/future"
    if cover:
        method = complement(observations, target=target, max_cells=HISTORY * len(MENU), **CONTEXT)
    else:
        method = shortlist(observations, target=target, limit=2, **CONTEXT)
    return [p["policy"] for p in method.configs]


def plan(history, target, rule, *, limit=2):
    """Retrieve comparable trials and rank by individual or incremental gain."""
    metric, k, mode = rule
    section = {"all": slice(None), "popularity": slice(4), "gaps": slice(4, None)}[metric]

    def distance(row):
        return sum(
            abs(a - b) for a, b in zip(row["features"][section], target[section], strict=True)
        )

    neighbors = sorted(history, key=distance)[:k]
    floor = [r["baseline"] for r in neighbors]
    order = []
    for _ in range(limit):

        def value(index, floor=floor):
            return sum(max(r["trials"][index][1], b) for r, b in zip(neighbors, floor, strict=True))

        leader = max((i for i in range(len(MENU)) if MENU[i] not in order), key=value)
        order.append(MENU[leader])
        if mode == "add":
            floor = [max(b, r["trials"][leader][1]) for r, b in zip(neighbors, floor, strict=True)]
    return order


def revision(stream, history):
    """An outer libRSI search changes the strategy supplied to later searches."""

    def score(c):
        rule = RULES[c["rule"]]
        gain = 0
        for i, row in enumerate(history):
            order = plan(history[:i] + history[i + 1 :], row["features"], rule)
            gain += max([0, *(v - row["baseline"] for k, v in row["trials"] if k in order)])
        return (gain,)

    ledger = Ledger(Budget(evaluations=len(RULES), model_calls=0))
    result = search(
        {"rule": list(range(len(RULES)))},
        score,
        ledger=ledger,
        strategy="grid",
        seed=seed(stream + "/meta"),
    )
    scores = [int(t.scores[0]) for t in result.trials]
    insist(
        [t.config["rule"] for t in result.trials] == list(range(len(RULES)))
        and ledger.usage["evaluations"] == len(RULES),
        "incomplete revision",
    )
    return {"scores": scores, "rule": scores.index(max(scores))}


def proposals(arm, history, target, orders, meta):
    if arm == "challenger":
        return plan(history, target, RULES[meta["rule"]])
    if arm == "nearest":
        return plan(history, target, ("all", 1, "rank"))
    if arm in {"neighbors", "neighbors3"}:
        return plan(history, target, ("all", 3, "add"), limit=3 if arm == "neighbors3" else 2)
    if arm == "expert":
        return ["mru", "lfu"]
    if arm == "leader":
        return orders["pair"][:1]
    return orders[arm]


def preflight():
    # Arithmetic feasibility bound for this menu and maximum service gain.
    return screen_reuse(
        scope="cache/prospective-v1",
        jobs=HORIZON,
        recursive=ReuseBounds(
            source="two-block-ceiling",
            setup_cost=(SETUP * PRICE, None),
            net_per_job=(None, 2 * SIZE - 2 * PRICE),
        ),
        alternatives={
            "expert": ReuseBounds(
                source="two-block-floor-before-clocks",
                setup_cost=0,
                net_per_job=(-2 * SIZE - 4 * PRICE, None),
            )
        },
        minimum_net=MARGIN,
    )


def estimate(rows):
    groups = list(rows.values())
    panel = [row for group in groups for row in group["sample"]]
    insist(len(panel) == SCREEN * SCREEN_JOBS, "incomplete screen")
    # On this finite table an oracle can pick the best policy independently
    # for each service window with free hindsight. Direct controls decide from
    # their own probes and see the first service result only upon monitoring.
    oracle = 0
    controls = Counter()
    best = Counter()
    differences = Counter()
    for row in panel:
        before, after = row["service"]
        oracle += sum(max(window.values()) - window["lru"] for window in (before, after))
        ranking = sorted(before.items(), key=lambda x: -x[1])
        if ranking[0][0] != "lru" and ranking[0][1] - ranking[1][1] >= 3:
            best[ranking[0][0]] += 1
        outcomes = dict(row["trials"])
        for arm, order in row["orders"].items():
            if arm == "challenger":
                continue
            if set(order) != set(row["orders"]["challenger"]):
                differences[arm] += 1
            action = max(order, key=outcomes.__getitem__)
            value = -len(order) * PRICE
            if outcomes[action] > row["baseline"]:
                first = before[action] - before["lru"]
                value += first - PRICE - PRICE / 2
                value += after[action] - after["lru"] if first > 0 else -PRICE / 2
            controls[arm] += value
    # This outer screen compares the exact finite mix, with all CPU prices
    # omitted. It makes no assumption that these are bounds on future jobs.
    cap = screen_reuse(
        scope="cache/screen-v1",
        jobs=HORIZON,
        minimum_net=MARGIN,
        recursive=ReuseBounds(
            source="separate-window-oracle",
            setup_cost=SETUP * PRICE + len(RULES) * REVISION,
            net_per_job=Fraction(oracle, len(panel)) - 2 * PRICE,
        ),
        alternatives={
            arm: ReuseBounds(
                source="exact-panel-" + arm, setup_cost=0, net_per_job=total / len(panel)
            )
            for arm, total in controls.items()
        },
    )
    strongest = max(controls, key=controls.__getitem__)
    heads = [k for k, count in best.items() if count >= 4]
    # Differences with any three-probe control are automatic. Require real
    # diversity relative to the best *two*-probe control as well.
    pair = max(
        (arm for arm in DIRECT if arm not in {"leader", "neighbors3"}), key=controls.__getitem__
    )
    return {
        "best_with_margin": dict(best),
        "strongest": strongest,
        "best_pair": pair,
        "pair_disagreements": dict(differences),
        "ceiling": cap.evidence_root,
        "oracle_mean": str(Fraction(oracle, len(panel))),
        "direct_net": {k: str(v / len(panel)) for k, v in controls.items()},
        "upper_per_job": {k: str(v) for k, v in cap.upper_per_job.items()},
        "eligible": len(heads) >= 2 and differences[pair] >= 10 and not cap.ruled_out,
    }


def source():
    insist(not preflight().ruled_out, "arithmetic preflight stopped the design")
    rows = {}
    for i in range(SCREEN):
        stream = f"screen/{i}"
        history, observations = training(stream)
        orders = {arm: fixed(observations, stream, arm == "cover") for arm in ("pair", "cover")}
        meta = revision(stream, history)
        sample = []
        for job in range(SCREEN_JOBS):
            label = f"{stream}/sample/{job}"
            row, _ = table(label)
            row["orders"] = {
                arm: proposals(arm, history, row["features"], orders, meta)
                for arm in (*DIRECT, "challenger")
            }
            row["service"] = [
                {p: hits(p, trace(label, part)) for p in ("lru", *MENU)} for part in (1, 2)
            ]
            sample.append(row)
        rows[stream] = dict(history=history, meta=meta, sample=sample)
    return {"streams": rows, "result": estimate(rows)}


def save(path, payload):
    with path.open("xb") as handle:
        handle.write(gzip.compress(json.dumps(payload, separators=(",", ":")).encode(), mtime=0))


def read(path, expected):
    encoded = path.read_bytes()
    insist(hashlib.sha256(encoded).hexdigest() == expected, "unregistered receipt")
    return json.loads(gzip.decompress(encoded))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    target = parser.parse_args().file
    insist(not target.exists(), "use a fresh path")
    start = now()
    data = source()
    data["clocks_ns"] = duration(start)
    save(target, data)
    print(json.dumps(data["result"], indent=2))
