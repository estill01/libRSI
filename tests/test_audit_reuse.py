"""Small unregistered exercises of the two-generation accounting and split controls."""

from __future__ import annotations

import pytest

from benchmarks.recursion.run import ARMS, HORIZONS, learn, panel
from benchmarks.recursion.workloads import BASE, DOMAINS, REGIMES, STAGES, sample, seed
from librsi.identity import digest
from librsi.search import selector_defaults


def test_protocol_has_no_repeated_sample_seeds_across_partitions():
    instances: set[str] = set()
    for domain in DOMAINS:
        for i in range(12):
            stream = f"{domain}/{i}"
            for g in (1, 2):
                for kind, count in (("develop", 2), ("qualify", 3)):
                    instances.update(f"{stream}/source/{g}/{kind}/{j}" for j in range(count))
            for regime in REGIMES:
                instances.update(f"{stream}/downstream/{regime}/{j}" for j in range(max(HORIZONS)))
    assert len(instances) == 36 * (10 + 32)
    used = [
        seed(x, label)
        for x in instances
        for label in ("instance", "search", *STAGES)
        if "/source/" not in x or label not in STAGES[1:]
    ]
    assert len(used) == len(set(used))


@pytest.mark.parametrize("domain", DOMAINS)
def test_reuse_payments_match_and_memory_flows_from_development_only(domain):
    stream = "smoke/" + domain
    first, second = learn(domain, stream)
    assert {k: first["selector"][k] for k in second["level"]["original"]} == second["level"][
        "original"
    ]
    assert set(first["level"]["training"]).isdisjoint(second["level"]["training"])
    for row in (first, second):
        assert row["setup"] == row["level"]["cost"]["evaluations"]
        assert row["setup"] == sum(row["calls"].values()) + 2
        assert row["setup"] <= (122 if "baseline" in row["level"] else 62)
    # Exercise remainder allocation without running a registered panel.
    panels = {arm: panel(domain, stream, "ordinary", 3, arm, second, 8) for arm in ARMS}
    assert {arm: s["invoice"] for arm, s in panels.items()} == {
        "recursive": 50,
        "original": 42,
        "memory": 50,
        "reinvest": 50,
    }
    memory = panels["memory"]["jobs"]
    assert [j["trials"] for j in memory] == [13, 13, 12]
    assert memory[0]["incoming"] == digest(selector_defaults())
    assert memory[1]["incoming"] == memory[0]["outgoing"]
    assert memory[0]["outgoing"] == panels["reinvest"]["jobs"][0]["outgoing"]
    for i, row in enumerate(memory):
        assert panels["reinvest"]["jobs"][i]["incoming"] == digest(selector_defaults())
        assert panels["recursive"]["jobs"][i]["incoming"] == digest(second["selector"])
        check = sample(domain, row["task"], "monitoring")
        assert row["monitoring"] == [check(BASE), check(row["winner"])]
        reference, proposed = row["verification"]
        assert row["switch"] == (proposed[0] > reference[0] and proposed[1] >= reference[1])
        assert row["rollback"] == (
            row["switch"] and row["monitoring"][1][1] < row["monitoring"][0][1]
        )


def test_stalled_search_reinvests_exact_remainder_without_repeated_configurations(monkeypatch):
    from benchmarks.recursion import run

    seen: set[tuple] = set()

    def score(x):
        choice = tuple(sorted(x.items()))
        assert choice not in seen
        seen.add(choice)
        return 0.75, 0.3

    def stationary(domain, task, stage, regime):
        return score if stage == "development" else lambda x: (0.75, 0.3)

    monkeypatch.setattr(run, "sample", stationary)
    row, _ = run.job("dispatch", "smoke/stagnation", "ordinary", 41, selector_defaults())
    assert row["segments"] == [17, 16, 8]
    assert len(seen) == 41
    assert row["count"] == 45
    assert not row["switch"]


def test_measured_recursion_pays_for_attempts_and_reports_all_32_controls():
    import json
    from pathlib import Path

    from benchmarks.recursion.analysis import analyze

    folder = Path(__file__).resolve().parents[1] / "docs" / "implementation" / "audit" / "evidence"
    report = analyze(folder / "reuse-2cf60f0.jsonl.gz")
    assert report == json.loads((folder / "reuse-2cf60f0.json").read_bytes())
    assert report["streams"] == 36 and report["jobs"] == 11520 and report["comparisons"] == 32
    assert [g["accepted"] for g in report["generations"]] == [0, 0]
    assert [g["setup"] for g in report["generations"]] == [2892, 3012]
    assert not report["robust"]
    for setting in report["settings"]:
        g = setting["generation"]
        spent = 2892 if g == 1 else 5904
        arms = setting["arms"]
        assert arms["recursive"]["evaluations"] - arms["original"]["evaluations"] == spent
        assert (
            arms["recursive"]["evaluations"]
            == arms["reinvest"]["evaluations"]
            == arms["memory"]["evaluations"]
        )
        assert arms["recursive"]["rollbacks"] == arms["original"]["rollbacks"] > 0
        difference = setting["effects"]["original"]
        assert difference["zero"] == 0
        assert difference["mean"] == pytest.approx(-spent * 0.0005 / (36 * setting["horizon"]))
        assert difference["upper"] < 0 and not setting["eligible"]
        assert setting["effects"]["reinvest"]["lower"] < 0


def test_v1_reporting_is_limited_to_the_exact_archive(tmp_path):
    import gzip
    from fractions import Fraction
    from pathlib import Path

    from benchmarks.recursion.analysis import V1_ARCHIVE, analyze

    # Change only the gzip timestamp. Repricing the same measurements through
    # the current path must preserve the decisions and use exact setup totals.
    folder = Path(__file__).resolve().parents[1] / "docs" / "implementation" / "audit" / "evidence"
    path = tmp_path / "reuse-2cf60f0.jsonl.gz"
    original = gzip.decompress((folder / path.name).read_bytes())
    path.write_bytes(gzip.compress(original, mtime=1))
    report = analyze(path)
    assert report["raw_sha256"] != V1_ARCHIVE
    assert len(report["settings"]) == 8 and not report["robust"]
    for setting in report["settings"]:
        units = 2892 if setting["generation"] == 1 else 5904
        effect = setting["effects"]["original"]
        assert effect["mean"] == float(Fraction(-units, 2000 * 36 * setting["horizon"]))
        assert effect["upper"] < 0 and not setting["eligible"]


def test_recursive_panels_ignore_only_clocks_and_compare_json_representation():
    from benchmarks.recursion.analysis import _without_clocks

    def row(clock, outcome):
        return dict(
            snapshots=[dict(cpu_ns=clock, wall_ns=clock, level=dict(cost=dict(seconds=clock)))],
            panels=[dict(jobs=[dict(cpu_ns=clock, wall_ns=clock, verification=outcome)])],
        )

    assert _without_clocks(row(1, (0, 1))) == _without_clocks(row(9, [0, 1]))
    assert _without_clocks(row(1, (0, 1))) != _without_clocks(row(1, [0, True]))
