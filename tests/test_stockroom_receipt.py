"""Check the frozen experiment independently, without running the timing study again."""

from __future__ import annotations

import json
import math
import random
from collections import Counter
from pathlib import Path
from statistics import fmean, stdev
from typing import Any

import pytest
from scipy.stats import t  # type: ignore[import-untyped]

from librsi.identity import digest

_MIXED = (1, 2, 3, 4, 8, 72)
_SMALL = (1, 1, 1, 2, 3, 8)
_PANELS = (
    ("past", 72000, 6),
    ("current", 72100, 6),
    ("development", 72200, 6),
    ("qualification", 72300, 6),
    ("mixed", 72400, 12),
    ("small", 72500, 12),
)


def _receipt() -> dict[str, Any]:
    file = (
        Path(__file__).resolve().parents[1]
        / "docs/implementation/operations/applications/stockroom.json"
    )
    report = json.loads(file.read_text(encoding="utf-8"))
    assert report["root"] == "79aa142b741c8172c4b600d534336e137992291a9f3b363bda7fedceebfd9594"
    for record in (report, report["decision"], report["impact"]):
        assert (
            digest({key: value for key, value in record.items() if key != "root"}) == record["root"]
        )
    return report


def test_oracle_answers_protected_dispatch_and_native_callback_invoice() -> None:
    report = _receipt()
    answers = []
    observed = {(row["phase"], row["cutoff"]): row for row in report["work"]}
    assert len(observed) == len(report["work"])
    chosen = report["candidate"]["cutoff"]
    assert chosen == 4 and report["singleton_scan_preserved"]
    for phase, first, count in _PANELS:
        sizes = _SMALL if phase == "small" else _MIXED
        for store in range(first, first + count):
            rng = random.Random(store)
            stock: Counter[int] = Counter()
            for _ in range(480):
                stock[rng.randrange(100)] += rng.randint(-7, 12)
            keys = [rng.randrange(108) for _ in range(72)]
            distinct = list(dict.fromkeys(keys))
            for order, size in enumerate(sizes):
                wanted = [distinct[order]] if size == 1 else keys[:size]
                answers.append([store, order, [stock[key] for key in wanted]])
        cutoffs = {
            "past": {0},
            "current": {0},
            "development": {0, 1, 2, 3, 4, 8, 72},
            "qualification": {0, chosen},
            "mixed": {0, 1, 3, chosen},
            "small": {0, 1, 3, chosen},
        }[phase]
        repeats = 1 if phase in {"past", "current"} else 3
        for cutoff in cutoffs:
            work = observed.pop((phase, cutoff))
            assert work["calls"] == work["scans"] + work["indexes"] == len(sizes) * count * repeats
            assert work["indexes"] == sum(0 < cutoff <= n for n in sizes) * count * repeats
            assert work["protected"] == sizes.count(1) * count * repeats
            assert work["protected_indexes"] == (work["protected"] if cutoff == 1 else 0)
            assert work["errors"] == 0
    assert not observed
    assert (
        len(answers) == report["oracle_cases"] == 288 and digest(answers) == report["oracle_root"]
    )
    clock = report["host_ns"]
    assert clock["total"] == sum(v for k, v in clock.items() if k != "total")
    usage = report["decision"]["result"]["usage"]
    assert sum(row["calls"] for row in report["work"]) == report["callbacks"] + 72
    assert usage["compute_units"] == report["callbacks"] <= 2700 and not usage["model_calls"]
    assert report["active"] == {"cutoff": 0} and not report["deployment_authorized"]
    assert report["advice"] == report["active"] and report["disposition"] == "impact-hold"
    assert report["decision"]["result"]["qualification"]["accepted"]
    assert not report["decision"]["result"]["recommended"]


def test_independent_group_intervals_and_repriced_adverse_controls() -> None:
    report = _receipt()
    impact = report["impact"]
    assert not impact["accepted"] and impact["total_cost"] < report["host_ns"]["total"] / 1e9
    comparisons = report["decision"]["result"]["impact"]["comparisons"]
    assert len(comparisons) == 6 and len(report["scenarios"]) == 6
    assert {(row["uses"], row["extra_per_use_cost"]) for row in report["scenarios"]} == {
        (uses, extra) for uses in (1_000, 100_000, 1_000_000) for extra in (0, 1e-6)
    }
    for index, panel in enumerate(("mixed", "small"), 1):
        for ordinal, control in enumerate(("baseline", "always_index", "fixed_three")):
            pair = impact["panels"][panel][control]
            effect = pair["comparison"]["metrics"]["elapsed_ns"]
            values = effect["deltas"]
            assert len(values) == effect["n"] == 12 and effect["alpha"] == pytest.approx(0.05 / 6)
            assert effect["wins"] == sum(v > 0 for v in values)
            assert effect["losses"] == sum(v < 0 for v in values)
            mean = fmean(values)
            radius = t.ppf(1 - 0.05 / 12, df=11) * stdev(values) / math.sqrt(12)
            assert effect["mean"] == pytest.approx(mean)
            assert effect["lower"] == pytest.approx(mean - radius)
            assert effect["upper"] == pytest.approx(mean + radius)
            (view,) = (
                row for row in comparisons if (row["panel"], row["control"]) == (index, ordinal)
            )
            assert view["mean"] == effect["mean"]
            assert view["net_lower"] == pair["projection"]["lower"]
            assert view["clears_net"] == (panel == "mixed" and control == "baseline")
            for scenario in report["scenarios"]:
                clock = report["host_ns"]["total"] / 1e9
                assert scenario["total_cost"] == pytest.approx(clock)
                projection = scenario["panels"][panel][control]
                net = (mean - radius) * 1e-9 - scenario["extra_per_use_cost"]
                assert projection["lower"] == pytest.approx(scenario["uses"] * net - clock)
                assert projection["clears_net"] == (net * scenario["uses"] > clock)
                assert projection["first_passing_use"] == (
                    math.floor(clock / net) + 1 if net > 0 else None
                )
                assert not scenario["accepted"] or impact["accepted"]
