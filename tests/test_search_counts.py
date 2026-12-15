"""Exact count receipts survive search, budgeting, replay and source ranking."""

import json
import sys
from fractions import Fraction

import pytest

from librsi.resources import Budget, Ledger
from librsi.search import SearchContext, search
from librsi.search.history import Development, shortlist
from librsi.search.records import scores

BASE = 10**18
MAXIMUM = int(sys.float_info.max)


def _account(size=4):
    return Ledger(Budget(evaluations=size))


def _grid(values, **options):
    return search(
        {"x": list(range(len(values)))},
        lambda c: values[c["x"]],
        ledger=_account(len(values)),
        strategy="grid",
        **options,
    )


@pytest.mark.parametrize("base", [2**53, BASE, -BASE, MAXIMUM - 1, -MAXIMUM + 1])
def test_adjacent_counts_reach_best_front_and_portfolio_history(base):
    result = _grid([(base,), (base + 1,), (base + 1,), (base - 1,)], baseline=(base - 1,))
    assert result.best is result.trials[1]
    assert SearchContext(result.space, result.trials, 1, _account(), 1).best is result.best
    assert result.front == result.trials[1:3]
    assert type(result.trials[0].scores[0]) is int
    assert result.trials[1].scores == (base + 1,)
    expected = [1 / max(abs(base - 1), abs(base)), 1 / max(abs(base), abs(base + 1)), 0, 0]
    assert expected[1] > 0
    assert [trial.reward for trial in result.trials] == expected
    (history,) = result.selector["history"].values()
    assert history["grid"] == expected


def test_reward_uses_first_changed_component_and_exact_mixed_endpoints():
    result = _grid(
        [(BASE, BASE + 1, -5), (BASE, BASE + 1, -4), (BASE + 1, 0, -10), (BASE, MAXIMUM, 20)],
        baseline=(float(BASE), float(BASE), 1),
    )
    assert [t.reward for t in result.trials] == [1 / (BASE + 1), 1 - 4 / 5, 1 / (BASE + 1), 0]
    assert result.best is result.trials[2]
    # The actual float lies one count above this integer, although converting
    # that integer to float first would make both endpoints identical.
    mixed = _grid([(float(BASE),)], baseline=(BASE - 1,))
    assert mixed.trials[0].reward == 1 / BASE
    opposite = _grid([(MAXIMUM,)], baseline=(-MAXIMUM,))
    assert opposite.trials[0].reward == 1


def test_finite_range_rejects_overflow_before_rounding_and_charges_bad_answers():
    for value in (
        MAXIMUM + 1,
        -MAXIMUM - 1,
        10**400,
        True,
        float("nan"),
        float("inf"),
    ):
        with pytest.raises(ValueError, match="finite"):
            scores((value,))
    for huge in (Fraction(10**400), Fraction(MAXIMUM + 1), Fraction(-MAXIMUM - 1)):
        with pytest.raises(ValueError, match="finite"):
            _grid([(huge,)])
    account = _account(1)
    with pytest.raises(ValueError, match="finite"):
        search({"x": [1]}, lambda _: (0,), ledger=account, baseline=(MAXIMUM + 1,))
    assert account.remaining_evaluations == 1
    with pytest.raises(ValueError, match="finite"):
        search({"x": [1]}, lambda _: (MAXIMUM + 1,), ledger=account)
    assert account.remaining_evaluations == 0


def test_ordinary_scores_and_existing_float_receipts_retain_their_roots():
    # Recorded before integer preservation. The last case is already a float.
    for gain, root in (
        (1, "08db647e252298e88ec790df7a1b2f9e65112ad27a011f4f58dd8a1c3c0d128b"),
        (0.75, "fa86508e2f78ef327eda49538bae3240e6f75f911d4e1c41b3b8925dc615eeb2"),
        (1e16, "250aa0ae07534ee48769710268c6a9558aac63f34538299492c6a8e5d8c72137"),
    ):
        result = _grid([(gain + x,) for x in range(3)], seed=42, baseline=(gain - 1,))
        assert all(type(t.scores[0]) is float for t in result.trials)
        assert result.root == root
    assert type(scores((2**53 - 1,))[0]) is float
    assert _grid([(Fraction(1, 2),)]).trials[0].scores == (0.5,)


