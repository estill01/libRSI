"""Independent application arithmetic must survive loss and cost counterexamples."""

from fractions import Fraction

import pytest

from docs.implementation.audit import application_costs as costs


def test_all_three_installations_preserve_the_demand_reversal_and_charge_the_host() -> None:
    observations = costs.verify()
    assert len(observations) == 3
    for apps in observations.values():
        assert apps["shift"]["decision"] == "impact-hold"
        assert apps["shift"]["panels"]["single"]["losses"] == 8
        assert apps["shift"]["panels"]["single"]["upper_ns"] < 0
        assert apps["shift"]["panels"]["single"]["first_host"] is None
        for name, trial in apps.items():
            p = trial["panels"]["all" if name == "digits" else "bulk"]
            assert p["wins"] == 8 and p["host_net_lower_seconds"] > 0
            assert p["first_host"] > p["first_billed"] > 0
    assert observations["3.12.14"]["digits"]["panels"]["all"]["first_host"] == 25242


def test_strict_breakeven_and_independent_student_critical_values() -> None:
    assert costs.critical(8, 0.05) == pytest.approx(2.36462425)
    assert costs.critical(4, 0.05) == pytest.approx(3.18244631)
    assert costs.first(Fraction(1), Fraction(1, 10)) == 11
    assert costs.first(Fraction(), Fraction()) is None


@pytest.mark.parametrize(
    "change,why",
    [
        ("receipt", "receipt"),
        ("count", "traffic"),
        ("decision", "decision"),
        ("first", "projection"),
        ("invoice", "charges"),
        ("charge", "prices"),
        ("host", "clock"),
        ("sign", "paired interval"),
        ("limit", "paired interval"),
    ],
)
def test_rehashing_cannot_turn_a_withheld_change_into_a_paid_win(change: str, why: str) -> None:
    row = costs.checked(costs.RAW, costs.PIN)["matrix"]["3.13.5"]["shift"]
    impact = row["impact"]
    pair = impact["panels"]["single"]["baseline"]
    if change == "receipt":
        impact["root"] = "0" * 64
    elif change == "count":
        pair["comparison"]["request_mix"]["requests"] += 1
    elif change == "decision":
        impact["reasons"] = []
        impact["accepted"] = True
        row["decision"] = "qualified"
        row["suggested"] = impact["candidate"]
    elif change == "first":
        pair["projection"]["first_passing_use"] = 1
    elif change == "invoice":
        impact["charged_through_measurement"]["compute_units"] -= 1
    elif change == "charge":
        impact["policy"]["cost_per_second"] = 0
    elif change == "host":
        row["elapsed_ns"]["total"] -= 1
    elif change == "sign":
        pair["comparison"]["metrics"]["elapsed_ns"]["losses"] = 0
    else:
        metric = pair["comparison"]["metrics"]["elapsed_ns"]
        metric.pop("ratios", None)
        metric["upper"] = 1000
    if change != "receipt":
        impact["root"] = costs.root(impact)
    with pytest.raises(ValueError, match=why):
        costs.review("shift", row)
