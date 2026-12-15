"""Keep independent evidence bound to the approved plan and serving revision."""

import json
from collections.abc import Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest

from librsi.autonomous import RSI, CalibratedEvaluator, Objective
from librsi.discovery import DiscoveryLibrary
from librsi.experimental import paired_effect
from librsi.identity import canonical_json, digest
from librsi.lifecycle import Lifecycle, RequalificationRequired
from librsi.longitudinal import EffectivenessPolicy, Observation
from librsi.recursion import SelectorProblem, optimize_selector
from librsi.resources import Budget, Ledger
from librsi.search import Hybrid, Real, Space, search
from librsi.sessions.studies import ScorerPreparation
from tests.test_autonomous import parameters
from tests.test_calibrated_evaluation import calibration, unused
from tests.test_delegated_inputs import _cohorts, _fit_inputs


def _review(live: Lifecycle, name: str, tick: int, *, passed: bool = True) -> Observation:
    return Observation(
        f"{name}-{tick}",
        live.subject(name),
        "default",
        tick,
        "accepted" if passed else "rejected",
        independent_review=True,
    )


@pytest.mark.parametrize("retire_after", [1, 2])
def test_reactivation_keeps_all_required_reviews_until_expiry(
    tmp_path: Path, retire_after: int
) -> None:
    path = tmp_path / "review.sqlite"
    policy = EffectivenessPolicy(max_age=6, retire_after=retire_after, confirmations=2)
    with Lifecycle(path) as live:
        seed = live.initialize("service", {"rate": 1})
        for tick, expected in (
            (1, "retire" if retire_after == 1 else "deactivate"),
            (2, "retain"),
            (3, "reactivate"),
        ):
            decision = live.monitor(
                "service",
                observations=[_review(live, "service", tick, passed=tick != 1)],
                now=tick,
                policy=policy,
                authorized=True,
            )
            assert decision.action == expected
        assert live.active("service") == seed
        assert live.history("service")[-1]["state"]["since"] == 3
    with Lifecycle(path) as live:
        current = live.monitor("service", now=4, policy=policy, authorized=True)
        assert current.action == "retain"
        assert current.confirmation_ids == ("service-2", "service-3")
        assert current.next_review_at == 8
        assert live.active("service") == seed
        expired = live.monitor("service", now=8, policy=policy, authorized=True)
        assert expired.action == "deactivate"
        assert expired.expired_ids == ("service-2",)
        with pytest.raises(RequalificationRequired):
            live.active("service")


def test_dependency_recovery_invalidates_reviews_sampled_while_unavailable(tmp_path: Path) -> None:
    path = tmp_path / "dependencies.sqlite"
    policy = EffectivenessPolicy(max_age=20)
    with Lifecycle(path) as live:
        pins = {"parent": digest(live.initialize("parent", {"v": 1}))}
        child = live.initialize("child", {"v": 2}, dependencies=pins)
        live.monitor(
            "parent",
            observations=[_review(live, "parent", 1, passed=False)],
            now=1,
            policy=policy,
            authorized=True,
        )
        previous = _review(live, "child", 2)
        live.monitor("child", observations=[previous], now=2, policy=policy)
        live.monitor(
            "parent",
            observations=[_review(live, "parent", 4)],
            now=4,
            policy=policy,
            authorized=True,
        )
    with Lifecycle(path) as live:
        decision = live.monitor(
            "child",
            observations=[previous, _review(live, "child", 3)],
            now=4,
            policy=policy,
            dependencies=pins,
            authorized=True,
        )
        assert decision.status == "inactive" and not decision.confirmation_ids
        with pytest.raises(RequalificationRequired):
            live.active("child")
        current = live.monitor(
            "child",
            observations=[_review(live, "child", 5)],
            now=5,
            policy=policy,
            dependencies=pins,
            authorized=True,
        )
        assert current.action == "reactivate" and live.active("child") == child


def test_qualified_evaluator_cannot_be_rebound_to_a_changed_plan() -> None:
    report = calibration()
    plan = replace(report.plan, objective=Objective(minimize="score"))
    altered = replace(report, plan=plan)
    with pytest.raises(ValueError, match="criteria changed"):
        CalibratedEvaluator(altered, unused, unused)
    with pytest.raises(ValueError, match="criteria changed"):
        altered.measure(plan=plan, signals={"signal": 1}, direct={})


def test_legacy_evaluator_requires_the_registered_reference_rows(tmp_path: Path) -> None:
    preparation = ScorerPreparation(directory=tmp_path, **_fit_inputs(_cohorts()))
    preparation.prepare(ledger=Ledger(Budget()))
    event = json.loads(preparation.path.read_text())
    # Reconstruct the pre-seal format while preserving all existing digests.
    evidence = event["report"]["evidence"]
    evidence["seals"].pop("development", None)
    evidence.pop("root")
    evidence["root"] = digest(evidence)

    def save() -> None:
        event["digest"] = digest([event["binding"], event["report"]])
        preparation.path.write_text(canonical_json(event))

    save()
    restored = replace(preparation).scorer.calibration.result
    assert digest(restored.to_dict()) == digest(event["report"])
    assert restored.measure(plan=restored.plan, signals={"signal": 1}, direct={}) == {"score": 1}
    event["report"]["references"]["development"] = digest("other training data")
    save()
    with pytest.raises(ValueError, match="references"):
        _ = replace(preparation).scorer


