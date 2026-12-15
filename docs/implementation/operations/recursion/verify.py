"""Check the retained panel and paired conclusions using only Python's standard library.

Reconstruct the workload, count misses with a different implementation, refit
the proposal rules, and integrate the Student density independently. Adaptive
orders are inputs here. Use replay.py to check their native ask/tell behavior.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import random
from collections import Counter, OrderedDict, defaultdict
from fractions import Fraction
from functools import lru_cache
from itertools import product
from pathlib import Path
from statistics import fmean, stdev

ROOT = Path(__file__).resolve().parent
PINS = {
    "protocol.md": "28f7c5341451cc17e37923526f829d9ff5e1de4e8a18a186759e6f2b273f1e65",
    "cache_screen.py": "38f2d2b4f29a2c9f59e5696baf7eae70fcf8fa676247269580aef0599f8a6795",
    "cache_collect.py": "e3a8eaa38bfdb2cb6cd2b1d6f524a2a669c38ce0b826db5cccc3e5e60fb78727",
    "cache_report.py": "fb94214ad1c85caadb5b4f99e68bf6ad81161ebbb56c97448909adf78412643f",
    "screen.json.gz": "eb133478df88c6cabd0ad7c7379463f8f6f5fe61b16520bd1d2351efb12d8be7",
    "setup.jsonl.gz": "f7313eb2338314cecd2061f470a5e439b254f71aa2400da301efb24176cbf97d",
    "terminal.jsonl.gz": "4b233e24866377bd0938116ffc740eaa5a1d033cab236eeccfd86f7b6a0bf532",
    "report.json": "e7ce71184011e24cb338385a2c963f6234666a2c13fba785bc1341bc6e37cfe3",
}
POLICIES = ("fifo", "mru", "lfu", "seen2", "seen3", "clock", "bottom", "alternate")
RULES = list(product((slice(8), slice(4), slice(4, 8)), (1, 3, 6), (False, True)))
CHEAP = ("expert", "leader", "pair", "cover", "nearest", "neighbors", "neighbors3")
ARMS = ("original", "reinvest", *CHEAP, "challenger")
REGIMES = ("ordinary", "shifted")
CHECKS = Counter()


def need(condition, what):
    if not condition:
        raise ValueError(what)


def key(label):
    return int(hashlib.sha256(("cache/v1/" + label).encode()).hexdigest()[:16], 16)


def requests(label, block=0, shifted=False):
    params = random.Random(key(label + ("/shift" if shifted else "/stable")))
    kind, size, hot, mixture = [
        params.randrange(lo, hi + 1) for lo, hi in ((0, 4), (13, 34), (3, 11), (4, 9))
    ]
    rng = random.Random(key(f"{label}/window/{block}"))
    offset = rng.randrange(size)
    result = []
    for i in range(192):
        cyc = (offset + i) % size
        if kind == 4:
            item = rng.randrange(hot) if (i // size) % 2 else cyc
        else:
            selected = rng.randrange(10) < mixture
            if kind == 0:
                item = cyc if selected else rng.randrange(size)
            elif kind == 1:
                item = rng.randrange(hot) if selected else size + i
            elif kind == 2:
                item = size * (i // 48) + rng.randrange(hot if selected else size)
            else:
                item = rng.randrange(hot) if selected else cyc
        result.append(item)
    return tuple(result)


def profile(items):
    indices = defaultdict(list)
    for n, x in enumerate(items):
        indices[x].append(n)
    counts = sorted(map(len, indices.values()), reverse=True)
    histogram = [0] * 4
    for places in indices.values():
        for n in range(1, len(places)):
            distance = places[n] - places[n - 1]
            histogram[
                next(i for i, threshold in enumerate((4, 12, 24, 192)) if distance <= threshold)
            ] += 1
    return [len(counts), counts.count(1), sum(counts[:3]), sum(counts[:12]), *histogram]


@lru_cache(maxsize=64)
def score(method, items):
    slots = OrderedDict()
    frequency = Counter()
    correct = 0
    for i, item in enumerate(items, 1):
        frequency[item] += 1
        if item in slots:
            correct += 1
            if method == "clock":
                slots[item] = True
            elif method != "fifo":
                slots.move_to_end(item)
            continue
        if method.startswith("seen") and frequency[item] < int(method[-1]):
            continue
        if method == "alternate" and (i - correct) % 2 == 0:
            continue
        if len(slots) == 12:
            if method == "lfu":
                del slots[min(slots, key=frequency.get)]
            elif method == "clock":
                while True:
                    old, marked = slots.popitem(last=False)
                    if not marked:
                        break
                    slots[old] = False
            else:
                slots.popitem(last=method == "mru")
        slots[item] = True
        if method == "bottom":
            slots.move_to_end(item, last=False)
    return correct


def rank(rows, how_many, greedy):
    gains = {
        p: [max(0, dict(row["trials"])[p] - row["baseline"]) for row in rows] for p in POLICIES
    }
    chosen = []
    for _ in range(how_many):
        name = max(gains, key=lambda k: sum(gains[k]))
        chosen.append(name)
        benefit = gains.pop(name)
        if greedy:
            gains = {
                p: [max(0, a - b) for a, b in zip(values, benefit, strict=True)]
                for p, values in gains.items()
            }
    return chosen


def nearby(rows, info, rule, n=2):
    region, k, greedy = rule
    distances = [
        sum(abs(a - b) for a, b in zip(r["features"][region], info[region], strict=True))
        for r in rows
    ]
    neighbors = [rows[i] for i in sorted(range(len(rows)), key=distances.__getitem__)[:k]]
    return rank(neighbors, n, greedy)


def order(arm, rows, info, selected):
    if arm == "challenger":
        return nearby(rows, info, RULES[selected])
    if arm in {"leader", "pair", "cover"}:
        return rank(rows, 1 if arm == "leader" else 2, arm == "cover")
    if arm == "expert":
        return ["mru", "lfu"]
    if arm == "nearest":
        return nearby(rows, info, RULES[0])
    return nearby(rows, info, RULES[3], 3 if arm == "neighbors3" else 2)


def table(row, label):
    inputs = requests(label)
    need(row["label"] == label and profile(inputs) == row["features"], "wrong context")
    need(
        score("lru", inputs) == row["baseline"]
        and [[m, score(m, inputs)] for m in POLICIES] == row["trials"],
        "wrong full search",
    )
    CHECKS["tables"] += 1


def refit(group, label):
    rows = group["history"]
    need(len(rows) == 12, "incomplete learning history")
    for i, row in enumerate(rows):
        table(row, f"{label}/history/{i}")
    totals = []
    for rule in RULES:
        gain = 0
        for i, row in enumerate(rows):
            choices = nearby(rows[:i] + rows[i + 1 :], row["features"], rule)
            gain += max(0, *(dict(row["trials"])[item] - row["baseline"] for item in choices))
        totals.append(gain)
    selected = totals.index(max(totals))
    need(group["meta"] == dict(scores=totals, rule=selected), "wrong revision")
    CHECKS["revisions"] += len(RULES)
    return selected


def screen():
    data = json.loads(gzip.decompress((ROOT / "screen.json.gz").read_bytes()))
    totals = Counter()
    differences = Counter()
    leaders = Counter()
    hindsight = 0
    for i in range(4):
        label = f"screen/{i}"
        group = data["streams"][label]
        selected = refit(group, label)
        rows = group["sample"]
        need(len(rows) == 24, "screen roster")
        for j, row in enumerate(rows):
            job = f"{label}/sample/{j}"
            table(row, job)
            choices = {
                k: order(k, group["history"], row["features"], selected)
                for k in (*CHEAP, "challenger")
            }
            need(row["orders"] == choices, "screen order")
            first, second = row["service"]
            for n, scores in enumerate((first, second), 1):
                window = requests(job, n)
                need(scores == {p: score(p, window) for p in ("lru", *POLICIES)}, "screen serving")
                hindsight += max(scores.values()) - scores["lru"]
            ordered = sorted(first, key=first.get, reverse=True)
            if ordered[0] != "lru" and first[ordered[0]] - first[ordered[1]] >= 3:
                leaders[ordered[0]] += 1
            for k in CHEAP:
                differences[k] += set(choices[k]) != set(choices["challenger"])
                totals[k] -= 2 * len(choices[k])
                trials = dict(row["trials"])
                winner = max(choices[k], key=trials.get)
                if trials[winner] > row["baseline"]:
                    gross = first[winner] - first["lru"]
                    totals[k] += 16 * gross - 3
                    totals[k] += 16 * (second[winner] - second["lru"]) if gross > 0 else -1
    result = data["result"]
    need(leaders == Counter(result["best_with_margin"]), "winner counts")
    need(differences == Counter(result["pair_disagreements"]), "changed pair counts")
    best = max(totals, key=totals.get)
    pair = max((k for k in CHEAP if k not in {"leader", "neighbors3"}), key=totals.get)
    need((best, pair) == (result["strongest"], result["best_pair"]), "best control")
    cap = Fraction(hindsight, 96) - Fraction(1, 4) - Fraction(21018, 168000)
    need(str(Fraction(hindsight, 96)) == result["oracle_mean"], "wrong oracle")
    for name in (*CHEAP, "unchanged"):
        direct = Fraction(totals[name], 96 * 16)
        need(str(cap - direct) == result["upper_per_job"][name], "wrong ceiling")
        if name != "unchanged":
            need(str(direct) == result["direct_net"][name], "wrong direct cost")
    need(
        sum(count >= 4 for count in leaders.values()) >= 2
        and differences[pair] >= 10
        and cap - max(0, Fraction(totals[best], 1536)) > Fraction(1, 4)
        and result["eligible"],
        "trial should have stopped",
    )


def paired(job, label, history, selected, arms):
    window = requests(label)
    info = profile(window)
    base = score("lru", window)
    need(label == job["label"] and job["baseline"] == base, "tuning data")
    expected = sorted(arms, key=lambda a: key("order/" + label + "/" + a))
    need(list(job["arms"]) == expected, "arm order")
    gain = {}
    for name, arm in job["arms"].items():
        names = [k for k, _ in arm["trials"]]
        if name not in ("original", "reinvest"):
            need(names == order(name, history, info, selected), "wrong proposals")
        else:
            need(
                len(set(names)) == len(names) == 2 + int(name == "reinvest"),
                "invalid adaptive count",
            )
        expected = [[k, score(k, window)] for k in names]
        need(arm["trials"] == expected, "invalid measurement")
        winner, value = max(expected, key=lambda item: item[1])
        need(arm["action"] == (winner if value > base else "lru"), "wrong decision")
        gain[name] = max(0, value - base)
        CHECKS["probes"] += len(names)
    return gain


def accept(group, label):
    k = refit(group, label)
    results = {}
    for stage in ("qualification", "confirmation"):
        panel = group["panels"][stage]
        need(len(panel) == 6, "short panel")
        results[stage] = 0
        for i, task in enumerate(panel):
            gains = paired(
                task, f"{label}/{stage}/{i}", group["history"], k, ("original", "challenger")
            )
            results[stage] += gains["challenger"] - gains["original"]
    need(
        group["advantages"] == results and group["accepted"] is (min(results.values()) > 0),
        "invalid gate",
    )
    need(
        group["orders"] == {a: order(a, group["history"], None, k) for a in ("pair", "cover")},
        "incorrect memory",
    )
    return k


def outcomes(job):
    for regime in REGIMES:
        windows = [requests(job["label"], p, regime == "shifted") for p in (1, 2)]
        ref = [score("lru", w) for w in windows]
        need(ref == job["reference"][regime], "wrong reference")
        for arm in job["arms"].values():
            obs = arm[regime]
            name = arm["action"]
            served = []
            rollback = False
            if name != "lru":
                served.append(score(name, windows[0]))
                rollback = served[0] <= ref[0]
                if not rollback:
                    served.append(score(name, windows[1]))
            need(rollback is obs["rollback"] and served == obs["observed"], "wrong monitoring")
            CHECKS["service_windows"] += len(served)


def bill(group, jobs, regime, name, arm):
    recursive = name == "recursive"
    fitting = "pair" if name == "leader" else name
    clocks = [group["clocks_ns"].get(fitting, [0, 0])]
    # Exact rates in units of 1/16 of a hit. Add the 18 cached proposals separately.
    units = 336 if recursive else 0
    gain = changed = restored = 0
    for task in jobs:
        row = task["arms"][arm]
        service = row[regime]
        clocks.extend([row["clocks_ns"], service["clocks_ns"]])
        units += 2 * len(row["trials"])
        if row["action"] != "lru":
            changed += 1
            restored += int(service["rollback"])
            units += 3 + int(service["rollback"])
            count = len(service["observed"])
            gain += sum(service["observed"]) - sum(task["reference"][regime][:count])
    need(
        all(len(pair) == 2 and all(type(n) is int and n >= 0 for n in pair) for pair in clocks),
        "invalid clocks",
    )
    money = 62500000 * units + 18000000 * recursive
    nets = (
        gain * 10**9 - money - 8 * sum(c for c, _ in clocks),
        gain * 10**9 - 3 * money - 24 * sum(map(max, clocks)),
    )
    return (*nets, gain, changed, restored)


def quantile():
    """Numerically integrate a Student density with 23 degrees of freedom."""
    coefficient = math.gamma(12) / math.gamma(11.5) / math.sqrt(23 * math.pi)
    low, high = 0.0, 10.0
    for _ in range(48):
        mid = (low + high) / 2
        h = mid / 4096
        integral = (
            coefficient
            * h
            / 3
            * sum(
                (1 if i in (0, 4096) else 4 if i % 2 else 2) * (1 + (i * h) ** 2 / 23) ** -12
                for i in range(4097)
            )
        )
        if integral > 0.5 - 0.05 / 160:
            high = mid
        else:
            low = mid
    return high


def check_effects(rows, view, regime, group_bills, q):
    report = rows["results"][view][regime]
    failed = []
    for name, invoices in group_bills.items():
        accepted = [
            invoice for i, invoice in enumerate(invoices) if f"trial/{i}" in rows["accepted"]
        ]
        for label, selected in (("arms", invoices), ("among_adopters", accepted)):
            observed = report[label][name]
            if not selected:
                need(observed is None, "undefined subset")
                continue
            for n, field in enumerate(("net", "stress", "gross", "switches", "restorations")):
                total = sum(entry[n] for entry in selected)
                if n < 3:
                    total /= len(selected) * 168 * (10**9 if n != 2 else 1)
                need(math.isclose(observed[field], total, abs_tol=1e-9), "wrong level")
    for name in (*ARMS[:-1], "unchanged"):
        target = group_bills["recursive"]
        control = group_bills.get(name, [(0, 0)] * 24)
        reason = None
        for i, scenario in enumerate(("nominal", "stress")):
            values = [
                (left[i] - right[i]) / 168e9 for left, right in zip(target, control, strict=True)
            ]
            observed = report["contrasts"][name][scenario]
            mean = fmean(values)
            radius = q * stdev(values) / math.sqrt(24)
            for metric, expected in (
                ("mean", mean),
                ("lower", mean - radius),
                ("upper", mean + radius),
                ("wins", sum(v > 0 for v in values)),
                ("ties", values.count(0)),
                ("losses", sum(v < 0 for v in values)),
                ("n", 24),
            ):
                need(abs(observed[metric] - expected) < 1e-8, "incorrect adjusted estimate")
            if reason is None and mean - radius <= 0.25:
                reason = ("cost-risk/" if i else "insufficient-net-gain/") + name
            CHECKS["intervals"] += 1
        if reason:
            failed.append(reason)
    need(failed == report["reasons"], "decision mismatch")


def raw(role, previous):
    with gzip.open(ROOT / f"{role}.jsonl.gz", "rt", encoding="utf-8") as archive:
        header, *entries, timing = [json.loads(line) for line in archive]
    need(header == dict(schema="cache/v1", role=role, source=PINS[previous]), "source changed")
    return entries, timing["total_ns"]


def diagnostics(groups, jobs):
    """Descriptive checks added after reviewing the registered report."""
    print("Historical leaders", dict(Counter(group["orders"]["pair"][0] for group in groups)))
    upper = max(
        (168 / 8 + 18 / 1000 + 8 * group["clocks_ns"]["recursive"][0] / 1e9) / 168
        for group in groups
    )
    print("Largest additional direct charge if paying for all setup", upper)
    for method in ("recursive", "leader"):
        contributions = Counter()
        for i, task in enumerate(jobs):
            arm = method
            if method == "recursive":
                arm = "challenger" if groups[i // 168]["accepted"] else "original"
            scores = task["arms"][arm]["shifted"]["observed"]
            for n, measured in enumerate(scores):
                delta = measured - task["reference"]["shifted"][n]
                contributions[f"window_{n + 1}"] += delta
                if not n:
                    contributions["first_losses"] += int(delta < 0)
                    contributions["first_ties"] += int(delta == 0)
        print("Shifted", method, dict(contributions))


def verify():
    CHECKS.clear()
    for path, pin in PINS.items():
        need(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == pin, f"changed file {path}")
    screen()
    groups, first = raw("setup", "screen.json.gz")
    jobs, second = raw("terminal", "setup.jsonl.gz")
    report = json.loads((ROOT / "report.json").read_text())
    need((report["setup_ns"], report["terminal_ns"]) == (first, second), "wrong times")
    need(len(groups) == 24 and len(jobs) == 4032, "incorrect roster")
    need([s["stream"] for s in groups if s["accepted"]] == report["accepted"], "wrong adopters")
    totals = defaultdict(lambda: defaultdict(list))
    differences = defaultdict(lambda: defaultdict(Counter))
    for i, group in enumerate(groups):
        stream = f"trial/{i}"
        need(stream == group["stream"], "wrong stream")
        k = accept(group, stream)
        block = jobs[i * 168 : (i + 1) * 168]
        for j, row in enumerate(block):
            paired(row, f"{stream}/job/{j}", group["history"], k, ARMS)
            outcomes(row)
        for view in ("gated", "ungated"):
            chosen = "challenger" if view == "ungated" or group["accepted"] else "original"
            for name in ARMS[:-1]:
                d = differences[view][name]
                for job in block:
                    x, y = job["arms"][chosen], job["arms"][name]
                    d["actions"] += x["action"] != y["action"]
                    d["probe_sets"] += dict(x["trials"]).keys() != dict(y["trials"]).keys()
            for regime in REGIMES:
                all_bills = totals[view, regime]
                for name in ("recursive", *ARMS[:-1]):
                    arm = chosen if name == "recursive" else name
                    all_bills[name].append(bill(group, block, regime, name, arm))
    need(differences == report["disagreements"], "incorrect disagreement counts")
    q = quantile()
    for (view, regime), amounts in totals.items():
        check_effects(report, view, regime, amounts, q)
    print(dict(CHECKS))
    diagnostics(groups, jobs)


if __name__ == "__main__":
    verify()
