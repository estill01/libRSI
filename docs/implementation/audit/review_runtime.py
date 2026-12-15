"""Check the frozen archive decision, operating panel and costs without libRSI."""

from __future__ import annotations

import gzip
import json
import math
import re
import statistics
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from docs.implementation.audit import candidate
from docs.implementation.audit.application_costs import root
from docs.implementation.audit.routing.assemble import VERSIONS, require, unique

type Row = dict[str, Any]
TARGET = candidate.TARGETS["eabcdef"]
PINS = {
    "312": "8acf6a8a0a866e08a986172b7cf1bf0024fab9dd791f13a4d287736f3ed803df",
    "313": "fcedea1693a2c0ad7c05fb1569bc6eec2645370882a16440f79b2be284ab4214",
    "314": "51e872550aaec96a249e9719123ef0a3770cf7864c42ca9d6aeba934e5f35574",
}
SIZES = {"summary": 16, "trace": 4}
ARMS = ["plain", "compressed"]


def read() -> Row:
    docs = {}
    for tag, pin in PINS.items():
        path = candidate.HERE / "evidence" / f"storage-eabcdef-{tag}.json.gz"
        require(candidate.sha(path) == pin, "unreviewed storage record")
        docs[tag] = json.loads(gzip.decompress(path.read_bytes()), object_pairs_hook=unique)
    return docs


def positive(value: Any) -> bool:
    return type(value) is int and value > 0


def pair(row: Row) -> int:
    a, b = row["plain"], row["compressed"]
    require(
        a["root"] == b["root"]
        and re.fullmatch("[a-f0-9]{64}", a["root"])
        and a["restored"] == b["restored"] == row.get("payload", a["restored"])
        and re.fullmatch("[a-f0-9]{64}", a["restored"])
        and all(
            item["intact"] is True
            and all(positive(item[k]) for k in ("size", "write_ns", "reopen_ns"))
            for item in (a, b)
        ),
        "different content, state or invalid measurement",
    )
    return int(a["size"] - b["size"])


