"""Checks for the retrospective checkpoint rule without collecting study data."""

from __future__ import annotations

import gzip
import json
from fractions import Fraction
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from benchmarks.applications import batching
from docs.implementation.audit import restore_rule as rule


def test_every_fixed_interval_uses_pre_fault_expectations(tmp_path: Path) -> None:
    raw = rule.ARCHIVE.read_bytes()
    changed = tmp_path / "different.gz"
    changed.write_bytes(raw + b"\0")
    with pytest.raises(ValueError, match="frozen"):
        rule.load(changed)
    floor, gaps = rule.load()
    assert floor == 328742
    data = json.loads(gzip.decompress(raw))
    result = rule.sensitivity(floor, gaps)
    for law, traces in data["terminal"].items():
        assert len(traces) == 32
        rows = [[Fraction(x["expected"]) for x in trace["calls"]] for trace in traces]
        fixed = result["fixed"][law]
        assert set(fixed) == set(range(1, 33))
        for b, entry in fixed.items():
            gap = sum((row[b - 1] - min(row) for row in rows), Fraction()) / 32
            assert entry["first_gap"] == entry["later_gap"] == gap
            assert entry["net_at_one"] == gap - floor
            assert entry["net_at_horizon"] == 2048 * gap - floor
            count = entry["first_possible"]
            assert (count - 1) * gap <= floor < count * gap
    ordinary, frequent = (result["fixed"][law] for law in ("ordinary", "interruptions"))
    assert [b for b, row in ordinary.items() if row["net_at_horizon"] <= 0] == [30, 31, 32]
    assert [b for b, row in frequent.items() if row["net_at_horizon"] <= 0] == [14, 15, 16]
    assert ordinary[32]["first_possible"] == 12400
    assert frequent[8]["first_possible"] == 247
    assert frequent[15]["first_possible"] == 2764
    assert frequent[16]["first_possible"] == 2406


def test_switch_cost_matches_every_short_schedule() -> None:
    _, gaps = rule.load()
    events = {"ordinary": 2, "interruptions": 14}
    for n in range(1, 8):
        worst = [Fraction() for _ in range(n)]
        by_mix: dict[tuple[int, int], Fraction] = {}
        for laws in product(events, repeat=n):
            changes = sum(a != b for a, b in zip(laws, laws[1:], strict=False))
            previous = None
            total = Fraction()
            for law in laws:
                total += gaps[law][rule.choose(previous)]
                previous = events[law]
            worst[changes] = max(worst[changes], total)
            key = changes, laws.count("ordinary")
            by_mix[key] = max(by_mix.get(key, Fraction()), total)
        assert [rule.worst_gap(gaps, n, k) for k in range(n)] == worst
        for k, count in product(range(n), range(n + 1)):
            assert rule.worst_gap(gaps, n, k, (count, count)) == by_mix.get((k, count))
    with pytest.raises(ValueError, match="fewer"):
        rule.worst_gap(gaps, 3, 3)


def test_joint_comparison_respects_the_same_mix_and_integer_ties() -> None:
    # Two specialized fixed options can leave a strict gain only when
    # both laws get more than two of the six logs.
    gaps = {
        "ordinary": {16: Fraction(3), 32: Fraction()},
        "interruptions": {16: Fraction(), 32: Fraction(3)},
    }
    assert rule.open_mix(gaps, 6, 6, Fraction()) == (3, 3)
    assert rule.open_mix(gaps, 6, 6, Fraction("0.01")) == (2, 4)
    assert rule.open_mix(gaps, 5, 6, Fraction()) is None
    for law in gaps:
        gaps[law][15] = Fraction(1)
    assert rule.open_mix(gaps, 6, 6, Fraction()) is None
    assert rule.open_mix(gaps, 6, 6, Fraction("0.01")) == (2, 4)


