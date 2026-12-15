"""Independent reconciliation of the unrounded source diagnostic and consumer decision."""

from fractions import Fraction

from docs.implementation.audit.scheduling import complement, pair_consumer


def test_paid_pair_has_equal_quality_at_higher_cost_without_calling_a_target():
    facts = complement.check(complement.read())
    row = pair_consumer.review()
    assert row["groups"] == 8 and row["cells"] == 112
    assert row["pairs"] == facts["greedy_extensions"] == 13
    assert tuple(row["proposed"]) == facts["exhaustive"]
    leader, runner, direct = (row["controls"][k] for k in ("leader", "top_two", "complement"))
    assert tuple(direct["order"]) == facts["greedy"]
    assert tuple(runner["order"]) == facts["historical"]
    # Public snapshots receive the original floating reports. The arithmetic
    # reconstruction separately uses integer durations, so compare within 1e-12.
    assert abs(Fraction(row["mean"]) - facts["exhaustive_mean"]) < Fraction(1, 10**12)
    assert Fraction(leader["gross"]) == Fraction(runner["gross"]) > 0
    assert abs(Fraction(runner["gross"]) - facts["mean_gain"]) < Fraction(1, 10**12)
    assert direct["same"] and not runner["same"] and not leader["same"]
    assert Fraction(direct["gross"]) == 0
    assert Fraction(direct["net"]) == (Fraction(13, 1000) - facts["setup"]) / 50
    assert all(Fraction(x["net"]) < 0 for x in (leader, runner, direct))
    assert row["decline"] and row["available"] == 2 and row["calls"] == 0
