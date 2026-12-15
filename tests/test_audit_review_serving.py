"""The independent serving review checks the paths, full costs and adverse results."""

import pytest

from docs.implementation.audit.routing import review_serving as review


def test_same_answers_less_overhead_and_no_complete_win_against_direct_controls():
    result = review.verify()
    assert result["consumer"]["decline"] and not result["consumer"]["calls"]
    rows = result["observations"]
    assert len(rows) == 3
    for row in rows.values():
        assert set(row["serving"]) == {"mix", "changed"}
        for panel in row["serving"].values():
            assert not panel["cleared"]
            for effect in panel["overhead_saved"].values():
                assert effect["lower"] > 0 and effect["wins"] == 12
        assert row["serving"]["mix"]["contrasts"]["each"]["scan"]["net_lower_s"] > 0
        assert row["serving"]["changed"]["contrasts"]["fixed"]["hand"]["upper"] < 0
        follow = row["follow"]
        assert not follow["accepted"] and not follow["cleared"]
        assert follow["total_s"] > follow["native_s"] > row["host_s"]
        assert follow["panels"]["mix"]["hand"]["wins"] == 0
        assert follow["panels"]["changed"]["baseline"]["upper"] < 0
    # The host clock alone reverses the result even holding the local interval fixed.
    check = rows["312"]["follow"]
    against_scan = check["panels"]["mix"]["baseline"]
    assert against_scan["native_lower_s"] > 0 > against_scan["net_lower_s"]
    assert against_scan["native_lower_s"] + check["native_s"] - check["total_s"] < 0


def test_wrong_branch_unmatched_work_and_missing_measurement_cannot_keep_the_result():
    doc = review.read()
    entries = doc["files"]["events"][:53]
    del entries[2]["value"]["ns"]["scan"][-1]
    with pytest.raises(ValueError, match="procedure or observation"):
        review.observations(doc)
    with pytest.raises(ValueError, match="missing arm"):
        review.blocks(entries[2:26], "mix", 0, 1)
    side = entries[26]["value"]["methods"]
    side["batch"] = side["hand"]
    with pytest.raises(ValueError, match="serving methods"):
        review.blocks(entries[26:50], "changed", 1, 1)
    entries[0]["matched"] = False
    with pytest.raises(ValueError, match="different installation"):
        review.setup("312", entries, doc["files"]["check"]["312"])


def test_paid_groups_loss_and_exact_fraction_survive_the_reconstruction():
    doc = review.read()
    trial, check = doc["files"]["events"][-52], doc["files"]["events"][-3]
    study = trial["study"]
    body = check["value"]
    plan, report = body["plan"], body["report"]
    # Rehash after each substitution to exercise semantic checks.
    report["reasons"] = []
    report["root"] = review.root(report)
    with pytest.raises(ValueError, match="decision"):
        review.follow(check, study)
    report["cost_ratios"]["total"][0] += 1
    with pytest.raises(ValueError, match="incorrect total"):
        review.costs(check, study["elapsed_ns"]["total"])
    ledger = report["evidence"]
    families = ledger["splits"]["followup"]["families"]
    families[1] = families[20]
    ledger["root"] = review.root(ledger)
    report["root"] = review.root(report)
    with pytest.raises(ValueError, match="groups"):
        review.family(body["source"], plan, report, study)


def test_equal_quality_pair_cannot_charge_fewer_or_more_calls_than_declared():
    data = review.read()["files"]
    for obs in data["pair"].values():
        obs["review"]["controls"]["complement"]["same"] = False
    with pytest.raises(ValueError, match="actions"):
        review.scheduling(data)
