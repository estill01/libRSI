from itertools import product

import pytest

from librsi.components import ComponentObservation, analyze_components, component_plan


def observations(values, sample="s", *, condition="trial", forbidden=()):
    return [
        ComponentObservation(
            sample, tuple(enabled), value, enabled not in forbidden, {"kind": condition}
        )
        for enabled, value in values.items()
    ]


def test_absence_and_replacement_are_paired_without_host_dependencies():
    plan = component_plan(["b", "a"])
    assert plan == (("a", "b"), ("b",), ("a",), ())
    cells = observations({"": 8, "a": 2, "b": 2, "ab": 2})
    metrics = analyze_components(cells, components=["a", "b"], direction="decrease")
    assert metrics["exhaustive"]
    report = metrics["overall"]
    assert report["effects"]["a"]["redundant"]
    assert report["effects"]["a"]["effect"] == 0
    (pair,) = report["interactions"]
    assert pair["effect"] == -6
    assert pair["substitutions"] == ({"replace": "a", "with": "b"}, {"replace": "b", "with": "a"})
    assert report["minimal_sufficient"] == (("a",), ("b",))
    assert not report["unverified_minima"]
    assert (
        analyze_components(reversed(cells), components=["b", "a"], direction="decrease") == metrics
    )


def test_pairing_exposes_offsetting_harm_and_effects_specific_to_conditions():
    samples = observations({"": 0, "a": 1, "b": 2, "ab": 9}, sample="left", condition="x")
    samples += observations({"": 0, "a": 2, "b": 8, "ab": 1}, sample="right", condition="y")
    report = analyze_components(samples, components=("a", "b"))
    a = report["overall"]["effects"]["a"]
    assert a["effect"] == 0 and a["benefited"] == a["harmed"] == 1
    assert not a["redundant"]
    by_kind = report["by_condition"]["kind"]
    assert by_kind["x"]["effects"]["a"]["effect"] == 7
    assert by_kind["y"]["effects"]["a"]["effect"] == -7
    assert by_kind["x"]["interactions"][0]["effect"] == 6
    assert by_kind["y"]["interactions"][0]["effect"] == -9
    assert by_kind["y"]["minimal_sufficient"] == (("a",), ("b",))
    assert by_kind["x"]["minimal_sufficient"] == (("a", "b"),)


def test_nonmonotonic_minima_need_more_than_failed_single_deletions():
    # Empty context and the full set work, but nothing in between works.
    partial = observations({"abc": 1, "ab": 0, "ac": 0, "bc": 0, "a": 0, "b": 0, "c": 0})
    report = analyze_components(partial, components=("a", "b", "c"))
    assert not report["exhaustive"]
    assert report["overall"]["unverified_minima"] == (("a", "b", "c"),)
    assert not report["overall"]["minimal_sufficient"]
    complete = analyze_components([*partial, *observations({"": 1})], components=("a", "b", "c"))
    assert complete["overall"]["minimal_sufficient"] == ((),)
    assert complete["exhaustive"]
    assert set(component_plan(["a", "b", "c"], exhaustive=True)) == {
        tuple(c for c, keep in zip("abc", mask, strict=True) if keep)
        for mask in product((False, True), repeat=3)
    }


def test_tolerance_cannot_override_inadmissibility_or_unpaired_substitution():
    cells = observations({"": 0, "a": 4.99, "b": 5, "ab": 5}, forbidden=("b",))
    result = analyze_components(cells, components=("a", "b"), threshold=5, tolerance=0.02)[
        "overall"
    ]
    assert not result["effects"]["a"]["without_admissible"]
    assert not result["effects"]["a"]["redundant"]
    assert result["effects"]["b"]["redundant"]
    assert result["minimal_sufficient"] == (("a",),)
    assert not result["interactions"][0]["substitutions"]
    assert not result["interactions"][0]["all_admissible"]


def test_fifty_components_require_only_one_hundred_cells_for_a_focal_ablation():
    ids = [f"component{i}" for i in range(50)]
    plan = component_plan(ids, focal=ids[:1])
    assert len(plan) == 100
    rows = [ComponentObservation("unit", enabled, len(enabled)) for enabled in plan]
    report = analyze_components(rows, components=ids, focal=ids[:1])
    assert len(report["overall"]["interactions"]) == 49
    assert list(report["overall"]["effects"]) == ids[:1]
    assert report["overall"]["effects"][ids[0]]["effect"] == 1
    assert not report["exhaustive"]
    with pytest.raises(ValueError, match="4096"):
        component_plan(ids, exhaustive=True)


def test_incomplete_or_ambiguous_measurements_fail_closed():
    ok = observations({"": 0, "a": 1})
    for invalid in (
        [],
        ok[:1],
        ok * 2,
        observations({"b": 0}),
        [*ok, *observations({"a": 0}, "other")],
    ):
        with pytest.raises(ValueError):
            analyze_components(invalid, components=("a",))
    with pytest.raises(ValueError, match="conditions changed"):
        analyze_components([ok[0], *observations({"a": 1}, condition="new")], components=("a",))
    with pytest.raises(ValueError, match="axes"):
        analyze_components(
            [*ok, ComponentObservation("s2", (), 1), ComponentObservation("s2", ("a",), 1)],
            components=("a",),
        )
    for bad in ("abc", ["a", "a"], [""], []):
        with pytest.raises(ValueError):
            component_plan(bad)
    with pytest.raises(ValueError):
        component_plan(["a"], exhaustive=1)
    with pytest.raises(ValueError):
        ComponentObservation("x", ("a",), 1, admissible=1)
    for bad_number in (True, "1", float("nan"), float("inf")):
        with pytest.raises(ValueError):
            ComponentObservation("x", ("a",), bad_number)
    with pytest.raises(ValueError):
        analyze_components(ok, components=["a"], tolerance=-1)
    with pytest.raises(ValueError):
        analyze_components(ok, components=["a"], direction="unknown")
