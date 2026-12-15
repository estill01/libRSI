"""Remeasure the seven registered public panels from a trusted Git source archive.

See repeat-domains.md for offline preparation and interpretation. Use an isolated
Linux interpreter with the frozen dependencies and no installed libRSI. The
independent replay path never imports the optimizer or benchmark implementation.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import resource
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import Counter
from pathlib import Path
from statistics import fmean
from typing import Any

PRIOR = "7f6b8738886fdd7fdd4640c3708d2e82456b5c9d4b7370766f723ef0f1da7bd9"
CHECKER = "9a5a812562f19c5ce648c96369d241cb6763df6f725b99eb0b0cdc9b00aebc27"
REFERENCE = "docs/benchmarks/discovery"
PHASES = ("qualification", "replication")
REGIMES = ("stable", "novel", "reversal")
LIMITS = {"calls": 1024, "seconds": 180, "remote_calls": 0, "dollars": 0}
THREADS = ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS")
type Row = dict[str, Any]


def sha(file: Path) -> str:
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checker() -> Any:
    """Use the historical arithmetic functions without changing either archive pin."""
    path = Path(__file__).with_name("recheck_discovery.py")
    assert sha(path) == CHECKER, "Review a changed independent checker first"
    spec = importlib.util.spec_from_file_location("discovery_arithmetic", path)
    assert spec and spec.loader
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    return audit


def write(path: Path, data: Row) -> None:
    with path.open("x", encoding="utf-8") as stream:
        print(json.dumps(data, sort_keys=True, indent=2, allow_nan=False), file=stream)


def unpack(archive: Path, revision: str, target: Path) -> Row:
    """Stage only the authorized application, harness, lock and public study files."""
    assert re.fullmatch(r"[0-9a-f]{40}", revision)
    exact = {"uv.lock", "pyproject.toml", "benchmarks/__init__.py"}
    inventory = {}
    total = 0
    with tarfile.open(archive) as source:
        assert source.pax_headers.get("comment") == revision, "Unexpected source revision"
        for entry in source:
            name = entry.name
            if entry.isdir() or not (
                name in exact
                or name.startswith(("src/librsi/", "benchmarks/discovery/", REFERENCE + "/"))
            ):
                continue
            path = Path(name)
            total += entry.size
            assert entry.isfile() and total < 128 * 1024**2
            assert path.as_posix() == name and ".." not in path.parts and not path.is_absolute()
            stream = source.extractfile(entry)
            assert stream is not None
            (target / path).parent.mkdir(parents=True, exist_ok=True)
            with stream, (target / path).open("xb") as out:
                out.write(stream.read())
            if name in {"uv.lock", "pyproject.toml"} or (
                name.startswith(("src/librsi/", "benchmarks/discovery/"))
                and (
                    name.endswith(".py")
                    or (name.startswith("src/librsi/") and name.endswith(".json"))
                )
            ):
                inventory[name] = sha(target / path)
    return inventory


_START = """
from pathlib import Path
import runpy, sys
root = Path.cwd()
sys.path[:0] = [str(root / "src"), str(root)]
import librsi, benchmarks.discovery
assert Path(librsi.__file__).resolve() == root / "src/librsi/__init__.py"
assert Path(benchmarks.discovery.__file__).resolve() == root / "benchmarks/discovery/__init__.py"
runpy.run_module("benchmarks.discovery", run_name="__main__")
"""


def memory(pid: int) -> int:
    """Sample process-tree RSS on Linux. Shared pages can be counted more than once."""
    pages = 0
    for task in Path("/proc").iterdir():
        try:
            if task.name.isdigit() and os.getpgid(int(task.name)) == pid:
                pages += int((task / "statm").read_text().split()[1])
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return pages * os.sysconf("SC_PAGE_SIZE")


def launch(root: Path, output: Path, step: str, wheel: Path) -> Row:
    """No network or provider material is passed to the local job."""
    argv = ["--" + step, "--output", str(output / "study")]
    if step == "check":
        argv.extend(["--compare", REFERENCE])
    else:
        argv.extend(["--wheel", str(wheel), "--model-calls", "0", "--seed", "173902"])
    env = dict.fromkeys(THREADS, "1")
    env.update(
        HOME=str(root),
        TMPDIR=str(root),
        PATH=os.defpath,
        LANG="C.UTF-8",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        UV_OFFLINE="1",
    )
    start = time.monotonic()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    peak = 0
    with (
        (output / (step + ".log")).open("xb") as out,
        (output / (step + ".err")).open("xb") as err,
        subprocess.Popen(
            [sys.executable, "-IB", "-c", _START, *argv],
            cwd=root,
            env=env,
            stdout=out,
            stderr=err,
            start_new_session=True,
        ) as job,
    ):
        try:
            while job.poll() is None:
                peak = max(peak, memory(job.pid))
                if time.monotonic() - start > 900:
                    raise TimeoutError("System time limit. Retain this partial run.")
                try:
                    job.wait(timeout=0.1)
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            if job.poll() is None:
                os.killpg(job.pid, signal.SIGKILL)
            raise
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    result = dict(
        status=job.returncode,
        wall_seconds=time.monotonic() - start,
        cpu_seconds=(usage.ru_utime + usage.ru_stime) - (before.ru_utime + before.ru_stime),
        sampled_tree_rss_bytes=peak,
    )
    if job.returncode and not (step == "check" and job.returncode == 1):
        raise RuntimeError(
            f"{step} stopped. Retain this output and inspect {step}.err and {step}.log"
        )
    return result


def contents(folder: Path) -> Row:
    return {
        p.relative_to(folder).as_posix(): sha(p)
        for p in folder.rglob("*")
        if p.is_file() and p != folder / "manifest.json"
    }


def verify_study(folder: Path, expected: str, audit: Any) -> Row:
    manifest = folder / "manifest.json"
    assert sha(manifest) == expected and contents(folder) == audit.read(manifest)
    return audit.read(folder / "summary.json")


def frozen(folder: Path, audit: Any) -> Row:
    release = audit.read(folder / "frozen.json")
    protocol = audit.read(folder / "protocol.json")
    assert audit.digest(audit.omit(protocol, "root")) == protocol["root"] == audit.PROTOCOL
    assert release["protocol"] == protocol["root"] and not release["unavailable"]
    assert release["seed"] == 173902 and release["scope"] == "public-regression"
    assert release["measurement_version"] == 2 and release["prior_wheel"] == PRIOR
    assert release["limits"] == LIMITS and release["host"]["threads"] == dict.fromkeys(THREADS, "1")
    assert audit.digest(audit.omit(release, "root")) == release["root"]
    assert audit.digest(release["sources"]) == release["release"]
    assert release["inputs"] == contents(folder / "inputs")
    assert set(protocol["studies"]) == audit.DOMAINS
    return release


def assignments(design: Row, raw: Row, audit: Any) -> Row:
    """Recover disjoint identities from the original precommitted rank rule."""
    domain = raw["domain"]
    strata = raw["strata"]
    selected: Row = {
        phase: []
        for phase in ("development", "confirmation", "verification", "audit", *PHASES, "training")
    }
    for i, (key, units) in enumerate(sorted(strata.items())):
        order = sorted(units, key=lambda x: audit.digest([173902, domain, key, x]))
        for phase, ids in selected.items():
            share, remainder = divmod(design["panels"][phase]["n"], len(strata))
            count = len(order) if phase == "training" else share + (i < remainder)
            ids.extend(order[:count])
            order = order[count:]
    combined = [k for seq in selected.values() for k in seq]
    assert len(set(combined)) == len(combined)
    for phase, ids in selected.items():
        assert design["panels"][phase] == dict(n=len(ids), sha256=audit.digest(ids))
    return selected


def charges(actor: Row, bill: Row, audit: Any) -> int:
    """Reconcile total and component prices, including nested learning work only once."""
    attempts = actor["attempts"]
    preparation = actor["preparation"]
    decisions = actor["selection"]
    history = preparation.get("history", [])
    assert actor["limits"] == LIMITS
    assert len(attempts) == actor["calls"] and len(attempts) + len(history) <= LIMITS["calls"]
    assert bill["operations"] == dict(Counter(r["phase"] for r in attempts))
    assert all(bill["operations"][k] == 1 for k in ("setup", "selection", "teardown"))
    assert bill["technical_failures"] == sum(r["status"] != "ok" for r in attempts)
    assert bill["declined"] == decisions["declined"] and actor["selected"] == bill["selected"]
    assert bill["qualification_failures"] == sum(
        not d["qualified"] for d in decisions.get("rounds", ()) if d["method"] != "probe"
    )
    assert bill["history_trials"] == len(history)
    costs = dict(
        total=sum(r["ns"] for r in attempts),
        preparation=attempts[0]["ns"],
        historical=sum(r["usage"]["elapsed_ns"] for r in history),
        fit=preparation.get("fit_ns", 0)
        + sum(r["ns"] for r in preparation.get("fits", {}).values()),
        build=sum(r["elapsed_ns"] for r in preparation.get("builds", {}).values()),
        compile=preparation.get("compile_ns", 0),
        bm25_index=preparation.get("bm25_index_ns", 0),
        char_index=preparation.get("character_index_ns", 0),
    )
    assert actor["ns"] == costs["total"] <= LIMITS["seconds"] * 10**9
    for part, ns in costs.items():
        audit.same(ns * 1e-9, bill[part + "_seconds"])
    if "model" in preparation:
        for key in ("calls", "tokens"):
            assert bill["inference_" + key] == sum(r["details"].get(key, 0) for r in attempts)
        assert 0 < bill["inference_calls"] <= 2 * LIMITS["calls"]
    return costs["total"]


def recoveries(rows: list[Row], summary: Row, audit: Any) -> None:
    """A lost target counts even when it has not returned by the last generation."""
    runs = [r["details"]["generations"] for r in rows if r["status"] == "ok"]
    if not runs:
        return
    losses = [g for g in runs if g[0]["verified_target"] and not g[1]["verified_target"]]
    recovered = [g for g in losses if g[2]["verified_target"]]
    spent = sum(g[2]["ns"] for g in losses)
    successes = sum(g[2]["ns"] for g in recovered)
    assert (
        len(losses)
        == summary["lost_targets"]
        == summary["recovered"] + summary["recovery_censored"]
    )
    assert summary["recovered"] == len(recovered)
    audit.same(spent * 1e-9, summary["recovery_seconds"])
    audit.same(successes * 1e-9, summary["successful_recovery_seconds"])
    audit.same((spent - successes) * 1e-9, summary["censored_recovery_seconds"])
    audit.same((spent - sum(g[0]["ns"] for g in losses)) * 1e-9, summary["recovery_delta_seconds"])
    if recovered:
        audit.same(spent * 1e-9 / len(recovered), summary["seconds_per_recovery"])
    else:
        assert summary["seconds_per_recovery"] is None
    for i, generation in enumerate(summary["generations"]):
        audit.same(fmean(g[i]["quality"] for g in runs), generation["quality"])
        audit.same(sum(g[i]["gate_ns"] for g in runs) * 1e-9, generation["qualification_seconds"])
        audit.same(sum(g[i]["ns"] for g in runs) * 1e-9, generation["seconds"])
        assert sum(g[i]["verified_target"] for g in runs) == generation["verified"]
        assert sum(len(g[i]["attempts"]) for g in runs) == generation["search_calls"]


def domain_result(
    folder: Path, plan: Row, report: Row, jobs: Row, counts: Counter[str], audit: Any
) -> Row:
    """Derive arm, regime and paired comparisons using the separate arithmetic implementation."""
    design = plan["domain"]
    name = design["domain"]
    target, control = ("learner", "adaptive") if name == "self" else ("discovery", "expert")
    raw = audit.read(folder / (name + ".json.gz"))
    data = report["domains"][name]
    assert (
        data["status"] == "completed" and not data["exclusions"] and not raw.get("demonstrations")
    )
    assert data["evidence"] == ("fresh-local-model" if name == "llm" else "offline")
    assert (
        raw["domain"] == name
        and raw["inputs"] == plan["inputs"]
        and raw["measurement_version"] == 2
    )
    assert raw["study"] == data["study"] == plan["root"]
    assert raw["scope"] == report["scope"] and raw["execution"] == report["execution"]
    keys = assignments(plan, raw, audit)
    locks = audit.read(folder / (name + ".lock.json"))
    assert set(locks) == set(raw["arms"]) == set(data["invoices"]) == set(plan["arms"])
    assert audit.digest(locks) == raw["locked"] == data["locked"]
    expected = [(p, k, s) for p in PHASES for k in keys[p] for s in design["seeds"]]

    def arm_order(p: str, k: str, s: int) -> list[str]:
        return sorted(locks, key=lambda a: audit.digest([plan["root"], p, k, s, a]))

    order = [arm_order(p, k, s) for p, k, s in expected]
    assert audit.digest(order) == raw["order"]
    costs = {}
    setup = {}
    held: Row = {}
    for arm, actor in raw["arms"].items():
        choice = actor["selection"]
        prep = actor["preparation"]
        assert actor["name"] == arm and actor["access"] == audit.digest(keys)
        assert audit.digest(audit.omit(choice, "root")) == choice["root"] == locks[arm]
        assert choice["prepared"] == audit.digest(prep)
        assert prep["training_root"] == audit.digest(sorted(keys["training"]))
        if arm == "prior":
            assert prep["wheel"] == PRIOR
        rows = actor["attempts"]
        assert rows[0]["phase"] == "setup" and rows[-1]["phase"] == "teardown"
        assert rows[0]["details"]["training"] == audit.digest(keys["training"])
        costs[arm] = charges(actor, data["invoices"][arm], audit)
        setup[arm] = sum(r["ns"] for r in rows if r["phase"] not in PHASES) * 1e-9
        counts["arms"] += 1
        counts["attempts"] += len(rows)
        seen: list[tuple[str, str, int]] = []
        held[arm] = {}
        for row in rows:
            assert row["receipt"] == audit.digest(audit.omit(row, "receipt"))
            assert row["origin"] == "measurement" and row["arm"] == arm and row["ns"] > 0
            phase, entity, seed = row["phase"], row["entity"], row["seed"]
            if phase in ("setup", "selection", "teardown"):
                assert not entity and row["status"] == "ok"
                continue
            assert entity in keys[phase] and phase != "training"
            audit.same(audit.score(row, name, jobs), row["score"])
            if phase not in PHASES:
                assert not seen and seed == design["seeds"][0]
                continue
            assert row["method"] == actor["selected"]
            if row["status"] == "ok":
                assert row["details"]["stream_seed"] == int(
                    audit.digest(["offline-v1", phase, seed])[:8], 16
                )
            seen.append((phase, entity, seed))
            held[arm][phase, entity, seed] = row
            counts["held_out"] += 1
            counts["held_out_failures"] += int(row["status"] != "ok")
        assert seen == expected
    assert sum(actor["calls"] for actor in raw["arms"].values()) == data["attempts"]

    primary = {}
    regimes = REGIMES if name == "self" else ("all",)
    assert set(data["panels"]) == set(PHASES)
    for phase in PHASES:
        assert set(data["panels"][phase]) == set(regimes)
        for offset, regime in enumerate(regimes):
            panel = data["panels"][phase][regime]
            assert panel["target"] == target and panel["control"] == control
            assert panel["arms"].keys() == locks.keys() and panel[
                "comparisons"
            ].keys() == locks.keys() - {target}
            # Group by assignment even for failed observations without any diagnostic details.
            ids = [(k, s) for k in keys[phase][offset :: len(regimes)] for s in design["seeds"]]
            arms = {arm: {(k, s): rows[phase, k, s] for k, s in ids} for arm, rows in held.items()}
            for arm, observations in arms.items():
                summary = panel["arms"][arm]
                counts["arm_panels"] += 1
                assert summary["n"] == len(observations) == design["groups"] * len(design["seeds"])
                audit.check_arm(observations, summary, setup[arm], design["target"])
                if name == "self":
                    assert all(
                        r["status"] != "ok" or r["details"]["regime"] == regime
                        for r in observations.values()
                    )
                    recoveries(list(observations.values()), summary["measures"], audit)
                if arm == target:
                    continue
                pair = panel["comparisons"][arm]
                assert set(pair["net"]) == {"1", "32", "512"}
                result = audit.contrast(
                    arms[target],
                    observations,
                    pair,
                    setup[target] - setup[arm],
                    design,
                    arm == control,
                )
                counts["contrasts"] += 1
                if arm == control:
                    assert panel["primary"] == pair["effect"]
                    counts["primary"] += 1
                    primary[phase + "/" + regime] = result
            if name == "retrieval":
                signs = {
                    target: 1,
                    "without_diagnosis": -1,
                    "without_invention": -1,
                    "without_diagnosis_invention": 1,
                }
                changes = {
                    key: sum(arms[a][key]["score"] * v for a, v in signs.items()) for key in ids
                }
                audit.effect(
                    changes,
                    panel["interaction"],
                    design["groups"],
                    design["margin"],
                    audit.SECONDARY,
                )
    return dict(
        primary=primary,
        target=target,
        comparator=control,
        billed_nanoseconds=costs,
        retained={k: v["selected"] for k, v in raw["arms"].items()},
        declined=raw["arms"][target]["selection"]["declined"],
    )


def reconcile(output: Path, pin: str, audit: Any) -> Row:
    """Read only the retained rows, the externally pinned receipt and registered rules."""
    receipt = output / "run.json"
    assert sha(receipt) == pin, "Unexpected run receipt"
    record = audit.read(receipt)
    assert record["prior_sha256"] == PRIOR and record["checker_sha256"] == CHECKER
    assert record["reference_sha256"] == audit.ARCHIVES["benchmarks/discovery"]
    for name, expected in record["logs"].items():
        assert sha(output / name) == expected
    folder = output / "study"
    report = verify_study(folder, record["manifest_sha256"], audit)
    release = frozen(folder, audit)
    assert report["scope"] == "public-regression" and report["field"] == "not-run"
    assert report["measurement_version"] == 2 and report["complete"]
    assert report["execution"] == release["root"] == record["execution"]
    assert report["release"] == record["source_root"] == release["release"]
    assert report["protocol"] == audit.PROTOCOL and set(report["domains"]) == audit.DOMAINS
    jobs = audit.read(folder / "inputs/jobshop.json.gz")
    protocol = audit.read(folder / "protocol.json")
    counts: Counter[str] = Counter()
    domains = {
        name: domain_result(folder, plan, report, jobs, counts, audit)
        for name, plan in protocol["studies"].items()
    }
    assert counts["arms"] == 49 and counts["held_out"] == 7664 and counts["primary"] == 18
    assert counts["contrasts"] == 104 and counts["arm_panels"] == 122
    compare = audit.read(output / "check.log")
    assert compare["current"] == release["release"] and len(compare["changes"]) == 18
    flagged = {k for k, v in compare["changes"].items() if v["regression"]}
    assert set(compare["regressions"]) == flagged
    return dict(
        receipt_sha256=pin,
        scope=report["scope"],
        revision=record["revision"],
        release=report["release"],
        protocol=report["protocol"],
        counts=dict(counts),
        billed_seconds=sum(sum(d["billed_nanoseconds"].values()) for d in domains.values()) * 1e-9,
        outcomes=dict(
            Counter(p["outcome"] for d in domains.values() for p in d["primary"].values())
        ),
        regressions=compare["regressions"],
        domains=domains,
        limit="Repeated public panels. No independent population sample, unobserved execution attestation or field effect.",
    )


def measure(source: Path, revision: str, wheel: Path, output: Path, audit: Any) -> str:
    """Run exactly once into a new destination. Keep failed and partial output."""
    assert sha(wheel) == PRIOR, "Wrong comparator wheel"
    assert importlib.util.find_spec("librsi") is None, "Use a dependencies-only environment"
    source_pin = sha(source)
    reference = audit.ARCHIVES["benchmarks/discovery"]
    with tempfile.TemporaryDirectory(prefix="librsi-seven-") as work:
        root = Path(work)
        inventory = unpack(source, revision, root)
        previous = root / REFERENCE
        baseline = verify_study(previous, reference, audit)
        assert baseline["complete"] and baseline["protocol"] == audit.PROTOCOL
        output.mkdir(parents=True, exist_ok=False)
        phases = {"freeze": launch(root, output, "freeze", wheel)}
        folder = output / "study"
        release = frozen(folder, audit)
        assert release["sources"] == inventory
        assert release["inputs"] == contents(previous / "inputs")
        assert audit.read(folder / "protocol.json") == audit.read(previous / "protocol.json")
        assert sha(wheel) == PRIOR and sha(source) == source_pin
        phases["run"] = launch(root, output, "run", wheel)
        phases["check"] = launch(root, output, "check", wheel)
        report = audit.read(output / "check.log")
        assert report["previous"] == baseline["release"] and report["current"] == release["release"]
        assert phases["check"]["status"] == int(bool(report["regressions"]))
        assert frozen(folder, audit) == release
        assert all(sha(root / name) == h for name, h in inventory.items())
        assert sha(wheel) == PRIOR and sha(source) == source_pin
    receipt = output / "run.json"
    write(
        receipt,
        dict(
            revision=revision,
            source_archive_sha256=source_pin,
            prior_sha256=PRIOR,
            source_root=release["release"],
            execution=release["root"],
            resources=phases,
            checker_sha256=CHECKER,
            launcher_sha256=sha(Path(__file__)),
            reference_sha256=reference,
            manifest_sha256=sha(folder / "manifest.json"),
            logs={p.name: sha(p) for p in output.iterdir() if p.is_file()},
        ),
    )
    return sha(receipt)


def main() -> int:
    if not __debug__ or not sys.flags.isolated:
        sys.exit("Use python -IB with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--run", action="store_true")
    action.add_argument("--check", metavar="RUN_JSON_SHA256")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, help="Trusted git archive --format=tar")
    parser.add_argument("--revision", help="Full exported Git commit ID")
    parser.add_argument("--prior-wheel", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    output = args.output.resolve()
    audit = checker()
    if args.run:
        if not (args.source and args.revision and args.prior_wheel):
            parser.error("Supply --source, --revision and --prior-wheel to run")
        pin = measure(
            args.source.resolve(), args.revision, args.prior_wheel.resolve(), output, audit
        )
        print(f"Retain run.json SHA256 {pin}", file=sys.stderr)
    else:
        pin = args.check
    result = reconcile(output, pin, audit)
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
    return int(bool(result["regressions"]))


if __name__ == "__main__":
    sys.exit(main())