@pytest.mark.parametrize("stop_case", [21, 31])
def test_interrupted_transfer_rechecks_invalidation_before_retry(
    tmp_path: Path, stop_case: int
) -> None:
    client = RSI.open(tmp_path)
    original = parameters()
    donor = client.improve(**original)
    recipient = {
        **original,
        "target": replace(original["target"], name="destination"),
        "development_cases": [21, 22],
        "qualification_cases": [31, 32],
    }

    def interrupt(config, case):
        if case == stop_case:
            raise TimeoutError
        return original["evaluator"](config, case)

    with pytest.raises(TimeoutError):
        client.improve(**{**recipient, "evaluator": interrupt})
    with DiscoveryLibrary(tmp_path / "knowledge.sqlite", context="profile") as library:
        entry = library.get(donor.discoveries[0])
        library.invalidate(entry, reason="the source evidence was withdrawn")

    reopened = RSI.open(tmp_path)
    with pytest.raises(RequalificationRequired, match="transfer"):
        reopened.improve(**{**recipient, "evaluator": unused})
    assert reopened.active(recipient["target"]) == recipient["target"].initial
    assert reopened.history(recipient["target"]) == ()
    assert reopened.improve(**{**original, "evaluator": unused}) == donor


def test_generated_hybrid_competes_against_fixed_search_on_unseen_tasks() -> None:
    development = search(
        {"x": Real(-2, 2)},
        lambda cfg: (-((cfg["x"] - 0.3) ** 2),),
        ledger=Ledger(Budget(evaluations=14)),
        baseline=(-9,),
    )
    programs = development.selector["programs"]
    method = next(t.strategy for t in development.trials if t.strategy in programs)
    frozen = Hybrid(**programs[method])
    assert frozen.name == method and len(set(frozen.parents)) == 2
    revision = digest(development.selector)
    deltas = []
    for seed, center in enumerate((-0.8, 0.2, 0.7), 1):

        def objective(config: Mapping[str, float], optimum: float = center) -> tuple[float]:
            return (-abs(config["x"] - optimum),)

        scores = []
        for arm in (method, "random"):
            account = Ledger(Budget(evaluations=3))
            result = search(
                {"x": Real(-1, 1)},
                objective,
                strategy=arm,
                selector=development.selector,
                seed=seed,
                ledger=account,
            )
            assert result.strategies == (arm,)
            assert account.usage["evaluations"] == len(result.trials) == 3
            best = result.best
            assert best is not None
            assert best.scores[0] == max(-abs(t.config["x"] - center) for t in result.trials)
            scores.append(best.scores[0])
        deltas.append(scores[0] - scores[1])
    comparison = paired_effect(deltas)
    assert comparison.n == 3 and comparison.mean == pytest.approx(sum(deltas) / 3)
    assert digest(development.selector) == revision


def test_structure_alone_changes_discovery_ranking_after_reopen(tmp_path: Path) -> None:
    path = tmp_path / "shapes.sqlite"
    with DiscoveryLibrary(path, context="owner") as library:
        first, second = (
            library.record(
                kind="strategy",
                family="ranking",
                run_id=name,
                procedure={name: {"weights": [1, 2]}},
                gain=1,
            )
            for name in ("prefix", "suffix")
        )
    with DiscoveryLibrary(path, context="owner") as library:
        retrieve = partial(library.retrieve, kind="strategy", family="ranking")
        assert retrieve() == (second, first)
        assert retrieve(structure={"prefix": {"weights": [8]}}) == (first, second)
        assert retrieve(structure={"suffix": {"weights": [8]}}) == (second, first)


def test_recursive_panels_reject_shared_children_before_spending() -> None:
    calls = []

    def measure(config: Mapping[str, float]) -> tuple[float]:
        calls.append(config["x"])
        return (config["x"],)

    leaf = SelectorProblem("base", Space({"x": Real(0, 1)}), measure, (0.0,), 2)
    fresh = replace(leaf, name="other")
    wrapped = leaf.lift(2)
    for train, held in (
        (leaf, wrapped),
        (wrapped, replace(wrapped, name="another-wrapper")),
        (replace(wrapped, name=leaf.name), replace(leaf, name="third")),
    ):
        account = Ledger(Budget(evaluations=64))
        with pytest.raises(ValueError, match="disjoint"):
            optimize_selector([train], [held, fresh], ledger=account)
        assert not calls and account.usage["evaluations"] == 0
