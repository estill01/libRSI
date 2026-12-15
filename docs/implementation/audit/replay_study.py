"""Reconcile the candidate study and reconstruct digit predictions independently.

Uses the locked scipy and scikit-learn data distribution. Never imports libRSI,
the workload runner, the application implementations or a model provider.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import importlib.metadata as meta
import importlib.util
import json
import math
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Sequence
from functools import lru_cache
from pathlib import Path
from statistics import fmean
from typing import Any
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / "evidence"
ARCHIVE = EVIDENCE / "domains-267148e.zip"
SCORECARD = EVIDENCE / "domains-267148e.json"
PREDICTIONS = EVIDENCE / "digits-267148e.json.gz"
ZIP_PIN = "128cfbc8241f1d74b3388c4a6e31c38b6cc7644e760417e695fc98db03cd8d7a"
RUN_PIN = "08b67f6e71f85fe1c309e6334e8abdeda3e28403c925c09ff3f6bdda7429cd48"
RESULT_PIN = "3289d09802639ba34a81591fee17cc63288a156d6d2275b3fe1d9f58b0c4abd1"
CSV_PIN = "09f66e6debdee2cd2b5ae59e0d6abbb73fc2b0e0185d2e1957e9ebb51e23aa22"
LABEL_PIN = "231ded491c52cd1af5b41d99f97ca78ee66de8a7253721962cdb85722aecf438"

type Row = dict[str, Any]
type Image = tuple[float, ...]
type Sample = tuple[Image, int]
type Classify = Callable[[Image, str, str], int]


def check(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def match(path: Path, expected: str) -> None:
    check(
        hashlib.sha256(path.read_bytes()).hexdigest() == expected,
        f"unexpected bytes for {path.name}",
    )


def module(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    if spec is None or spec.loader is None:
        raise ImportError(name)
    target = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(target)
    return target


def unpack(root: Path) -> Row:
    """Pin the complete container before interpreting path names or contents."""
    match(ARCHIVE, ZIP_PIN)
    match(SCORECARD, RESULT_PIN)
    with ZipFile(ARCHIVE) as package:
        for member in package.infolist():
            path = root / member.filename
            check(
                path.resolve().is_relative_to(root.resolve()) and not member.is_dir(),
                "invalid member",
            )
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as dest:
                dest.write(package.read(member))
    receipt = root / "run.json"
    match(receipt, RUN_PIN)
    run: Row = json.loads(receipt.read_bytes())
    build = module("candidate")
    reviewed = build.reviewed()
    check(
        run["revision"] == reviewed["revision"]
        and run["source_archive_sha256"] == reviewed["archive"],
        "different source archive",
    )
    match(HERE / "repeat_domains.py", run["launcher_sha256"])
    match(HERE / "recheck_discovery.py", run["checker_sha256"])
    check(
        set(run["resources"]) == {"freeze", "run", "check"}
        and all(
            v["status"] == 0 and v["wall_seconds"] > 0 and v["cpu_seconds"] > 0
            for v in run["resources"].values()
        ),
        "incomplete study",
    )
    frozen = json.loads((root / "study/frozen.json").read_bytes())
    for key, value in frozen["sources"].items():
        match(HERE.parents[2] / key, value)
    return run


def images(audit: Any, raw: Row) -> dict[str, list[Sample]]:
    """Recreate groups by content from the packaged UCI image table."""
    distribution = meta.distribution("scikit-learn")
    check(distribution.version == "1.10.0", "use the frozen image distribution")
    source = Path(str(distribution.locate_file("sklearn/datasets/data/digits.csv.gz")))
    match(source, CSV_PIN)
    samples: dict[str, Sample] = {}
    with gzip.open(source, "rt", encoding="ascii") as table:
        for fields in csv.reader(table):
            pixels = tuple(map(float, fields[:-1]))
            check(len(pixels) == 64 and all(0 <= x <= 16 for x in pixels), "bad digit")
            samples.setdefault(audit.digest(pixels), (pixels, int(fields[-1])))
    ids = sorted(samples)
    groups = {}
    for offset in range(0, len(ids) - 5, 6):
        keys = ids[offset : offset + 6]
        groups[audit.digest(keys)] = [samples[k] for k in keys]
    check(
        audit.digest([groups, None]) == raw["inputs"]
        and list(groups) == raw["strata"]["uci-digits"],
        "different UCI streams",
    )
    return groups


def oracle(gallery: list[Sample]) -> Classify:
    """Scalar distances with first-neighbour tie resolution. No array or estimator API."""
    centers = []
    for label in range(10):
        rows = [x for x, y in gallery if y == label]
        centers.append((tuple(fmean(column) for column in zip(*rows, strict=True)), label))

    @lru_cache(maxsize=8192)
    def nearest(pixels: Image, style: str, method: str) -> int:
        check(
            style in {"stable", "novel", "reversal"}
            and method in {"normalize", "negative", "identity", "centroid"},
            "unknown digit transform",
        )
        if style == "novel":
            pixels = tuple(float(round(2 + v * 0.33)) for v in pixels)
        if style == "reversal":
            pixels = tuple(16 - v for v in pixels)
        if method == "negative":
            pixels = tuple(16 - v for v in pixels)
        elif method == "normalize":
            floor = min(pixels)
            span = max(1, max(pixels) - floor)
            pixels = tuple(16 * (v - floor) / span for v in pixels)
        pool = centers if method == "centroid" else gallery
        return min(pool, key=lambda pair: math.dist(pair[0], pixels))[1]

    return nearest


def outcomes(
    item: Row, style: str, calibration: Sequence[Sample], pair: Sequence[Sample], predict: Classify
) -> Row:
    """Recompute both probe scores, the gate and the previously unseen decision."""
    trials = item["attempts"]
    check(len(trials) == 2 and len(calibration) == 6 and len(pair) == 2, "incomplete search")
    attempts = {}
    for method, score in trials:
        predicted = [predict(pixels, style, method) for pixels, _ in calibration]
        correct = sum(a == b for a, (_, b) in zip(predicted, calibration, strict=True))
        check(score == correct / 6 and method not in attempts, "misreported or repeated probe")
        attempts[method] = predicted
    proposed = item["proposed"]
    check(
        (proposed, max(x[1] for x in trials)) in [tuple(t) for t in trials],
        "proposal lost on probes",
    )
    (first, y), (second, z) = pair
    gate = predict(first, style, proposed)
    method = proposed if gate == y else "identity"
    final = predict(second, style, method)
    check(item["passed"] is (gate == y) and item["retained"] == method, "wrong gate decision")
    check(
        item["quality"] == int(final == z)
        and item["verified_target"] is (gate == y and final == z),
        "wrong retained prediction",
    )
    return dict(
        probes=attempts,
        expected=[label for _, label in calibration],
        proposed=proposed,
        gate=[gate, y],
        retained=method,
        downstream=[final, z],
    )


def labels(folder: Path, procedure: Any, audit: Any) -> bytes:
    raw = audit.read(folder / "self.json.gz")
    design = audit.read(folder / "protocol.json")["studies"]["self"]
    panels = procedure.assignments(design, raw, audit)
    groups = images(audit, raw)
    training = [x for key in panels["training"] for x in groups[key]]
    predict = oracle(training[:270])
    probes = training[270:318]
    records = []
    for name, actor in raw["arms"].items():
        for row in actor["attempts"]:
            phase, entity, seed = row["phase"], row["entity"], row["seed"]
            if phase in {"setup", "selection", "teardown"}:
                continue
            if phase in ("qualification", "replication"):
                seed = int(audit.digest(["offline-v1", phase, seed])[:8], 16)
            data = row["details"]
            regime = ("stable", "novel", "reversal")[panels[phase].index(entity) % 3]
            check(
                data["stream_seed"] == seed and data["regime"] == regime and row["status"] == "ok",
                "invalid stream",
            )
            results = []
            for i, (style, g) in enumerate(
                zip(("stable", regime, "stable"), data["generations"], strict=True)
            ):
                check(g["generation"] == i, "generation mismatch")
                calibration = [probes[(seed + 6 * i + n) % len(probes)] for n in range(6)]
                results.append(
                    outcomes(g, style, calibration, groups[entity][2 * i : 2 * i + 2], predict)
                )
            check(
                row["score"] == fmean(x["downstream"][0] == x["downstream"][1] for x in results),
                "score mismatch",
            )
            records.append(
                dict(
                    arm=name,
                    phase=phase,
                    entity=entity,
                    seed=seed,
                    receipt=row["receipt"],
                    predictions=results,
                )
            )
    return json.dumps(records, sort_keys=True, separators=(",", ":")).encode()


def reconcile(*, export: Path | None = None) -> Row:
    if not __debug__:
        raise ValueError("enable assertions")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        unpack(root)
        procedures = module("repeat_domains")
        audit = procedures.checker()
        measured = procedures.reconcile(root, RUN_PIN, audit)
        check(json.loads(SCORECARD.read_bytes()) == measured, "changed scorecard")
        reconstructed = labels(root / "study", procedures, audit)
        if export:
            with export.open("xb") as dest:
                dest.write(gzip.compress(reconstructed, mtime=0))
        else:
            match(PREDICTIONS, LABEL_PIN)
            check(
                gzip.decompress(PREDICTIONS.read_bytes()) == reconstructed,
                "different reconstructed labels",
            )
        counts = Counter(r["phase"] for r in json.loads(reconstructed))
        return dict(
            outcomes=measured["outcomes"],
            counts=measured["counts"],
            digit_streams=dict(counts),
            generations=3 * sum(counts.values()),
            labels_sha256=hashlib.sha256(reconstructed).hexdigest(),
        )


if __name__ == "__main__":
    if not sys.flags.isolated:
        sys.exit("use python -IB")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="write new derived labels to an unused path")
    print(json.dumps(reconcile(export=parser.parse_args().export), sort_keys=True))
