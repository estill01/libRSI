"""Small invented jobs for the portfolio study. No terminal performance inputs."""

import pytest

from docs.implementation.audit.scheduling import collect as c
from docs.implementation.audit.scheduling.estimate import estimate, receipt

JOB = {
    "duration_matrix": [[3, 5, 2], [2, 3, 3], [1, 2, 6]],
    "machines_matrix": [[0, 1, 2], [1, 2, 0], [1, 0, 2]],
    "metadata": {"lower_bound": 11},
}


def test_every_order_is_a_complete_witness_and_an_omission_is_rejected():
    for method in (c.BASE, *c.RULES):
        makespan, order = c.solve(JOB, method)
        assert len(order) == 9 and makespan >= 11
        assert c.witness(JOB, order) == makespan
        with pytest.raises(ValueError, match="Incomplete"):
            c.witness(JOB, order[:-1])
        with pytest.raises(ValueError, match="Invalid job"):
            c.witness(JOB, b"\x03" + order[1:])


def test_negative_pilot_pays_full_setup_and_uses_fallback_even_after_rejection():
    groups = {
        group: [f"{group}-{i}" for i in range(count)]
        for group, count in (("development", 8), ("qualification", 10), ("confirmation", 10))
    }
    groups["terminal"] = [f"swv{i}" for i in range(11, 21)] + [f"ta{i}" for i in range(41, 81)]
    tasks = {k: JOB for jobs in groups.values() for k in jobs}
    source = c.run_source(tasks, groups)
    source.update(provenance=dict(groups=groups), cpu_ns=500_000_000, wall_ns=600_000_000)
    assert not source["qualified"]
    assert source["evaluations"] == 300 and source["compute_units"] == 91
    target = c.run_target(tasks, groups, source)
    assert target["evaluations"] == 1600
    bill = receipt("ta42", source, target, view="screened", horizon=50)
    assert bill["recursive"]["changes"] == bill["original"]["changes"]
    assert bill["recursive"]["evaluations"] == bill["reinvest"]["evaluations"] == 8
    assert bill["recursive"]["setup"] == 6 and bill["original"]["evaluations"] == 2
    assert bill["one"]["evaluations"] == 1
    result = estimate(source, target)
    assert result["settings"] == 24
    actual = result["reports"]["screened"]["50"]["all"]["pilot"]
    assert actual["effects"]["original"]["mean"] == pytest.approx(-0.6 - (0.5 + 0.091) / 50)
    assert "insufficient-net-gain/original" in actual["reasons"]
    del target["terminal"]["ta80"]
    with pytest.raises(ValueError, match="Incomplete terminal"):
        estimate(source, target)
