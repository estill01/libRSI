"""Offline replay of a development-only lossless encoding study. No packages are imported."""

import gzip
import hashlib
import itertools
import json
import math
from collections import defaultdict
from functools import partial
from pathlib import Path
from statistics import median
from typing import Any, NamedTuple

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent
RECEIPT = "9c6db602cd306a60b599c1e3b55dbbfa85498ed68d7857ee2d846b673e048f85"
PROJECTS = "1894f7181ea1666f06aa9a23875c8f48af4f29b48adde5a8d1cff4db075b3659"
RELEASES = (
    "botocore-1.44.23",
    "coverage-7.18.0",
    "fsspec-2026.9.0",
    "fonttools-4.69.1",
    "hpack-4.2.0",
    "jsonschema-specifications-2025.9.1",
    "narwhals-2.31.0",
    "pygments-2.21.0",
    "regex-2026.12.10",
    "sqlalchemy-2.1.10",
    "tenacity-9.2.1",
    "z3-solver-5.5.0.0",
)
CODECS = ("zstd1", "zstd3", "zstd9", "zstd15", "zlib1", "zlib6", "zlib9", "bz25", "lzma0", "lzma4")
ACTIONS = ("raw", *CODECS)
SETS = [s for n in range(4) for s in itertools.combinations(CODECS, n)]
SCENARIOS = {"primary": (4, 80), "fast": (4, 8), "many": (32, 80)}
ROUNDS = {"nominal": None, "omit0": 0, "omit1": 1, "omit2": 2}


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def receipt() -> Row:
    raw = gzip.decompress((HERE / "observations.json.gz").read_bytes())
    require(digest(raw) == RECEIPT, "Changed receipt")
    return json.loads(raw)


def positive(v: object) -> bool:
    return type(v) is int and v > 0


