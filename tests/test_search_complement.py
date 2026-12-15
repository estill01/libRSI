"""Two mandatory probes, their fitted value and their actual target behavior."""

from dataclasses import FrozenInstanceError
from decimal import Decimal
from fractions import Fraction

import pytest

from librsi.identity import canonical_json
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger
from librsi.search import history, search
from librsi.search.history import Development, complement, screen_pair, shortlist

SPACE = {"lane": ["a", "b", "c", "d"]}
PRICES = {"proposal": 1.3, "leader": 0.1, "top_two": 0.2, "complement": 0.2}
REVERSED = ({"lane": "c"}, {"lane": "a"})


def _row(name, scores, seed, fallback, *, space=SPACE):
    result = search(
        space,
        lambda c: (scores[c["lane"]],),
        strategy="grid",
        seed=seed,
        ledger=Ledger(Budget(evaluations=4)),
    )
    return Development(name, result, context="routing-v1", maximize="points", fallback=fallback)


def _sources():
    return [
        _row("north", dict(a=10, b=9, c=0, d=0), 1, 0),
        _row("south", dict(a=0, b=6, c=10, d=10), 2, 6),
    ]


def _options(**options):
    return dict(
        dict(target="west", context="routing-v1", maximize="points", max_cells=8), **options
    )


def test_best_addition_uses_fallback_and_grid_ties_without_changing_shortlist():
    sources = _sources()
    ordinary = shortlist(sources, target="west", context="routing-v1", maximize="points", limit=2)
    # Recorded before adding the comparator.
    assert ordinary.root == "72b0c45d9f813314fbc13535e657bf9ffa7b6c116a25a69e572e166da7252289"
    assert [c["lane"] for c in ordinary.configs] == ["a", "b"]
    method = complement(sources, **_options())
    assert [c["lane"] for c in method.configs] == ["a", "c"]
    assert method.means == (8, 5)
    assert complement(sources[::-1], **_options()).root == method.root
    unfloored = [sources[0], _row("south", dict(a=0, b=6, c=10, d=10), 2, 0)]
    assert complement(unfloored, **_options()).configs[0]["lane"] == "b"
    changed = [_row("north", dict(a=10, b=9, c=0, d=0), 3, 0), sources[1]]
    assert complement(changed, **_options()).root != method.root


def test_equal_actions_differ_from_equal_fits_and_charges_are_independent():
    sources = _sources()
    report = screen_pair(sources, REVERSED, costs=PRICES, **_options())
    assert report.method == complement(sources, **_options())
    assert report.pairs == 3
    assert (report.groups, report.cells, report.proposal_mean) == (2, 8, 10)
    assert report.complement.same_actions and report.complement.gross == 0
    assert report.complement.mean == 10 and report.complement.net == Fraction(-11, 10)
    assert report.leader.gross == report.top_two.gross == 2
    assert report.leader.net == Fraction(4, 5) and report.top_two.net == Fraction(9, 10)
    assert not report.leader.same_actions and not report.top_two.same_actions
    other = screen_pair(sources, [{"lane": "a"}, {"lane": "d"}], costs=PRICES, **_options())
    assert other.complement.gross == 0 and not other.complement.same_actions
    cheaper = screen_pair(sources, REVERSED, costs={**PRICES, "proposal": 0.1}, **_options())
    assert cheaper.complement.net == Fraction(1, 10)
    assert len({report.root, other.root, cheaper.root}) == 3
    for row, field in ((report, "proposal_cost"), (report.leader, "net")):
        with pytest.raises(FrozenInstanceError):
            setattr(row, field, None)


def test_pair_excluding_leader_can_win_by_half_a_count_and_only_break_even():
    b = 10**18
    sources = [
        _row("one", dict(a=b + 3, b=b + 4, c=b, d=b), 1, b),
        _row("two", dict(a=b + 3, b=b, c=b + 4, d=b), 2, b),
    ]
    costs = dict.fromkeys(PRICES, b)
    report = screen_pair(
        sources,
        [{"lane": "b"}, {"lane": "c"}],
        costs={**costs, "proposal": Decimal("1000000000000000000.5")},
        **_options(),
    )
    assert report.proposal_mean == b + 4
    assert report.pairs == 4
    assert report.top_two.mean == report.complement.mean == b + Fraction(7, 2)
    assert report.complement.gross == Fraction(1, 2) and report.complement.net == 0
    assert not report.complement.same_actions and report.leader.net == Fraction(1, 2)