def test_checkpoint_keeps_adjacent_counts_and_rejects_a_rounded_baseline(tmp_path):
    path = tmp_path / "counts.json"
    calls = []

    def measure(config):
        calls.append(config["x"])
        return (BASE + config["x"],)

    def run(baseline, limit):
        return search(
            {"x": [0, 1, 2]},
            measure,
            ledger=_account(),
            strategy="grid",
            max_trials=limit,
            baseline=(baseline,),
            checkpoint=path,
            problem_id="counter-v1",
        )

    run(BASE, 2)
    saved = json.loads(path.read_text())["data"]["trials"]
    assert type(saved[0]["scores"][0]) is int
    assert saved[1]["scores"] == [BASE + 1]
    for changed in (BASE + 1, float(BASE)):
        with pytest.raises(ValueError, match="identity mismatch"):
            run(changed, 3)
    resumed = run(BASE, 3)
    assert calls == [0, 1, 2]
    fresh = _grid([(BASE + x,) for x in range(3)], baseline=(BASE,), max_trials=3)
    assert resumed.root == fresh.root


def test_legacy_float_checkpoint_cannot_restore_lost_counts(tmp_path):
    options = dict(checkpoint=tmp_path / "old.json", problem_id="float-v1", max_trials=2)
    # Reproduce the old representation where both observations were floats.
    old = _grid([(float(BASE),), (float(BASE + 1),)], baseline=(float(BASE),), **options)
    assert old.front == old.trials
    values = [(BASE,), (BASE + 1,)]
    with pytest.raises(ValueError, match="identity mismatch"):
        _grid(values, baseline=(BASE,), **options)
    restored = _grid(values, baseline=(float(BASE),), **options)
    assert restored.root == old.root and type(restored.trials[0].scores[0]) is float
    assert _grid(values, baseline=(BASE,), max_trials=2).root != old.root


def test_parallel_recovery_preserves_paid_integer_answer_behind_failed_peer(tmp_path):
    path = tmp_path / "pending.json"
    account = _account(2)
    options = dict(
        space={"x": [0, 1]}, strategy="grid", workers=2, checkpoint=path, problem_id="counts-v1"
    )

    def partial(config):
        if config["x"] == 0:
            raise RuntimeError("interrupted")
        return (BASE + 1,)

    with pytest.raises(RuntimeError, match="interrupted"):
        search(**options, evaluate=partial, ledger=account)
    outstanding = json.loads(path.read_text())["data"]["outstanding"]
    assert outstanding[1]["answer"]["scores"] == [BASE + 1]

    def missing(config):
        assert config["x"] == 0
        return (BASE,)

    recovered = Ledger.resume(account.checkpoint())
    result = search(**options, evaluate=missing, ledger=recovered)
    assert result.best is result.trials[1]
    assert result.trials[1].reward == 1 / (BASE + 1)
    assert recovered.usage["evaluations"] == 2


def test_history_preserves_an_advantage_of_half_a_count():
    sources = []
    for seed in (0, 1):
        run = _grid([(BASE,), (BASE + seed,)], seed=seed)
        sources.append(
            Development(str(seed), run, context="counts/v1", maximize="saved", fallback=BASE)
        )
    method = shortlist(sources, context="counts/v1", maximize="saved", target="fresh", limit=1)
    assert method.configs[0]["x"] == 1
    assert method.means == (BASE + Fraction(1, 2),)
    assert float(method.means[0]) == float(BASE)


def test_large_float_history_does_not_reverse_the_measured_integer_winner():
    # The nearest representable float is 8,388,608 counts below the
    # integer suggested by its short decimal representation.
    previous = 1e23
    winner = int(previous) + 1
    assert previous < winner < 10**23
    sources = []
    for i in (1, 2):
        result = _grid([(previous,), (winner,)], seed=i)
        assert result.best is result.trials[1]
        sources.append(
            Development(str(i), result, context="tasks-v1", maximize="units", fallback=previous)
        )
    method = shortlist(sources, target="third", context="tasks-v1", maximize="units", limit=2)
    assert [row["x"] for row in method.configs] == [1, 0]
    assert method.means == (winner, int(previous))
