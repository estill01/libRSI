"""Native selector priors, independent history, cost attribution and content replay."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError, replace

import pytest

from librsi.identity import FrozenMap, digest
from librsi.recursion import SelectorProblem, evaluate_selector
from librsi.resources import Budget, Ledger
from librsi.search import Hybrid, Integer, Real, Space, characterize, search, selector_defaults
from librsi.strategy_memory import SelectorRevision, StrategyMemory, TaskContext

SPACE = Space({"x": list(range(64))})


def task(name, seed=9):
    return SelectorProblem(name, SPACE, lambda c: (float(c["x"] == 0),), (0.0,), 3, seed)


def run(problem, strategy, *, ledger=None, **kwargs):
    return search(
        problem.space,
        problem.evaluate,
        baseline=problem.baseline,
        seed=problem.seed,
        ledger=ledger or Ledger(Budget()),
        max_trials=problem.trials,
        strategy=strategy,
        **kwargs,
    )


def history(*, ledger=None, reverse=False, **context):
    memory = StrategyMemory()
    groups = ("random", "grid") if reverse else ("grid", "random")
    for method in groups:
        for seed in range(4):
            problem = task(f"{method}-{seed}", seed)
            result = run(problem, method, ledger=ledger)
            memory.observe(problem, result.trials, selector=result.selector, **context)
    return memory


def test_revision_drives_native_search():
    account = Ledger(Budget(evaluations=30))
    memory = history(ledger=account)
    assert account.usage["evaluations"] == memory.total_cost == 24
    target = task("held-apart")
    revisions = memory.propose(
        replace(target, evaluate=lambda *_: pytest.fail("opened a target label"))
    )
    assert len(revisions) == len({r.root for r in revisions}) == 3
    revision = revisions[0]
    assert revision.initial_root == digest(selector_defaults())
    assert revision.sample_count == 4 and revision.expected_gain == 1
    assert revision.variance == 0 and revision.success_probability == pytest.approx(5 / 6)
    assert revision.evidence["method"] == "grid" and revision.evidence["incumbent"] == "random"
    assert revision.evidence["non_improvements"] == 20
    assert set(revision.selector) == set(selector_defaults())
    assert set(revision.training_ids) == {f"{s}-{i}" for s in ("random", "grid") for i in range(4)}
    context = digest([characterize(target.space), ""])
    assert revision.selector["history"][context]["random"] == (0.0,) * 4
    assert all(0 < x < 1 for x in revision.selector["history"][context]["grid"])
    before = evaluate_selector(revision.initial, target, ledger=account)
    after = evaluate_selector(revision.selector, target, ledger=account)
    assert before["cost"] == after["cost"] == 3
    assert before["utility"] == 0 < after["utility"] == 1
    assert account.remaining_evaluations == 0


def test_unrelated_work_and_holdouts_are_rejected():
    settings = dict(
        family="routing", version="tickets-v2", features={"priority": "reported", "size": 3}
    )
    memory = history(**settings)
    target = task("new")
    assert memory.propose(target) == ()
    for diff in ({"version": "v3"}, {"family": "unrelated"}, {"features": {"priority": "other"}}):
        assert memory.propose(target, **{**settings, **diff}) == ()
    for changed in (
        replace(target, trials=40),
        replace(target, space=Space({"x": Real(-1, 1)})),
        replace(target, space=Space({"x": [0, 1]})),
        replace(target, baseline=(0.0, 0.0)),
        replace(target, cost_weight=0.1),
        target.lift(3),
    ):
        assert memory.propose(changed, **settings) == ()
    (revision,) = memory.propose(target, limit=1, native_family="deployment", **settings)
    assert revision.compatible(target, **settings)
    assert not revision.compatible(task("grid-1"), **settings)
    assert not revision.compatible(target)
    assert (
        evaluate_selector(revision.selector, target, ledger=Ledger(Budget()), family="deployment")[
            "gain"
        ]
        == 1
    )
    assert not memory.propose(target, exclude=revision.training_ids, **settings)
    (without,) = memory.propose(target, limit=1, exclude=["grid-1"], **settings)
    assert without.sample_count == 3 and "grid-1" not in without.training_ids
    result = run(target, "grid")
    for split in ("qualification", "confirmation", "verification", "audit"):
        with pytest.raises(ValueError, match="development"):
            memory.observe(target, result.trials, stage=split)
        record = {**result.trials[0].to_dict(), "provenance": {"split": split}}
        with pytest.raises(ValueError, match="development"):
            memory.observe(target, [record])
    assert len(memory) == 8


def test_replay_and_import_preserve_failures(tmp_path):
    memory = history()
    assert history(reverse=True).root == memory.root
    target = task("new")
    before = memory.propose(target)[0]
    for i in range(24):
        problem = task(f"failed-{i}")
        memory.observe(problem, (), failed=True, failed_strategy="grid", cost=3)
    memory.observe(task("unattributed"), (), failed=True, cost=2)
    assert memory.total_cost == 98
    revision = memory.propose(target)[0]
    assert revision.evidence["failed"] == 25
    assert revision.evidence["cost"] == 98 and revision.evidence["method"] != "grid"
    assert revision.sample_count == 0 and revision.expected_gain == 0
    assert revision.evidence["method_scores"]["grid"] < before.evidence["method_scores"]["grid"]
    assert revision.root != before.root and len(before.training_ids) == 8
    path = tmp_path / "history" / "version.json"
    memory.save(path)
    original = path.read_bytes()
    restored = StrategyMemory.load(path)
    assert restored.root == memory.root and restored.total_cost == 98
    assert restored.propose(target) == memory.propose(target)
    restored.save(path)
    assert path.read_bytes() == original
    packed = json.loads(json.dumps(revision.to_dict()))
    assert SelectorRevision.from_dict(packed) == revision
    packed["selector"]["transfer"] = 0.01
    with pytest.raises(ValueError, match="digest"):
        SelectorRevision.from_dict(packed)
    with pytest.raises(FrozenInstanceError):
        revision.expected_gain = 20
    with pytest.raises(TypeError):
        revision.selector["transfer"] = 0.4
    raw = memory.to_dict()
    raw["observations"][0]["cost"] = 0
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="digest"):
        StrategyMemory.load(path)


def test_deduplicate_task_trace_and_declared_evidence_before_training():
    p = task("case")
    result = run(p, "grid")
    memory = StrategyMemory()
    row = memory.observe(p, result.trials)
    assert memory.observe(p, [t.to_dict() for t in result.trials]) == row
    assert len(memory) == 1 and memory.total_cost == 3
    with pytest.raises(ValueError, match="conflicting"):
        memory.observe(p, result.trials, cost=4)
    with pytest.raises(ValueError, match="duplicate"):
        memory.observe(replace(p, name="renamed", seed=12), result.trials)
    with pytest.raises(ValueError, match="duplicate configuration"):
        memory.observe(replace(p, name="duplicate"), [result.trials[0]] * 2)
    p2 = task("another", 1)
    r2 = run(p2, "random")
    memory.observe(p2, r2.trials, evidence_ids=("case-group", "payload"))
    with pytest.raises(ValueError, match="overlapping"):
        memory.observe(task("third"), (), failed=True, evidence_ids=("case-group", "another-group"))
    with pytest.raises(ValueError, match="duplicate source"):
        memory.observe(task("third"), (), failed=True, evidence_ids=("a", "a"))
    revision = memory.propose(task("target"))[0]
    assert {"case-group", "payload"} <= set(revision.training_ids)
    assert memory.propose(task("target"), exclude=["payload"]) == ()
    assert memory.propose(task("case-group")) == ()


def test_constraints_and_failed_or_transferred_runs_never_earn_credit():
    memory = StrategyMemory()
    for i in range(3):
        p = replace(
            task(str(i), i), baseline=(0.0, 0.0), gain_index=1, evaluate=lambda _: (-1.0, 100.0)
        )
        result = run(p, "grid")
        rows = [{**trial.to_dict(), "reward": 1.0} for trial in result.trials]
        episode = memory.observe(p, rows)
        assert all(not item["gain"] and not item["reward"] for item in episode["samples"])
    assert not memory.propose(replace(p, name="other"))
    p = task("lost")
    result = run(p, "grid")
    lost = memory.observe(p, result.trials, failed=True, cost=4)
    assert all(item["gain"] == 0 for item in lost["samples"])
    transfer = replace(result.trials[0], strategy="transfer", reward=100.0)
    paid = memory.observe(task("paid"), [transfer])
    assert paid["samples"][0]["reward"] == 0 and memory.total_cost == 14
    assert not memory.propose(task("fresh"))


def test_utility_contrasts_include_failed_and_partial_work():
    memory = StrategyMemory()
    for method in ("grid", "random"):
        for i in range(4):
            p = replace(task(f"{method}-{i}", i), cost_weight=0.1)
            result = run(p, method)
            memory.observe(
                p,
                result.trials,
                failed=method == "grid" and i == 0,
                cost=5 if method == "grid" else 3,
            )
    target = replace(task("new"), cost_weight=0.1)
    revision = memory.propose(target)[0]
    assert revision.sample_count == 4
    assert revision.expected_gain == pytest.approx(0.75 - 0.2)
    assert revision.variance == pytest.approx(0.25)
    assert revision.evidence["cost"] == 32
    assert revision.evidence["failed"] == 1
    with pytest.raises(ValueError, match="account for all"):
        memory.observe(target, run(target, "grid").trials, cost=2)


def test_mixed_arms_compare_equal_exposures_and_only_count_one_task():
    memory = StrategyMemory()
    for i in range(4):
        p = task(f"mixed-{i}", i)
        result = run(p, "grid")
        a, b, c = result.trials
        memory.observe(p, (a, replace(b, strategy="random"), replace(c, strategy="random")))
    revision = memory.propose(task("new"))[0]
    assert revision.sample_count == 4 and revision.expected_gain == 1
    assert len(revision.training_ids) == 4
    # A second run against the already-favored method has no observed contrast.
    next_revision = memory.propose(task("second"), initial=revision.selector)[0]
    assert next_revision.expected_gain == next_revision.sample_count == 0


def test_task_characterization_uses_structure_without_reading_labels():
    left = TaskContext.from_problem(task("a"))
    renamed = TaskContext.from_problem(
        replace(task("b"), space=Space({"renamed": list(range(64))}))
    )
    smaller = TaskContext.from_problem(replace(task("c"), space=Space({"x": list(range(32))})))
    assert left.relatedness(renamed) == 1 and left.root != renamed.root
    assert 0 < left.relatedness(smaller) < 1
    assert left.relatedness(smaller) == smaller.relatedness(left)
    nested = TaskContext.from_problem(task("leaf").lift(4))
    assert nested.ids == ("selector/leaf", "leaf")
    assert TaskContext.from_dict(nested.to_dict()) == nested
    space = Space(
        {"integer": Integer(0, 2), "real": Real(0, 1), "choice": [{"op": "sum"}, {"op": "max"}]}
    )
    mixed = TaskContext.from_problem(replace(task("d"), space=space))
    assert mixed.shape["structural"] and mixed.sizes == (2, 3, 5)
    with pytest.raises(ValueError):
        replace(left, children=("a",))
    with pytest.raises(ValueError):
        replace(mixed, version=" ")


def test_only_measured_native_programs_are_portable():
    hybrid = Hybrid(("random", "local"), "left")
    selector = {"programs": {hybrid.name: hybrid.to_dict()}}
    memory = StrategyMemory()
    for i in range(2):
        p = replace(task(f"hybrid-{i}", i), evaluate=lambda _: (1.0,))
        result = run(p, hybrid.name, selector=selector)
        memory.observe(p, result.trials, selector=result.selector)
    revision = memory.propose(task("new"))[0]
    assert revision.selector["programs"][hybrid.name].to_dict() == hybrid.to_dict()
    with pytest.raises(ValueError, match="program identity"):
        memory.propose(task("new"), initial={"programs": {"other": hybrid.to_dict()}})
    # Synthetic prior rewards cannot replace observed task-level history.
    inflated = selector_defaults()
    key = digest([characterize(SPACE), ""])
    inflated["history"] = {key: {"grid": [1.0] * 128}}
    fresh = history().propose(task("new"), initial=inflated)[0]
    assert len(fresh.selector["history"][key]["grid"]) == 4


def test_large_histories_keep_early_failures_and_bound_native_priors():
    memory = StrategyMemory()
    for i in range(128):
        memory.observe(task(f"a-{i}"), (), failed=True, failed_strategy="grid")
    p = task("z-winner")
    memory.observe(p, run(p, "grid").trials)
    revision = memory.propose(task("fresh"))[0]
    samples = revision.selector["history"][digest([characterize(SPACE), ""])]["grid"]
    assert len(samples) == 128 and 0 < sum(samples) < 1 / 3
    assert revision.evidence["tasks"] == 129 and revision.evidence["failed"] == 128


def test_invalid_records_and_incompatible_proposals_are_not_accepted():
    memory = StrategyMemory()
    p = task("task")
    first = run(p, "grid").trials[0]
    for altered in (
        replace(first, forecast=FrozenMap({"context": "foreign"})),
        replace(first, dimensions=FrozenMap({"other": "new"})),
        replace(first, scores=(1.0, 2.0)),
    ):
        with pytest.raises(ValueError):
            memory.observe(p, [altered])
    with pytest.raises(ValueError):
        memory.observe(p, (), failed=False)
    with pytest.raises(ValueError):
        memory.observe(p, [first], cost=float("nan"))
    with pytest.raises(ValueError):
        memory.propose(p, limit=-1)
    assert len(memory) == 0
    revision = history().propose(p)[0]
    with pytest.raises(ValueError):
        replace(revision, sample_count=10**3)


def test_rehashed_envelopes_still_validate_inner_invariants():
    def seal(row):
        row["root"] = digest({key: value for key, value in row.items() if key != "root"})

    memory = history()
    snapshot = memory.to_dict()
    observation = snapshot["observations"][0]
    observation["samples"][0]["reward"] = 2
    seal(observation)
    seal(snapshot)
    with pytest.raises(ValueError, match="invalid historical"):
        StrategyMemory.from_dict(snapshot)

    duplicate = memory.to_dict()
    duplicate["observations"].append(duplicate["observations"][0])
    seal(duplicate)
    with pytest.raises(ValueError, match="inconsistent strategy memory"):
        StrategyMemory.from_dict(duplicate)

    version = memory.propose(task("new"))[0].to_dict()
    del version["selector"]["version"]
    seal(version)
    with pytest.raises(ValueError, match="inconsistent selector"):
        SelectorRevision.from_dict(version)


def test_candidate_limit_cannot_duplicate_the_incumbent():
    memory = history()
    candidate = memory.propose(task("new"), limit=10)[-1]
    proposals = memory.propose(task("another"), initial=candidate.selector, limit=10)
    assert len(proposals) == 2
    assert all(p.selector != p.initial == candidate.selector for p in proposals)
