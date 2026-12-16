"""Replay the estimates and measure the generated lookup trials with the standard library."""

from __future__ import annotations

import json
import random
import runpy
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

C = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("catalog.py"))))
# Hand-derived expected differences against ascending order, in head and tail batches.
SAVINGS = {"stop": (0, 0), "own": (-12, 76), "buy": (-96, 96), "pair": (-32, 96)}
SHIFT = {"sample": (5, 1, 2), "test": (4, 4, 0), "lab": (6, 1, 1)}


def verify(row, t):
    """Recover the reader's estimates by exact arithmetic, including tie rules."""
    sponsor = t.sponsor_gain - 2 > 1
    worker = t.price - t.labor > 1 and bool(t.family % 13)
    assert row["sponsor"] is sponsor and row["worker"] is worker
    charges = t.charges(sponsor)
    auth = t.authority(worker)

    def value(action, head, tail):
        a, b = SAVINGS[action]
        return head * a + tail * b - (head + tail) * charges[action][0]

    predictions = {a: Fraction(value(a, 8 - t.tail, t.tail), 8) for a in C.ACTIONS}
    computed = {}
    for name, (correct, wrong, missing) in C.MODEL.items():
        cash, wait = charges[name]
        feasible = ["stop", *(a for a in C.ACTIONS if auth[a] and charges[a][0] + cash <= t.cash)]
        expected = 0
        rule = {}
        for reply, h, k in (
            ("head", correct, wrong),
            ("tail", wrong, correct),
            ("none", missing, missing),
        ):
            if h + k == 0:
                continue
            options = {a: value(a, h * (8 - t.tail), k * t.tail) for a in feasible}
            best = max(options.values())
            rule[reply] = "stop" if best == 0 else min(a for a in feasible if options[a] == best)
            expected += best
        computed[name] = rule
        predictions[name] = Fraction(expected, 64) - cash - t.rate * wait
    assert computed == row["rules"] and predictions == row["estimates"]
    ranked = sorted(
        a for a, v in predictions.items() if v > 0 and auth[a] and charges[a][0] <= t.cash
    )
    ranked.sort(key=lambda a: (-predictions[a], *charges[a], a != "own"))
    assert row["rank"] == [*ranked, "stop"]
    assert row["choice"] == row["rank"][0]
    return charges, auth


def draw(*fields):
    # Separate deterministic pseudo-random streams for each draw.
    return sha256(json.dumps(["lookup-v1", *fields]).encode()).digest()[0]


def measure(action, keys):
    """Count actual comparisons and check the item returned for every query."""
    comparisons = 0
    for key in keys:
        for candidate in C.ORDERS[action]:
            comparisons += 1
            if candidate == key:
                break
        else:
            raise AssertionError("lost an item")
    return comparisons


def experiment(row, t, charges, auth, window, repeat):
    prefix = (t.family, window, repeat)
    tail = t.tail if window == "first" else 8 - t.tail
    state = int(draw(*prefix, "traffic") % 8 < tail)
    readings = {}
    for name, (right, wrong, _) in (C.MODEL if window == "first" else SHIFT).items():
        value = draw(*prefix, name) % 8
        answers = ("head", "tail")
        readings[name] = (
            answers[state]
            if value < right
            else answers[1 - state]
            if value < right + wrong
            else "none"
        )
    # Missing traffic never enters the scorer. Settlement and response logs remain.
    keys = None
    if t.family % 29:
        keys = [12 * state + draw(*prefix, "key", i) % 4 for i in range(8)]
    choices = {a: a if a in row["rank"] else "stop" for a in ("stop", *C.ACTIONS, *C.REPORTS)}
    choices["direct"] = next(a for a in row["rank"] if a not in C.REPORTS)
    choices["adaptive"] = row["choice"]
    results = {}
    for policy, method in choices.items():
        check = method in C.REPORTS
        report = readings[method] if check else None
        action = row["rules"][method][report] if check else method
        assert auth.get(action, action == "stop") and auth.get(method, method == "stop")
        cash = charges[method][0] + (charges[action][0] if check else 0)
        assert cash <= t.cash
        delay = charges[method][1] * t.rate
        expense = cash + delay
        subsidy = 2 if method == "lab" and row["sponsor"] else 0
        received = t.price if method == "lab" else 0
        if method == "lab":
            assert charges[method][0] + subsidy == received
        net = None if keys is None else measure("stop", keys) - measure(action, keys) - expense
        results[policy] = dict(
            method=method,
            action=action,
            answer=report,
            cash=cash,
            delay=delay,
            cost=expense,
            forecast=row["estimates"].get(method, 0),
            net=net,
            funded=subsidy,
            received=received,
            labor=t.labor if method == "lab" else 0,
        )
    return results


