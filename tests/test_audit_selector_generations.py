"""Verify two real adoptions and independently recompute the fixed-panel comparison."""

import json
from math import fsum

import pytest

from examples.selector_generations import run as run_study
from librsi.autonomous import RSI
from librsi.experimental import EvidenceLedger
from librsi.identity import digest
from librsi.lifecycle import Lifecycle
from librsi.rsi import RSIResult


@pytest.fixture(scope="module")
def generations(tmp_path_factory):
    folder = tmp_path_factory.mktemp("generations")
    report = run_study(folder)
    assert digest(json.loads((folder / "comparison.json").read_text(encoding="utf-8"))) == digest(
        report
    )
    return folder, report


@pytest.mark.slow
def test_successive_adoptions_recover_independent_native_reviews_and_fallbacks(generations):
    folder, report = generations
    profile = RSI.open(folder)
    target = profile.search_selector
    history = profile.history(target)
    assert report["target"] == target.name
    assert len(history) == len(report["generations"]) == 2
    assert history[0]["native_root"] != history[1]["native_root"]
    prior = report["initial"]
    assert prior == target.initial
    with Lifecycle(folder / "lifecycle.sqlite") as registry:
        initial, first, second = registry.history(target.name)
        assert initial["state"]["active"] == prior
        for i, (run, row, event) in enumerate(
            zip(history, report["generations"], (first, second), strict=True), 1
        ):
            assert event["kind"] == "adopted"
            assert (
                event["state"]["fallback"] == run["recursion"]["selector"] == row["prior"] == prior
            )
            assert event["state"]["active"] == run["active"] == row["active"] != prior
            assert row["decision"] == run["disposition"] == "verified"
            assert len({digest(t["config"]) for t in run["experiments"]}) == 2
            assert run["improvements"]["qualification"]["accepted"]
            assert row["qualification_per_probe"]["lower"] > 0.05
            assert run["verification"]["verification_mode"] == "disjoint"
            assert run["verification"]["repeated_cases"] == 0
            assert run["verification"]["verification"] == "verified"
            for phase, stage in (
                ("dev", "development"),
                ("qual", "qualification"),
                ("verify", "verification"),
            ):
                assert digest(run["evidence"]["splits"][stage]) == digest(
                    report["evidence"]["splits"][f"{phase}-{i}"]
                )

            proof = registry.adoption_result(target.name, pass_id=row["run_id"]).native
            assert isinstance(proof, RSIResult)
            assert proof.root == run["native_root"] == row["native_root"]
            assert "selection-policy" in proof.request.declaration.change_classes
            review = proof.governance.independent_review
            assert review is not None and review.disposition == "accepted"
            assert review.review.reviewer_id != proof.request.declaration.candidate_author_id
            assert proof.approval is not None and proof.approval.rollback_snapshot.state == prior
            assert proof.application is not None and proof.application.verification is not None
            assert run["resource_usage"] == row["usage"]
            assert row["usage"]["evaluations"] == 12
            assert row["usage"]["compute_units"] == 144
            assert row["cumulative_usage"]["evaluations"] == 12 * i
            assert row["cumulative_usage"]["compute_units"] == 144 * i
            prior = row["active"]
    assert profile.active(target) == prior != target.initial


@pytest.mark.slow
def test_remeasure_against_fixed_initial_after_all_costs_and_detect_forgetting(generations):
    _, report = generations
    evidence = EvidenceLedger.from_dict(report["evidence"])
    snapshots = [report["initial"], *(g["active"] for g in report["generations"])]
    assert len(set(map(digest, snapshots))) == 3
    assert [e.stage for e in evidence.exposures] == list(report["panels"])
    splits = report["evidence"]["splits"]
    assert len({p for split in splits.values() for p in split["payloads"]}) == 60
    for name, panel in report["panels"].items():
        assert report["evidence"]["seals"][name][1:] == tuple(sorted(map(digest, snapshots)))
        cases = [{k: r[k] for k in ("radius", "incumbent")} for r in panel["rows"]]
        assert tuple(map(digest, cases)) == splits[name]["payloads"]
        assert len(cases) == (24 if name == "mixed" else 4)
        assert panel["usage"]["evaluations"] == 3
        assert panel["usage"]["compute_units"] == 3 * 3 * len(cases)
        gains: list[tuple[float, float]] = []
        for row in panel["rows"]:
            radius = row["radius"]
            scores = []
            for arm in row["probes"]:
                x, y = arm["x"]
                assert x == 0.5 and y in (0.25, 0.75, 1)
                assert arm["methods"] == ["scipy", "scipy" if y == 1 else "local"]
                quality = max(10 - (abs(point - 0.5) / radius - 1) ** 2 for point in (x, y))
                assert quality == pytest.approx(arm["quality"])
                scores.append(quality)
            base, first, second = scores
            gains.append((first - base, second - base))
        for label, values in (
            ("first_vs_initial", [a for a, _ in gains]),
            ("second_vs_initial", [b for _, b in gains]),
            ("second_vs_first", [b - a for a, b in gains]),
        ):
            assert panel[label]["method"] == "finite"
            assert panel[label]["total"] == pytest.approx(fsum(values))
            assert panel[label]["mean"] == pytest.approx(fsum(values) / len(cases))
        assert panel["gains_lost"] == sum(a > 0 >= b for a, b in gains)

    mixed = report["panels"]["mixed"]
    assert mixed["gains_lost"] == 8
    assert report["panels"]["narrow_strong"]["second_vs_initial"]["wins"] == 4
    assert report["panels"]["wide_weak"]["second_vs_first"]["wins"] == 4
    assert report["panels"]["narrow_weak"]["gains_lost"] == 4
    assert report["panels"]["narrow_weak"]["second_vs_initial"]["ties"] == 4
    assert report["final_usage"]["evaluations"] == 12
    assert report["final_usage"]["compute_units"] == 324
    assert report["total_usage"]["evaluations"] == 36
    assert report["total_usage"]["compute_units"] == 612
    assert report["total_usage"]["cost_usd"] == report["total_usage"]["model_calls"] == 0
    assert report["quality_points_per_evaluation_and_per_compute_unit"] == 0.01
    for i, row in enumerate(report["generations"], 1):
        gross = mixed["first_vs_initial" if i == 1 else "second_vs_initial"]["total"]
        assert row["gross_mixed_gain"] == gross
        assert row["cumulative_adoption_cost"] == pytest.approx(i * 1.56)
        assert row["net_vs_initial"] == pytest.approx(gross - i * 1.56 - 3.36)
        assert row["net_after_all_work"] == pytest.approx(gross - 6.48)
        assert row["net_after_all_work_at_double_price"] == pytest.approx(gross - 12.96)
    first, second = report["generations"]
    assert first["net_after_all_work"] > second["net_after_all_work"] > 0
    assert second["net_after_all_work_at_double_price"] < 0


def test_synthetic_study_cannot_change_an_existing_profile(tmp_path):
    profile = RSI.open(tmp_path)
    initial = profile.active(profile.search_selector)
    with pytest.raises(ValueError, match="empty directory"):
        run_study(tmp_path)
    assert profile.history() == ()
    assert profile.active(profile.search_selector) == initial
