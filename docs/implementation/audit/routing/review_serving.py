"""Reconcile the installed serving experiment without importing the application or library."""

from __future__ import annotations

import gzip
import json
import math
import random
import sys
from collections import Counter
from datetime import datetime
from fractions import Fraction
from functools import cache
from pathlib import Path
from statistics import mean
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from docs.implementation.audit import candidate
from docs.implementation.audit.application_costs import exact, first, root
from docs.implementation.audit.routing import analyze as prior
from docs.implementation.audit.routing import pack_overhead as pack
from docs.implementation.audit.routing.analyze import HORIZON, NANO, digest, paired
from docs.implementation.audit.routing.assemble import VERSIONS, require, unique
from docs.implementation.audit.scheduling import complement

type Row = dict[str, Any]
RAW = pack.HERE / "evidence/serving-bab6fae.json.gz"
PIN = "04e6705c835eae4ca8070edb50b21d2ad6dcb950ea58efee80d54ebe52dcbbbd"
EVENTS = "8430403e9eccdf0a96a7ab7588a6f801d032ed6e1b56d1fa2c1ff8666a35c901"
PANELS = {"mix": (1, 8, 72), "changed": (1, 5, 16, 96)}
PATHS = ("fixed", "batch", "each")
DIRECT = ("scan", "index", "hand")
LABELS = ("baseline", "hand", "index")
BUILDS = {"old": candidate.ROUTING, "new": candidate.TARGETS["bab6fae"]}


def read() -> Row:
    raw = RAW.read_bytes()
    require(pack.sha(raw) == PIN, "unreviewed serving record")
    return json.loads(gzip.decompress(raw), object_pairs_hook=unique)


def observations(doc: Row) -> Row:
    files = doc["files"]
    require(
        doc["schema"] == "librsi.audit.serving/v1"
        and doc["revision"] == BUILDS["new"].revision
        and doc["scripts"] == {k: candidate.sha(pack.HERE / k) for k in pack.SCRIPTS}
        and doc["sha256"] == {k: pack.sha(v) for k, v in pack.content(files).items()}
        and doc["sha256"]["serving.ndjson"] == EVENTS,
        "changed procedure or observation",
    )
    order: list[tuple[str, str, str]] = []
    for i, tag in enumerate(VERSIONS):
        order.extend((tag, who, "open") for who in BUILDS)
        for block in range(24):
            sides = ("new", "old") if (block + i) % 2 else ("old", "new")
            order.extend((tag, who, "block") for who in sides)
        order.append((tag, "new", "follow"))
        order.extend((tag, who, "close") for who in BUILDS)
    events = files["events"]
    dates = [datetime.fromisoformat(e["at"]) for e in events]
    require(
        [(e["tag"], e["build"], e["action"]) for e in events] == order
        and all(a < b for a, b in zip(dates, dates[1:], strict=False)),
        "unexpected run order or clock",
    )
    return files


def setup(tag: str, entries: list[Row], check: Row) -> tuple[Row, Row]:
    packages = entries[0]["setup"]["packages"]
    for i, build in enumerate(BUILDS.values()):
        receipt = candidate.reviewed(build)
        event = entries[i]
        s = event["setup"]
        require(
            event["matched"] is True
            and entries[-2 + i]["modules"] > 0
            and s["revision"] == build.revision
            and s["archive"] == receipt["archive"]
            and s["wheel"] == build.digests[candidate.WHEEL]
            and s["members"] == build.members
            and s["python"] == VERSIONS[tag]
            and s["system"] == "Linux"
            and s["machine"] == "x86_64"
            and s["packages"] == packages
            and len(packages) == 100
            and packages["libRSI"] == "0.3.0"
            and s["application"] == receipt["inputs"]["examples/stockroom/run.py"]
            and s["application"] == candidate.sha(candidate.ROOT / "examples/stockroom/run.py")
            and all(
                s[label] == candidate.sha(pack.HERE / name)
                for label, name in (
                    ("observer", "observe.py"),
                    ("collector", "routing/collect.py"),
                    ("procedure", "routing/overhead.py"),
                    ("protocol", "routing/overhead.md"),
                )
            ),
            "different installation, study or application",
        )
        prior.native(event["study"], event["elapsed_ns"])
    require(
        check["recommendation"] == "qualified"
        and check["verified_members"] == BUILDS["new"].members
        and check["exchange"] == "private, 3 web assets, embedded"
        and check["import_seconds"] > 0
        and len(check["backend_versions"]) == 10
        and all(packages[k] == v for k, v in check["backend_versions"].items()),
        "failed installed smoke check",
    )
    return entries[0]["study"], entries[1]["study"]


