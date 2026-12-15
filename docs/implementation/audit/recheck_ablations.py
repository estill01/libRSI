"""Independently reconcile the archived switch experiment with the standard library.

Reconstruct the cases and host decisions. Treat the learned proposals, solver
records, optimizer work counts and timings as observations. The separate
benchmark replay reruns the original scientific implementations.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
from collections.abc import Sequence
from functools import cache
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random
from statistics import fmean, stdev
from typing import Any

type Row = dict[str, Any]
ARCHIVE = Path(__file__).resolve().parent / "evidence/ablation-switches.json.gz"
SHA256 = "ff37c4c765c7b44bb5443065587c68379750d199a01b7325c7684abc37623494"
SEARCH = ("quadratic", "polynomial", "tpe", "hybrid", "constraint")
CELLS = (*SEARCH, "reduction", "rewrite", "proof-safe", "proof-hole", "proxy")
LABELS = tuple(f"registered-{i}" for i in range(8))
ARMS = ("off", "on", "masked")
STAGES = ("development", "validation", "verification", "ordinary", "novel")
VERSION = "switches-v1"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def digest(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode()).hexdigest()


def rng(label: str, role: str) -> Random:
    return Random(int(sha256(f"{VERSION}/{label}/{role}".encode()).hexdigest()[:8], 16))


@cache
def critical(n: int, comparisons: int) -> float:
    """Integrate Student's density via t = sqrt(df) tan(theta), then bisect.

    For these odd degrees of freedom the integral of cos(theta)**(df-1)
    reduces to the integral of one in finitely many integration-by-parts steps.
    """
    df = n - 1
    require(df in (7, 15), "unexpected sample size")
    scale = math.gamma(n / 2) / (math.sqrt(math.pi) * math.gamma(df / 2))
    low, high = 0.0, 32.0
    for _ in range(64):
        x = (low + high) / 2
        theta = math.atan(x / math.sqrt(df))
        integral = theta
        for m in range(2, df, 2):
            integral = (math.sin(theta) * math.cos(theta) ** (m - 1) + (m - 1) * integral) / m
        if 0.5 + scale * integral < 1 - 0.025 / comparisons:
            low = x
        else:
            high = x
    return low


def inputs(cell: str, label: str) -> dict[str, list[tuple[Any, ...]]]:
    gen = rng(label, "coefficients")
    u, v = gen.randint(5, 27), gen.randint(5, 27)
    k = rng(label, "offset").randint(2, 17)
    picked = iter(rng(label, "inputs").sample(range(65536 if cell in SEARCH else 4096), 80))
    result: dict[str, list[tuple[Any, ...]]] = {}
    for stage in STAGES:
        novel = stage == "novel"
        noise = rng(label, stage)
        batch: list[tuple[Any, ...]] = []
        for i in range(16):
            index = next(picked)
            if cell in SEARCH:
                a, b = divmod(index, 256)
                label_value = (32 - u) * a + (32 - v) * b if novel else u * a + v * b
                batch.append((a, b, label_value + noise.randint(-16, 16)))
            elif cell == "reduction":
                batch.append((index / 2048 if novel else 3 + 5 * index / 4096,))
            elif cell == "proxy":
                p = noise.random()
                chance = 0.1 + 0.8 * p
                batch.append((p, 1 - p, noise.random() < (1 - chance if novel else chance)))
            else:
                x = k if novel and i == 0 else index + (10000 if novel else 20)
                batch.append((x,))
        result[stage] = batch
    return result


def development(row: Row) -> tuple[list[Row], int, int, int]:
    """Rebuild the candidate menu, setup bill and host proposal count."""
    cell, label, arm, log = (row[k] for k in ("cell", "label", "arm", "log"))
    acquired = arm != "off"
    enabled = arm == "on"
    points: list[Row] = [{"x": 0, "y": 0}]
    setup = fitting = proposals = 0
    if cell in SEARCH:
        warm = 0 if cell == "constraint" else 8
        for phase, limit in (("warm", warm), ("fallback", 1)):
            draws = 0
            if acquired and phase == "fallback":
                require(log["collision"] is (log["acquired"] in points), "collision mismatch")
            if (
                phase == "fallback"
                and enabled
                and log["acquired"] is not None
                and log["acquired"] not in points
            ):
                points.append(log["acquired"])
                limit = 0
            for i in range(32):
                if not limit:
                    break
                gen = rng(label, f"{phase}-{i}")
                p = {"x": gen.randrange(33), "y": gen.randrange(33)}
                draws += 1
                if p not in points and (cell != "constraint" or p["x"] + 2 * p["y"] == 48):
                    points.append(p)
                    limit -= 1
            require(
                draws == log["attempts" if phase == "warm" else "draws"], "incorrect draw count"
            )
            proposals += draws
        setup = int(acquired)
        if acquired and cell == "polynomial":
            # Eight observations times three linear and six quadratic terms.
            # One optimizer call charges the value and its two partials.
            require(
                log["fit"] == 72 and log["optimizer"] % 3 == 0 and log["optimizer"] >= 0, "fit bill"
            )
            setup += 72 + log["optimizer"]
    elif cell == "reduction":
        if acquired:
            require(
                log["status"] == "verified" and log["acquired"]["y"]["values"] == [0],
                "bad reduction",
            )
        grid = [dict(x=x, y=y) for x, y in product(range(9), range(1 if enabled else 9))]
        points.extend(rng(label, "grid").sample(grid[1:], 6))
        proposals = len(grid)
        setup = (
            2 * (6 + 4 + 1) * int(acquired)
        )  # Proof and replay of the six-to-four operation change.
    elif cell == "proxy":
        if acquired:
            rule = log["acquired"]
            require(
                log["status"] == "qualified"
                and log["candidates"] == 4
                and log["qualified"] == 2
                and rule["name"] == "fit:signal"
                and math.isclose(rule["intercept"], 0.1)
                and math.isclose(rule["weights"]["signal"], 0.8),
                "unexpected proxy",
            )
            fitting, setup = 2 + 4 + 2, 16 + 16 + 64
        prior = dict(name="legacy", intercept=0.0, weights={"legacy": 1.0})
        points = [
            {"constant": 0},
            {k: v for k, v in log["acquired"].items() if k != "version"} if enabled else prior,
        ]
    else:
        k = rng(label, "offset").randint(2, 17)
        points = [{"source": f"x*x + {2 * k}*x + {k * k} + x-x + x-x"}]
        if cell == "rewrite":
            if enabled:
                points.append({"source": f"(x + {k})**2"})
            setup = 8 * int(acquired)
        else:
            hole = cell == "proof-hole"
            code = f"(x+{k})**2" + (f"*(x-{k})/(x-{k})" if hole else "")
            points.append({"source": code})
            if acquired:
                require(
                    log["status"] == ("counterexample" if hole else "verified")
                    and log["witness"] == ({"x": f"{k}.0"} if hole else {}),
                    "proof verdict",
                )
                setup = 15 if hole else 11
    return points, fitting, setup, proposals


def batch_scores(
    cell: str, label: str, c: Row, cases: Sequence[tuple[Any, ...]]
) -> tuple[Row, int]:
    errors: list[int] = []
    unit = 1
    if cell in SEARCH:
        x, y = c["x"], c["y"]
        require(all(type(k) is int and 0 <= k <= 32 for k in (x, y)), "bad numerical point")
        require(cell != "constraint" or x + 2 * y == 48 or x == y == 0, "illegal candidate")
        values = [1 - (target - a * x - b * y) ** 2 / 2**28 for a, b, target in cases]
    elif cell == "reduction":
        unit = 6
        values = [1 - (z - c["x"]) ** 2 / 64 for (z,) in cases]
    elif cell == "proxy":
        # Qualified prediction 0.1 + 0.8*p crosses the threshold at p=0.5.
        values = []
        for p, legacy, answer in cases:
            action = False if "constant" in c else (legacy if c["name"] == "legacy" else p) >= 0.5
            values.append(float(action == answer))
    else:
        unit = 8 if c["source"].startswith("x*x") else 6 if "/" in c["source"] else 2
        values = [1 - unit / 100] * 16
        pole = rng(label, "offset").randint(2, 17)
        if unit == 6:
            for i, (x,) in enumerate(cases):
                if x == pole:
                    errors.append(i)
                    values[i] = 0.0
    return dict(config=c, scores=values, errors=errors), unit * 16


def verify_arm(row: Row) -> tuple[int, Row]:
    cell, label = row["cell"], row["label"]
    menu, fitting, setup, proposals = development(row)
    require(
        row["setup"] == dict(evaluations=fitting, compute_units=setup)
        and row["proposals"] == dict(evaluations=0, compute_units=proposals),
        "acquisition costs",
    )
    work = setup + proposals
    count = 0
    splits = {}
    seen: set[str] = set()
    seals = {}
    exposures = []
    outcomes: Row = {}
    winner = menu[0]
    for stage, cases in inputs(cell, label).items():
        dev = stage == "development"
        keys = [digest(case[:-1] if cell in SEARCH or cell == "proxy" else case) for case in cases]
        require(len(set(keys)) == 16 and seen.isdisjoint(keys), "reused input")
        seen.update(keys)
        split = dict(ids=keys, payloads=keys, protected=not dev, families=[])
        splits[stage] = split
        require(row["cohorts"][stage] == digest([stage, split]), "cohort identity")
        choices = menu if dev else ([menu[0]] if winner == menu[0] else [menu[0], winner])
        if not dev:
            seals[stage] = [digest([VERSION, cell]), *sorted(map(digest, choices))]
        exposures.append(
            dict(
                stage=stage,
                recipient="host" if dev else "direct",
                purpose="development" if dev else "assessment",
            )
        )
        batches = []
        for p in choices:
            batch, units = batch_scores(cell, label, p, cases)
            batches.append(batch)
            work += units
            count += 1
        recorded = row["trace"] if dev else row["assessments"][stage]
        require(recorded == batches, f"measurement mismatch on {cell} {label} {stage}")
        if dev:
            means = [fmean(b["scores"]) for b in batches]
            index = max(range(1, len(menu)), key=means.__getitem__, default=0)
            winner = menu[index]
            improved = means[index] > means[0]
        else:
            outcomes[stage] = [
                b - a for a, b in zip(batches[0]["scores"], batches[-1]["scores"], strict=True)
            ]
    require(
        row["evidence"] == digest(dict(version=1, splits=splits, seals=seals, exposures=exposures)),
        "exposure or candidate binding",
    )
    require(
        row["usage"] == dict(evaluations=count + fitting, compute_units=work)
        and count + fitting <= 32
        and work <= 4096,
        "total invoice",
    )
    assessment = outcomes["validation"]
    allowed = cell != "proof-hole" or row["arm"] != "on"
    passed = improved and allowed and fmean(assessment) > critical(16, 1) * stdev(assessment) / 4
    undo = passed and sum(outcomes["verification"]) < 0
    used = passed and not undo
    require(
        row["candidate"] == winner
        and row["accepted"] is passed
        and row["rollback"] is undo
        and row["retained"] == (winner if used else menu[0]),
        "incorrect retention",
    )
    return 16 * count, {s: fmean(outcomes[s]) if used else 0.0 for s in STAGES[-2:]}


def close(actual: float, expected: float, name: str) -> None:
    require(
        type(actual) in (float, int) and math.isclose(actual, expected, rel_tol=0, abs_tol=1e-10),
        f"incorrect {name}",
    )


def reconcile(data: Row) -> tuple[int, int, int]:
    keys = [
        (cell, label, ARMS[(i + j) % 3])
        for cell in CELLS
        for i, label in enumerate(LABELS)
        for j in range(3)
    ]
    rows = data["records"]
    plan = data["plan"]
    require(
        plan["version"] == VERSION
        and plan["size"] == 16
        and tuple(plan["labels"]) == LABELS
        and tuple(plan["cells"]) == CELLS
        and tuple(plan["arms"]) == ARMS
        and tuple(plan["stages"]) == STAGES,
        "changed plan",
    )
    require(
        [(r["cell"], r["label"], r["arm"]) for r in rows] == keys, "missing or changed assignment"
    )
    counted = 0
    records = dict(zip(keys, rows, strict=True))
    scores: dict[tuple[str, str, str], Row] = {}
    for key, row in zip(keys, rows, strict=True):
        n, scores[key] = verify_arm(row)
        counted += n
    for cell, label in product(CELLS, LABELS):
        off, on, mask = (records[cell, label, a] for a in ARMS)
        require(
            off["trace"] == mask["trace"] and off["assessments"] == mask["assessments"],
            "masked observations changed",
        )
        require(
            on["setup"] == mask["setup"]
            and {k: v for k, v in on["log"].items() if k != "draws"}
            == {k: v for k, v in mask["log"].items() if k != "draws"},
            "different acquisition",
        )
    effects = 0
    for cell, stage in product(CELLS, STAGES[-2:]):
        report = data["summary"][cell][stage]
        cost = {}
        elapsed = {}
        for arm in ARMS:
            values = [scores[cell, label, arm][stage] for label in LABELS]
            selected = [records[cell, label, arm] for label in LABELS]
            close(report["gain"][arm], fmean(values), "gain")
            close(report["losses"][arm], sum(x < 0 for x in values), "regressions")
            failures = sum(
                len(row["assessments"][stage][-1]["errors"])
                for row in selected
                if row["accepted"] and not row["rollback"]
            )
            close(report["failures"][arm], failures, "retained errors")
            cost[arm] = fmean(
                r["usage"]["evaluations"] / 2000 + r["usage"]["compute_units"] / 1_000_000
                for r in selected
            )
            elapsed[arm] = fmean(r["cpu_ns"] for r in selected) / 1e9
        diffs = [
            scores[cell, label, "on"][stage] - scores[cell, label, "off"][stage] for label in LABELS
        ]
        estimate = fmean(diffs)
        radius = critical(8, 20) * stdev(diffs) / math.sqrt(8)
        extra = cost["on"] - cost["off"]
        close(report["priced"], estimate - extra, "priced effect")
        close(report["double_price"], estimate - 2 * extra, "double-priced effect")
        close(
            report["cpu_priced"],
            estimate - extra - (elapsed["on"] - elapsed["off"]) / 500,
            "CPU sensitivity",
        )
        wins = sum(x > 0 for x in diffs)
        losses = sum(x < 0 for x in diffs)
        n = wins + losses
        tail = sum(math.comb(n, i) for i in range(min(wins, losses) + 1))
        observed = report["paired"]
        for name, x in (
            ("n", 8),
            ("wins", wins),
            ("ties", 8 - n),
            ("losses", losses),
            ("adjusted_sign_p", min(1.0, 40 * tail / 2**n)),
            ("mean", estimate),
            ("lower", estimate - radius),
            ("upper", estimate + radius),
        ):
            close(observed[name], x, f"{cell} {stage} {name}")
        effects += 1
    return len(rows), counted, effects


def recheck(path: Path = ARCHIVE) -> str:
    raw = path.read_bytes()
    observed = sha256(raw).hexdigest()
    require(observed == SHA256, "archive SHA-256 differs from the registered measurement")
    arms, scores, effects = reconcile(json.loads(gzip.decompress(raw)))
    return f"Verified {arms} arms, {scores} scores, {effects} paired effects. SHA-256 {observed}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path, default=ARCHIVE)
    try:
        print(recheck(parser.parse_args().archive))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
