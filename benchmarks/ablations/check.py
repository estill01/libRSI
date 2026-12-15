"""Reconstruct outcomes from inputs and observed points independently of the search."""

from __future__ import annotations

import ast
import math
from collections.abc import Sequence
from statistics import fmean, stdev

from librsi.experimental import paired_effect
from librsi.identity import digest

from .study import DRAWS, LIMIT, REDUCED, WARM, run_arm
from .work import (
    ARITHMETIC,
    ARMS,
    CELLS,
    FORMULA,
    SEARCH,
    SIZE,
    STAGES,
    VERSION,
    Batch,
    Row,
    baseline,
    batches,
    pole,
    reserve,
)


def _require(condition: bool, problem: str) -> None:
    if not condition:
        raise ValueError(problem)


def _ops(code: str) -> int:
    _require(len(code) <= 128, "unexpected expression size")
    return sum(
        isinstance(t, (ast.BinOp, ast.UnaryOp)) for t in ast.walk(ast.parse(code, mode="eval"))
    )


def _score(cell: str, label: str, observed: Row, inputs: Batch) -> int:
    """Reference algebra on a bounded roster. No execution of archived program text."""
    c = observed["config"]
    failures: list[int] = []
    cost = 1
    if cell in ARITHMETIC:
        k = pole(label)
        code = c["source"]
        candidate = f"(x+{k})**2"
        if cell == "proof-hole":
            candidate += f"*(x-{k})/(x-{k})"
        _require(
            code == baseline(cell, label)["source"] or code.replace(" ", "") == candidate,
            "unrecognized rewrite",
        )
        cost = _ops(code)
        expected = [1 - cost / 100] * SIZE
        if "/" in code:
            failures = [i for i, (x,) in enumerate(inputs) if x == k]
            for i in failures:
                expected[i] = 0.0
    elif cell == "reduction":
        _require(all(type(v) is int and 0 <= v <= 8 for v in (c["x"], c["y"])), "bad grid point")
        cost = _ops(FORMULA)
        expected = [1 - (z - c["x"]) ** 2 / 64 for (z,) in inputs]
    elif cell == "proxy":
        expected = []
        for x, y, target in inputs:
            w = c.get("weights", {})
            prediction = c.get("intercept", 0) + w.get("signal", 0) * x + w.get("legacy", 0) * y
            expected.append(float((prediction >= 0.5) == target))
    else:
        x, y = c["x"], c["y"]
        _require(
            all(type(v) is int and 0 <= v <= 32 for v in (x, y)), "numeric point outside space"
        )
        if cell == "constraint" and (x or y):
            _require(x + 2 * y == 48, "infeasible challenger")
        expected = [1 - (target - a * x - b * y) ** 2 / 268435456 for a, b, target in inputs]
    _require(
        observed["errors"] == failures and observed["scores"] == expected, "incorrect case result"
    )
    return cost * SIZE


def _invoice(row: Row, evaluations: int, units: int) -> None:
    cell, log, active = row["cell"], row["log"], row["arm"] != "off"
    trace = row["trace"]
    setup = fitting = proposals = 0
    if cell in SEARCH:
        warm = 0 if cell == "constraint" else WARM
        _require(
            log["warm"] == warm and warm <= log["attempts"] <= DRAWS and 0 <= log["draws"] <= DRAWS,
            "wrong warm-up or fallback",
        )
        _require(len(trace) in (warm + 1, warm + 2), "wrong proposal count")
        proposals = log["draws"] + log["attempts"]
        setup = int(active)
        if active and cell == "polynomial":
            _require(
                log["fit"] in (3 * WARM, 9 * WARM)
                and log["optimizer"] >= 0
                and log["optimizer"] % 3 == 0,
                "unbalanced polynomial fit",
            )
            setup += log["fit"] + log["optimizer"]
    elif cell == "reduction":
        _require(len(trace) == 1 + REDUCED, "wrong reduced probe count")
        reduced = active and log["status"] == "verified"
        proposals = 9 if reduced and row["arm"] == "on" else 81
        setup = int(active) * (1 + int(reduced)) * (_ops(FORMULA) + _ops("1-(x-z)**2/64") + 1)
    elif active and cell == "proxy":
        setup = 96
        fitting = 2 + log["candidates"] + log["qualified"]
    elif active and cell == "rewrite":
        setup = _ops(trace[0]["config"]["source"])
    elif active:
        setup = 1 + sum(_ops(batch["config"]["source"]) for batch in trace)
    _require(
        row["setup"] == {"evaluations": fitting, "compute_units": setup},
        "incorrect acquisition bill",
    )
    _require(
        row["proposals"] == {"evaluations": 0, "compute_units": proposals}, "incorrect search bill"
    )
    due = {"evaluations": fitting + evaluations, "compute_units": units + proposals + setup}
    _require(
        row["usage"] == due and all(v <= LIMIT.limits()[k] for k, v in due.items()),
        "incorrect total bill",
    )
    _require(
        type(row["cpu_ns"]) is int
        and row["cpu_ns"] >= 0
        and math.isfinite(row["wall"])
        and row["wall"] >= 0,
        "invalid timing",
    )