def net(delta: Row, ns: int) -> Row:
    lower = Fraction(str(delta["lower"]))
    return dict(
        **delta, net_lower_s=float((HORIZON * lower - ns) / NANO), repay=first(Fraction(ns), lower)
    )


def blocks(events: list[Row], name: str, panel: int, host: int) -> Row:
    results: dict[str, list[dict[str, Fraction]]] = {"old": [], "new": []}
    for n in range(12):
        start = 6000 + 12 * ((20 + panel) * 12 + n)
        for row in events[2 * n : 2 * n + 2]:
            medians, total = prior.block(row["value"], start, PANELS[name], 8)
            require(0 < total < row["elapsed_ns"], "serving clock shorter than measured calls")
            results[row["build"]].append(medians)
    old, new = results.values()
    require(len(events) == 24 and len(old) == len(new) == 12, "unequal block counts")
    # The difference in excess times subtracts common execution and request assembly.
    reduction = {
        k: paired(
            [(a[k] - a["fixed"]) - (b[k] - b["fixed"]) for a, b in zip(old, new, strict=True)],
            0.05 / 66,
        )
        for k in ("batch", "each")
    }
    contrasts = {
        path: {arm: net(paired([v[arm] - v[path] for v in new], 0.05 / 66), host) for arm in DIRECT}
        for path in PATHS
    }
    return dict(
        times={
            label: {k: float(mean(r[k] for r in rows)) for k in (*DIRECT, *PATHS)}
            for label, rows in results.items()
        },
        overhead_saved=reduction,
        contrasts=contrasts,
        cleared=[k for k, d in contrasts.items() if all(x["net_lower_s"] > 0 for x in d.values())],
    )


@cache
def reproduce(panel: int, sizes: tuple[int, ...]) -> Row:
    """Generate fresh orders and compute answers by summing matching changes."""
    orders = []
    answers = []
    for store in range(10_000 + 12 * panel, 10_012 + 12 * panel):
        rng = random.Random(store)
        changes = [(rng.randrange(100), rng.randint(-7, 12)) for _ in range(480)]
        draw = random.Random(100_000 + store)
        for i in range(12):
            ids = [draw.randrange(108) for _ in range(96)]
            ids = ([i] + ids[1:])[: sizes[i % len(sizes)]]
            orders.append((store, changes, ids))
            answers.append([sum(d for n, d in changes if n == wanted) for wanted in ids])
    return dict(inputs=digest(orders), answers=digest(answers))


def family(source: Row, plan: Row, report: Row, study: Row) -> None:
    require(
        source["verification"] == study["impact"]
        and source["active"] == study["active"]
        and source["best_candidate"] == study["suggested"]
        and source["disposition"] == "qualified"
        and plan["source_root"] == report["source_root"] == digest(source)
        and plan["root"] == report["plan_root"] == root(plan)
        and report["root"] == root(report)
        and plan["mode"] == "batch"
        and plan["routed"] is True
        and plan["policy"] == dict(study["impact"]["policy"], panels=[[p, 144] for p in PANELS])
        and plan["baseline"] == report["active"] == study["active"]
        and plan["candidate"] == study["suggested"]
        and not plan["deployment_authorized"]
        and not report["deployment_authorized"]
        and plan["retain_measurements"] is True
        and report["state"] == "completed",
        "different source, prices or deployment state",
    )
    arm = plan["controls"]
    require(
        set(arm) == set(LABELS)
        and arm["hand"]["kind"] == "function"
        and arm["baseline"] == dict(kind="original", setting=study["active"])
        and arm["index"] == dict(kind="setting", setting={"method": "index"})
        and plan["objective"]
        == dict(
            alpha=0.05,
            constraints=["matches_reference == 1"],
            description="",
            maximize=[],
            minimize=["elapsed_ns"],
            minimum_effect=1e-9,
            priorities=["elapsed_ns"],
        ),
        "changed controls or objective",
    )
    evidence = report["evidence"]
    split = evidence["splits"]["followup"]
    names = split["families"]
    require(
        evidence["root"] == root(evidence)
        and split["protected"]
        and len(set(split["ids"])) == len(split["ids"]) == plan["requests"] == 288
        and len(names) == 288
        and len(set(names)) == plan["groups"] == 24
        and all(len(set(names[i : i + 12])) == 1 for i in range(0, 288, 12))
        and evidence["exposures"]
        == [dict(purpose="assessment", stage="followup", recipient="host-advice")]
        and all(
            set(split[k]).isdisjoint(old[k])
            for old in source["evidence"]["splits"].values()
            for k in ("ids", "families", "payloads")
        ),
        "dependent follow-up groups or invalid exposure",
    )
    samples = report["measurements"]
    counts: Counter[str] = Counter()
    for sizes in PANELS.values():
        for n in sizes:
            counts[digest({"method": "index" if 8 <= n <= 72 else "scan"})] += 3 * (
                144 // len(sizes)
            )
    require(
        report["settings"] == counts
        and report["lookups"] == 72
        and set(samples) == {*LABELS, "candidate"}
        and report["regressions"] == dict.fromkeys(samples, True)
        and report["observed_root"] == digest([plan["root"], samples])
        and all(
            len(rows) == 288
            and all(
                row["matches_reference"] == 1
                and type(row["elapsed_ns"]) in (float, int)
                and row["elapsed_ns"].is_integer()
                and row["elapsed_ns"] > 0
                for row in rows
            )
            for rows in samples.values()
        ),
        "wrong branch, answer or observation",
    )


