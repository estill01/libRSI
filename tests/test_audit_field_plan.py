"""Pre-enrollment checks use synthetic design inputs and preserve all prior evidence."""

from dataclasses import replace

import pytest

from docs.implementation.audit.field_plan import Limits, assess, check_registration, demo, scenario
from examples.learn_transfer_conditions import experiment, source_release
from tests.test_exchange_field import DESIGN, _approve, _roster, _unexpected
from tests.test_exchange_field import ledger as ledger
from tests.test_exchange_field import source as source


def test_generic_bound_misses_a_structurally_impossible_lookup_target():
    request = demo()
    assert request["plan"] == experiment(source_release()).fit.plan.to_dict()
    original = scenario(request)
    assert original["possible"] is False and original["any_mix_ceiling"] == 43
    assert original["first_size"] is None and original["reservation"] == 21_120
    for group in original["groups"]:
        assert not group["projection"]["reasons"]
        assert group["projection"]["required_effect"] == 53
        assert group["projection"]["best_possible"] == 64
        assert group["vs_local_ceiling"] == 63 and group["vs_blanket_ceiling"] == 33
        assert group["blockers"] == ["held_loss"]
    assert original["scope"] == [] and not original["authorized"]


def test_exact_first_balanced_size_and_fixed_reservation():
    request = demo(sensitivity=True)
    sensitivity = scenario(request)
    assert sensitivity["groups"][0]["blockers"] == ["power"]
    first = sensitivity["first_size"]
    assert first["families"] == 1028 and first["reservation"] == 67_848
    request["cells"] = first["cells"]
    actual = scenario(request)
    assert actual["possible"] and actual["projection"] == first["projection"]
    assert actual["scope"] == [] and not actual["authorized"]
    request["cells"][0].update(families=1026, selected=513)
    assert not scenario(request)["possible"]
    request["design"]["budget"] = 67_847
    assert scenario(request)["first_size"] is None
    request["cells"].append(dict(request["cells"][0]))
    with pytest.raises(ValueError, match="Duplicate cell"):
        scenario(request)


def test_no_aggregate_can_rescue_an_adverse_stratum_or_spend(source):
    plan = source["plan"]
    design = replace(DESIGN, strata=("small", "large"), budget=10_000, effect=38)
    cells = {("pilot", "small"): (1000, 400), ("pilot", "large"): (1000, 600)}
    limits = Limits(gain=95, loss=95, study_floor=1, transfer_floor=3)
    result = assess(plan, design, limits, cells)
    overall, large, small = result["groups"]
    assert not overall["blockers"]
    assert large["blockers"] == ["held_loss"] and small["blockers"] == ["selected_gain"]
    assert result["assignment_cost_floor"] == 5 and not result["possible"]
    costly = assess(plan, design, replace(limits, transfer_floor=4), cells)
    assert all("minimum_charge" in g["blockers"] for g in costly["groups"])
    with pytest.raises(ValueError, match="increment bound"):
        assess(plan, design, replace(limits, loss=101), cells)
    with pytest.raises(ValueError, match="integer"):
        replace(limits, transfer_floor=True)


def test_host_can_reject_infeasible_or_changed_registration_before_observation(ledger, source):
    study = ledger.register(DESIGN, _roster(), **source)
    cells = {("pilot", "small"): (200, 100)}
    possible = Limits(gain=100, loss=100)
    expected = assess(study.plan, DESIGN, possible, cells)["projection"]
    check_registration(study, possible, expected)
    with pytest.raises(PermissionError, match="changed"):
        check_registration(study, replace(possible, gain=99), expected)
    blocked = replace(possible, loss=80)
    rejected = assess(study.plan, DESIGN, blocked, cells)["projection"]

    def consent(registered):
        check_registration(registered, blocked, rejected)
        return _approve(registered)

    with pytest.raises(PermissionError, match="rule it out"):
        ledger.run(study.root, authorize=consent, observe=_unexpected)
    assert ledger.read(study.root) == study