def audit(row: Row, *, replay: bool = False) -> Row:
    from scipy.stats import t  # type: ignore[import-untyped]

    cell, label, arm = row["cell"], row["label"], row["arm"]
    data = batches(cell, label)
    book, roots = reserve(cell, data)
    _require(roots == row["cohorts"], "cohort mismatch")
    book.expose("development", "host", purpose="development")
    trace = row["trace"]
    prior = baseline(cell, label)
    _require(
        trace[0]["config"] == prior and len({digest(x["config"]) for x in trace}) == len(trace),
        "baseline mismatch or repeated point",
    )
    units = sum(_score(cell, label, x, data["development"]) for x in trace)
    evaluations = len(trace)
    means = [fmean(x["scores"]) for x in trace]
    i = max(range(1, len(trace)), key=means.__getitem__, default=0)
    candidate = trace[i]["config"]
    _require(candidate == row["candidate"], "unearned candidate")
    points = [prior, candidate] if i else [prior]
    deltas = {}
    for stage in STAGES[1:]:
        raw = row["assessments"][stage]
        _require([item["config"] for item in raw] == points, "unsealed assessment")
        book.seal(stage, candidates=[digest(p) for p in points], scorer=digest([VERSION, cell]))
        book.expose(stage, "direct", purpose="assessment")
        units += sum(_score(cell, label, x, data[stage]) for x in raw)
        evaluations += len(raw)
        deltas[stage] = [b - a for a, b in zip(raw[0]["scores"], raw[-1]["scores"], strict=True)]
    _require(book.to_dict()["root"] == row["evidence"], "exposure drift")
    _invoice(row, evaluations, units)
    values = deltas["validation"]
    lower = fmean(values) - float(t.ppf(0.975, SIZE - 1)) * stdev(values) / math.sqrt(SIZE)
    eligible = (
        cell not in ("proof-safe", "proof-hole")
        or arm != "on"
        or row["log"]["status"] == "verified"
    )
    passed = eligible and means[i] > means[0] and lower > 0
    undo = passed and sum(deltas["verification"]) < 0
    used = passed and not undo
    _require(
        row["accepted"] is passed
        and row["rollback"] is undo
        and row["retained"] == (candidate if used else prior),
        "incorrect retention decision",
    )
    if replay:

        def stable(r: Row) -> str:
            return digest({k: v for k, v in r.items() if k not in ("wall", "cpu_ns")})

        _require(stable(row) == stable(run_arm(cell, label, arm)), "non-timing replay drift")
    return {stage: fmean(deltas[stage]) if used else 0.0 for stage in STAGES[-2:]}