def costs(event: Row, initial: int) -> tuple[Fraction, int]:
    row = event["value"]
    plan, report, clock = row["plan"], row["report"], row["host_ns"]
    usage = report["resource_usage"]
    duration = usage["seconds"]
    require(
        row["problem"] is None
        and plan["host_seconds"] == initial / NANO
        and plan["extra_cost"] == clock["data"] / NANO
        and all(type(v) is int and v > 0 for v in clock.values())
        and sum(clock[k] for k in ("data", "planning", "running", "verifying"))
        == clock["total"]
        < event["elapsed_ns"]
        and 0 < report["advice_ns"] < duration * NANO < clock["running"],
        "unaccounted host clock or offline verification failure",
    )
    require(
        plan["maximum_calls"] == 3456
        and plan["repeats"] == 3
        and plan["regression_cases"] == 0
        and plan["evaluations"] == 4
        and plan["budget"]
        == dict(
            compute_units=3456,
            evaluations=4,
            max_cost_usd=0,
            memory_mb=None,
            model_calls=0,
            seconds=None,
            tokens=0,
        )
        and usage
        == dict(
            evaluations=4,
            compute_units=3456,
            model_calls=0,
            tokens=0,
            memory_mb=0,
            cost_usd=0,
            seconds=duration,
        ),
        "wrong bill or authorization",
    )
    previous = Fraction(initial + clock["data"], NANO)
    charged = Fraction(str(duration))
    bill = dict(
        prior=previous,
        elapsed=charged,
        reported=Fraction(),
        compute=Fraction(),
        other=Fraction(),
        additional=charged,
        total=charged + previous,
    )
    ratios = {
        k: [v.numerator, v.denominator] for k, v in bill.items() if v != Fraction(str(float(v)))
    }
    require(
        report["costs"] == {k: float(v) for k, v in bill.items()}
        and report["cost_ratios"] == ratios
        and plan["prior_cost"] == float(previous),
        "incorrect total or rounding",
    )
    return bill["total"], initial + clock["total"]


def reconcile(
    pair: Row, before: list[int], after: list[int], bill: Fraction
) -> tuple[Row, list[str]]:
    changes = [x - y for x, y in zip(before, after, strict=True)]
    gains = [Fraction(sum(changes[i : i + 12]), 12) for i in range(0, 144, 12)]
    local = paired(gains, 0.05 / 6)
    c = pair["comparison"]
    m = c["metrics"]["elapsed_ns"]
    weighted = c["request_mix"]
    require(
        not c["violations"]
        and not pair["control_violations"]
        and pair["worst_gain"] == min(changes)
        and m["alpha"] == 0.05 / 6
        and m["threshold"] == 1e-9
        and m["deltas"] == list(map(float, gains))
        and m["method"] == "student"
        and all(local[k] == m[k] for k in ("n", "wins", "ties", "losses"))
        and exact(m, "mean") == mean(gains)
        and m["baseline"] == mean(before)
        and m["candidate"] == mean(after)
        and all(
            math.isclose(local[k], float(exact(m, k)), rel_tol=1e-8, abs_tol=1e-4)
            for k in ("lower", "upper")
        ),
        "changed group comparison",
    )
    mix = weighted["metrics"]["elapsed_ns"]
    average = mean(gains)
    adequate = average >= Fraction(1, NANO)
    lower = exact(m, "lower")
    good = lower >= Fraction(1, NANO)
    require(
        weighted["accepted"] is adequate
        and weighted["requests"] == weighted["distinct"] == 144
        and mix["accepted"] is adequate
        and Fraction(*mix["ratio"]) == average
        and mix["mean"] == float(average)
        and c["accepted"] is (adequate and good),
        "wrong request mix",
    )
    margins = {
        label: float(HORIZON * exact(m, field) / NANO - bill)
        for label, field in (("net", "mean"), ("lower", "lower"), ("upper", "upper"))
    }
    passing = HORIZON * lower > bill * NANO
    require(
        pair["projection"]
        == dict(
            uses=HORIZON, first_passing_use=first(bill * NANO, lower), clears_net=passing, **margins
        ),
        "invalid net or break-even use",
    )
    reasons = []
    if not adequate:
        reasons.append("request-mix")
    if not good:
        reasons.append("insufficient-effect")
    if not passing:
        reasons.append("net")
    return paired(gains, 0.05 / 18), reasons