def validate(doc: Row) -> tuple[dict[str, list[str]], dict[str, int], dict]:
    sources = doc["projects"]
    releases = tuple(f"{s['project']}-{s['version']}" for s in sources)
    require(releases == RELEASES, "Changed project or version")
    require(
        digest(json.dumps(sources, sort_keys=True, separators=(",", ":")).encode()) == PROJECTS,
        "Changed source identity, sample or assembly clock",
    )
    groups = {s["project"]: [b["id"] for b in s["blocks"]] for s in sources}
    blocks = {b["id"]: b for s in sources for b in s["blocks"]}
    require(len(blocks) == len({b["sha256"] for b in blocks.values()}) == 32, "Duplicate block")
    require(
        sum(s["files"] for s in sources) == 3463 and sum(s["length"] for s in sources) == 142932357,
        "Changed assembly",
    )
    require(sum(b["bytes"] for b in blocks.values()) == 2073371, "Changed sample length")
    expected: list[tuple[str, str, int, str]] = []
    for s in sources:
        n = max(1, min(3, s["length"] // 65536))
        require(len(s["blocks"]) == n, "Incomplete sample")
        for i, b in enumerate(s["blocks"]):
            require(
                b["offset"] == (s["length"] - 65536) * i // max(n - 1, 1)
                and b["bytes"] == min(65536, s["length"])
                and b["id"] == f"{s['project']}-{i}",
                "Bad range",
            )
            for rnd in range(3):
                shift = (int(b["sha256"], 16) + rnd * 4) % len(ACTIONS)
                expected.extend(
                    (s["project"], b["id"], rnd, k) for k in ACTIONS[shift:] + ACTIONS[:shift]
                )
    clocks = doc["clocks"]
    require(
        set(clocks) == {"assembly", "measure", "analysis", "no_probe", "ceiling"}, "Missing stage"
    )
    for clock, total in (("cpu", 6197354266), ("wall", 6218593225)):
        require(
            all(positive(v[clock]) for v in clocks.values())
            and sum(v[clock] for v in clocks.values()) == total,
            "Changed stage cost",
        )
        require(
            sum(s[clock] for s in sources) <= clocks["assembly"][clock], "Undercharged assembly"
        )
    observed = doc["trials"]
    require(len(observed) == len(expected) == 1056, "Incomplete trial ledger")
    history = defaultdict(list)
    for row, key in zip(observed, expected, strict=True):
        p, k = row["id"], row["key"]
        require(
            (row["project"], p, row["rnd"], k) == key and type(row["rnd"]) is int,
            "Wrong trial or rotation",
        )
        require(
            len(row["reads"]) == 4
            and all(
                positive(v)
                for v in [row["encode"], row["verify"], row["wall"], row["size"], *row["reads"]]
            ),
            "Invalid trial cost",
        )
        require(
            len(row["sha"]) == 64 and all(c in "0123456789abcdef" for c in row["sha"]), "Bad digest"
        )
        if k == "raw":
            require(
                (row["size"], row["sha"]) == (blocks[p]["bytes"], blocks[p]["sha256"]),
                "Wrong raw identity",
            )
        history[p, k].append(row)
    require(
        all(len({(r["size"], r["sha"]) for r in runs}) == 1 for runs in history.values()),
        "Unstable encoding",
    )
    require(
        sum(r["wall"] for r in observed) <= clocks["measure"]["wall"]
        and sum(r["encode"] + r["verify"] + sum(r["reads"]) for r in observed)
        <= clocks["measure"]["cpu"],
        "Undercharged measurements",
    )
    return groups, {p: b["unique"] for p, b in blocks.items()}, history


class Price(NamedTuple):
    setup: int
    delivery: int
    forecast: int
    size: int
    verify: int


def prices(history: dict, profile: str, omit: int | None = None, reduce=median) -> dict:
    """Half-nanosecond ticks cover every median including omission of one round."""
    copies, rate = SCENARIOS[profile]
    table = {}
    for (p, k), runs in history.items():
        used = [r for r in runs if r["rnd"] != omit]
        encode = int(reduce(2 * r["encode"] for r in used))
        verify = int(reduce(2 * r["verify"] for r in used))
        reads = int(reduce(copies // 2 * sum(r["reads"]) for r in used))
        size = runs[0]["size"]
        link = copies * rate * size * 2
        table[p, k] = Price(
            0 if k == "raw" else encode + verify, link + reads, link + copies * verify, size, verify
        )
    return table


def loss(table: dict, p: str, probes: tuple, oracle: bool = False) -> int:
    menu = [table[p, k] for k in ("raw", *probes)]
    winner = min(menu, key=lambda row: row.delivery if oracle else row.forecast)
    return sum(r.setup for r in menu) + winner.delivery


def lower_bound(low: dict, high: dict, p: str, champion: str, depth: int) -> int:
    """Minimum oracle minus fixed loss. Cancel shared components before taking extrema."""
    base = high[p, champion]
    # Same delivered representation. Both costs for the winner cancel.
    candidates = [sum(sorted(low[p, k].setup for k in CODECS if k != champion)[: depth - 1])]
    for w in ACTIONS:
        if w == champion:
            continue
        # For a raw winner the single-probe oracle can skip probing entirely.
        n = 0 if w == "raw" and depth == 1 else depth - int(w != "raw")
        # If the champion is also probed, its setup cancels the fixed charge.
        extras = sorted(base.setup if k == champion else low[p, k].setup for k in CODECS if k != w)
        best = low[p, w]
        candidates.append(best.setup + best.delivery + sum(extras[:n]) - base.setup - base.delivery)
    return min(candidates)


def adaptive(table: dict, others: list[list[str]], p: str, probes: tuple) -> tuple:
    """A direct rule using only probe size and verification time to find analogues."""

    def distance(u: str) -> float:
        return sum(
            abs(table[p, k].size / table[p, "raw"].size - table[u, k].size / table[u, "raw"].size)
            + 0.1 * abs(math.log(table[p, k].verify / table[u, k].verify))
            for k in probes
        )

    while probes and len(probes) < 3:
        nearby = sorted((min(ps, key=distance) for ps in others), key=distance)[:4]
        options = [probes] + [(*probes, k) for k in CODECS if k not in probes]
        best = min(
            options,
            key=lambda s: math.fsum(loss(table, u, s) / table[u, "raw"].size for u in nearby),
        )
        if best == probes:
            break
        probes = best
    return probes


def controls(record: Row, table: dict, groups: dict, weights: dict) -> tuple[str, dict]:
    costs = {s: {p: loss(table, p, s) for p in weights} for s in SETS}
    score = {s: sum(weights[p] * v for p, v in vs.items()) for s, vs in costs.items()}
    fixed = {k: () if k == "raw" else (k,) for k in ACTIONS}
    champion = min(fixed, key=lambda k: score[fixed[k]])
    ceilings: dict[str, list[tuple[str, ...]]] = {
        "oracle1": SETS[:11],
        "oracle2": [s for s in SETS if len(s) == 2],
        "oracle3": [s for s in SETS if len(s) == 3],
        "oracleZ3": [s for s in SETS if "zstd3" in s],
    }
    names = set(fixed) | set(ceilings) | {"best_one", "best_prefix", "direct_knn"}
    require(
        set(record["losses"]) == set(record["choices"]) == names
        and set(record["planning"]) == set(weights),
        "Missing direct control",
    )
    require(
        all(
            set(rows) == set(weights)
            for field in ("losses", "choices")
            for rows in record[field].values()
        ),
        "Wrong control sample",
    )
    totals = dict.fromkeys(names, 0)
    for owner, held in groups.items():
        others = [ps for h, ps in groups.items() if h != owner]
        trained = {s: score[s] - sum(weights[p] * costs[s][p] for p in held) for s in SETS}
        one = min(SETS[:11], key=trained.__getitem__)
        prefix = min(SETS, key=trained.__getitem__)
        for p in held:
            seq = {
                **fixed,
                "best_one": one,
                "best_prefix": prefix,
                "direct_knn": adaptive(table, others, p, one),
            }
            for name, options in ceilings.items():
                seq[name] = min(options, key=partial(loss, table, p, oracle=True))
            for name, s in seq.items():
                require(record["choices"][name][p] == list(s), f"Wrong {name} probe choice on {p}")
                cost = loss(table, p, s, name in ceilings)
                if name == "direct_knn":
                    delay = record["planning"][p]
                    require(positive(delay), "Invalid planning clock")
                    cost += delay * 2
                value = record["losses"][name][p]
                require(positive(value) and 2 * value == cost, f"Wrong {name} loss on {p}")
                totals[name] += weights[p] * cost
    return champion, {k: v / (2 * sum(weights.values()) * 1e6) for k, v in sorted(totals.items())}


def sample_controls(record: Row, table: dict, groups: dict, weights: dict, signal: dict) -> dict:
    """Post hoc investigation. Refit both cuts and encoders without each held-out project."""
    losses = record["losses"]
    require(
        set(losses) == {"fixed", "neighbor", "stump", "adaptive"}
        and all(set(v) == set(weights) for v in losses.values()),
        "Missing sampled rule",
    )
    require(
        set(record["fit"]) == {"fixed", "stump", "adaptive"}
        and all(
            set(v) == set(groups) and all(positive(t) for t in v.values())
            for v in record["fit"].values()
        ),
        "Missing fit time",
    )
    cost = {(p, k): loss(table, p, () if k == "raw" else (k,)) for p in weights for k in ACTIONS}
    totals = dict.fromkeys(losses, 0)
    project = {p: g for g, ps in groups.items() for p in ps}

    def fit(paths: list) -> str:
        return min(ACTIONS, key=lambda k: sum(weights[p] * cost[p, k] for p in paths))

    for g, held in groups.items():
        train = [p for p in weights if project[p] != g]
        single = fit(train)
        options = [(-1, single, single)]
        for cut in range(32, 225, 32):
            sides = ([p for p in train if signal[p] <= cut], [p for p in train if signal[p] > cut])
            if all(len({project[p] for p in ps}) >= 3 for ps in sides):
                options.append((cut, fit(sides[0]), fit(sides[1])))
        risk = {
            (cut, a, b): sum(weights[p] * cost[p, a if signal[p] <= cut else b] for p in train)
            for cut, a, b in options
        }
        rules = {
            "adaptive": min(options, key=risk.__getitem__),
            "stump": min((r for r in options if r[0] in (-1, 128)), key=risk.__getitem__),
        }
        for p in held:

            def dist(u: str, block=p) -> int:
                return abs(signal[u] - signal[block])

            nearest = sorted((min(ps, key=dist) for h, ps in groups.items() if h != g), key=dist)[
                :4
            ]
            by_codec = {k: sum(cost[u, k] / table[u, "raw"].size for u in nearest) for k in ACTIONS}
            prediction: dict[str, tuple[int | None, str]] = {
                "fixed": (None, single),
                "neighbor": (None, min(ACTIONS, key=by_codec.__getitem__)),
            }
            prediction.update(
                {k: (cut, a if signal[p] <= cut else b) for k, (cut, a, b) in rules.items()}
            )
            for name, (boundary, k) in prediction.items():
                row = losses[name][p]
                require(row["cut"] == boundary and row["codec"] == k, "Wrong sampled prediction")
                charged = cost[p, k] + 2 * row["clock"]
                require(
                    positive(row["clock"])
                    and type(row["loss"]) in (int, float)
                    and 2 * row["loss"] == charged,
                    "Wrong sampled charge",
                )
                totals[name] += weights[p] * charged
    return {k: v / (2 * sum(weights.values()) * 1e6) for k, v in totals.items()}


def replay(doc: Row) -> Row:
    groups, signal, history = validate(doc)
    weights = {p: 6 // len(ps) for ps in groups.values() for p in ps}
    require(
        set(doc["controls"]) == set(SCENARIOS)
        and set(doc["sample"])
        == {f"{mode}-{scenario}" for mode in ROUNDS for scenario in SCENARIOS},
        "Missing price or leave-out",
    )
    summary = {}
    for scenario in SCENARIOS:
        record = doc["controls"][scenario]
        fixed, means = controls(record, prices(history, scenario), groups, weights)
        bounds = {}
        sampled = {}
        for mode in (*ROUNDS, "envelope"):
            if mode == "envelope":
                low, high = (prices(history, scenario, reduce=fn) for fn in (min, max))
            else:
                low = high = prices(history, scenario, ROUNDS[mode])
                sampled[mode] = sample_controls(
                    doc["sample"][f"{mode}-{scenario}"], low, groups, weights, signal
                )
            for depth in (1, 2, 3):
                diffs = {p: lower_bound(low, high, p, fixed, depth) for p in weights}
                if mode == "nominal":
                    for p, delta in diffs.items():
                        ref = high[p, fixed]
                        require(
                            ref.setup + ref.delivery == 2 * record["losses"][fixed][p]
                            and delta
                            == 2
                            * (record["losses"][f"oracle{depth}"][p] - record["losses"][fixed][p]),
                            "Ceiling disagreement",
                        )
                bounds[f"{mode}-{depth}"] = {
                    "blocks_losing": sum(v > 0 for v in diffs.values()),
                    "projects_losing": sum(sum(diffs[p] for p in ps) > 0 for ps in groups.values()),
                    "exceptions": [p for p, v in diffs.items() if v < 0],
                }
        summary[scenario] = {
            "fixed": fixed,
            "mean_ms": means,
            "bounds": bounds,
            "sample_ms": sampled,
        }
    planning = sum(sum(r["planning"].values()) for r in doc["controls"].values())
    sampled_cpu = sum(
        sum(sum(fit.values()) for fit in r["fit"].values())
        + sum(row["clock"] for rows in r["losses"].values() for row in rows.values())
        for r in doc["sample"].values()
    )
    require(
        planning <= doc["clocks"]["analysis"]["cpu"]
        and sampled_cpu <= doc["clocks"]["no_probe"]["cpu"],
        "Undercharged policy evaluation",
    )
    return summary


if __name__ == "__main__":
    print(json.dumps(replay(receipt()), indent=2))
