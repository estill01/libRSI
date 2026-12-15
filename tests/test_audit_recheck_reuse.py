"""Check protocol 1.1 independently of the optimizer and the campaign reporter."""

import gzip
import json
import math
from collections import Counter
from itertools import product
from pathlib import Path

import pytest

from docs.implementation.audit import recheck_reuse as audit


@pytest.fixture
def stream() -> audit.Row:
    with gzip.open(audit.MEASUREMENTS) as archive:
        return json.loads(next(archive))


def test_reuse_archive_reconciles_all_effects_and_rejects_altered_claims(tmp_path: Path) -> None:
    observed = audit.recheck()
    reported = json.loads(audit.REPORT.read_text(encoding="utf-8"))
    audit.compare(observed, reported)
    assert observed["streams"] == 36 and observed["jobs"] == 11_520
    assert observed["restarts"] == 1470 and observed["robust"] == []
    assert [g["setup"] for g in observed["generations"]] == [2892, 3012]
    assert all(g["accepted"] == 0 for g in observed["generations"])
    settings = observed["settings"]
    assert len(settings) == 8
    assert sum(arm["rollbacks"] for s in settings for arm in s["arms"].values()) == 505
    for setting in settings:
        assert len(setting["effects"]) == 4 and not setting["eligible"]
        effect = setting["effects"]["original"]
        assert effect["n"] == 36 and effect["zero"] == 0 and effect["upper"] < 0
    last = reported["settings"][-1]
    for record, key, replacement in (
        (last["effects"]["memory"], "lower", 0.1),
        (last["effects"]["reinvest"], "cpu", 10.0),
        (last["effects"]["unchanged"], "n", 576),
        (last["arms"]["recursive"], "rollbacks", False),
        (last, "eligible", True),
        (reported, "robust", [{"generation": 2, "horizon": 16}]),
    ):
        original, record[key] = record[key], replacement
        with pytest.raises(ValueError, match=key):
            audit.compare(observed, reported)
        record[key] = original
    partial = tmp_path / "partial.gz"
    partial.write_bytes(audit.MEASUREMENTS.read_bytes()[:-1])
    with pytest.raises(ValueError, match="Frozen"):
        audit.recheck(partial)
    with pytest.raises(ValueError, match="Duplicate"):
        json.loads('{"eligible":true,"eligible":false}', object_pairs_hook=audit.unique)


def test_synthetic_qualified_revision_becomes_the_next_incumbent(stream: audit.Row) -> None:
    # All three matched tasks improve equally. The actual campaign contains no accepted revision.
    first, second = stream["snapshots"]
    level = first["level"]
    for before, after in zip(level["baseline"], level["revision"], strict=True):
        before.update(gain=0.5, utility=0.5)
        after.update(gain=0.75, utility=0.75)
    level["effect"].update(mean=0.25, lower=0.25, upper=0.25, wins=3, losses=0, ties=0)
    level["accepted"] = True
    first.update(reason="qualified", selector={**audit.DEFAULT, **level["proposed"]})
    prior = audit.source(stream["stream"], 1, audit.DEFAULT, first)
    assert prior != audit.DEFAULT and prior["patience"] == 17
    with pytest.raises(ValueError, match="starting selector"):
        audit.source(stream["stream"], 2, prior, second)
    # Exchange the proposed and original points so the second search still has two distinct trials.
    second["level"]["candidates"][0]["config"] = level["original"]
    second["level"]["original"] = level["proposed"]
    second["selector"] = prior
    assert audit.source(stream["stream"], 2, prior, second) == prior
    level["revision"][0].update(gain=0.25, utility=0.25)
    with pytest.raises(ValueError, match="mean"):
        audit.source(stream["stream"], 1, audit.DEFAULT, first)


