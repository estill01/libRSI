"""The storage decision is useful, yet leaves a larger opportunity unselected."""

import pytest

from docs.implementation.audit import review_runtime as compare


def test_both_prices_and_every_loss_on_fresh_orders() -> None:
    report = compare.review(compare.read())
    for check in report.values():
        assert check["evaluation_bytes"] == 24952832
        summary, trace = (check["results"][k] for k in ("summary", "trace"))
        assert summary["forecast"] == {"summary": 16367616, "trace": 7077888}
        assert summary["cost"] == 6848512 and trace["cost"] == 7815168
        assert summary["grew"] == [79, 90]
        assert summary["wins"] == 46 and trace["wins"] == 48
        assert summary["initial_break_even"] == 1672
        assert summary["break_even_files"] == 1824
        assert trace["break_even_files"] == 159
        assert trace["net_bytes"] == 70828032 > summary["net_bytes"] > 0
        assert check["better_than_default"] == pytest.approx(53646677.33333333, abs=1e-6)
        assert 0 < trace["slower_reopens"] < 48


@pytest.mark.parametrize("change", ["dropped", "restored", "state", "integrity", "order", "digest"])
def test_storage_panel_rejects_replacement_and_content_mismatch(change: str) -> None:
    data = compare.read()
    panel = data["313"]["records"]
    if change == "dropped":
        del panel[0]
    elif change == "restored":
        panel[0]["plain"]["restored"] = panel[1]["payload"]
    elif change == "state":
        panel[0]["compressed"]["root"] = panel[1]["compressed"]["root"]
    elif change == "integrity":
        panel[0]["plain"]["intact"] = False
    elif change == "order":
        panel[0]["order"].reverse()
    else:
        panel[0]["plain"]["root"] = panel[0]["compressed"]["root"] = "0" * 64
    with pytest.raises(ValueError):
        compare.review(data)


@pytest.mark.parametrize("change", ["sample", "confirmation", "calls", "price", "choice", "guard"])
def test_cannot_hide_a_file_or_rewrite_the_original_decision(change: str) -> None:
    doc = compare.read()
    trial = doc["312"]["decisions"][0]
    plan = trial["decision"]
    if change == "sample":
        trial["all_file_bytes"] -= trial["profile_bytes"]["trace"][0]
    elif change == "confirmation":
        trial["fresh"].pop()
    elif change == "calls":
        trial["trial_bytes"].pop()
    elif change == "price":
        plan["trials"]["trace"]["next_cost"] = 0
    elif change == "choice":
        plan["selected"] = "trace"
    else:
        trial["qualification"]["accepted"] = False
    plan["root"] = compare.root(plan)
    with pytest.raises(ValueError):
        compare.review(doc)
