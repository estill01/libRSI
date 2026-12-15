"""Check measured serving paths separately from the trial's own comparison."""

import json
from fractions import Fraction

import pytest
from scipy.stats import t  # type: ignore[import-untyped]

from docs.implementation.audit.routing import analyze, assemble


def test_paid_gain_against_scan_never_clears_all_direct_policies() -> None:
    report = analyze.verify()
    assert analyze.table(report).encode() == (analyze.HERE / "results.csv").read_bytes()
    assert len(report) == 3 and len(analyze.table(report).splitlines()) == 136
    for observation in report.values():
        trial = observation["native"]
        assert trial["minimum"] == 8 and trial["lower_ns"] > 0 > trial["worst_ns"]
        assert trial["billed_s"] < trial["host_s"] < trial["pilot_s"]
        panels = observation["panels"]
        for panel in panels.values():
            for record in panel["decisions"].values():
                assert set(record["against"]) == {"hand", "index", "scan"}
                assert record["clears_all"] == {"operating": False, "host": False, "pilot": False}
                for contrast in record["against"].values():
                    assert (
                        contrast["wins"] + contrast["ties"] + contrast["losses"]
                        == contrast["n"]
                        == 12
                    )
                    prices = contrast["cost"]
                    assert (
                        prices["pilot"]["net_lower_s"]
                        < prices["host"]["net_lower_s"]
                        < prices["operating"]["net_lower_s"]
                    )
        mixed = panels["mix"]["decisions"]
        fixed = mixed["fixed"]["against"]
        assert fixed["scan"]["cost"]["pilot"]["clears"]
        assert fixed["index"]["lower"] > 0 and not fixed["index"]["cost"]["host"]["clears"]
        assert fixed["hand"]["lower"] < 0 < fixed["hand"]["upper"]
        assert mixed["each"]["against"]["scan"]["upper"] < 0
        shifted = panels["changed"]["decisions"]["fixed"]["against"]["hand"]
        assert shifted["losses"] == 12 and shifted["upper"] < 0
    assert [
        x["panels"]["mix"]["decisions"]["batch"]["against"]["scan"]["cost"]["host"]["clears"]
        for x in report.values()
    ] == [True, True, False]


def test_strict_whole_request_threshold_uses_paired_blocks_and_all_135_contrasts() -> None:
    for n, alpha in [(4, 0.05), (8, 0.05), (12, 0.05 / 135)]:
        assert analyze.even_critical(n, alpha) == pytest.approx(
            t.ppf(1 - alpha / 2, n - 1), rel=2e-10
        )
    values = [Fraction(x) for x in range(-5, 7)]
    summary = analyze.paired(values, 0.05 / 135)
    assert summary["mean"] == 0.5 and summary["ties"] == 1 and summary["losses"] == 5
    assert summary["upper"] == pytest.approx(0.5 + t.ppf(1 - 0.05 / 270, 11) * (13 / 12) ** 0.5)
    assert analyze.prices(Fraction(1, 2), {"host": 25000})["host"] == dict(
        first_use=50001, clears=False, net_lower_s=0
    )
    assert analyze.prices(Fraction(0), {"host": 0})["host"]["first_use"] is None


@pytest.mark.parametrize(
    ("problem", "reason"),
    [
        ("answers", "answers"),
        ("order", "order"),
        ("methods", "methods"),
        ("timing", "duration"),
        ("invoice", "investigation"),
        ("policy", "prices"),
        ("counts", "mix"),
        ("net", "repayment"),
        ("decisions", "active"),
        ("mean", "store contrast"),
        ("history", "history"),
        ("missing", "platform"),
    ],
)
def test_changed_installation_bills_inputs_and_witnesses_are_rejected(
    problem: str, reason: str
) -> None:
    doc = analyze.read()
    run = doc["runs"]["312"]
    order = run["orders"]
    study = order["study"]
    impact = study["impact"]
    group = impact["panels"]["mixed"]["baseline"]
    block = order["panels"]["changed"][-1]
    if problem == "answers":
        block["answers"] = order["panels"]["mix"][0]["answers"]
    elif problem == "order":
        block["order"].reverse()
    elif problem == "methods":
        block["methods"]["fixed"] = block["methods"]["hand"]
    elif problem == "timing":
        block["ns"]["each"].pop()
    elif problem == "invoice":
        impact["charged_through_measurement"]["compute_units"] -= 1
    elif problem == "policy":
        impact["policy"]["cost_per_second"] = 0
    elif problem == "counts":
        group["comparison"]["request_mix"]["requests"] = 8
    elif problem == "net":
        group["projection"]["first_passing_use"] -= 1
    elif problem == "decisions":
        study["active"] = study["suggested"]
    elif problem == "mean":
        group["comparison"]["metrics"]["elapsed_ns"]["deltas"][0] += 1
    elif problem == "history":
        run["history"]["terminal"] = 49
    else:
        doc["runs"].pop("313")
    # Recomputing checksums cannot fix inconsistent facts.
    impact["root"] = analyze.root(impact)
    run["hashes"] = {k: assemble.sha(v) for k, v in assemble.files(run).items()}
    with pytest.raises(ValueError, match=reason):
        analyze.verify(doc)


def test_retained_files_round_trip_and_duplicate_keys_are_refused() -> None:
    run = analyze.read()["runs"]["314"]
    raw = assemble.files(run)
    assert {k: assemble.sha(v) for k, v in raw.items()} == run["hashes"]
    assert json.loads(raw["history"]) == run["history"]
    with pytest.raises(ValueError, match="repeated"):
        json.loads('{"history": 10, "history": 20}', object_pairs_hook=assemble.unique)
