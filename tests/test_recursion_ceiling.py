"""Only tiny practice traces. No registered payload or outcome is opened here."""

from __future__ import annotations

import gzip
import hashlib
import json
from fractions import Fraction
from itertools import combinations
from math import comb

import pytest

from benchmarks.applications.batching import process
from benchmarks.recursion import ceiling

LINES = [f'["clock",{x}]\n' for x in (1, -2, 1, 4, 8, 9, 2)]


def test_closed_form_matches_every_practice_fault_draw_and_its_exact_probability():
    n = len(LINES)
    index = ceiling._Index.build(LINES)
    # Ordinary faults draw the count uniformly, then the distinct offsets uniformly.
    ordinary = [
        (list(f), Fraction(1, 3 * comb(n, count)))
        for count in (1, 2, 3)
        for f in combinations(range(1, n + 1), count)
    ]
    # Seven records can have at most two renewals. Even the unused second
    # gap after a first gap of 8 or 9 gets its full probability here.
    renewal = [
        ([p for p in (first, first + second) if p <= n], Fraction(1, 49))
        for first in range(3, 10)
        for second in range(3, 10)
    ]
    for law, samples in zip(ceiling.LAWS, (ordinary, renewal), strict=True):
        p = ceiling._probabilities(n, law)
        for batch in (2, 7):
            measured = Fraction()
            for faults, probability in samples:
                run = process(dict(lines=LINES, faults=faults), batch=batch)
                expected = index.receipt(batch, faults)
                for key in ("reads", "writes", "restores", "work", "replayed_rows"):
                    assert run[key] == expected[key]
                measured += run["work"] * probability
            denominator = 7 * 49
            assert index.expected(batch, [int(x * denominator) for x in p], denominator) == measured


def test_incremental_cost_floor_and_strict_crossover():
    # Work falls by one byte per interval step. Every call pays a verification fee.
    calls = [dict(work=35 - i, verification=2) for i in ceiling.BATCHES]
    result = ceiling._setup([dict(calls=calls)] * 6)
    assert result["selector_floor"] == 2 * 6 * (5 + 6 + 7)
    controls = result["controls"]
    assert controls["fixed32"] == {"setup": 0, "calls": 0, "batch": 32}
    assert controls["fixed8"] == {"setup": 0, "calls": 0, "batch": 8}
    assert controls["small"] == {"setup": 2 * (29 + 21 + 5), "calls": 6, "batch": 32}
    assert controls["reinvest"] == {
        "setup": 6 * (36 + 33 + 29 + 21 + 13 + 5),
        "calls": 36,
        "batch": 32,
    }
    boundary = ceiling._margin(Fraction(1, 2), 1024)
    assert boundary["first_possible"] == 2049
    assert boundary["ruled_out"] == [1, 2048]
    assert boundary["upper"]["2048"] == "0"
    assert ceiling._margin(Fraction(), 0)["first_possible"] is None
    assert ceiling._margin(Fraction(), -1)["first_possible"] == 1


def test_practice_archive_rechecks_without_running_the_processor(monkeypatch):
    monkeypatch.setattr(ceiling, "VERSION", "tiny-ceiling-practice")
    monkeypatch.setattr(ceiling, "SOURCE", 1)
    monkeypatch.setattr(ceiling, "TERMINAL", 1)
    monkeypatch.setattr(ceiling, "_lines", lambda g: [s.replace("clock", g[:8]) for s in LINES])
    report = ceiling._experiment(measure=True)
    assert report["calls"] == 96

    def replay():
        data = gzip.compress(ceiling._wire(report), mtime=0)
        return ceiling._check(data, hashlib.sha256(data).hexdigest())

    monkeypatch.setattr(ceiling, "_measure", lambda *_: pytest.fail("no measurement on replay"))
    assert replay() == report
    assert json.loads(ceiling._wire(report)) == report
    report["terminal"]["ordinary"][0]["calls"][4]["restores"] += 1
    with pytest.raises(ValueError, match="reconstructed"):
        replay()
