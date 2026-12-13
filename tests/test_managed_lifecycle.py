"""Native publication, rollback, evidence retirement and monitored replacement."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from librsi import LocalLearningStore
from librsi.identity import digest
from librsi.lifecycle import Lifecycle, RequalificationRequired, investigate_components
from librsi.longitudinal import EffectivenessPolicy, Observation
from librsi.resources import Budget, BudgetExceeded, Ledger
from tests.test_adaptive_loop import SHADOW, TRAIN, loop

POLICY = EffectivenessPolicy(10, retire_after=2)


def approved(subject, tick, context="default"):
    return Observation(f"ok-{tick}", subject, context, tick, "accepted", independent_review=True)


def failed(subject, tick):
    return replace(approved(subject, tick), evidence_id=f"bad-{tick}", protected_failure=True)


@pytest.mark.slow
def test_only_verified_native_publication_can_change_serving_revision(tmp_path):
    path = tmp_path / "registry.sqlite"
    seed = {"offsets": [1]}
    name = "ideas"
    with LocalLearningStore(
        tmp_path / "experiment", profile_id=name, initial_configuration=seed, compress=True
    ) as store:
        engine = loop(store)
        for task in TRAIN:
            engine.run_task(task)
        result = engine.learn("adopt", shadow_cases=SHADOW, activate=True)
        assert result is not None and result.adopted
    candidate = result.strategy_after.state
    settings = dict(expected=seed, configuration=candidate, result=result)
    with Lifecycle(path, compress=True) as live:
        assert live.initialize(name, seed) == {"offsets": (1,)}
        original = {name: digest(seed)}
        downstream = {"rule": "x"}
        live.initialize("dependent", downstream, dependencies=original)
        with pytest.raises(PermissionError):
            live.adopt(name, **settings)
        with pytest.raises(ValueError, match="adopted"):
            live.adopt(name, authorized=True, **dict(settings, result=object()))
        with pytest.raises(ValueError, match="projection"):
            live.adopt(
                name, authorized=True, **dict(settings, result=replace(result, pass_id="wrong"))
            )
        with pytest.raises(ValueError, match="different target"):
            live.adopt(name, authorized=True, **dict(settings, configuration={"offsets": [42]}))
        assert live.active(name) != candidate
        assert live.adopt(name, authorized=True, **settings) == candidate
        assert live.adopt(name, authorized=True, **settings) == candidate
        assert live.subject(name) == result.strategy_after.root
        assert len(live.history(name)) == 2
        with pytest.raises(RequalificationRequired):
            live.active("dependent")
        current = {name: digest(candidate)}
        with pytest.raises(RequalificationRequired):
            live.initialize("dependent", downstream, dependencies=current)
        new = approved(live.subject("dependent"), 1)
        renewed = live.monitor(
            "dependent",
            now=1,
            policy=POLICY,
            observations=[new],
            authorized=True,
            dependencies=current,
        )
        assert renewed.action == "reactivate"
        assert live.initialize("dependent", downstream, dependencies=current) == downstream
        assert live.initialize("dependent", downstream) == downstream
        with pytest.raises(ValueError, match="pins"):
            live.initialize("dependent", downstream, dependencies=original)
    with Lifecycle(path) as live:
        assert live.initialize(name, seed) == candidate
        assert live.adoption_result(name, pass_id="adopt") == result
        subject = live.subject(name)
        assert live.monitor(name, now=1, policy=POLICY).reason == "qualified"
        decision = live.monitor(name, observations=[failed(subject, 2)], now=2, policy=POLICY)
        assert decision.action == "deactivate"
        assert live.active(name) == candidate
        decision = live.monitor(name, now=2, policy=POLICY, authorized=True)
        assert decision.reason == "protected_failure"
        assert live.active(name) == {"offsets": (1,)}
    with Lifecycle(path) as live:
        with pytest.raises(ValueError, match="suspended"):
            live.adopt(name, authorized=True, **settings)
        retired = live.monitor(
            name, observations=[failed(subject, 3)], now=3, policy=POLICY, authorized=True
        )
        assert retired.status == "retired" and live.subject(name) == subject
        renewed = live.monitor(
            name, observations=[approved(subject, 4)], now=4, policy=POLICY, authorized=True
        )
        assert renewed.action == "reactivate" and live.active(name) == candidate
        assert [event["kind"] for event in live.history(name)][-3:] == [
            "deactivate",
            "retire",
            "reactivate",
        ]
        assert (
            live.monitor(name, context="new", now=5, policy=POLICY, authorized=True).reason
            == "context_invalidated"
        )
        assert live.active(name) == {"offsets": (1,)}
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE lifecycle_proofs SET document='tampered'")
        with pytest.raises(ValueError, match="bytes changed"):
            live.adoption_result(name, pass_id="adopt")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DELETE FROM lifecycle_proofs")
        with pytest.raises(ValueError, match="missing"):
            live.adoption_result(name, pass_id="adopt")


def test_drift_retires_without_fallback_and_only_new_confirmations_restore_it(tmp_path):
    path = tmp_path / "lifecycle.sqlite"
    with Lifecycle(path) as lc, Lifecycle(path) as other:
        config = lc.initialize("n", {"step": 2})
        subject = lc.subject("n")
        obs = approved(subject, 1)
        decision = lc.monitor("n", observations=[obs], now=1, policy=POLICY, authorized=True)
        assert decision.status == "active"
        assert lc.monitor("n", observations=[obs], now=1, policy=POLICY).evidence_ids == (
            obs.evidence_id,
        )
        with pytest.raises(ValueError, match="conflicting"):
            lc.monitor("n", observations=[replace(obs, stale=True)], now=2, policy=POLICY)
        with pytest.raises(ValueError, match="scope"):
            lc.monitor("n", observations=[approved("other", 2)], now=2, policy=POLICY)
        with pytest.raises(ValueError, match="monotonic"):
            lc.monitor("n", now=4, policy=POLICY)
            lc.monitor("n", now=3, policy=POLICY)
        assert other.active("n") == config
        decision = lc.monitor(
            "n",
            observations=(failed(subject, 5), failed(subject, 6)),
            now=6,
            policy=POLICY,
            authorized=True,
        )
        assert decision.action == "retire"
        with pytest.raises(RequalificationRequired):
            other.active("n")
        stale = lc.monitor(
            "n", observations=[approved(subject, 6)], now=6, policy=POLICY, authorized=True
        )
        assert stale.status == "retired"
        fresh = lc.monitor(
            "n", observations=[approved(subject, 7)], now=7, policy=POLICY, authorized=True
        )
        assert fresh.action == "reactivate" and other.active("n") == config
        expired = lc.monitor("n", now=17, policy=POLICY, authorized=True)
        assert expired.reason == "evidence_expired"
        with pytest.raises(RequalificationRequired):
            other.active("n")


def test_dependency_invalidation_cascades_and_requalification_requires_live_pins():
    with Lifecycle() as lc:
        base = lc.initialize("source", {"version": 1})
        pins = {"source": digest(base)}
        mid = lc.initialize("dependent", {"mode": "fast"}, dependencies=pins)
        leaf = lc.initialize("consumer", {"limit": 2}, dependencies={"dependent": digest(mid)})
        with pytest.raises(ValueError, match="cyclic"):
            lc.initialize("cycle", {"x": 1}, dependencies={"cycle": "never"})
        with pytest.raises(RequalificationRequired):
            lc.initialize("ambiguous", {"x": 1}, dependencies={"source": "unseen"})
        for name in ("source", "dependent", "consumer"):
            lc.monitor(
                name,
                observations=(approved(lc.subject(name), 1),),
                now=1,
                policy=POLICY,
                authorized=True,
            )
        lc.monitor(
            "source",
            observations=(failed(lc.subject("source"), 2),),
            now=2,
            policy=POLICY,
            authorized=True,
        )
        for name in ("dependent", "consumer"):
            assert lc.history(name)[-1]["kind"] == "dependency-changed"
            with pytest.raises(RequalificationRequired):
                lc.active(name)
        confirm = [approved(lc.subject("dependent"), 3)]
        kwargs = dict(now=3, observations=confirm, policy=POLICY, authorized=True)
        with pytest.raises(RequalificationRequired, match="fresh"):
            lc.monitor("dependent", **kwargs)
        with pytest.raises(ValueError, match="graph"):
            lc.monitor("dependent", dependencies={}, **kwargs)
        with pytest.raises(RequalificationRequired):
            lc.monitor("dependent", dependencies=pins, **kwargs)
        lc.monitor(
            "source",
            observations=[approved(lc.subject("source"), 3)],
            now=3,
            policy=POLICY,
            authorized=True,
        )
        assert lc.monitor("dependent", dependencies=pins, **kwargs).action == "reactivate"
        assert lc.active("dependent") == mid
        lc.monitor(
            "consumer",
            dependencies={"dependent": digest(mid)},
            observations=[approved(lc.subject("consumer"), 4)],
            now=4,
            policy=POLICY,
            authorized=True,
        )
        assert lc.active("consumer") == leaf


def test_complete_component_study_preserves_interactions_and_measures_cost_separately():
    with Lifecycle() as lc:
        seed = lc.initialize("planner", {"fixed": 1, "both_a": 2, "both_b": 3, "waste": 1})
        ledger = Ledger(Budget(evaluations=16))

        def evaluate(config, case):
            # Removing either partner is harmful. Removing both is neutral.
            quality = case["base"] - int(("both_a" in config) != ("both_b" in config))
            return quality, True

        result = lc.investigate(
            "planner",
            components=("both_a", "both_b", "waste"),
            cases=[{"base": 8}, {"base": 10}],
            evaluate=evaluate,
            costs={"both_a": 2, "both_b": 3, "waste": 4},
            ledger=ledger,
            exhaustive=True,
        )
        assert result.analysis["overall"]["effects"]["waste"]["redundant"]
        assert result.analysis["overall"]["interactions"][0]["effect"] == 2
        assert result.candidates[0]["configuration"] == {"fixed": 1}
        assert (
            result.candidates[0]["quality_gain"] == 0 and result.candidates[0]["cost_saving"] == 9
        )
        assert ledger.usage["evaluations"] == len(result.trials) == 16
        assert lc.history("planner")[-1]["study"]["candidates"] == result.candidates
        assert lc.active("planner") == seed
        with pytest.raises(BudgetExceeded):
            lc.investigate(
                "planner",
                components=["waste"],
                cases=[{"base": 6}],
                evaluate=evaluate,
                ledger=ledger,
            )


def test_component_experiment_requires_admissibility_and_stable_authority():
    kwargs = dict(
        components=["x"],
        cases=[{"base": 1}],
        evaluate=lambda c, _: (1, "x" in c),
        ledger=Ledger(Budget(evaluations=30)),
    )
    config = {"x": 1, "fixed": True}
    assert not investigate_components(config, **kwargs).candidates
    for changes in [
        dict(cases=[]),
        dict(components=["missing"]),
        dict(costs={"x": -1}),
        dict(tolerance=-1),
    ]:
        with pytest.raises(ValueError):
            investigate_components(config, **dict(kwargs, **changes))
    with Lifecycle() as lc:
        lc.initialize("n", config)

        def change(_cfg, _case):
            lc.monitor("n", now=0, policy=POLICY)
            return 1, True

        with pytest.raises(ValueError, match="changed during"):
            lc.investigate("n", **dict(kwargs, evaluate=change))


def test_history_is_hash_linked_and_validates_its_head(tmp_path):
    for bad_sql in [
        "UPDATE lifecycle_events SET document=replace(document,'initialized','unknown')",
        "DELETE FROM lifecycle_heads",
    ]:
        path = tmp_path / f"{digest(bad_sql)}.db"
        with Lifecycle(path) as lc:
            lc.initialize("n", {"cost": 1})
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(bad_sql)
        with Lifecycle(path) as lc, pytest.raises(ValueError, match="lifecycle"):
            lc.active("n")


def test_malformed_lifecycle_requests_reject():
    with pytest.raises(TypeError, match="compress"):
        Lifecycle(compress=3)
    with Lifecycle() as lc:
        with pytest.raises(KeyError):
            lc.active("missing")
        with pytest.raises(ValueError, match="name"):
            lc.initialize(" ", {"ok": 1})
        with pytest.raises(ValueError, match="configuration"):
            lc.initialize("n", {})
        with pytest.raises(TypeError, match="dependencies"):
            lc.initialize("n", {"x": 1}, dependencies=["bad"])
        lc.initialize("n", {"x": 1})
        with pytest.raises(ValueError, match="seed"):
            lc.initialize("n", {"x": 2})
        with pytest.raises(TypeError, match="observations"):
            lc.monitor("n", observations=[None], now=0, policy=POLICY)
        with pytest.raises(TypeError, match="policy"):
            lc.monitor("n", now=0, policy=POLICY, authorized=1)
        with pytest.raises(KeyError):
            lc.adoption_result("n", pass_id="absent")
