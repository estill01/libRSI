"""Check registered job results separately from runtime verification and handoff."""

from __future__ import annotations

import gzip
import json
import math
import statistics
from hashlib import sha256

import pytest

from docs.implementation.audit.application_costs import even_critical
from docs.implementation.audit.freight import fixed


def read() -> list[fixed.Row]:
    raw = gzip.decompress(fixed.SAVED.read_bytes())
    assert (
        sha256(raw).hexdigest()
        == "936cf5061019d935771db5fc96f62ebe4a36ffe7612df95a76455db5a0f68319"
    )
    return json.loads(raw)


def test_all_nine_jobs_retain_their_original_costs_and_strongest_control() -> None:
    jobs = read()
    rows = fixed.replay(jobs)
    assert len(rows) == 9 and sum(r["calls"] for r in rows) == 2268
    assert sum(r["elapsed_ns"] for r in rows) == 3_596_369_535
    for part in jobs:
        assert {r["alternative"] for r in part["rows"]} == set(fixed.OPTIONS)
        for item, row in zip(part["rows"], rows[:3], strict=True):
            assert item["source"]["resource_usage"]["compute_units"] == 132
            assert item["impact"]["accepted"] and item["impact"]["uses"] == 240_000
            if item["alternative"] == "setting":
                assert row["state"] == "already-available" and row["calls"] == 132
                assert all(k not in item for k in ("follow", "measurements", "account", "later_ns"))
                continue
            case = item["alternative"] == "function"
            assert row["calls"] == (348 if case else 276)
            assert row["billed_ns"] == row["elapsed_ns"] + row["calls"]
            report = item["measurements"]
            assert report["resource_usage"]["compute_units"] == row["calls"] - 132
            assert report["lookups"] == report["advice_ns"] == 0
            paths = report["measurements"]
            controls = {"baseline", "direct"} if case else {"baseline"}
            assert paths.keys() == controls | {"candidate"}
            assert all(
                len(p) == 24 and all(v["matches_reference"] == 1 for v in p) for p in paths.values()
            )
            # The retained values are per-case medians of three calls. Rebuild
            # both paired contrasts and pay the clock through actual handoff.
            lower = {}
            for control in controls:
                deltas = [
                    a["elapsed_ns"] - b["elapsed_ns"]
                    for a, b in zip(paths[control], paths["candidate"], strict=True)
                ]
                radius = (
                    even_critical(24, 0.05 / len(controls))
                    * statistics.stdev(deltas)
                    / math.sqrt(24)
                )
                lower[control] = (
                    (statistics.mean(deltas) - radius) * 240_000 - row["billed_ns"]
                ) / 1e9
            winner = min(lower, key=lambda k: lower[k])
            assert winner == row["worst"]["control"] == ("direct" if case else "baseline")
            assert row["worst"]["lower"] == pytest.approx(lower[winner], abs=1e-8)
            assert (
                row["accepted"] is item["account"]["accepted"] is (lower[winner] > 0) is (not case)
            )
            assert item["setting"] == {"chooser": "sort" if case else "single"}
        rows = rows[3:]


def test_different_clock_comparator_or_proposal_cannot_explain_the_same_handoff() -> None:
    data = read()
    a, b, c = data[0]["rows"]
    assert (a["alternative"], b["alternative"], c["alternative"]) == fixed.OPTIONS
    a["elapsed_ns"] = a["original_ns"] + a["later_ns"] - 1
    with pytest.raises(ValueError, match="changed confirmation"):
        fixed.verify(data[0])
    data = read()
    c = data[0]["rows"][2]
    direct = c["follow"]["controls"].pop("direct")
    with pytest.raises(ValueError, match="changed confirmation"):
        fixed.verify(data[0])
    c["follow"]["controls"]["direct"] = direct
    c["setting"] = {"chooser": "single"}
    with pytest.raises(ValueError, match="changed handoff"):
        fixed.verify(data[0])
    c["setting"] = {"chooser": "sort"}
    c["account"]["total_cost"] = 0
    with pytest.raises(ValueError, match="changed handoff"):
        fixed.verify(data[0])
