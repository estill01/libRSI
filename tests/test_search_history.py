"""Reuse ranks proposals. The host still pays for new measurements and decides."""

from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
from typing import TypedDict

import pytest

from librsi.identity import FrozenMap, canonical_json, digest
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger
from librsi.search import Integer, Real, SearchContext, SearchResult, Space, search
from librsi.search.history import Development, shortlist


class _Plan(TypedDict):
    context: str
    maximize: str


SPACE = Space({"lane": ["a", "b", "c"]})
PLAN = _Plan(context="private-task-v1", maximize="private-score")
LEFT = {"a": 10, "b": 9, "c": 7}
RIGHT = {"a": 0, "b": 8, "c": 5}


def _ledger(n=3):
    return Ledger(Budget(evaluations=n, model_calls=0))


def _run(table, seed=1, space=SPACE):
    return search(
        space, lambda c: (table[c["lane"]],), strategy="grid", ledger=_ledger(), seed=seed
    )


def _sources():
    return [
        Development("private-north", _run(LEFT), fallback=0, **PLAN),
        Development("private-south", _run(RIGHT, 2), fallback=9, **PLAN),
    ]


def _rank(sources=None, **options):
    plan = dict(**PLAN, target="private-target", limit=2)
    return shortlist(_sources() if sources is None else sources, **{**plan, **options})


def _target(method, *, space=SPACE, ledger=None, name=None, **options):
    name = name or method.name
    return search(
        space,
        lambda c: ({"a": 0, "b": 1, "c": 100}[c["lane"]],),
        ledger=ledger or _ledger(),
        baseline=(4,),
        strategy=name,
        strategies={name: method},
        **options,
    )


def test_fallback_changes_order_and_parallel_target_can_lose_under_shift():
    sources = _sources()
    method = _rank(sources)
    assert method.means == (Fraction(19, 2), 9)
    assert [c["lane"] for c in method.configs] == ["a", "b"]
    no_floor = Development("private-south", _run(RIGHT, 2), fallback=0, **PLAN)
    assert _rank([sources[0], no_floor]).configs[0]["lane"] == "b"
    account = _ledger()
    result = _target(method, ledger=account, workers=2)
    assert result.stop_reason == "abstained"
    assert account.remaining_evaluations == 1 and account.usage["model_calls"] == 0
    assert tuple(t.config for t in result.trials) == method.configs
    assert [t.provenance["rank"] for t in result.trials] == [1, 2]
    assert all(t.strategy == method.name and not t.dimensions for t in result.trials)
    assert result.best is not None and result.best.scores == (1.0,)  # Below the live fallback.
    full = _target(_rank(limit=3))
    assert full.best is not None and full.best.scores == (100.0,)


def test_frozen_summary_binds_declarations_without_exporting_host_data():
    sources = _sources()
    original = _rank(sources)
    assert _rank(sources[::-1]).root == original.root
    assert original.root != _rank(limit=1).root
    assert original.root != _rank(target="other").root
    changed = Development("private-north", _run(LEFT, 7), fallback=0, **PLAN)
    revision = _rank([changed, sources[1]])
    assert revision.configs == original.configs and revision.root != original.root
    sources.clear()
    for record, key in ((changed, "fallback"), (original, "configs")):
        with pytest.raises(FrozenInstanceError):
            setattr(record, key, None)
    result = _target(original)
    provenance = result.trials[0].provenance
    assert provenance["root"] == original.root
    assert provenance["limit"] == 2 and provenance["space"] == SPACE.root
    assert provenance["evidence"] == digest(sorted(row.root for row in _sources()))
    assert provenance["context"] == digest([PLAN["context"], PLAN["maximize"], "private-target"])
    assert set(provenance) == {
        "root",
        "rank",
        "schema",
        "limit",
        "space",
        "order",
        "context",
        "evidence",
    }
    assert "private-" not in canonical_json(result.to_dict())


