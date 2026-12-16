"""Reconstruct each choice, cost and contrast with the standard library alone."""

from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import runpy
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = runpy.run_path(str(HERE / "workload.py"))
D = DATA["DESIGN"]
K = D["results"]
N = D["families"]
PRIMARY = D["primary_price"]
NEW = D["challenger"]
SIMPLE = [r for r in D["rules"] if r != NEW]


def ratio(n, d):
    return round(n / d, 6) if d else None


def features(card):
    return dict(
        topic="same" if card["topic"] == "lookup" else "other",
        intent=card["role"],
        coverage=("absent", "partial", "complete")[len(card["features"])],
    )


def rule_for(record):
    training = list(DATA["development"]())
    rows = [(features(c), y) for _, c, _, y in training if y is not None]
    assert record["unknown"] == len(training) - len(rows)
    assert record["shown"] == sum(shown for _, _, shown, _ in training)
    rules = record["rule"]
    assert len(rules) <= 1 and record["default"] in ("alert", "defer")
    if rules:
        test = rules[0]
        assert test["op"] == "eq" and test["route"] in ("alert", "defer")
        assert test["feature"] in rows[0][0]
        n = sum(x[test["feature"]] == test["value"] for x, _ in rows)
        assert min(n, len(rows) - n) >= D["min_support"]

    def proposed(x):
        if rules and x[rules[0]["feature"]] == rules[0]["value"]:
            return rules[0]["route"] == "alert"
        return record["default"] == "alert"

    def worth(y):
        return D["value"] * y - PRIMARY

    # Exhaust all one-feature yes/no questions independently of the fitter.
    high = max(0, sum(worth(y) for _, y in rows))
    for key in rows[0][0]:
        for value in {x[key] for x, _ in rows}:
            groups = [
                [worth(y) for x, y in rows if (x[key] == value) == flag] for flag in (True, False)
            ]
            if min(map(len, groups)) >= D["min_support"]:
                high = max(high, sum(max(0, sum(g)) for g in groups))
    assert sum(worth(y) for x, y in rows if proposed(x)) == high
    known = [x for x, _ in rows]
    return lambda c: proposed(features(c)) if features(c) in known else None


def check(row, cards, rule):
    ids = list(range(len(cards)))
    assert len(ids) == D["read_limit"] == D["screen_limit"]
    assert set(row["alerts"]) == set(D["rules"])
    expected = [
        ("unresolved" if c["capacity"] is None else "clear" if c["capacity"] >= 12 else "violated")
        for c in cards
    ]
    assert expected == row["conditions"]
    count = [len(c["features"]) for c in cards]
    words = [len(set(c["words"].split()) & set(DATA["QUERY"])) for c in cards]
    by_count = sorted((i for i in ids if count[i]), key=lambda i: -count[i])
    together = sorted(by_count, key=lambda i: cards[i]["together"] is None)
    want = dict(
        silence=[],
        chronological=ids,
        topic=[i for i in ids if cards[i]["topic"] == "lookup"],
        lexical=sorted((i for i in ids if words[i]), key=lambda i: -words[i]),
        structure=by_count,
        bundle=together,
        screen=[i for i in by_count if expected[i] == "clear"],
        learned=[i for i in ids if rule(cards[i]) is True],
    )
    assert row["abstained"] == [i for i in ids if rule(cards[i]) is None]
    assert all(row["alerts"][arm] == values[:K] for arm, values in want.items())


def utility(picks, truth, pair, arm, price):
    credit = sum(truth[i] for i in picks if i not in pair or pair.issubset(picks))
    expense = D["per_scan"] * (arm != "silence") + len(picks) * price
    if arm == "screen":
        expense += D["per_screen"] * len(truth)
    return D["value"] * credit - expense


def partial(labels):
    unknown = [j for j, y in enumerate(labels) if not y["audited"]]
    for flags in itertools.product((False, True), repeat=len(unknown)):
        masked = [r["wanted"] if r["audited"] else None for r in labels]
        for j, value in zip(unknown, flags, strict=True):
            masked[j] = value
        yield masked


def summarize(rows, arm, setup):
    counts = Counter()
    misses = Counter()
    totals = Counter({price: -setup for price in D["prices"]})
    for row, tail, labels, pair in rows:
        alerts = set(row["alerts"][arm])
        actual = [y["wanted"] for y in labels]
        for price in D["prices"]:
            totals[price] += utility(alerts, actual, pair, arm, price)
        counts["alerts"] += len(alerts)
        counts["quiet"] += not alerts
        counts["no_match"] += not any(actual)
        counts["false_alarm"] += not any(actual) and bool(alerts)
        counts["pair"] += pair.issubset(alerts) and all(actual[i] for i in pair)
        for i, lab in enumerate(labels):
            wanted = lab["wanted"]
            hit = i in alerts
            counts["hits"] += hit and wanted
            counts["useful"] += wanted
            counts["protected"] += tail and wanted
            counts["retained"] += tail and wanted and hit
            if wanted and not hit:
                misses[lab["kind"]] += 1
            if lab["audited"]:
                counts["known"] += wanted
                counts["confirmed"] += wanted and hit
            else:
                counts["shown_missing" if hit else "unshown_missing"] += 1
    hit, offers = counts["hits"], counts["alerts"]
    h, t, u, v = (counts[k] for k in ("confirmed", "known", "shown_missing", "unshown_missing"))
    return dict(
        alerts=offers,
        useful_alerts=hit,
        unwanted=offers - hit,
        missed=dict(sorted(misses.items())),
        batches_without_alert=counts["quiet"],
        no_match_alerts=counts["false_alarm"],
        both_delivered=counts["pair"],
        precision=ratio(hit, offers),
        recall=ratio(hit, counts["useful"]),
        slot_yield=ratio(hit, K * N),
        protected_recall=ratio(counts["retained"], counts["protected"]),
        partial_precision=[ratio(h, offers), ratio(h + u, offers)],
        partial_recall=[ratio(h, t + v), ratio(h + u, t + u)],
        setup_ticks=setup,
        cost_ticks=setup
        + offers * PRIMARY
        + N
        * (
            D["per_scan"] * (arm != "silence")
            + D["per_screen"] * D["read_limit"] * (arm == "screen")
        ),
        net_ticks={str(price): totals[price] for price in D["prices"]},
    )


