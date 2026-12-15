"""Check the 512-use comparison against the original simulator and independent arithmetic."""

import gzip
import json
import math
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
from statistics import fmean, stdev

import pytest

from benchmarks import contextual
from docs.implementation.audit import direct_controls as check
from docs.implementation.audit.recheck_reuse import critical


def test_responsive_policy_only_needs_observed_probes_and_stops_at_its_budget():
    model = [[i, 1, 0] for i in range(24)]
    model[2][1] = 1000
    assert [e[0] for e in check.direct("responsive", model, 4)] == [0, 23, 1, 2]
    model[23][1] = 2
    assert [e[0] for e in check.direct("responsive", model, 3)] == [0, 23, 22]
    assert check.direct("short", model, 4) == model[:2]
    assert check.account([[[0, 0, 1], [1, 0, 1]]])["net"] == -200


def test_observed_action_failure_budget_and_stage_receipts_cannot_be_substituted():
    with gzip.open(check.INPUTS / "runs.jsonl.gz") as stream:
        block = json.loads(next(stream))
    assert check.block(block)["seed"] == 1001
    trace = next(iter(block["test"].values()))[0]
    for index in (0, 1, 2):
        saved = trace[0][index]
        trace[0][index] = 99 if index == 0 else 1 - saved
        with pytest.raises(ValueError, match="incorrect action"):
            check.block(block)
        trace[0][index] = saved
    block["runs"][0]["spent"] += 1
    with pytest.raises(ValueError, match="spent"):
        check.block(block)
    block["runs"][0]["spent"] -= 1
    block["studies"]["contextual"]["comparisons"]["qualification"]["calls"] -= 1
    with pytest.raises(ValueError, match="discovery invoice"):
        check.block(block)


def test_every_paired_effect_and_volume_uses_an_independent_stream():
    payload = gzip.decompress(check.EVIDENCE.read_bytes())
    records = json.loads(payload)
    summary = json.loads(check.SUMMARY.read_bytes())
    assert (
        sha256(payload).hexdigest()
        == summary["block_sha256"]
        == ("e0bd0d2dc4874ae78f306f2ea1fabbf0850a42dc36567c893bea0de3bfeaf303")
    )
    assert summary["observed_target_probes"] == 923136 and summary["targets"] == 131072
    assert summary["robust"] == [] and len(summary["results"]) == 4
    assert not any(v["supported"] for v in summary["results"])
    assert len(records) == len({(r["setting"], r["seed"]) for r in records}) == 256
    critical_value = critical(128, 32)
    totals = defaultdict(list)
    for record in records:
        for regime, row in record["regimes"].items():
            paid = {
                arm: v["gross"] - 100 * (v["setup"] + v["calls"]) for arm, v in row["arms"].items()
            }
            assert len(row["deltas"]) == 8
            for name, diff in row["deltas"].items():
                assert diff == paid["contextual"] - paid[name]
                totals[record["setting"], regime, name].append(diff / 51200)
    assert len(totals) == 32
    for panel in summary["results"]:
        lowers = []
        for name, effect in panel["effects"].items():
            values = totals.pop((panel["setting"], panel["budget"], name))
            assert len(values) == 128
            half = stdev(values) * critical_value / math.sqrt(len(values))
            avg = fmean(values)
            assert effect["mean"] == pytest.approx(avg, abs=1e-11)
            assert effect["lower"] == pytest.approx(avg - half, abs=1e-9)
            assert effect["upper"] == pytest.approx(avg + half, abs=1e-9)
            assert effect["wins"] == sum(v > 0 for v in values)
            assert effect["losses"] == sum(v < 0 for v in values)
            assert effect["ties"] == values.count(0)
            lowers.append(avg - half)
        assert panel["lower_total"] == pytest.approx(512 * min(lowers))
    assert not totals


@pytest.mark.slow
def test_new_actions_agree_with_the_original_task_implementation_for_all_streams():
    """Do not reuse the alternative generator or the report's accounting function."""
    archive = json.loads(gzip.decompress(check.EVIDENCE.read_bytes()))
    assert {(r["setting"], r["seed"]) for r in archive} == set(
        product(("ranked", "late-reversal"), range(1001, 1129))
    )
    for block in archive:
        token = block["setting"], block["seed"]
        totals: Counter[tuple[str, str]] = Counter()
        for i in range(512):
            original = contextual.Task.create(token, "test", i)

            def item(index, current=original):
                return 0 if index in current.failures else current.rewards[index]

            front, back = item(0), item(23)
            for budget, limit in (("matched-depth", 3), ("matched-cap", 3 + int(i < 216))):
                options = {
                    "short": [front, item(1)],
                    "prefix": [front, item(1), item(2), item(3)],
                    "ends": [front, back, item(1), item(22)],
                    "responsive": [front, back, item(1), item(2)]
                    if front >= back
                    else [front, back, item(22), item(21)],
                }
                for name, values in options.items():
                    chosen = values[:limit]
                    totals[budget, name] += max(chosen) - 100 * len(chosen)
        assert len(totals) == 8
        for (budget, name), net in totals.items():
            assert block["regimes"][budget]["arms"][name]["net"] == net