def follow(event: Row, study: Row) -> Row:
    body = event["value"]
    report = body["report"]
    family(body["source"], body["plan"], report, study)
    invoice, full = costs(event, study["elapsed_ns"]["total"])
    reasons: list[dict[str, str]] = []
    results: Row = {}
    require(report["panels"].keys() == body["inputs"].keys() == PANELS.keys(), "missing panel")
    for pos, (key, sizes) in enumerate(PANELS.items()):
        require(
            body["inputs"][key] == reproduce(pos, sizes)
            and set(report["panels"][key]) == set(LABELS),
            "different requests, answers or methods",
        )
        sample = {
            k: [int(v["elapsed_ns"]) for v in rows[pos * 144 : (pos + 1) * 144]]
            for k, rows in report["measurements"].items()
        }
        results[key] = {}
        for label in LABELS:
            value = report["panels"][key][label]
            effect, rejected = reconcile(value, sample[label], sample["candidate"], invoice)
            reasons.extend(dict(panel=key, control=label, reason=r) for r in rejected)
            results[key][label] = dict(
                **net(effect, full),
                native_lower_s=value["projection"]["lower"],
                worst_ns=value["worst_gain"],
                candidate_ns=mean(sample["candidate"]),
                control_ns=mean(sample[label]),
            )
    require(
        report["reasons"] == reasons and report["accepted"] is (not reasons),
        "different decision or omissions",
    )
    return dict(
        total_s=full / NANO,
        native_s=float(invoice),
        billing=report["costs"],
        host_ns=body["host_ns"],
        root=report["root"],
        accepted=report["accepted"],
        panels=results,
        cleared=[k for k, p in results.items() if all(v["net_lower_s"] > 0 for v in p.values())],
    )


def scheduling(files: Row) -> Row:
    ref = complement.check(complement.read())
    result = files["pair"]["312"]["review"]
    require(
        all(files["pair"][tag] == dict(python=v, review=result) for tag, v in VERSIONS.items())
        and result["groups"] == 8
        and result["cells"] == 112
        and result["pairs"] == 13
        and tuple(result["proposed"]) == ref["exhaustive"]
        and result["available"] == 2
        and result["calls"] == 0
        and result["decline"] is True,
        "different search screen or target dispatch",
    )
    price = Fraction(1, 5) + ref["setup"] / 50
    fitted = Fraction(result["mean"])
    require(
        price == Fraction(result["price"])
        and abs(fitted - ref["exhaustive_mean"]) < Fraction(1, 10**12),
        "incorrect proposal mean or price",
    )
    for key, order, cost in (
        ("leader", ref["historical"][:1], Fraction(1, 10)),
        ("top_two", ref["historical"], Fraction(1, 5)),
        ("complement", ref["greedy"], Fraction(1, 5) + Fraction(13, 50_000)),
    ):
        c = result["controls"][key]
        same = set(order) == set(ref["exhaustive"])
        gain = Fraction(c["gross"])
        require(
            tuple(c["order"]) == order
            and c["same"] is same
            and Fraction(c["cost"]) == cost
            and gain == fitted - Fraction(c["mean"])
            and Fraction(c["net"]) == gain - price + cost < 0
            and (gain == 0 if same else abs(gain - ref["mean_gain"]) < Fraction(1, 10**12)),
            "changed actions or control comparison",
        )
    return result


def verify(doc: Row | None = None) -> Row:
    data = observations(read() if doc is None else doc)
    results = {}
    for tag in VERSIONS:
        entries = [e for e in data["events"] if e["tag"] == tag]
        old, new = setup(tag, entries, data["check"][tag])
        host = new["elapsed_ns"]["total"]
        serving = {}
        for j, name in enumerate(PANELS):
            serving[name] = blocks(entries[2 + 24 * j : 26 + 24 * j], name, j, host)
        results[tag] = dict(
            host_s=host / NANO,
            old_host_s=old["elapsed_ns"]["total"] / NANO,
            serving=serving,
            follow=follow(entries[-3], new),
        )
    return dict(consumer=scheduling(data), observations=results)


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True, indent=2))
