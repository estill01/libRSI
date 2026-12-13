"""Unseen selector workloads, independent inference and fully billed reuse."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace

import pytest

from benchmarks import contextual as study
from librsi.identity import digest


def test_contextual_protocol_and_power():
    primary, followup = study.PRIMARY, study.FOLLOWUP
    assert primary.horizons == (8, 32, 128) and followup.horizons == (512,)
    assert set(primary.tokens()).isdisjoint(followup.tokens())
    assert len(set(primary.tokens())) == 520 and len(set(followup.tokens())) == 256
    assert study.protocol(followup)["followup_of"] == primary.root
    for plan, comparisons, minimum, power in (
        (primary, 150, 102, 0.9116582),
        (followup, 20, 121, 0.9222470),
    ):
        assert plan.family_size == comparisons
        assert study._freeze(plan)["root"] == plan.root
        with pytest.raises(ValueError, match="design"):
            study._freeze(replace(plan, seeds=range(20)))
        calculation = study._power(plan)
        assert calculation["minimum_n"] == minimum <= len(plan.seeds)
        assert calculation["power"] == pytest.approx(power)
        assert calculation["power_by_sd"]["3"] < study.POWER <= calculation["power"]
    assert study.HISTORY_CAP == 36 and study.DISCOVERY_CAP == 180


def test_contextual_search_prefixes_and_split_isolation():
    # A native shorter search must make identical proposals before a longer
    # allowance can be reused as a prefix. Include both shape signatures.
    for setting in ("ranked", "capacity"):
        token = (setting, 0)
        history, revisions = study._history(token)
        assert revisions and history["calls"] == study.HISTORY_CAP
        splits = study._evidence(token, study.PRIMARY).to_dict()["splits"]
        ids = [key for split in splits.values() for key in split["ids"]]
        assert len(set(ids)) == len(ids) == sum(study.SPLITS.values()) + 128
        for revision in revisions:
            assert {digest(k) for k in revision.training_ids} <= set(splits["history"]["ids"])
        for selector in (study.selector_defaults(), *(r.selector.to_dict() for r in revisions)):
            panel = study._test(study.Task.create(token, "test", 0), selector, 30)
            for limit in (3, 4, 9, 19):
                assert (
                    study._test(study.Task.create(token, "test", 0), selector, limit)
                    == panel[:limit]
                )


def test_contextual_full_invoices_and_failures():
    block = next(study.retained())
    study._validate(block, ("ranked", 1))
    assert len(block["runs"]) == 24
    for row in block["runs"]:
        h = row["horizon"]
        assert row["cap"] == 216 + 3 * h == row["spent"] + row["unused"]
        assert row["history"] == (0 if row["arm"] == "adaptive" else 36)
        assert row["setup"] == sum(
            row[key] for key in ("history", "development", "qualification", "confirmation")
        )
        allocated = row["per_task"] * h + row["extra"]
        if row["regime"] == "matched-cap":
            assert allocated + row["setup"] == row["cap"]
        else:
            assert allocated == 3 * h
        assert row["spent"] == row["setup"] + row["test_calls"]
        assert row["net"] == pytest.approx(10 * row["gain"] - row["spent"] / h)
        assert row["test_calls"] <= allocated
    assert any(row["test_failures"] for row in block["runs"])
    task = study.Task("outage", "dispatch", (900,) * 24, frozenset(range(24)))
    trace = study._test(task, study.selector_defaults(), 3)
    assert len(trace) == 3 and all(event[1:] == [0, 1] for event in trace)


def test_contextual_no_silent_exclusions_or_post_selection_changes(tmp_path):
    token = next(study.PRIMARY.tokens())
    block = next(study.retained())
    with pytest.raises(ValueError, match="duplicated"):
        study.summarize([block, block])
    with pytest.raises(ValueError, match="shorter"):
        study.write(tmp_path, [block])
    assert not (tmp_path / "summary.json").exists()
    with pytest.raises(ValueError, match="acquisition"):
        study._validate({**block, "history": {**block["history"], "calls": 0}}, token)
    with pytest.raises(ValueError, match="seal"):
        study._validate({**block, "seal": "changed"}, token)
    changed = deepcopy(block)
    changed["revisions"][0]["history"].append(study.Task.create(token, "test", 0).name)
    with pytest.raises(ValueError, match="source history"):
        study._validate(changed, token)
    changed = deepcopy(block)
    changed["studies"]["8"]["selector"] = changed["revisions"][0]["selector"]
    with pytest.raises(ValueError, match="fall back"):
        study._validate(changed, token)
    changed = deepcopy(block)
    changed["runs"][0]["test_failures"] -= 1
    with pytest.raises(ValueError, match="traces"):
        study._validate(changed, token)
    changed = deepcopy(block)
    changed["studies"]["contextual"]["comparisons"]["development"]["calls"] -= 1
    with pytest.raises(ValueError, match="discovery work"):
        study._validate(changed, token)
    changed = deepcopy(block)
    first = next(iter(changed["test"].values()))[0]
    first[1] = first[0]
    with pytest.raises(ValueError, match="downstream"):
        study._validate(changed, token)


@pytest.mark.slow
def test_retained_contextual_studies():
    for plan, directory in (
        (study.PRIMARY, study.DIRECTORY),
        (study.FOLLOWUP, study.DIRECTORY / "followup"),
    ):
        result = study.verify(directory, plan=plan)
        assert result["blocks"] == len(plan.settings) * len(plan.seeds)
        assert result["runs"] == len(plan.horizons) * result["blocks"] * 8
        tests = []
        for setting in result["settings"].values():
            for regimes in setting.values():
                for group in regimes.values():
                    assert set(group["arms"]) == set(study.ARMS)
                    tests.extend(group["effects"].values())
        assert len(tests) == plan.family_size
        for effect in tests:
            assert (
                effect["n"] == len(plan.seeds) == effect["wins"] + effect["ties"] + effect["losses"]
            )
            assert effect["alpha"] == pytest.approx(0.05 / plan.family_size)
            assert effect["lower"] <= effect["mean"] <= effect["upper"]
        if plan == study.PRIMARY:
            groups = result["settings"]
            unrelated = groups["unrelated"]["matched-depth"]["128"]["arms"]
            for arm in ("contextual", "economic", "transfer"):
                assert unrelated[arm]["reasons"] == {"no-proposals": 104}
                assert unrelated[arm]["gain"] == unrelated["adaptive"]["gain"]
                assert unrelated[arm]["setup"] == 36
            ranked = groups["ranked"]["matched-depth"]["128"]["effects"]
            assert ranked["contextual vs adaptive"]["status"] == "inconclusive"
            assert ranked["transfer vs adaptive"]["meaningful"]
            reversed_order = groups["late-reversal"]["matched-depth"]["128"]["effects"]
            assert reversed_order["transfer vs adaptive"]["upper"] < 0
        else:
            stable = result["settings"]["ranked"]["matched-cap"]["512"]
            assert stable["effects"]["contextual vs adaptive"]["lower"] > 0
            assert not stable["effects"]["contextual vs adaptive"]["meaningful"]
            assert stable["effects"]["economic vs adaptive"]["status"] == "inconclusive"
            assert stable["arms"]["contextual"]["reasons"]["qualified"] == 59
            drift = result["settings"]["late-reversal"]["matched-cap"]["512"]
            assert drift["effects"]["contextual vs adaptive"]["upper"] < 0


@pytest.mark.slow
def test_contextual_native_replay(tmp_path):
    # Small disjoint smoke study, without touching either retained design.
    plan = replace(study.PRIMARY, settings=("ranked",), seeds=range(2001, 2003))
    plan = replace(plan, root=digest(study.protocol(plan)))
    report = study.write(tmp_path, study.measure(1, plan), plan)
    assert report["runs"] == 48
    assert study.verify(tmp_path, plan=plan, replay=True) == report
    (tmp_path / "summary.json").write_text(json.dumps({**report, "blocks": 0}))
    with pytest.raises(ValueError, match="summary"):
        study.verify(tmp_path, plan=plan)
    with pytest.raises(ValueError, match="protocol"):
        study.verify(tmp_path)
    with pytest.raises(ValueError, match="separate"):
        study.write(tmp_path, [], study.PRIMARY)