def contrast(rows, baseline, setup, draws):
    delta = []
    lo = hi = -setup
    for row, _, labels, pair in rows:

        def difference(truth, row=row, pair=pair):
            return utility(row["alerts"][NEW], truth, pair, NEW, PRIMARY) - utility(
                row["alerts"][baseline], truth, pair, baseline, PRIMARY
            )

        delta.append(difference([r["wanted"] for r in labels]))
        feasible = [difference(truth) for truth in partial(labels)]
        lo += min(feasible)
        hi += max(feasible)
    sampled = sorted(sum(delta[j] for j in sample) - setup for sample in draws)
    rank = math.ceil(len(draws) * D["one_sided_percent"] / 100) - 1
    return dict(difference=sum(delta) - setup, lower=sampled[rank], partial=[lo, hi])


def analyze(doc):
    assert __debug__ and doc["schema"] == D["schema"] and doc["design"] == DATA["pin"](D)
    assert list(doc["panels"]) == D["windows"]
    rule = rule_for(doc)
    seen = set()
    publishers = set()
    for family, card, _, _ in DATA["development"]():
        seen.add(family)
        publishers.add(card["issuer"])
    assert len(seen) == len(publishers) == D["development"]
    setup = (len(seen) - doc["unknown"]) * D["reviewed_label"] + D["fit"]
    report = dict(
        schema=D["schema"],
        choices=DATA["pin"](doc),
        policy=doc["policy"],
        rule=doc["rule"],
        default=doc["default"],
        development=dict(
            seen=doc["shown"], missed=len(seen) - doc["shown"], unreviewed=doc["unknown"]
        ),
        windows={},
    )
    passes = []
    for window, batches in doc["panels"].items():
        assert len(batches) == N
        rows = []
        population = Counter()
        for source, row in zip(DATA["panel"](window), batches, strict=True):
            family, tail, cards, labels = source
            assert row["family"] == family and family not in seen
            seen.add(family)
            for card in cards:
                assert card["issuer"] not in publishers
                publishers.add(card["issuer"])
            check(row, cards, rule)
            pair = {j for j, y in enumerate(labels) if y["kind"] in ("left", "right")}
            assert len(pair) == 2
            rows.append((row, tail, labels, pair))
            population["batches"] += 1
            population["tail"] += tail
            population["no_match"] += not any(r["wanted"] for r in labels)
            population["input_bytes"] += len(
                json.dumps(cards, sort_keys=True, separators=(",", ":")).encode()
            )
            population["abstained_leads"] += len(row["abstained"])
            for lab, state in zip(labels, row["conditions"], strict=True):
                population["items"] += 1
                population["useful"] += lab["wanted"]
                population["reviewed"] += lab["audited"]
                population["exposed"] += lab["shown"]
                population["missed_by_old_rule"] += not lab["shown"] and lab["wanted"]
                population["unshown_reviewed"] += not lab["shown"] and lab["audited"]
                population["unknown_screen"] += state == "unresolved"
                population["supported"] += state == "clear"
                population["false_support"] += state == "clear" and not lab["compatible"]
        # Eight forced negatives. Other batches can also have no useful
        # records if every candidate fails its synthetic pilot.
        assert population["tail"] == 12
        assert all(not any(x["wanted"] for x in rows[i][2]) for i in range(0, N, 6))
        stats = {arm: summarize(rows, arm, setup if arm == NEW else 0) for arm in D["rules"]}
        champion = max(SIMPLE, key=lambda s: stats[s]["net_ticks"][str(PRIMARY)])
        rng = random.Random(DATA["pin"](D["seed"], window))
        draws = [[int(rng.random() * N) for _ in range(N)] for _ in range(D["paired_resamples"])]
        comparisons = {name: contrast(rows, name, setup, draws) for name in SIMPLE}
        for arm, c in comparisons.items():
            assert (
                c["difference"]
                == stats[NEW]["net_ticks"][str(PRIMARY)] - stats[arm]["net_ticks"][str(PRIMARY)]
            )
        passed = dict(
            utility=all(
                stats[NEW]["net_ticks"][str(price)] > stats[name]["net_ticks"][str(price)]
                for name in SIMPLE
                for price in D["prices"]
            ),
            uncertainty=all(c["lower"] > D["minimum_advantage"] for c in comparisons.values()),
            missing=all(c["partial"][0] > D["minimum_advantage"] for c in comparisons.values()),
            protected=stats[NEW]["protected_recall"] + D["protected_recall_loss"]
            >= stats[champion]["protected_recall"],
            coverage=population["reviewed"] / population["items"] >= D["minimum_review_coverage"],
        )
        passes.append(all(passed.values()))
        report["windows"][window] = dict(
            population=dict(population),
            results=stats,
            best_simple=champion,
            learned_minus=comparisons,
            pass_checks=passed,
        )
    report["decision"] = "another_control" if all(passes) else "retain_simple"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    result = analyze(json.loads(args.trace.read_bytes()))
    if args.compare:
        assert result == json.loads(args.compare.read_bytes())
        print("Verified both windows and the decision.")
    else:
        print(json.dumps(result, indent=2, sort_keys=True))