def test_exact_means_and_grid_ties_do_not_depend_on_encounter_order():
    base = 10**16
    one = _run(dict.fromkeys("abc", base))
    two = _run({"a": base, "b": base + 2, "c": base + 2}, 2)
    reversed_trials = SearchResult(two.trials[::-1], two.selector, two.stop_reason, SPACE)
    result = _rank(
        [
            Development("one", one, fallback=0, **PLAN),
            Development("two", reversed_trials, fallback=0, **PLAN),
        ]
    )
    assert result.means == (base + 1, base + 1)
    assert float(result.means[0]) == float(base)
    assert [c["lane"] for c in result.configs] == ["b", "c"]


def test_identity_rejects_duplicate_groups_and_retimed_copies():
    original = _run(LEFT)
    first = Development("one", original, fallback=0, **PLAN)
    retimed = SearchResult(
        tuple(replace(t, provenance=FrozenMap({"clock": 55})) for t in original.trials),
        original.selector,
        original.stop_reason,
        SPACE,
    )
    assert original.root != retimed.root
    reordered = SearchResult(original.trials[::-1], original.selector, original.stop_reason, SPACE)
    for group, result, fallback in (
        ("one", _run(RIGHT, 2), 0),
        ("two", original, 0),
        ("two", original, 5),
        ("two", retimed, 0),
        ("two", reordered, 0),
    ):
        other = Development(group, result, fallback=fallback, **PLAN)
        with pytest.raises(ValueError, match="reused"):
            _rank([first, other])
    independent = Development("two", _run(LEFT, 2), fallback=0, **PLAN)
    assert _rank([first, independent]).means == (10, 9)
    with pytest.raises(ValueError, match="reused"):
        _rank([first, independent], target="one")


def test_missing_groups_bad_limits_or_wrong_context_fail_closed():
    with pytest.raises(ValueError, match="two"):
        _rank(_sources()[:1])
    with pytest.raises(ValueError, match="Development"):
        _rank([_sources()[0], _run(LEFT)])
    for limit in (True, 0, 4, 1.5):
        with pytest.raises(ValueError, match="limit"):
            _rank(limit=limit)
    for values in (dict(context="new"), dict(maximize="other"), dict(target=" padded")):
        with pytest.raises(ValueError):
            _rank(**values)
    with pytest.raises(ValueError, match="identity"):
        Development("", _run(LEFT), fallback=0, **PLAN)
    for fallback in (True, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="finite"):
            Development("one", _run(LEFT), fallback=fallback, **PLAN)


def test_reject_partial_duplicate_changed_and_non_scalar_measurements():
    original = _run(LEFT)
    a, b, c = original.trials
    invalid = [
        (a, b),
        (a, a, c),
        (a, b, c, replace(c, config=FrozenMap({"lane": "d"}))),
        (a, b, replace(c, scores=(0, 1))),
        (a, b, replace(c, scores=(True,))),
        (a, b, replace(c, scores=(float("nan"),))),
        (a, b, replace(c, dimensions=FrozenMap({"lane": {}}))),
    ]
    for trials in invalid:
        result = SearchResult(trials, original.selector, "limit", SPACE)
        with pytest.raises(ValueError):
            Development("one", result, fallback=0, **PLAN)
    for reason in ("paused", "failure"):
        with pytest.raises(ValueError, match="completed"):
            Development("one", SearchResult(original.trials, {}, reason, SPACE), fallback=0, **PLAN)


def test_finite_space_and_target_bind_every_choice_in_order():
    different = Space({"lane": ["c", "a", "b"]})
    revised = Development("other", _run(RIGHT, 2, different), fallback=0, **PLAN)
    with pytest.raises(ValueError, match="development spaces"):
        _rank([_sources()[0], revised])
    account = _ledger()
    with pytest.raises(ValueError, match="target space"):
        _target(_rank(), space=different, ledger=account)
    assert account.remaining_evaluations == 3
    continuous = search(
        {"x": Real(0, 1, points=3)}, lambda _: (1,), strategy="grid", ledger=_ledger()
    )
    with pytest.raises(ValueError, match="finite"):
        Development("one", continuous, fallback=0, **PLAN)


