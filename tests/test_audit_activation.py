"""Reprice each pair and challenge the public cross-installation record."""

from __future__ import annotations

import json
from copy import deepcopy
from statistics import median

import pytest

from docs.implementation.audit import activation_check as audit


def test_cross_installation_readers_preserve_the_bill_and_every_measurement() -> None:
    raw = json.loads(audit.ARCHIVE.read_bytes())
    report = audit.verified()
    for field in ("cpu_ns", "wall_ns", "peak_kib", "seconds"):
        old, new = report[field]["medians"]
        assert 0 < new < old
        changes = sorted((a - b) / a for a, b in report[field]["pairs"])
        assert len(changes) == 4
        assert report[field]["reduction"] == pytest.approx(
            dict(low=changes[0], median=median(changes), high=changes[-1])
        )
    assert report["cpu_ns"]["reduction"]["median"] == pytest.approx(0.56118715)
    assert len({row["write"]["outcome"]["result"] for row in raw["rows"]}) == 8
    assert sum(len(row["write"]["calls"]) for row in raw["rows"]) == 192
    assert sum(len(row["read"]["scores"]) for row in raw["rows"]) == 0


def test_rereading_or_reordering_a_comparison_cannot_supply_missing_pairs() -> None:
    raw = json.loads(audit.ARCHIVE.read_bytes())
    with pytest.raises(ValueError, match="incomplete"):
        audit.compare({**raw, "rows": raw["rows"][:-1]})
    swapped = deepcopy(raw)
    rows = swapped["rows"]
    rows[0], rows[1] = rows[1], rows[0]
    with pytest.raises(ValueError, match="order"):
        audit.compare(swapped)
    copied = deepcopy(raw)
    copied["rows"][0] = {**raw["rows"][3], "pair": 1}
    with pytest.raises(ValueError, match="repeated"):
        audit.compare(copied)
    reread = deepcopy(raw)
    reread["rows"][2]["read"]["calls"].append([40, 2, 42])
    with pytest.raises(ValueError, match="callback"):
        audit.compare(reread)


def test_consistent_but_wrong_clocks_charges_and_answers_are_rejected() -> None:
    raw = json.loads(audit.ARCHIVE.read_bytes())
    for field, value, reason in [
        ("evaluations", 11, "bill"),
        ("compute_units", 25.0, "bill"),
        ("model_calls", False, "bill"),
        ("seconds", 1000.0, "clock"),
    ]:
        changed = deepcopy(raw)
        for mode in ("read", "write"):
            changed["rows"][0][mode]["outcome"]["resources"][field] = value
        with pytest.raises(ValueError, match=reason):
            audit.compare(changed)
    for sample in raw["rows"]:
        sample["write"]["calls"][0] = [0, 0, 7]
        sample["write"]["scores"][0] = [0, 7, 2]
    with pytest.raises(ValueError, match="readings"):
        audit.compare(raw)