def panel(records: list[Row]) -> Row:
    expected = [
        (i, kind)
        for i in range(50, 98)
        for kind in (["trace", "summary"] if i % 2 else ["summary", "trace"])
    ]
    require(
        [(r["index"], r["name"]) for r in records] == expected
        and len({r["payload"] for r in records}) == 96,
        "missing, repeated or reordered fresh observation",
    )
    require(
        all(r["order"] == (ARMS[::-1] if (r["index"] // 2) % 2 else ARMS) for r in records),
        "changed compression order",
    )
    result = {}
    for name in SIZES:
        cases = [r for r in records if r["name"] == name]
        deltas = [pair(r) for r in cases]
        result[name] = dict(
            wins=sum(x > 0 for x in deltas),
            ties=deltas.count(0),
            losses=sum(x < 0 for x in deltas),
            grew=[r["index"] for r, d in zip(cases, deltas, strict=True) if d < 0],
            total_saved=sum(deltas),
            pairs=len(deltas),
            volume={a: sum(r[a]["size"] for r in cases) for a in ARMS},
            median_ns={
                k: [statistics.median(r[a][k] for r in cases) for a in ARMS]
                for k in ("write_ns", "reopen_ns")
            },
            slower_reopens=sum(
                r["compressed"]["reopen_ns"] > r["plain"]["reopen_ns"] for r in cases
            ),
        )
    return result


def ledger(trial: Row, *, target: str | None) -> Row:
    floor = trial["schema_bytes"]
    profiles = trial["profile_bytes"]
    plan = trial["decision"]
    offers = plan["trials"]
    names = {target} if target else set(SIZES)
    require(
        positive(floor)
        and trial["target"] == target
        and plan["root"] == root(plan)
        and plan["policy"]["initial_fraction"] == 0.1
        and plan["policy"]["periods"] == 400
        and plan["unit"] == plan["focus"] == "work"
        and plan["deployment_authorized"] is False
        and offers.keys() == names
        and profiles.keys() == SIZES.keys()
        and positive(trial["elapsed_ns"]),
        "different decision or policy",
    )
    total = floor
    forecast = {}
    for name, count in SIZES.items():
        sizes = profiles[name]
        require(
            len(sizes) == count and all(positive(x) and x >= floor for x in sizes),
            "profile changed",
        )
        total += sum(sizes)
        if name in offers:
            offer = offers[name]
            price = 36 * max(sizes)
            ceiling = sum(sizes) // count - floor
            forecast[name] = ceiling * 40 * count - price
            require(
                offer["maximum_calls"] == plan["maximum_calls"] == 24
                and offer["next_cost"] == price <= plan["available"] == 32 * 1024**2
                and offer["declared_ceiling"] == offer["remaining_gain_per_use"] == ceiling
                and offer["observed"]["work"] == sum(sizes)
                and offer["observed"]["calls"] == count
                and offer["future_uses"] == 400 * count
                and offer["returns"] == []
                and offer["expected_net"] == forecast[name]
                and offer["marginal_gain_per_use"] == ceiling / 10,
                "incorrect forecast or price",
            )
    winner = max(forecast, key=forecast.__getitem__)
    require(
        plan["selected"] == winner
        and forecast[winner] > 0
        and offers[winner]["decision"] == "selected",
        "incorrect selection",
    )
    sizes = trial["trial_bytes"]
    require(
        trial["calls"] == len(sizes) == 24
        and all(positive(v) for v in sizes)
        and trial["active"] == {"compress": False}
        and trial["outcome"] == "qualified"
        and trial["suggested"] == {"compress": True}
        and trial["qualification"]["accepted"] is True,
        "different execution or qualification",
    )
    metrics = trial["qualification"]["metrics"]["work"]
    left, right = sizes[16:20], sizes[20:24]
    require(
        metrics["n"] == 4
        and metrics["baseline"] == statistics.mean(left)
        and metrics["candidate"] == statistics.mean(right)
        and metrics["deltas"] == [a - b for a, b in zip(left, right, strict=True)]
        and metrics["lower"] > metrics["threshold"]
        and not trial["qualification"]["violations"],
        "different paired qualification",
    )
    pairs = trial["fresh"]
    require([r["index"] for r in pairs] == list(range(40, 46)), "different confirmation")
    saved = sum(map(pair, pairs))
    total += sum(sizes) + sum(r[arm]["size"] for r in pairs for arm in ARMS)
    require(
        total == trial["all_file_bytes"]
        and trial["break_even_files"]
        == (math.ceil(Fraction(6 * total, saved)) if saved > 0 else None),
        "incomplete bill or wrong repayment count",
    )
    return dict(
        selected=winner,
        forecast=forecast,
        cost=total,
        initial_break_even=trial["break_even_files"],
        elapsed_ns=trial["elapsed_ns"],
    )


def review(docs: Row) -> Row:
    build = candidate.reviewed(TARGET)
    require(docs.keys() == VERSIONS.keys(), "missing interpreter")
    result = {}
    reference = None
    for tag, version in VERSIONS.items():
        doc = docs[tag]
        require(
            doc["schema"] == "librsi.storage-opportunity/v1"
            and doc["revision"] == TARGET.revision
            and doc["wheel"] == TARGET.digests[candidate.WHEEL]
            and doc["python"] == version
            and doc["modules"] > 0
            and doc["inputs"]
            == {
                "examples/tune_runtime.py": build["inputs"]["examples/tune_runtime.py"],
                **{
                    "docs/implementation/audit/" + name: candidate.sha(candidate.HERE / name)
                    for name in ("runtime_observe.py", "runtime-protocol.md")
                },
            },
            "different build or workload",
        )
        stats = panel(doc["records"])
        identities = [
            (r["payload"], r["plain"]["root"], r["plain"]["size"], r["compressed"]["size"])
            for r in doc["records"]
        ]
        if reference is None:
            reference = identities
        require(reference == identities, "different comparison between readers")
        require(
            [d["target"] for d in doc["decisions"]] == [None, "trace"]
            and all(d["sqlite"] == doc["sqlite"] for d in doc["decisions"]),
            "different authorizations",
        )
        for decision in doc["decisions"]:
            bill = ledger(decision, target=decision["target"])
            chosen = bill["selected"]
            require(chosen == (decision["target"] or "summary"), "different default")
            row = stats[chosen]
            mean = Fraction(row["total_saved"], row["pairs"])
            net = mean * 400 * SIZES[chosen] - bill["cost"]
            row.update(
                bill,
                mean_saved=float(mean),
                net_bytes=float(net),
                break_even_files=math.ceil(bill["cost"] / mean) if mean > 0 else None,
            )
        result[tag] = dict(
            sqlite=doc["sqlite"],
            results=stats,
            better_than_default=stats["trace"]["net_bytes"] - stats["summary"]["net_bytes"],
            evaluation_bytes=sum(sum(row["volume"].values()) for row in stats.values()),
        )
    return result


if __name__ == "__main__":
    print(json.dumps(review(read()), indent=2, sort_keys=True))