def test_bounded_grid_walk_on_huge_incomplete_space(monkeypatch):
    result = search({"x": Integer(0, 10**30)}, lambda _: (1,), strategy="grid", ledger=_ledger(1))
    original = Space.grid
    visited = []

    def checked(space):
        for config in original(space):
            visited.append(config)
            assert len(visited) <= 2
            yield config

    monkeypatch.setattr(Space, "grid", checked)
    with pytest.raises(ValueError, match="complete"):
        Development("one", result, fallback=0, **PLAN)
    assert len(visited) == 2


def test_typed_choices_and_conditional_integers_survive_exclusions():
    space = Space({"x": [1, True, 1.0], "y": Integer(2, 3, when={"x": True})})
    sources = []
    for seed in (1, 2):
        result = search(space, lambda _: (1,), strategy="grid", seed=seed, ledger=_ledger(4))
        sources.append(Development(str(seed), result, fallback=0, **PLAN))
    method = _rank(sources, limit=4)
    result = search(
        space,
        lambda _: (1,),
        ledger=_ledger(4),
        exclude=[{"x": 1}],
        strategy=method.name,
        strategies={method.name: method},
    )
    assert [digest(t.config) for t in result.trials] == [
        digest({"x": True, "y": 2}),
        digest({"x": True, "y": 3}),
        digest({"x": 1.0}),
    ]


def test_exclusions_and_filters_skip_without_expanding_the_shortlist():
    method = _rank()
    excluded = _target(method, exclude=[{"lane": "a"}])
    assert [t.config["lane"] for t in excluded.trials] == ["b"]
    assert excluded.trials[0].provenance["rank"] == 2
    blocked = _target(method, feasible=lambda c: c["lane"] != "a")
    assert [t.config["lane"] for t in blocked.trials] == ["b"]
    assert blocked.trials[0].provenance["rank"] == 2
    assert blocked.stop_reason == "abstained"
    assert not _target(method, feasible=lambda _: False).trials
    aliased = _target(method, equivalent=lambda _: "same")
    assert len(aliased.trials) == 1 and aliased.stop_reason == "abstained"


def test_budget_cancellation_and_scalar_target_checks():
    method = _rank()
    result = _target(method, ledger=_ledger(1))
    assert len(result.trials) == 1 and result.stop_reason == "budget"
    inner = Ledger(Budget(evaluations=0, compute_units=1))
    nested = _target(method, ledger=inner, evaluation_meter="compute_units", max_trials=1)
    assert len(nested.trials) == 1 and inner.remaining_compute_units == 0
    context = SearchContext(SPACE, (), 1, _ledger(), 0)
    assert method.propose(context) is None
    wrong = replace(result.trials[0], scores=(1, 2))
    with pytest.raises(ValueError, match="one maximized"):
        method.propose(replace(context, trials=(wrong,), remaining=1))
    context.ledger.cancel()
    with pytest.raises(Cancelled):
        method.propose(context)

    def deadline():
        return Ledger(Budget(seconds=2), clock=iter(range(4)).__next__)

    with pytest.raises(BudgetExceeded, match="seconds"):
        Development("one", _run(LEFT), fallback=0, ledger=deadline(), **PLAN)
    with pytest.raises(BudgetExceeded, match="seconds"):
        _rank(ledger=deadline())


def test_history_name_pins_resume_and_aliases_fail_before_work(tmp_path):
    original, changed = _rank(), _rank(limit=1)
    args = dict(checkpoint=tmp_path / "bound", problem_id="run/v1", max_trials=1)
    old = _target(original, **args)
    assert _target(_rank(), **args).trials == old.trials
    with pytest.raises(ValueError, match="identity mismatch"):
        _target(changed, **args)
    for alias in ("unversioned", original.name):
        account = _ledger(1)
        with pytest.raises(ValueError, match="generated name"):
            _target(changed, name=alias, ledger=account, **args)
        assert account.remaining_evaluations == 1

    from librsi.tuning import prepare

    with pytest.raises(ValueError, match="generated name"):
        prepare(lambda: None, [], strategies={"fixed": original})


def test_mismatched_order_or_means_cannot_reuse_the_original_identity():
    method = _rank()
    for changes in (
        dict(configs=method.configs[::-1]),
        dict(means=method.means[::-1]),
        dict(configs=method.configs[:1], means=method.means[:1]),
    ):
        with pytest.raises(ValueError, match="binding"):
            replace(method, **changes)