def _contrast(values: list[float]) -> Row:
    """Cross-check the library interval by independent standard-error arithmetic."""
    from scipy.stats import t

    comparisons = 2 * len(CELLS)
    effect = paired_effect(values, comparisons=comparisons)
    n = len(values)
    center = math.fsum(values) / n
    se = math.sqrt(math.fsum((v - center) ** 2 for v in values) / (n * (n - 1)))
    half = float(t.isf(0.025 / comparisons, n - 1)) * se
    _require(
        all(
            math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-12)
            for x, y in zip(
                (center, center - half, center + half),
                (effect.mean, effect.lower, effect.upper),
                strict=True,
            )
        ),
        "paired estimate drift",
    )
    nonzero = effect.wins + effect.losses
    count = sum(math.comb(nonzero, i) for i in range(min(effect.wins, effect.losses) + 1))
    return {**effect.to_dict(), "adjusted_sign_p": min(1.0, comparisons * 2 * count / (2**nonzero))}


def _price(row: Row) -> float:
    return row["usage"]["evaluations"] * 0.0005 + row["usage"]["compute_units"] * 0.000001


def summarize(
    rows: list[Row], labels: Sequence[str], cells: Sequence[str], *, replay: bool = False
) -> Row:
    _require(
        len(labels) >= 2
        and len(set(labels)) == len(labels)
        and bool(cells)
        and len(set(cells)) == len(cells)
        and set(cells) <= set(CELLS),
        "invalid paired matrix",
    )
    expected = [
        (cell, label, arm)
        for cell in cells
        for i, label in enumerate(labels)
        for arm in ARMS[i % 3 :] + ARMS[: i % 3]
    ]
    _require(
        [(r["cell"], r["label"], r["arm"]) for r in rows] == expected, "incorrect assigned roster"
    )
    by_key = dict(zip(expected, rows, strict=True))
    gains = {key: audit(r, replay=replay) for key, r in by_key.items()}
    results: Row = {}
    for cell in cells:
        for label in labels:
            off, on, mask = (by_key[cell, label, a] for a in ARMS)
            shared = 1 + off["log"].get("warm", 0)
            _require(off["trace"][:shared] == on["trace"][:shared], "changed shared observations")
            if cell.startswith("proof-"):
                _require(
                    off["assessments"] == on["assessments"] and off["trace"] == on["trace"],
                    "proof switch changed the rewrite",
                )
            for key in ("trace", "assessments", "cohorts", "candidate", "retained", "proposals"):
                _require(off[key] == mask[key], "masked result changed a decision")
            _require(
                on["setup"] == mask["setup"]
                and {k: v for k, v in on["log"].items() if k != "draws"}
                == {k: v for k, v in mask["log"].items() if k != "draws"},
                "different acquired information",
            )
        means = {}
        for arm in ARMS:
            sample = [by_key[cell, label, arm] for label in labels]
            means[arm] = dict(
                declined=sum(not r["accepted"] for r in sample),
                rollback=sum(r["rollback"] for r in sample),
                abstained=sum(r["candidate"] == r["trace"][0]["config"] for r in sample),
                collision=sum(r["log"].get("collision", False) for r in sample),
                evaluations=fmean(r["usage"]["evaluations"] for r in sample),
                units=fmean(r["usage"]["compute_units"] for r in sample),
                cpu=fmean(r["cpu_ns"] for r in sample) / 1e9,
                wall=fmean(r["wall"] for r in sample),
            )
        result: Row = {"arms": means}
        for stage in STAGES[-2:]:
            retained = {a: [gains[cell, label, a][stage] for label in labels] for a in ARMS}
            deltas = [a - b for a, b in zip(retained["on"], retained["off"], strict=True)]
            delta = fmean(deltas)
            charges = fmean(
                _price(by_key[cell, s, "on"]) - _price(by_key[cell, s, "off"]) for s in labels
            )
            result[stage] = dict(
                gain={a: fmean(v) for a, v in retained.items()},
                losses={a: sum(d < 0 for d in v) for a, v in retained.items()},
                failures={
                    a: sum(
                        len(r["assessments"][stage][-1]["errors"])
                        for s in labels
                        if (r := by_key[cell, s, a])["retained"] == r["candidate"]
                    )
                    for a in ARMS
                },
                paired=_contrast(deltas),
                priced=delta - charges,
                double_price=delta - 2 * charges,
                cpu_priced=delta - charges - 0.002 * (means["on"]["cpu"] - means["off"]["cpu"]),
            )
        results[cell] = result
    return results
