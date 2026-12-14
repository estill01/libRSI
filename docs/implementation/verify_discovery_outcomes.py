"""Independent, read-only audit of retained discovery outputs.

Run python -B docs/implementation/verify_discovery_outcomes.py from a source checkout.
The only non-stdlib import is scipy.stats for Student and noncentral-F quantiles.
No study package, workload adapter, optimizer or candidate is invoked.
"""

import argparse
import gzip
import hashlib
import importlib.metadata
import json
import math
import statistics as st
import tomllib
from collections import Counter, defaultdict
from itertools import batched, chain, pairwise
from pathlib import Path

from scipy.stats import ncf, t  # type: ignore[import-untyped]

if not __debug__:
    raise RuntimeError("This independent verifier requires Python assertions. Disable -O.")

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--prior-wheel", type=Path, help="also verify the historical comparator wheel")
parser.add_argument(
    "--check-environment",
    action="store_true",
    help="also require the original installed package RECORDs",
)
parser.add_argument(
    "--public-regression",
    action="store_true",
    help="check the separate post-correction run on exposed public data",
)
args = parser.parse_args()
ROOT = Path(__file__).resolve().parents[2]
PRIMARY = ROOT / "docs/benchmarks/discovery"
BASE = ROOT / "docs/implementation/discovery-regression" if args.public_regression else PRIMARY
SCOPE = "public-regression" if args.public_regression else "registered"
MANIFEST = {
    "registered": "3090b8853a4042e9250e6371e56eee3de9aed065df00e1a19a5465ba1483d45d",
    "public-regression": "56d7e627f33a2d87e0f882e69b9dde466c2c2f319c9f1e0ffea271ea5a975ad7",
}
EXECUTION = {
    "registered": "ebce5a30b3906e9a8bb6765d9b9cb6c23483ea4d22745e24e61929606e2a6f1d",
    "public-regression": "f59ed93942a9274870710fb05f9d66e5dba77f216c4650c4e71c4924f70e9e65",
}
print("Scope", SCOPE)
FINAL = ("qualification", "replication")
REGIMES = ("stable", "novel", "reversal")
CONTRASTS = 18
SECONDARY = 1872
TARIFF = 0.01
HORIZONS = (1, 32, 512)
DOMAINS = {
    "retrieval": (["base", "short", "long"], ["character"]),
    "llm": (["syntax", "short", "full"], ["rerank"]),
    "math": (["vector"], ["reuse"]),
    "software": (["base"], ["cache"]),
    "operations": (["beam"], ["work"]),
    "ml": (["regularized", "balanced", "loose"], ["forest", "deep"]),
    "self": ([], []),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(data):
    return sha(
        json.dumps(
            data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    )


def no(data, *keys):
    return {k: v for k, v in data.items() if k not in keys}


def load(path):
    raw = (BASE / path).read_bytes()
    return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)


def chk(actual, expected):
    if expected is None or isinstance(expected, (str, bool, list, dict)):
        assert actual == expected, (actual, expected)
    else:
        assert math.isclose(actual, expected, rel_tol=1e-9, abs_tol=2e-11), (actual, expected)


def check_dict(actual, **expected):
    for k, v in expected.items():
        chk(actual[k], v)


def aggregate(seeds, values):
    # IDs are entity-major. Repeated seeds do not add independent units.
    assert seeds and len(values) % len(seeds) == 0
    return [st.fmean(batch) for batch in batched(values, len(seeds))]


def p95(xs):
    return sorted(xs)[math.ceil(0.95 * len(xs)) - 1]


def inv(data):
    return sum(r["ns"] for r in data) / 1e9


manifest = load("manifest.json")
assert sha((BASE / "manifest.json").read_bytes()) == MANIFEST[SCOPE]
assert manifest == {
    str(p.relative_to(BASE)): sha(p.read_bytes())
    for p in BASE.rglob("*")
    if p.is_file() and p.name != "manifest.json"
}
protocol, release, summary = map(load, ["protocol.json", "frozen.json", "summary.json"])
assert release["root"] == summary["execution"] == digest(no(release, "root")) == EXECUTION[SCOPE]
assert (
    release["protocol"]
    == protocol["root"]
    == summary["protocol"]
    == digest(no(protocol, "root"))
    == "3f2ca9992514aa9f3b76b42bef794beabb09b90fdf83ea3a0d1052d4ecd582a6"
)
assert digest(release["sources"]) == summary["release"] == release["release"]
assert (
    not release["unavailable"]
    and summary["complete"]
    and summary["scope"] == release["scope"] == SCOPE
)
assert summary["field"] == release["procedure"]["field"] == "not-run"
assert set(summary["domains"]) == set(protocol["studies"]) == set(DOMAINS)
assert release["limits"] == dict(calls=1024, seconds=180, dollars=0, remote_calls=0)
assert set(release["host"]["threads"].values()) == {"1"}
assert all(manifest["inputs/" + k] == v for k, v in release["inputs"].items())
assert (
    sha(gzip.decompress((BASE / "inputs/jobshop.json.gz").read_bytes()))
    == "17d12fcb317057188a00deab413b2b321b0ab2d9b2526ae8c9676e33b6b4d0a4"
)
lock = (ROOT / "uv.lock").read_bytes()
assert sha(lock) == "35d28342b28011e86435a45e112d14c53b95fe88c323cfd1bf9dda223553bc47"
assert sorted(set(r["name"] for r in tomllib.loads(lock.decode())["package"])) == load(
    "inputs/names.json"
)
if args.prior_wheel is not None:
    assert sha(args.prior_wheel.read_bytes()) == release["prior_wheel"]
    print("Historical wheel verified", release["prior_wheel"])
if args.check_environment:
    for package, r in release["host"]["packages"].items():
        dist = importlib.metadata.distribution(package)
        assert (
            dist.version == r["version"] and digest(dist.read_text("RECORD")) == r["inventory"]
        ), package
    print("Installed package inventories verified", len(release["host"]["packages"]))

# Reconstruct exactly what ran even if the candidate now contains reviewed fixes.
delta = ROOT / "docs/implementation/discovery-study-source"
review = json.loads((delta / "comparison.json").read_bytes())
tracked = [ROOT / "uv.lock", ROOT / "pyproject.toml"]
for folder in ("src/librsi", "benchmarks/discovery"):
    tracked.extend((ROOT / folder).rglob("*.py"))
tracked.extend((ROOT / "src/librsi").rglob("*.json"))
tested = {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in tracked}
assert digest(tested) == review["tested"]
assert sha((PRIMARY / "manifest.json").read_bytes()) == MANIFEST["registered"]
original_files = json.loads((PRIMARY / "manifest.json").read_bytes())
for file in ("summary.json", "frozen.json"):
    assert sha((PRIMARY / file).read_bytes()) == original_files[file]
measured = json.loads((PRIMARY / "frozen.json").read_bytes())
assert review["schema"] == 1 and review["measured"] == measured["release"]
changes = review["changes"]
assert set(changes) == {
    key
    for key in tested.keys() | measured["sources"].keys()
    if tested.get(key) != measured["sources"].get(key)
}
reconstructed = tested.copy()
for key, correction in changes.items():
    assert correction["tested"] == tested.get(key)
    assert correction["measured"] == measured["sources"].get(key)
    if key in measured["sources"]:
        assert not Path(key).is_absolute() and ".." not in Path(key).parts
        saved = delta / (key + ".txt")
        assert saved.resolve().is_relative_to(delta)
        reconstructed[key] = sha(saved.read_bytes())
    else:
        del reconstructed[key]
assert reconstructed == measured["sources"]
assert release["sources"] == (tested if args.public_regression else reconstructed)

print(
    "Archive files",
    len(manifest),
    "measured sources",
    len(reconstructed),
    "reviewed changes",
    len(changes),
)
assert load("controls.json")["null"] == dict(adjusted=183, unadjusted=1784, n=10_000, seed=84942)
JOBS = load("inputs/jobshop.json.gz")
STREAMS = {
    phase: {str(i): int(digest(["offline-v1", phase, i])[:8], 16) for i in [7, 43, 101]}
    for phase in FINAL
}
assert (
    release["streams"] == STREAMS and len(set(chain(*(d.values() for d in STREAMS.values())))) == 6
)

counts: defaultdict[str, float] = defaultdict(int)


def observation(name, row):
    # Compute from raw observations, independent of recorded panel scores.
    m = row["details"]
    if row["status"] != "ok":
        counts["technical-failures"] += 1
        assert row["score"] == 0
        return 0
    assert m["stream_seed"] == (
        STREAMS[row["phase"]][str(row["seed"])] if row["phase"] in FINAL else row["seed"]
    )
    if name == "retrieval":
        truth = set(m["judgments"])
        ranking = m["ranking"]
        assert (
            truth
            and len(ranking) == len(set(ranking)) <= 10
            and row["entity"] not in truth | set(ranking)
        )
        matched = [i for i, x in enumerate(ranking) if x in truth]
        check_dict(
            m,
            hits=matched,
            no_hit=not matched,
            recall=len(matched) / len(truth),
            relevant=len(truth),
        )

        def dcg(positions):
            return sum(1 / math.log2(i + 2) for i in positions)

        return dcg(matched) / dcg(range(min(10, len(truth))))
    if name == "llm":
        assert (
            m["provider"] == "local-fit"
            and m["calls"] == 1 + int(m["escalated"])
            and m["tokens"] > 0
            and m["latency_ns"] > 0
        )
        return int(not m["tool_failure"] and m["predicted"] == m["expected"])
    if name in ("math", "software"):
        batches = m["samples_ns"]
        assert len(batches) == 7 and min(batches) > 0
        elapsed = st.median(batches)
        if name == "math":
            assert 0 <= m["ulp"] <= m["tolerance"] and m["scalar_operations"] == 128
            assert row["entity"].startswith(m["operation"] + ":")
            return 1 / (1 + elapsed / 5000)
        assert m["peak_python_bytes"] >= 0 and m["cold_ns"] > 0
        chk(m["throughput"], 1e9 / elapsed)
        return 1 / (1 + elapsed / 300)
    if name == "ml":
        probs = m["probabilities"]
        y = m["actual"]
        assert min(probs) >= 0 and 0 <= y < len(probs)
        chk(sum(probs), 1)
        loss = (1 + sum(x * x for x in probs) - 2 * probs[y]) / 2
        check_dict(
            m, squared_error=loss, confidence=max(probs), correct=probs.index(max(probs)) == y
        )
        return 1 - loss
    if name == "operations":
        orig = JOBS[row["entity"]]
        machines = defaultdict(list)
        jobs = defaultdict(list)
        for job, machine, start, end in m["schedule"]:
            assert all(type(x) is int and x >= 0 for x in (job, machine, start, end))
            assert end > start
            machines[machine].append((start, end))
            jobs[job].append((start, end, machine))
        assert set(jobs) == set(range(len(orig["duration_matrix"])))
        for j, ops in jobs.items():
            ordered = sorted(ops)
            assert [(mac, end - start) for start, end, mac in ordered] == list(
                zip(orig["machines_matrix"][j], orig["duration_matrix"][j], strict=True)
            )
        slots = [[(start, end) for start, end, _ in operations] for operations in jobs.values()]
        for occupied in chain(machines.values(), slots):
            assert all(a[1] <= b[0] for a, b in pairwise(sorted(occupied)))
        end = max(t for ops in machines.values() for _, t in ops)
        lb = orig["metadata"]["lower_bound"]
        assert 0 < lb <= end and 0 < m["solution_ns"] <= 250_000_000
        check_dict(m, objective=end, lower_bound=lb, relative_gap=(end - lb) / lb)
        counts["schedules"] += 1
        return lb / end
    assert name == "self"
    trials = m["generations"]
    assert len(trials) == 3
    for i, g in enumerate(trials):
        assert g["generation"] == i and 0 < g["gate_ns"] <= g["ns"]
        attempts = dict(g["attempts"])
        assert len(attempts) == 2 and attempts[g["proposed"]] == max(attempts.values())
        assert g["retained"] == (g["proposed"] if g["passed"] else "identity")
        assert g["verified_target"] == bool(g["passed"] and g["quality"])
        counts["generations"] += 1
    return sum(g["quality"] for g in trials) / 3


def hit(row, goal):
    if row["status"] != "ok" or row["score"] < goal:
        return 0
    trials = row["details"].get("generations")
    return int(
        trials is None or sum(g["passed"] * g["quality"] for g in trials) >= goal * len(trials)
    )


def interval(report, values, margin, tests):
    n = len(values)
    avg = st.fmean(values)
    alpha = 0.05 / tests
    width = st.stdev(values) * t.isf(alpha / 2, n - 1) / math.sqrt(n)
    lo, hi = avg - width, avg + width
    outcome = "insufficient evidence"
    if hi > lo:
        if lo > margin:
            outcome = "benefit"
        elif hi < -margin:
            outcome = "harm"
        elif lo > -margin and hi < margin:
            outcome = "practical equivalence"
    check_dict(
        report,
        n=n,
        method="student",
        margin=margin,
        alpha=alpha,
        mean=avg,
        lower=lo,
        upper=hi,
        outcome=outcome,
        wins=sum(x > 0 for x in values),
        ties=sum(x == 0 for x in values),
        losses=sum(x < 0 for x in values),
    )
    counts["intervals"] += 1
    return avg, lo, hi


def panels_of(source, domain, design):
    counts = {"development": 8, "confirmation": 9, "verification": 9, "audit": 4}
    counts.update(dict.fromkeys(FINAL, 96 if domain == "self" else 40))
    parts = defaultdict(list)
    for i, label in enumerate(sorted(source)):
        seq = sorted(source[label], key=lambda name: digest([design["seed"], domain, label, name]))
        for stage, n in counts.items():
            take, extra = divmod(n, len(source))
            take += i < extra
            parts[stage].extend(seq[:take])
            del seq[:take]
        parts["training"].extend(seq)
    flat = list(chain(*parts.values()))
    assert len(set(flat)) == len(flat)
    assert {key: dict(n=len(ids), sha256=digest(ids)) for key, ids in parts.items()} == design[
        "panels"
    ]
    return parts


def reconcile(arm, panels, domain, design):
    allrows = arm["attempts"]
    sel = arm["selection"]
    prep = arm["preparation"]
    key = arm["name"]
    assert key in design["arms"] and arm["baseline"] == "base"
    assert arm["limits"] == design["caps"] == release["limits"]
    assert arm["access"] == digest(panels)
    assert prep["training_root"] == digest(sorted(panels["training"]))
    assert prep["training_groups"] == len(panels["training"])
    assert allrows[0]["phase"] == "setup" and allrows[-1]["phase"] == "teardown"
    assert allrows[0]["details"]["training"] == digest(panels["training"])
    assert arm["ns"] == sum(r["ns"] for r in allrows) <= 180e9
    assert len(allrows) == arm["calls"] and len(allrows) + len(prep.get("history", [])) <= 1024
    counts["receipts"] += len(allrows)
    counts["arm-seconds"] += arm["ns"] / 1e9
    counts["arms"] += 1
    for r in allrows:
        assert r["arm"] == key and type(r["ns"]) is int and r["ns"] > 0
        assert r["receipt"] == digest(no(r, "receipt"))
        if r["phase"] in ("setup", "teardown", "selection"):
            assert not r["entity"] and r["status"] == "ok"
            continue
        assert r["entity"] in panels[r["phase"]]
        chk(r["score"], observation(domain, r))
        counts["scored"] += 1
        if domain == "self":
            assert r["details"]["regime"] == REGIMES[panels[r["phase"]].index(r["entity"]) % 3]
    assert sel["root"] == digest(no(sel, "root"))
    split = next(i for i, r in enumerate(allrows) if r["phase"] in FINAL)
    assert sel["invoices"] == digest([r["receipt"] for r in allrows[:split]])
    assert sel["prepared"] == digest(prep)
    assert (
        allrows[split - 1]["phase"] == "selection"
        and allrows[split - 1]["method"] == arm["selected"]
    )
    held = allrows[split:-1]
    assert all(r["method"] == arm["selected"] for r in held)
    assert [(r["phase"], r["entity"], r["seed"]) for r in held] == [
        (stage, e, s) for stage in FINAL for e in panels[stage] for s in design["domain"]["seeds"]
    ]
    counts["held"] += len(held)
    history = prep.get("history", [])
    if domain == "self":
        assert prep["isolated"]
        if key == "prior":
            assert prep["wheel"] == release["prior_wheel"]
        if key not in ("prior", "adaptive"):
            assert (
                len(history) == 96
                and sum(x["usage"]["elapsed_ns"] for x in history) < allrows[0]["ns"]
            )
            for j, r in enumerate(history):
                assert r["run_id"] == panels["training"][53 + j // 4]
                assert (
                    r["step"] == j % 4
                    and r["choice"] == ["identity", "normalize", "negative", "centroid"][j % 4]
                )
                assert r["source"] == "development" and r["cost"] == 1
            if key != "frozen":
                assert prep["training_cost"] == 97
            counts["nested-history"] += len(history)
    if domain == "llm":
        assert prep["fit_ns"] > 0 and prep["training_tokens"] > 0 and prep["training_calls"] > 0
        model_calls = sum(r["details"].get("calls", 0) for r in allrows)
        assert model_calls <= 2048
        counts["local-model-calls"] += model_calls
        counts["model-tokens"] += sum(r["details"].get("tokens", 0) for r in allrows)
    pre = allrows[1 : split - 1]
    assert all(r["seed"] == design["domain"]["seeds"][0] and r["phase"] not in FINAL for r in pre)
    counters: Counter[tuple[str, int]] = Counter()

    def take(stage, method, entities, reported):
        measured = pre[: len(entities)]
        del pre[: len(entities)]
        assert [r["entity"] for r in measured] == entities
        assert all(r["method"] == method and r["phase"] == stage for r in measured)
        mean = st.fmean(r["score"] for r in measured)
        chk(reported, mean)
        return mean

    def gate(stage, method, r):
        ids = panels[stage]
        if stage in ("confirmation", "verification"):
            first = ids.index(pre[0]["entity"])
            assert first % 3 == 0 and not counters[stage, first]
            counters[stage, first] += 1
            ids = ids[first : first + 3]
        before = take(stage, "base", ids, r["baseline"])
        after = take(stage, method, ids, r["candidate"])
        chk(r["gain"], after - before)
        if abs(after - before) > 1e-11:
            assert r["qualified"] == bool(after > before and r["feasible"])
        counts["paired-gates"] += 1

    if "rounds" in sel:
        assert sel["spent"]["dollars"] == 0 and sel["spent"]["evaluations"] == len(pre)
        tested = [x["config"]["method"] for x in sel["rounds"]]
        assert len(set(tested)) == len(tested) and len(tested) <= 3 + int("probe" in tested)
        assert key != "without_invention" or "fusion" not in tested
        assert key != "without_information" or "expand" not in tested
        assert key != "without_routing" or "route" not in tested
        assert key != "without_diagnosis" or "probe" not in tested
        assert key != "without_diagnosis_invention" or not set(tested) & {"probe", "fusion"}
        for x in sel["rounds"]:
            method = x["config"]["method"]
            for stage, claim in [
                ("development", "search"),
                ("confirmation", "confirmation"),
                ("verification", "verification"),
            ]:
                if claim in x:
                    gate(stage, method, x[claim])
            if x["qualified"]:
                assert (
                    method != "probe"
                    and x["confirmation"]["qualified"]
                    and x["verification"]["qualified"]
                )
        if sel["audit"]:
            assert sel["candidate"] in [
                r["config"]["method"] for r in sel["rounds"] if r["qualified"]
            ]
            gate("audit", sel["candidate"], sel["audit"])
        accepted = bool(sel["audit"] and sel["candidate"] and sel["audit"]["qualified"])
        assert accepted == sel["verified"] and accepted != sel["declined"]
        assert arm["selected"] == (sel["candidate"] if accepted else "base")
    else:
        options = (
            [key]
            if domain == "self"
            else ["base"]
            if key == "incumbent"
            else DOMAINS[domain][int(key == "alternative")]
        )
        assert set(sel["development"]) == set(options)
        scores = [
            take("development", opt, panels["development"], sel["development"][opt])
            for opt in options
        ]
        assert arm["selected"] == options[scores.index(max(scores))]
        audit = take("audit", arm["selected"], panels["audit"], sel["audit_score"])
        assert sel["verified"] == (audit >= design["domain"]["target"])
    assert not pre
    return {(r["phase"], r["entity"], r["seed"]): r for r in held}


def check_arm(block, d, bill, goal, domain):
    n = len(block)
    times = [r["ns"] for r in block]
    hits = [r for r in block if hit(r, goal)]
    quality = st.fmean(r["score"] for r in block)
    check_dict(
        d,
        n=n,
        quality=quality,
        setup_seconds=bill,
        serving_seconds=inv(block),
        hit_count=len(hits),
        target_success=len(hits) / n,
        censored=n - len(hits),
        seconds_per_hit=(bill + inv(block)) / len(hits) if hits else None,
        mean_hit_seconds=bill + inv(hits) / len(hits) if hits else None,
        failed=sum(r["status"] != "ok" for r in block),
    )
    for h in HORIZONS:
        chk(d["net"][str(h)], quality - TARIFF * (bill / h + inv(block) / n))
    m = d["measures"]
    ok = [r["details"] for r in block if r["status"] == "ok"]
    check_dict(
        m,
        valid=len(ok),
        failures=n - len(ok),
        latency_p95_ns=p95(times),
        timeouts=sum(r["status"] == "timeout" for r in block),
    )
    means = [
        st.fmean(r["score"] for r in block if r["seed"] == seed)
        for seed in sorted({r["seed"] for r in block})
    ]
    chk(m["seed_sd"], st.stdev(means) if len(means) > 1 else None)
    if domain == "retrieval":
        check_dict(
            m,
            no_hits=sum(x["no_hit"] for x in ok) + n - len(ok),
            recall_10=sum(x["recall"] for x in ok) / n,
            query_p95_ns=p95([x["query_ns"] for x in ok]),
        )
    if domain == "llm":
        check_dict(
            m,
            tokens=sum(x["tokens"] for x in ok),
            model_calls=sum(x["calls"] for x in ok),
            escaped_to_full=sum(x["escalated"] for x in ok),
            tool_failures=sum(x["tool_failure"] for x in ok),
            model_p95_ns=p95([x["latency_ns"] for x in ok]),
        )
    if domain in ("math", "software"):
        times = list(chain(*(x["samples_ns"] for x in ok)))
        check_dict(m, repeated_batches=len(times), p95_ns=p95(times), median_ns=st.median(times))
        if domain == "software":
            check_dict(
                m,
                cold_p95_ns=p95([x["cold_ns"] for x in ok]),
                throughput_per_second=1e9 / st.fmean(times),
                peak_python_bytes=max(x["peak_python_bytes"] for x in ok),
            )
        else:
            check_dict(m, max_ulp=max(x["ulp"] for x in ok), elements=128 * len(ok))
    if domain == "operations":
        check_dict(
            m,
            feasible=len(ok) / n,
            valid_mean_makespan=st.fmean(x["objective"] for x in ok),
            valid_mean_gap=st.fmean(x["relative_gap"] for x in ok),
            valid_p95_ns=p95([x["solution_ns"] for x in ok]),
        )
    if domain == "ml":
        bins: defaultdict[int, float] = defaultdict(float)
        for x in ok:
            bins[min(9, int(x["confidence"] * 10))] += x["correct"] - x["confidence"]
        check_dict(
            m,
            calibration_error=sum(abs(x) for x in bins.values()) / len(ok),
            inference_p95_ns=p95([x["inference_ns"] for x in ok]),
        )
        for k, v in m["subgroups"].items():
            chk(v, st.fmean(not x["correct"] for x in ok if x["subgroup"] == k))
    if domain == "self":
        gen = [x["generations"] for x in ok]
        check_dict(
            m,
            forgotten=sum(g[0]["quality"] > g[-1]["quality"] for g in gen),
            recovered=sum(g[1]["quality"] < g[-1]["quality"] for g in gen),
            recovery_seconds=inv([g[-1] for g in gen]),
        )
        for i, stats in enumerate(m["generations"]):
            step = [g[i] for g in gen]
            check_dict(
                stats,
                quality=st.fmean(x["quality"] for x in step),
                verified=sum(x["verified_target"] for x in step),
                declined=sum(not x["passed"] for x in step),
                retained=sum(x["retained"] == "identity" for x in step),
                seconds=inv(step),
                qualification_seconds=sum(x["gate_ns"] for x in step) / 1e9,
            )


for name, design in protocol["studies"].items():
    raw = load(name + ".json.gz")
    domain = summary["domains"][name]
    d = design["domain"]
    assert (
        raw["study"]
        == domain["study"]
        == design["root"]
        == digest(no(design, "power", "exploratory", "low_power", "root"))
    )
    assert design["inputs"] == raw["inputs"]
    assert (
        raw["scope"] == SCOPE
        and raw["execution"] == release["root"]
        and not domain["exclusions"]
        and domain["status"] == "completed"
    )
    assert (
        design["family"] == CONTRASTS
        and design["alpha"] == 0.05
        and not (design["exploratory"] or design["low_power"])
    )
    n = d["groups"]
    margin = d["margin"]
    seeds = d["seeds"]
    goal = d["target"]
    boundary = t.isf(0.05 / (2 * CONTRASTS), n - 1)
    power = ncf.sf(boundary**2, 1, n - 1, n * (margin / d["planned_sd"]) ** 2)
    assert power >= 0.8 and abs(power - design["power"]) < 5.1e-9
    panels = panels_of(raw["strata"], name, design)
    trial = raw["arms"]
    assert set(trial) == set(design["arms"]) == set(domain["invoices"])
    assert domain["attempts"] == sum(len(a["attempts"]) for a in trial.values())
    locked = load(name + ".lock.json")
    assert locked == {k: v["selection"]["root"] for k, v in trial.items()}
    assert raw["locked"] == domain["locked"] == digest(locked)
    orders = [
        sorted(trial, key=lambda k: digest([design["root"], phase, e, s, k]))
        for phase in FINAL
        for e in panels[phase]
        for s in seeds
    ]
    assert digest(orders) == raw["order"]
    arms = {}
    bills = {}
    for key, arm in trial.items():
        arms[key] = reconcile(arm, panels, name, design)
        bills[key] = inv(r for r in arm["attempts"] if r["phase"] not in FINAL)
        invoice = domain["invoices"][key]
        check_dict(
            invoice,
            selected=arm["selected"],
            total_seconds=arm["ns"] / 1e9,
            operations=dict(Counter(r["phase"] for r in arm["attempts"])),
            preparation_seconds=arm["attempts"][0]["ns"] / 1e9,
            historical_seconds=sum(
                r["usage"]["elapsed_ns"] for r in arm["preparation"].get("history", [])
            )
            / 1e9,
            technical_failures=sum(r["status"] != "ok" for r in arm["attempts"]),
        )
        if name == "ml":
            for model, fit in arm["preparation"]["fits"].items():
                members = set(raw["strata"][model.split("/")[-1]]) & set(panels["training"])
                assert fit["root"] == digest(sorted(members)) and fit["ns"] > 0
    if name == "self":
        for x, a in arms["learner"].items():
            b = arms["adaptive"][x]
            for g, h in zip(a["details"]["generations"], b["details"]["generations"], strict=True):
                assert no(g, "ns", "gate_ns") == no(h, "ns", "gate_ns")
                assert h["policy"] == "adaptive"
                counts["matched-generations"] += 1
        for key in ("learner", "without_transfer"):
            assert trial[key]["selection"]["declined"] and trial[key]["selected"] == "base"
    print(name, "n", n, "power", round(power, 6), "attempts", domain["attempts"])
    for phase in FINAL:
        group = domain["panels"][phase]
        assert set(group) == (set(REGIMES) if name == "self" else {"all"})
        for regime, row in group.items():
            entities = (
                panels[phase] if regime == "all" else panels[phase][REGIMES.index(regime) :: 3]
            )
            assert len(entities) == row["n"] == n
            ids = [(phase, e, s) for e in entities for s in seeds]
            primary, control = (
                ("learner", "adaptive") if name == "self" else ("discovery", "expert")
            )
            assert (row["target"], row["control"]) == (primary, control)
            assert row["primary"] == row["comparisons"][control]["effect"]
            assert set(row["comparisons"]) == set(trial) - {primary}

            for key, receipts in arms.items():
                block = [receipts[x] for x in ids]
                card = row["arms"][key]
                check_arm(block, card, bills[key], goal, name)
                chk(card["checkpoints"]["cap"]["actual_seconds"], trial[key]["ns"] / 1e9)
                chk(
                    card["checkpoints"]["entry"]["quality"],
                    row["arms"]["adaptive" if name == "self" else "incumbent"]["quality"],
                )
                if key == primary:
                    continue
                counts["comparisons"] += 1
                comp = row["comparisons"][key]
                a = arms[primary]
                b = receipts
                values = aggregate(seeds, [a[x]["score"] - b[x]["score"] for x in ids])
                got = interval(
                    comp["effect"], values, margin, CONTRASTS if key == control else SECONDARY
                )
                hits = [hit(a[x], goal) - hit(b[x], goal) for x in ids]
                check_dict(
                    comp,
                    new_hits=hits.count(1),
                    lost_hits=hits.count(-1),
                    protected_failures=sum(
                        a[x]["status"] != "ok" and b[x]["status"] == "ok" for x in ids
                    ),
                )
                interval(
                    comp["target_effect"],
                    aggregate(seeds, hits),
                    0,
                    SECONDARY,
                )
                net = aggregate(
                    seeds,
                    [
                        (
                            (a[x]["score"] - TARIFF * a[x]["ns"] * 1e-9)
                            - (b[x]["score"] - TARIFF * b[x]["ns"] * 1e-9)
                        )
                        for x in ids
                    ],
                )
                ns = interval(comp["marginal_net"], net, 0, SECONDARY)
                setup = bills[primary] - bills[key]
                chk(comp["setup_delta_seconds"], setup)
                for h in HORIZONS:
                    for k, y in zip(("mean", "lower", "upper"), ns, strict=True):
                        chk(comp["net"][str(h)][k], y - TARIFF * setup / h)
                expected = None
                if ns[2] > ns[1] > 0:
                    expected = max(1, math.floor(TARIFF * setup / ns[1]) + 1)
                chk(comp["supported_crossover"], expected)
                if name == "self":
                    for stage, i in [("early", 0), ("late", -1)]:
                        interval(
                            comp[stage],
                            aggregate(
                                seeds,
                                [
                                    (
                                        a[x]["details"]["generations"][i]["quality"]
                                        - b[x]["details"]["generations"][i]["quality"]
                                    )
                                    for x in ids
                                ],
                            ),
                            margin,
                            SECONDARY,
                        )
                if key == control:
                    out = comp["effect"]["outcome"]
                    counts[out] += 1
                    print(
                        " ",
                        phase,
                        regime,
                        trial[primary]["selected"],
                        "vs",
                        trial[key]["selected"],
                        *(round(x, 6) for x in got),
                        out,
                        "hits",
                        row["arms"][primary]["hit_count"],
                        card["hit_count"],
                        "new/lost",
                        hits.count(1),
                        hits.count(-1),
                        "net-h1",
                        round(ns[0] - 0.01 * setup, 5),
                        "crossover",
                        expected,
                    )
            if name == "retrieval":
                terms = [
                    "discovery",
                    "without_diagnosis",
                    "without_invention",
                    "without_diagnosis_invention",
                ]
                interval(
                    row["interaction"],
                    aggregate(
                        seeds,
                        [
                            sum(
                                z * arms[k][x]["score"]
                                for k, z in zip(terms, [1, -1, -1, 1], strict=True)
                            )
                            for x in ids
                        ],
                    ),
                    margin,
                    SECONDARY,
                )
                labels = raw["topics"]
                assert digest(labels) == release["topic_root"]
                known = {labels.get(x) for k, v in panels.items() if k not in FINAL for x in v}
                partition: dict[str, list[tuple[str, str, int]]] = {
                    k: [] for k in ("seen", "unseen", "unmapped")
                }
                for x in ids:
                    partition[
                        "unmapped"
                        if x[1] not in labels
                        else "seen"
                        if labels[x[1]] in known
                        else "unseen"
                    ].append(x)
                for k, sub in partition.items():
                    assert row["topics"][k]["n"] == len(sub)
                    for method, stats in row["topics"][k]["arms"].items():
                        observations = [arms[method][x] for x in sub]
                        check_dict(
                            stats,
                            ndcg_10=st.fmean(r["score"] for r in observations),
                            recall_10=st.fmean(r["details"]["recall"] for r in observations),
                            no_hits=sum(r["details"]["no_hit"] for r in observations),
                        )
assert counts["receipts"] == 9987 and counts["held"] == 7664 and counts["arms"] == 49
assert counts["model-tokens"] == 9305 and counts["local-model-calls"] == 1657
assert counts["technical-failures"] == 0 and counts["matched-generations"] == 1152
assert counts["intervals"] == 374 and counts["comparisons"] == 104
assert (
    counts["benefit"] == 4
    and counts["practical equivalence"] == 6
    and counts["insufficient evidence"] == 8
)
print("Totals:", dict(counts))

if args.public_regression:
    # Compare the same decision rule across versions. These inputs have been
    # exposed and cannot provide a second independent generalization claim.
    prior = json.loads((PRIMARY / "summary.json").read_bytes())
    assert prior["protocol"] == summary["protocol"]
    comparison = json.loads((BASE.parent / "discovery-regression-comparison.json").read_bytes())
    assert (
        comparison["previous"] == prior["release"] and comparison["current"] == summary["release"]
    )
    differences = {}
    for domain_name, study in protocol["studies"].items():
        previous = prior["domains"][domain_name]["panels"]
        for phase_name, groups in summary["domains"][domain_name]["panels"].items():
            for regime_name, sample in groups.items():
                key = sample["target"]
                new = sample["arms"][key]
                old = previous[phase_name][regime_name]["arms"][key]
                loss = new["failed"] - old["failed"]
                change = new["quality"] - old["quality"]
                differences[f"{domain_name}/{phase_name}/{regime_name}"] = dict(
                    delta=change,
                    change_in_failures=loss,
                    regression=loss > 0 or change < -study["domain"]["margin"],
                )
    assert differences == comparison["changes"] and len(differences) == CONTRASTS
    assert sorted(k for k, v in differences.items() if v["regression"]) == sorted(
        comparison["regressions"]
    )
    print("Public regression checks", len(differences), "flagged", comparison["regressions"])