def test_cold_start_switches_and_overhead_preserve_strict_ties() -> None:
    floor, gaps = rule.load()
    result = rule.sensitivity(floor, gaps)
    frequent = result["rule"]["interruptions"]
    allowance = floor - gaps["interruptions"][32] - 2047 * gaps["interruptions"][16]
    assert frequent["max_total_direct_cost"] == allowance
    assert frequent["net_at_horizon"] == -allowance
    assert frequent["first_possible"] == 2392
    assert result["first_unresolved_switch_count"] == 31
    assert result["ordinary_counts_unresolved_by_fixed"] == (62, 1913)
    assert result["first_joint_unresolved_switch_count"] == 34
    # 18 frequent runs separated by 17 ordinary ones. Check the witness
    # directly from the counts of first and subsequent logs in each law.
    f, o = gaps["interruptions"], gaps["ordinary"]
    by_rule = 18 * f[32] + 1968 * f[16] + 17 * o[16] + 45 * o[32]
    by_fixed = min(1986 * f[b] + 62 * o[b] for b in range(1, 33))
    assert 833 < by_rule - floor < 834
    assert 878 < by_fixed - floor < 879
    bounds = {r["switches"]: r for r in result["rule_switch_bounds"]}
    assert -407 < bounds[30]["net_at_most"] < -406
    assert 766 < bounds[31]["net_at_most"] < 767

    charged = rule.sensitivity(
        floor, gaps, fixed_setup=Fraction(19), rule_setup=Fraction(1024), telemetry=Fraction(16)
    )
    assert charged["first_unresolved_switch_count"] == 9
    assert charged["first_joint_unresolved_switch_count"] == 13
    assert charged["rule"]["interruptions"]["net_at_horizon"] == 1024 + 2048 * 16 - allowance
    assert charged["fixed"]["ordinary"][32]["net_at_one"] == gaps["ordinary"][32] + 19 - floor
    exact = rule.sensitivity(floor, gaps, telemetry=allowance / 2048)
    assert exact["rule"]["interruptions"]["net_at_horizon"] == 0
    assert exact["rule"]["interruptions"]["first_possible"] == 2049
    assert exact["first_unresolved_switch_count"] == 1
    above = rule.sensitivity(floor, gaps, telemetry=allowance / 2048, rule_setup=Fraction("1e-30"))
    assert above["first_unresolved_switch_count"] == 0

    zero = Fraction()
    assert rule.stable(zero, zero, 1, Fraction(1), zero)["first_possible"] is None
    assert rule.stable(zero, zero, 1, Fraction("1.001"), zero)["first_possible"] == 1
    assert rule.stable(zero, zero, 1, Fraction("0.8"), Fraction("0.1"))["first_possible"] == 3
    with pytest.raises(ValueError, match="nonnegative"):
        rule.sensitivity(floor, gaps, telemetry=Fraction(-1))


def test_restore_events_can_be_counted_before_selecting_next_log(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The real rollup decodes a checkpoint [cursor, totals] only at a restore.
    # A reading is [meter, delta]. Instrument the decoder locally in this test.
    sizes: list[int] = []

    def observe(text: str) -> Any:
        pair = json.loads(text)
        if type(pair[0]) is int and isinstance(pair[1], dict):
            sizes.append(len(text.encode()))
        return pair

    monkeypatch.setattr(batching, "json", SimpleNamespace(loads=observe))
    lines = [f'["meter",{i}]\n' for i in range(128)]
    expected = batching.oracle(lines)
    schedules = iter([[1, 64, 128], list(range(9, 129, 9)), list(range(3, 129, 3)), [1], [3, 4]])
    previous = None
    for selected in (32, 32, 16, 16, 32):
        sizes.clear()
        batch = rule.choose(previous)
        assert batch == selected
        faults = next(schedules)
        run = batching.process({"lines": lines, "faults": faults}, batch=batch)
        previous = len(sizes)
        assert previous == len(faults)
        assert sum(sizes) == run["restores"]
        assert json.loads(run["checkpoint"]) == expected