def describe(values):
    known = [v for v in values if v["net"] is not None]
    errors = [v["net"] - v["forecast"] for v in known]
    return dict(
        methods=dict(Counter(v["method"] for v in values)),
        outcomes=len(known),
        unavailable=len(values) - len(known),
        net=sum(v["net"] for v in known),
        losses=sum(v["net"] < 0 for v in known),
        severe=sum(v["net"] < -25 for v in known),
        failed=sum(v["answer"] == "none" for v in values),
        mean_error=sum(errors) / len(errors),
        mean_absolute_error=sum(map(abs, errors)) / len(errors),
        spending={
            k: sum(v[k] for v in values) for k in ("cash", "delay", "funded", "received", "labor")
        },
        unobserved_cost=sum(v["cost"] for v in values if v["net"] is None),
    )


def differences(pairs):
    # Pair on the very same traffic even for the unknown cases. Bound only
    # their unobserved change in comparisons. Charges are already known.
    grouped = defaultdict(list)
    low = high = 0
    for family, left, right in pairs:
        if left["net"] is None:
            delta = right["cost"] - left["cost"]
            swings = [
                8 * (C.ORDERS[right["action"]].index(k) - C.ORDERS[left["action"]].index(k))
                for k in (0, 1, 2, 3, 12, 13, 14, 15)
            ]
            low += delta + min(swings)
            high += delta + max(swings)
        else:
            grouped[family].append(left["net"] - right["net"])
    totals = [sum(d) for d in grouped.values()]
    assert all(len(d) == 2 for d in grouped.values())
    seed = random.Random(1847)
    count = len(totals) * 2
    draws = sorted(sum(seed.choices(totals, k=len(totals))) / count for _ in range(2000))
    gain = sum(totals)
    return dict(
        mean=gain / count,
        paired_range=[draws[49], draws[1949]],
        missing_range=[(gain + low) / len(pairs), (gain + high) / len(pairs)],
        wins=sum(x > 0 for group in grouped.values() for x in group),
        losses=sum(x < 0 for group in grouped.values() for x in group),
    )


def analyze(rows):
    assert __debug__
    assert [r["family"] for r in rows] == list(range(C.FAMILIES))
    checks = [verify(row, C.Terms(row["family"])) for row in rows]
    windows = {}
    for period in ("first", "shift"):
        trials = [
            (f, experiment(row, C.Terms(f), *checks[f], period, repeat))
            for f, row in enumerate(rows)
            for repeat in range(2)
        ]
        arms = {arm: describe([results[arm] for _, results in trials]) for arm in C.ARMS}
        relative = {
            arm: differences([(f, x["adaptive"], x[arm]) for f, x in trials])
            for arm in C.ARMS
            if arm != "adaptive"
        }
        leader = max(relative, key=lambda arm: arms[arm]["net"])
        passes = arms["adaptive"]["severe"] <= arms["direct"]["severe"] and all(
            x["paired_range"][0] > 0 and x["missing_range"][0] > 0 for x in relative.values()
        )
        windows[period] = dict(
            arms=arms, adaptive_minus=relative, best_control=leader, passes=passes
        )
    return dict(
        schema="librsi.measurement-study/v1",
        basis="generated",
        deployed=False,
        field_effect="unmeasured",
        willing={k: sum(r[k] for r in rows) for k in ("worker", "sponsor")},
        windows=windows,
        passed=all(window["passes"] for window in windows.values()),
    )


if __name__ == "__main__":
    print(json.dumps(analyze(json.loads(Path(sys.argv[1]).read_bytes())), sort_keys=True, indent=2))