def test_typed_grid_identity_rejects_duplicates_unknown_points_and_unsafe_costs():
    sources = [
        _row(name, {1: 0}, seed, 0, space={"lane": [1, True, 1.0]})
        for seed, name in enumerate(("left", "right"))
    ]

    def check(*values, costs=PRICES):
        return screen_pair(sources, [{"lane": x} for x in values], costs=costs, **_options())

    assert check(True, 1).complement.same_actions
    assert not check(1, 1.0).complement.same_actions
    for pair in ((1,), (1, 1), (1, True, 1.0), (True, 2)):
        with pytest.raises(ValueError):
            check(*pair)
    for prices in (
        {},
        {**PRICES, "extra": 0},
        *({**PRICES, "leader": x} for x in (-1, True, float("inf"), "1")),
    ):
        with pytest.raises(ValueError):
            check(1, True, costs=prices)


def test_real_search_and_checkpoint_bind_method_even_with_identical_action_order(tmp_path):
    sources = _sources()
    method = complement(sources, **_options())
    calls = []

    def run(strategy, **options):
        def measure(config):
            calls.append(config["lane"])
            return (int(config["lane"] == "d"),)

        return search(
            SPACE,
            measure,
            ledger=Ledger(Budget(evaluations=3)),
            strategy=strategy.name,
            strategies={strategy.name: strategy},
            **options,
        )

    checkpoint = dict(checkpoint=tmp_path / "order", problem_id="west/v1")
    result = run(method, **checkpoint)
    assert calls == ["a", "c"] and result.stop_reason == "abstained"
    assert result.best is not None and result.best.scores == (0,)  # Missed d under shift.
    assert [trial.provenance["rank"] for trial in result.trials] == [1, 2]
    assert all(t.provenance["root"] == method.root for t in result.trials)
    assert all(
        k not in canonical_json(result.to_dict()) for k in ("north", "south", "west", "routing-v1")
    )
    assert run(complement(sources[::-1], **_options()), **checkpoint).root == result.root
    with pytest.raises(ValueError, match="identity mismatch"):
        run(complement(sources, **_options(target="fresh")), **checkpoint)
    assert calls == ["a", "c"]
    blocked = run(method, feasible=lambda c: c["lane"] != "a")
    assert [t.config["lane"] for t in blocked.trials] == ["c"]
    same = [_row(name, dict.fromkeys("abcd", 1), i, 0) for i, name in enumerate(("left", "right"))]
    ordered = shortlist(same, target="west", context="routing-v1", maximize="points", limit=2)
    direct = complement(same, **_options())
    assert ordered.configs == direct.configs and ordered.root != direct.root
    with pytest.raises(ValueError, match="generated name"):
        search(
            SPACE,
            lambda _: (1,),
            ledger=Ledger(Budget(evaluations=2)),
            strategy=ordered.name,
            strategies={ordered.name: direct},
        )


def test_work_is_bounded_checked_and_never_invents_an_evaluation(monkeypatch):
    sources = _sources()
    for cap in (None, True, 7, 8.0):
        with pytest.raises(ValueError, match="max_cells"):
            complement(sources, **_options(max_cells=cap))
    for change in (dict(target="north"), dict(context="different"), dict(maximize="other")):
        with pytest.raises(ValueError):
            screen_pair(sources, REVERSED, costs=PRICES, **_options(**change))
    with pytest.raises(ValueError, match="reused"):
        complement([sources[0]] * 2, **_options())
    work = []
    pair = history._Table.pair_mean

    def tracked(table, left, right, ledger):
        work.append((left, right))
        return pair(table, left, right, ledger)

    monkeypatch.setattr(history._Table, "pair_mean", tracked)
    account = Ledger(Budget(evaluations=0, compute_units=0, model_calls=0))
    complement(sources, **_options(ledger=account))
    assert work == [(0, 1), (0, 2), (0, 3)]
    assert all(account.usage[k] == 0 for k in ("evaluations", "compute_units", "model_calls"))
    account.cancel()
    with pytest.raises(Cancelled):
        screen_pair(sources, REVERSED, costs=PRICES, **_options(ledger=account))
    deadline = Ledger(Budget(seconds=15), clock=iter(range(50)).__next__)
    with pytest.raises(BudgetExceeded, match="seconds"):
        complement(sources, **_options(ledger=deadline))