def test_assignments_charges_restarts_and_memory_are_checked_per_job(stream: audit.Row) -> None:
    original, recursive, reinvest, memory = stream["panels"][:4]
    first, second = stream["snapshots"]
    call = next(iter(first["calls"]))
    for record, key, change, error in (
        (first["calls"], call, 29, "development charges"),
        (first["level"]["cost"], "evaluations", 121, "setup"),
        (first["level"]["candidates"][0], "seed", 1, "proposal"),
        (second["level"], "accepted", True, "retention"),
        (original, "arm", "recursive", "assignment"),
        (recursive, "invoice", 56, "invoice"),
        (memory["jobs"][1], "incoming", audit.digest(audit.DEFAULT), "memory"),
        (reinvest["jobs"][0], "segments", [1, 40], "segments"),
        (reinvest["jobs"][1], "count", 44, "bill"),
        (recursive["jobs"][0], "quality", 0.0, "repeated"),
        (reinvest["jobs"][0], "task", "other", "assignment"),
    ):
        previous, record[key] = record[key], change
        with pytest.raises(ValueError, match=error):
            audit.reconcile_stream(stream, Counter())
        record[key] = previous
    # Preserve total charges but give one of the earlier extra trials to the wrong job.
    a, b = reinvest["jobs"][0], reinvest["jobs"][3]
    for key in ("trials", "count", "segments"):
        a[key], b[key] = b[key], a[key]
    with pytest.raises(ValueError, match="segments or bill"):
        audit.reconcile_stream(stream, Counter())


def test_declines_keep_zero_and_accepted_rollback_keeps_the_negative_gain(
    stream: audit.Row,
) -> None:
    job = stream["panels"][0]["jobs"][0]
    job.update(
        verification=[[0.5, 0.5], [0.5, 0.6]],
        monitoring=[[0.75, 0.5], [0.25, 0.4]],
        switch=False,
        rollback=False,
    )
    assert audit.realized(job, {}) == 0.0
    job["verification"][1] = [0.75, 0.49]
    assert audit.realized(job, {}) == 0.0
    job["verification"][1] = [0.75, 0.5]
    job["switch"] = True
    with pytest.raises(ValueError, match="decision"):
        audit.realized(job, {})
    job["rollback"] = True
    assert audit.realized(job, {}) == -0.5


def test_adjusted_intervals_cpu_cost_and_critical_rollback_all_govern_eligibility() -> None:
    # At two degrees of freedom the two-sided Student tail has a closed form.
    assert audit.critical(3, 1) == pytest.approx(math.sqrt(2 * 0.95**2 / (1 - 0.95**2)), abs=1e-12)
    assert audit.critical(36, 32) == pytest.approx(3.43025603601452, abs=1e-12)
    benefit = audit.Bill(0.4, 56, 1, 0)
    control = audit.Bill(0.3, 56, 1, 0)
    arm = dict.fromkeys(audit.CONTROLS, control)
    arm["unchanged"] = audit.Bill(0, 0, 0, 0)
    arm["recursive"] = benefit
    condition = (1, "ordinary", 4)
    assert audit.summarize(condition, [arm] * 36)["eligible"]
    for altered in (benefit._replace(rollbacks=1), benefit._replace(cpu_ns=100_000_000_000)):
        assert not audit.summarize(condition, [{**arm, "recursive": altered}] * 36)["eligible"]
    mixed = [{**arm, "memory": control._replace(gain=2.0)}, *([arm] * 35)]
    result = audit.summarize(condition, mixed)
    assert result["effects"]["memory"]["lower"] < 0 < result["effects"]["memory"]["mean"]
    assert not result["eligible"]


def test_robustness_requires_both_regimes_on_the_same_snapshot_and_horizon() -> None:
    rows = {k: {"eligible": False} for k in product((1, 2), audit.REGIMES, (4, 16))}
    for setting in ((1, "ordinary", 4), (2, "shifted", 4), (1, "shifted", 16)):
        rows[setting]["eligible"] = True
    assert audit.robust(rows) == []
    rows[1, "shifted", 4]["eligible"] = True
    assert audit.robust(rows) == [{"generation": 1, "horizon": 4}]
