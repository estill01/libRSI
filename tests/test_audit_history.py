"""Test how a practical history policy corresponds to the original scheduling study."""

import pytest

from docs.implementation.audit.scheduling import history


def test_history_reconstructs_the_original_order_and_measured_outcomes():
    source, target = history.read("source"), history.read("target")
    result = history.check(source, target)
    assert result["order"] == ["ready-fraction", "ready-tail"]
    assert (result["development"], result["terminal"], result["evaluations"]) == (8, 50, 212)
    assert result["order"] != source["order"]["proposal"]
    assert not source["qualified"]


def test_history_does_not_use_a_held_out_task_or_reorder_a_recorded_outcome():
    source, target = history.read("source"), history.read("target")
    space, sources = history.development(source)
    name, job = next(iter(target["terminal"].items()))
    with pytest.raises(ValueError, match="reused"):
        history.replay(space, sources[0].group, job, sources)
    job["arms"]["memory"]["calls"].reverse()
    with pytest.raises(ValueError, match="before observing"):
        history.replay(space, name, job, sources)
    job["arms"]["memory"]["calls"].reverse()
    job["arms"]["memory"]["score"] += 1
    with pytest.raises(ValueError, match="fallback"):
        history.replay(space, name, job, sources)
    target["terminal"].pop(name)
    with pytest.raises(ValueError, match="overlapping"):
        history.check(source, target)
