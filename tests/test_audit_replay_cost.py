"""Keep initial and repeated calls, work and runtime events distinct."""

import json
from copy import deepcopy

import pytest

from docs.implementation.audit import replay_cost as timing


def test_first_and_repeated_replays_have_distinct_denominators() -> None:
    record = json.loads((timing.HERE / "evidence/replay-cost-267148e.json").read_bytes())
    timing.verify(record)
    # Check the recorded series, never prescribe a speedup on a later run.
    for side in timing.ORDER[:2]:
        stages = record["summary"][side]
        assert stages["replay"]["n"] == 6 and stages["isolated"]["n"] == 48
    assert record["summary"]["candidate"]["replay"]["full"] == 6
    assert record["summary"]["baseline"]["replay"]["full"] == 0
    assert record["summary"]["baseline"]["status"]["full"] == 6
    assert record["summary"]["candidate"]["status"]["full"] == 0


def test_missing_replay_or_shifted_meter_cannot_improve_a_report() -> None:
    original = json.loads((timing.HERE / "evidence/replay-cost-267148e.json").read_bytes())
    changed = deepcopy(original)
    changed["blocks"][3]["rows"][0]["isolated"].pop()
    with pytest.raises(ValueError, match="missing isolated"):
        timing.verify(changed)
    changed = deepcopy(original)
    changed["blocks"][2]["rows"][3]["check"]["calls"] -= 1
    with pytest.raises(ValueError, match="work changed"):
        timing.verify(changed)
    changed = deepcopy(original)
    changed["blocks"][1]["rows"][2]["replay"]["gc"].clear()
    with pytest.raises(ValueError, match="summary"):
        timing.verify(changed)
