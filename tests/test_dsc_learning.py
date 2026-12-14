"""Development-only research policies, protected comparison and restart controls."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog
from librsi.discovery.learning import (
    Episode,
    Feature,
    ResearchMemory,
    ResearchPolicy,
    ResearchTask,
    comparison_metrics,
)
from librsi.resources import Budget, BudgetExceeded, Ledger

PINS = {"evaluator": "score-v1", "workload": "tasks-v1"}
SCOPE = "lab"
BOUND: dict[str, Any] = dict(scope=SCOPE, dependencies=PINS)
MENU = {"direct": 1, "adaptive": 1, "reuse": 1, "learned": 1, "revision": 1}
BASE = {"shape": "smooth"}


def episode(name="run", choice="learned", *, stage="generation", reward=1, options=MENU, **changes):
    defaults = dict(
        run_id=name,
        step=0,
        family="training",
        stage=stage,
        features=BASE,
        alternatives=options,
        choice=choice,
        reward=reward,
        cost=options[choice],
    )
    return Episode(**{**defaults, **changes})


def train(store, method="learned", **options):
    rows = [episode(f"{method}-train-{i}", method, **options) for i in range(3)]
    for row in rows:
        store.record(row)
    return ResearchPolicy.fit(rows, **BOUND, setup_cost=1)


def task_list(tag, *, stage="generation", options=MENU, count=14):
    return [
        ResearchTask(
            f"{tag}-{i}",
            "new-" + str(i),
            stage,
            BASE,
            options,
            "direct",
            "adaptive",
            "reuse",
            max(options.values()),
        )
        for i in range(count)
    ]


def qualify(memory, policy, tag, *, winner="learned", **changes):
    awards = dict(
        ledger=Ledger(Budget(evaluations=1000, compute_units=1000)),
        evaluation_id=tag,
        evaluate=lambda problem, action, ledger: float(action == winner),
        tasks=task_list(tag),
        setup_cost=2,
    )
    return memory.qualify(policy, **{**awards, **changes})


def test_dsc_058_episodes(tmp_path: Path):
    path = tmp_path / "research.sqlite"
    fields: dict[str, Any] = dict(
        run_id="job",
        step=1,
        family="training",
        stage="generation",
        choice="learned",
        alternatives=MENU,
        reward=1,
        cost=1,
        probability=0.6,
        delay=2,
        usage={"evaluations": 2},
        reason="substitution",
        observation={"improved": True},
    )
    available = {"shape": Feature("smooth", 0)}
    extended = {**available, "heldout": Feature(0.99, 0, "verification"), "future": Feature(100, 2)}
    row = Episode.from_trace(features=extended, **fields)
    assert Episode.from_trace(features=available, **fields).root == row.root
    rows = [
        episode("job", "direct", reward=None, cost=0, status="rejected"),
        row,
        episode("job", "adaptive", step=2, status="failed", reward=-0.2, failure="regression"),
        episode("job", "reuse", step=3, status="invalid", reward=None, failure="timeout"),
        episode("job", "direct", step=4, status="censored", reward=None),
        episode("job", "stop", step=5, options={"stop": 0}, status="stopped", reward=None),
    ]
    with ResearchMemory(path, profile="a") as memory, Catalog(path, profile="a") as catalog:
        assert memory.episodes() == () and memory.active(**BOUND) is None and not path.exists()
        for item in rows:
            memory.record(item, catalog=catalog, dependencies=PINS)
        assert memory.episodes() == tuple(rows)
        assert len(catalog.history()) == len(rows)
        assert memory.history()["accounting"]["development"] == 4
        with pytest.raises(ValueError, match="conflicting"):
            memory.record(replace(row, reward=-0.1))
        with pytest.raises(PermissionError):
            memory.record(row, catalog=Catalog(profile="other"))
        with pytest.raises(ValueError, match="no reward"):
            replace(row, status="rejected")
        with pytest.raises(ValueError, match="development"):
            replace(row, source="audit")

    def replay(index):
        with ResearchMemory(path, profile="a") as other:
            return other.record(row)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(replay, range(2))) == [row.root, row.root]
    with ResearchMemory(path, profile="a") as memory:
        assert memory.episodes() == tuple(rows)
        assert ResearchPolicy.fit([*rows, row], **BOUND).training_cost == 4
        with pytest.raises(ValueError, match="conflicting"):
            ResearchPolicy.fit([*rows, replace(row, reward=-0.2)], **BOUND)
    with ResearchMemory(path, profile="b") as foreign:
        assert foreign.episodes() == ()


def test_dsc_059_diagnosis():
    probes = {"direct": 4, "adaptive": 3, "reuse": 3, "isolate": 1}
    with ResearchMemory(profile="owner") as memory:
        rows = []
        for i in range(4):
            for name, gain in (("direct", 0.5), ("isolate", 0.9)):
                rows.append(
                    episode(
                        f"train-{name}-{i}",
                        name,
                        stage="diagnosis",
                        reward=gain,
                        options=probes,
                        family="train-family-" + str(i),
                        uncertainty=0.02,
                    )
                )
        rows.append(episode("failed", "isolate", stage="diagnosis", reward=-0.05, options=probes))
        for row in rows:
            memory.record(row)
        revision = ResearchPolicy.fit(rows, **BOUND)
        args: dict[str, Any] = dict(
            stage="diagnosis", features=BASE, alternatives=probes, fallback="direct", budget=4
        )
        assert revision.choose(**args).choice == "isolate"
        unknown = revision.choose(**{**args, "features": {"shape": "discontinuous"}})
        assert unknown.choice == "direct" and unknown.abstained
        assert revision.choose(**args).estimates["isolate"]["support"] == 5
        panel = task_list("diagnostic", stage="diagnosis", options=probes)
        assert not set(r.family for r in rows) & {t.family for t in panel}

        def localize(task, method, ledger):
            n = int(task.task_id.split("-")[-1])

            def pipeline(repaired):
                retrieved = n + int(n % 2 == 0 and repaired != "retrieve")
                ranked = retrieved - int(n % 2 == 1 and repaired != "rank")
                return retrieved, ranked

            # Use a measured intermediate checksum to choose the first
            # intervention. Only restoring the final result earns credit.
            trace, original = pipeline(None)
            affected = "rank" if method == "isolate" and trace == n else "retrieve"
            _, candidate = pipeline(affected)
            return float(candidate == n and original != n)

        comparison = qualify(memory, revision, "diagnosis", tasks=panel, evaluate=localize)
        metrics = comparison_metrics(comparison, target=1)
        assert metrics["fixed"]["trials_per_hit"] == 2 and metrics["fixed"]["missed"] == 7
        assert metrics["candidate"]["trials_per_hit"] == 1 and metrics["candidate"]["missed"] == 0
        assert metrics["candidate"]["cost"] == 14 < metrics["fixed"]["cost"]
        assert comparison["cost"] == 156 and not comparison["qualified"]


def test_dsc_060_experiments():
    menu = {"proxy": 1, "direct": 4, "probe": 2, "stop": 0}
    rows = [
        episode(
            f"trial-{i}-{k}",
            k,
            stage="experiment",
            options=menu,
            reward=g,
            proxy=0.9 if k == "proxy" else None,
            direct=0.9 if k == "proxy" else None,
        )
        for i in range(4)
        for k, g in (("proxy", 0.9), ("direct", 1), ("probe", 0.8))
    ]
    policy = ResearchPolicy.fit(rows, **BOUND)
    args: dict[str, Any] = dict(
        stage="experiment", features=BASE, alternatives=menu, fallback="direct", budget=4
    )
    assert policy.choose(**args).choice == "proxy"
    assert policy.choose(**args, final=True).choice == "direct"
    reversal = episode(
        "spot", "proxy", stage="experiment", options=menu, reward=-1, proxy=0.9, direct=-0.6
    )
    updated = ResearchPolicy.fit([*rows, reversal], **BOUND)
    advice = updated.choose(**args)
    assert advice.choice == "probe" and advice.estimates["proxy"]["retired"]
    assert advice.estimates["probe"]["score"] > advice.estimates["direct"]["score"]
    assert updated.choose(**args, final=True).reason == "direct_gate"
    with pytest.raises(ValueError, match="paired"):
        replace(reversal, direct=None)
    for seed in range(30):
        assert updated.choose(**args, exploration=1, seed=seed).choice != "proxy"


def test_dsc_061_generation():
    options = {"direct": 1, "reuse": 1, "deep": 1, "deep+swap": 1, "new": 1}
    rows = []
    for condition in ("wide", "narrow"):
        for i in range(5):
            gains = {
                "direct": 0.4,
                "reuse": 1 if i == 0 else -0.1,
                "deep": 0.2 if condition == "wide" else 0.7,
                "deep+swap": 0.7 if condition == "wide" else -0.2,
            }
            for k, v in gains.items():
                rows.append(
                    episode(
                        f"{condition}-{k}-{i}",
                        k,
                        reward=v,
                        options=options,
                        components=("deep", "swap") if k == "deep+swap" else (),
                        features={"kind": condition, "width": 100},
                    )
                )
    rows.append(
        episode(
            "failed",
            "deep",
            status="failed",
            failure="abort",
            reward=None,
            options=options,
            features={"kind": "wide", "width": 100},
        )
    )
    p = ResearchPolicy.fit(rows, **BOUND)
    options_args: dict[str, Any] = dict(
        stage="generation", alternatives=options, fallback="direct", budget=1
    )
    wide = {"kind": "wide", "width": 101}
    narrow = {"kind": "narrow", "width": 101}
    selected = p.choose(**options_args, features=wide)
    assert selected.choice == "deep+swap" and selected.estimates["deep+swap"]["support"] == 5
    assert selected.estimates["deep"]["estimate"] == pytest.approx(0.2)
    assert selected.estimates["deep"]["failures"] == 1
    assert selected.estimates["new"]["novel"] and selected.estimates["new"]["score"] is None
    assert p.choose(**options_args, features=narrow).choice == "deep"
    assert p.transfer(**options_args, features=wide).choice == "reuse"
    explored = [
        p.choose(**options_args, features=wide, exploration=0.5, seed=i) for i in range(100)
    ]
    assert any(row.choice == "new" and row.probability == 0.1 for row in explored)
    assert p.choose(**options_args, features={"kind": "wide", "width": 10000}).abstained
    # Prospective matched development applications for direct, retrieval and learned methods.
    actions = {
        "direct": lambda x: 2 * x,
        "reuse": lambda x: x - 1,
        "deep+swap": lambda x: 2 * x + 1,
    }
    effects = {
        name: sum(1 / (1 + abs(fn(x) - (2 * x + 1))) for x in range(7)) / 7
        for name, fn in actions.items()
    }
    assert (
        effects[selected.choice]
        > effects["direct"]
        > effects[p.transfer(**options_args, features=wide).choice]
    )
    with pytest.raises(BudgetExceeded):
        p.choose(**{**options_args, "budget": 0}, features=wide)


def test_dsc_062_persistence():
    menu = {"direct": 1, "reuse": 5, "switch": 1, "buy": 2, "continue": 2, "stop": 0}
    states = dict(
        stable={"direct": 0.2, "reuse": 0.6},
        shifted={"direct": 0.2, "reuse": -0.2, "switch": 0.5},
        delayed={"direct": 0.2, "continue": 1},
        scarce={"direct": 0.1, "buy": 0.6},
        exhausted={"direct": 0, "reuse": -0.1},
    )
    rows = [
        episode(
            f"{state}-{name}-{i}",
            name,
            stage="persistence",
            options=menu,
            features={"state": state},
            reward=gain,
            delay=2 if name == "continue" else 0,
        )
        for state, values in states.items()
        for name, gain in values.items()
        for i in range(3)
    ]
    p = ResearchPolicy.fit(rows, **BOUND, price=0.15)

    def choose(state, horizon):
        return p.choose(
            stage="persistence",
            features={"state": state},
            alternatives=menu,
            fallback="direct",
            budget=5,
            horizon=horizon,
        )

    assert choose("stable", 10).choice == "reuse"
    assert choose("stable", 1).choice == "direct"
    assert choose("shifted", 10).choice == "switch"
    assert choose("delayed", 1).choice == "direct" and choose("delayed", 10).choice == "continue"
    assert choose("exhausted", 1).choice == "stop" and choose("scarce", 10).choice == "buy"
    with ResearchMemory(profile="owner") as store:
        for r in rows:
            store.record(r)
        panel = [
            ResearchTask(
                "future-" + state,
                "new-" + state,
                "persistence",
                {"state": state},
                menu,
                "direct",
                "switch",
                "reuse",
                5,
                horizon=10,
            )
            for state in states
        ]
        report = qualify(
            store,
            p,
            "persistence",
            tasks=panel,
            horizon=10,
            evaluate=lambda task, k, ledger: states[task.features["state"]].get(k, 0),
        )
        metrics = comparison_metrics(report, target=0.5)
        assert metrics["candidate"]["reuse"] == 1 and metrics["candidate"]["missed"] == 0
        assert metrics["transfer"]["missed"] == 3 and metrics["transfer"]["wasted"] == 20
        assert metrics["fixed"]["gap"] > 0 and report["prior_cost"] == p.training_cost


def test_dsc_063_qualify(tmp_path):
    path = tmp_path / "revision.sqlite"
    with ResearchMemory(path, profile="lab", clock=lambda: 1) as memory:
        p = train(memory)
        assert p.root == ResearchPolicy.from_dict(p.to_dict()).root
        assert p.training_cost == 4 and len(p.training_ids) == 3
        first = task_list("independent")
        with pytest.raises(ValueError, match="independent"):
            qualify(memory, p, "leak", tasks=[replace(first[0], lineage=(p.training_ids[0],))])
        with pytest.raises(ValueError, match="independent"):
            qualify(memory, p, "duplicate", tasks=[first[0], first[0]])
        short = Ledger(Budget(evaluations=55, compute_units=100))
        with pytest.raises(BudgetExceeded):
            qualify(memory, p, "insufficient", ledger=short)
        assert short.usage["evaluations"] == 0
        account = Ledger(Budget(evaluations=56, compute_units=58))
        report = qualify(memory, p, "independent", ledger=account)
        assert report["qualified"] and set(report["effects"]) == {"fixed", "adaptive", "transfer"}
        assert account.usage["evaluations"] == 56
        assert report["total_cost"] == report["prior_cost"] + account.usage["compute_units"] == 62
        assert memory.active(**BOUND) is None
        assert memory.episodes() == p.episodes
        assert qualify(memory, p, "independent", ledger=account) == report
        with pytest.raises(ValueError, match="conflicting"):
            qualify(memory, p, "independent", minimum_gain=0.1)
        with pytest.raises(ValueError, match="protected"):
            memory.record(episode("public", lineage=("independent-0",)))
        with Catalog(path, profile="lab") as catalog, pytest.raises(ValueError, match="protected"):
            catalog.observe(episode("independent-0"), dependencies=PINS)
        assert memory.approve("independent", approval_id="adopt", expires_at=30).root == p.root
    with ResearchMemory(path, profile="lab", clock=lambda: 2) as memory:
        assert memory.active(**BOUND) == p
        assert memory.active(**BOUND, expected="other") is None
        assert memory.approve("independent", approval_id="adopt", expires_at=30) == p
        with pytest.raises(ValueError, match="stale"):
            memory.approve("independent", approval_id="again", expires_at=99)
        with pytest.raises(ValueError, match="conflicting"):
            memory.approve("independent", approval_id="adopt", expires_at=31)
        with pytest.raises(ValueError, match="circular"):
            qualify(memory, p, "circular")
        regression = train(memory, "revision")
        with pytest.raises(ValueError, match="over-depth"):
            qualify(memory, regression, "depth", max_depth=1)
        result = qualify(memory, regression, "harm", winner="learned")
        assert not result["qualified"] and result["effects"]["incumbent"]["harm"] == 14
        with pytest.raises(PermissionError):
            memory.approve("harm", approval_id="no", expires_at=30)
        assert memory.active(**BOUND) == p
        assert memory.history()["accounting"]["known_total"] == 62 + 4 + 72
        unknown = ResearchPolicy.fit([episode("never-recorded")], **BOUND)
        with pytest.raises(ValueError, match="profile"):
            qualify(memory, unknown, "unknown")


def test_dsc_064_lifelong(tmp_path):
    path = tmp_path / "long.sqlite"
    approved: list[ResearchPolicy] = []
    for index, action in enumerate(("learned", "revision", "third")):
        with ResearchMemory(path, profile="lab", clock=lambda: 3) as memory:
            methods = {**MENU, "third": 1}
            p = train(memory, action, options=methods)
            tag = f"release-{index}"
            checked = qualify(memory, p, tag, winner=action, tasks=task_list(tag, options=methods))
            assert checked["qualified"] and checked["lineage"] == [r.root for r in approved]
            assert memory.approve(tag, approval_id=tag, expires_at=10) == p
            approved.append(p)
    with ResearchMemory(path, profile="lab", clock=lambda: 4) as memory:
        latest = approved[-1]
        assert memory.active(**BOUND) == latest
        for key in ("workload", "evaluator"):
            assert memory.active(scope=SCOPE, dependencies={**PINS, key: "changed"}) is None
        missing = memory.monitor(**BOUND, expected=latest.root, task_id="spot-1", gain=None, cost=1)
        assert not missing["retired"] and missing["forgetting"] is None
        reverse = dict(**BOUND, expected=latest.root, task_id="spot-2", gain=-0.15, cost=1)
        loss = memory.monitor(**reverse)
        assert loss["retired"] and loss["forgetting"] == 0.15 and loss["lost_investment"] == 73
        assert memory.monitor(**reverse) == loss
        with pytest.raises(ValueError, match="conflicting"):
            memory.monitor(**{**reverse, "cost": 2})
        with pytest.raises(ValueError, match="stale"):
            memory.monitor(**{**reverse, "task_id": "other"})
    with ResearchMemory(path, profile="lab", clock=lambda: 5) as memory:
        assert memory.active(**BOUND) == approved[-2]
        assert memory.active(**BOUND, expected=latest.root) is None
        history = memory.history()
        assert len(history["approvals"]) == 3 and history["accounting"]["monitoring"] == 2
        assert [a["root"] for a in history["approvals"]] == [p.root for p in approved]
    with ResearchMemory(path, profile="lab", clock=lambda: 10) as memory:
        assert memory.active(**BOUND) is None


def test_interrupted_assessment_never_reopens_exposed_descendants(tmp_path):
    path = tmp_path / "lost.sqlite"

    def interrupted(task, choice, ledger):
        raise KeyboardInterrupt

    with ResearchMemory(path, profile="lab") as memory:
        p = train(memory)
        with pytest.raises(KeyboardInterrupt):
            qualify(memory, p, "partial", evaluate=interrupted)
        assert memory.history()["accounting"]["reserved"] == 58
    with ResearchMemory(path, profile="lab") as memory:
        with pytest.raises(ValueError, match="reconciliation"):
            qualify(memory, p, "partial")
        with pytest.raises(ValueError, match="reconcile"):
            qualify(memory, p, "fresh")
        with pytest.raises(ValueError, match="maximum"):
            memory.reconcile("partial", cost=59)
        memory.reconcile("partial", cost=3)
        memory.reconcile("partial", cost=3)
        with pytest.raises(ValueError, match="independent"):
            qualify(memory, p, "alias", tasks=task_list("partial"))
        report = qualify(memory, p, "fresh")
        assert report["prior_cost"] == 7
        with pytest.raises(ValueError, match="already settled"):
            memory.reconcile("fresh", cost=58)


def test_changed_or_truncated_profile_cannot_authorize(tmp_path):
    import sqlite3
    from contextlib import closing

    path = tmp_path / "broken.sqlite"
    with ResearchMemory(path, profile="lab", clock=lambda: 1) as memory:
        p = train(memory)
        qualify(memory, p, "clean")
        memory.approve("clean", approval_id="approved", expires_at=5)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM discovery_events WHERE stream='approvals'")
        db.execute("UPDATE discovery_events SET body='{}' WHERE stream='development'")
    with ResearchMemory(path, profile="lab", clock=lambda: 2) as memory:
        with pytest.raises(ValueError, match="integrity"):
            memory.episodes()
        with pytest.raises(ValueError, match="head"):
            memory.active(**BOUND)


def test_zero_dollar_session_consumes_the_pinned_revision(tmp_path):
    from librsi.discovery.contracts import Action, DiscoverySpec
    from librsi.sessions import Policy, Request, Route, Sessions
    from tests.test_session_routes import _host

    path = tmp_path / "profile.sqlite"
    with (
        ResearchMemory(path, profile="lab", clock=lambda: 2) as memory,
        Catalog(path, profile="lab") as catalog,
    ):
        p = train(memory)
        checked = qualify(memory, p, "local")
        assert checked["qualified"]
        memory.approve("local", approval_id="yes", expires_at=100)
        host = _host(
            (0.8, 0.89, 0.96),
            routes=(Route("direct", expected_gain=0.09), Route("learned", expected_gain=0.08)),
        )
        spec = DiscoverySpec(
            "device",
            "tester",
            profile="lab",
            features=BASE,
            family=SCOPE,
            actions={k: Action("search") for k in ("direct", "learned")},
            memory=memory,
            catalog=catalog,
            policy_root=p.root,
            dependencies=PINS,
        )
        host = replace(
            host,
            discovery=spec,
            costs={k: {"dollars": 0} for k in host.costs},
            caps={"dollars": 0},
            policy=Policy(on_target="stop"),
        )
        with Sessions(tmp_path / "local", host) as sessions:
            report = sessions.start("zero", Request())
            assert report["spent"] == {"dollars": 0}
            assert report["recommended"] == {"variant": 2}
            assert report["rounds"][0]["method"] == "learned"
            assert sessions.start("zero", Request()) == report
        new = memory.episodes()[-1]
        assert new.cost == 0 and new.choice == "learned"
        assert new.reward == pytest.approx(0.16)
        assert catalog.history()[0].discovery.cost == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"stage": "audit"},
        {"choice": "unknown"},
        {"step": -1},
        {"reward": None},
        {"failure": "timeout"},
        {"probability": 0},
        {"features": {"nested": [1]}},
        {"status": "rejected", "reward": None},
        {"alternatives": {}},
    ],
)
def test_invalid_episode_cannot_be_used_for_research(bad):
    with pytest.raises(ValueError):
        replace(episode(), **bad)


def test_no_independent_support_or_authority():
    rows = [episode(f"item-{i}", lineage=("base",)) for i in range(5)]
    rows += [episode("bridge", lineage=("item-1", "other"))]
    p = ResearchPolicy.fit(rows, **BOUND)
    args: dict[str, Any] = dict(
        stage="generation", alternatives=MENU, features=BASE, budget=1, fallback="direct"
    )
    assert p.choose(**args).reason == "insufficient_overlap"
    assert p.choose(**args).estimates["learned"]["support"] == 1
    losses = ResearchPolicy.fit([episode(f"negative-{i}", reward=-1) for i in range(2)], **BOUND)
    assert losses.choose(**args).reason == "no_positive_evidence"
    with pytest.raises(BudgetExceeded):
        p.transfer(**{**args, "budget": 0})
    with pytest.raises(ValueError, match="stage"):
        p.choose(**{**args, "stage": "approval"})
    with pytest.raises(ValueError, match="similarity"):
        ResearchPolicy.fit(rows, **BOUND, similarity=0)
    with pytest.raises(ValueError, match="empty"):
        ResearchPolicy.fit([], **BOUND)
    with pytest.raises(ValueError, match="unknown"):
        ResearchPolicy.from_dict({"schema": "altered"})
    with pytest.raises(ValueError, match="funded"):
        replace(task_list("unknown")[0], fixed="other")


def test_research_price_and_all_stage_comparison():
    with ResearchMemory(profile="lab") as memory:
        p = replace(train(memory), price=0.1)
        quote = qualify(memory, p, "expensive")
        assert not quote["qualified"]
        assert quote["effects"]["fixed"]["break_even_uses"] == 7
        assert quote["effects"]["fixed"]["net_from_now"] > quote["effects"]["fixed"]["net"]
        assert qualify(memory, p, "long", horizon=100)["qualified"]
        mixed = [episode(f"extra-{i}", stage="diagnosis") for i in range(3)]
        for e in mixed:
            memory.record(e)
        combined = ResearchPolicy.fit(memory.episodes(), **BOUND)
        with pytest.raises(ValueError, match="every learned"):
            qualify(memory, combined, "partial")
        panel = [*task_list("many"), *task_list("hold", stage="diagnosis", count=1)]
        result = qualify(
            memory,
            combined,
            "mixed",
            tasks=panel,
            evaluate=lambda task, k, ledger: float(
                (task.stage == "generation") == (k == "learned")
            ),
        )
        assert result["effects"]["fixed"]["qualified"]
        assert result["stage_effects"]["diagnosis"]["fixed"] < 0
        assert not result["qualified"]


def test_qualification_guards_and_censored_costs():
    with ResearchMemory(profile="lab") as memory:
        p = train(memory)

        def missing(task, arm, ledger):
            if arm == "learned":
                raise TimeoutError()
            return 1.0

        report = qualify(memory, p, "broken", evaluate=missing)
        assert not report["valid"] and not report["qualified"]
        metrics = comparison_metrics(report, target=1)["candidate"]
        assert metrics["censored"] == 14 and metrics["cost"] == 14 and metrics["missed"] == 0
        for kw in ({"alpha": 1.1}, {"max_depth": 0}):
            with pytest.raises(ValueError):
                qualify(memory, p, "bad", **kw)

        def overspend(task, arm, ledger):
            ledger.charge(cost_usd=1)
            return 1.0

        with pytest.raises(BudgetExceeded):
            qualify(memory, p, "outside", evaluate=overspend)
        assert memory.history()["outstanding"] == ["outside"]


def test_episode_identity_and_descendant_guards():
    first = episode("source")
    child = episode("alias", lineage=(first.root,))
    grandchild = episode("alias-2", lineage=(child.key,))
    nested = ResearchPolicy.fit([grandchild, first, child], **BOUND)
    advice = nested.choose(
        stage="generation", features=BASE, alternatives=MENU, fallback="direct", budget=1
    )
    assert advice.abstained and advice.estimates["learned"]["support"] == 1
    assert nested.root == ResearchPolicy.from_dict(nested.to_dict()).root
    with ResearchMemory(profile="lab") as memory:
        policy = train(memory)
        for ancestor in (policy.episodes[0].root, policy.episodes[1].key, policy.root):
            panel = task_list("derived")
            panel[0] = replace(panel[0], lineage=(ancestor,))
            ledger = Ledger(Budget(evaluations=100, compute_units=100))
            with pytest.raises(ValueError, match="independent"):
                qualify(memory, policy, "related", tasks=panel, ledger=ledger)
            assert ledger.usage["evaluations"] == 0 and ledger.usage["compute_units"] == 0
        assert not memory.history()["assessments"]
        later = episode("later")
        alias = episode("copy")
        panel = task_list("fresh")
        panel[0] = replace(panel[0], lineage=(later.root, alias.key))
        assert qualify(memory, policy, "fresh", tasks=panel)["qualified"]
        for source in (later, alias):
            with pytest.raises(ValueError, match="protected"):
                memory.record(source)
        newer = train(memory, "revision")
        other = task_list("other")
        other[0] = replace(other[0], lineage=(policy.root,))
        with pytest.raises(ValueError, match="independent"):
            qualify(memory, newer, "same", tasks=other)


def test_composed_policy_requires_exercised_stages(tmp_path):
    path = tmp_path / "research.sqlite"
    with ResearchMemory(path, profile="lab", clock=lambda: 1) as memory:
        train(memory)
        for i in range(3):
            memory.record(episode(f"d-{i}", stage="diagnosis"))
        policy = ResearchPolicy.fit(memory.episodes(), **BOUND)
        probe = task_list("probe", stage="diagnosis", count=1)[0]
        panel = [*task_list("fresh"), replace(probe, features={"shape": "other"})]
        result = qualify(memory, policy, "skipped", tasks=panel)
        assert all(effect["qualified"] for effect in result["effects"].values())
        assert result["choices"][-1]["candidate"] == "direct"
        assert not result["qualified"] and result["unexercised_stages"] == ["diagnosis"]
    with ResearchMemory(path, profile="lab", clock=lambda: 2) as memory:
        assert qualify(memory, policy, "skipped", tasks=panel) == result
        with pytest.raises(PermissionError, match="independent"):
            memory.approve("skipped", approval_id="bad", expires_at=20)
        fresh = [*task_list("next"), *task_list("next-probe", stage="diagnosis", count=3)]
        report = qualify(memory, policy, "checked", tasks=fresh)
        assert report["qualified"] and report["unexercised_stages"] == []
        memory.approve("checked", approval_id="ok", expires_at=20)
        assert memory.active(**BOUND) == policy


def test_retired_proxy_is_ineligible_for_fallback_or_transfer():
    quotes = {"direct": 2, "cheap": 1}
    args: dict[str, Any] = dict(
        stage="experiment", features=BASE, alternatives=quotes, fallback="direct", budget=2
    )
    rows = [
        episode(f"spot-{i}", "cheap", stage="experiment", options=quotes, proxy=1, direct=1)
        for i in range(3)
    ]
    candidate = ResearchPolicy.fit(rows, **BOUND)
    assert candidate.transfer(**args).choice == "cheap"
    with pytest.raises(ValueError, match="non-proxy"):
        candidate.choose(**{**args, "fallback": "cheap"}, final=True)
    updated = ResearchPolicy.fit(
        [*rows, replace(rows[0], run_id="reversal", direct=-1, reward=-1)], **BOUND
    )
    assert updated.transfer(**args).choice == "direct"
    assert updated.choose(**args).choice == "direct"
    for decision in (updated.choose, updated.transfer):
        with pytest.raises(ValueError, match="retired"):
            decision(**{**args, "fallback": "cheap"})
    with pytest.raises(ValueError, match="stage"):
        updated.transfer(**{**args, "stage": "approval"})
    with pytest.raises(ValueError, match="positive"):
        episode("invalid", status="failed", failure="infeasible", reward=1)
    with pytest.raises(ValueError, match="timeout"):
        episode("timeout", status="failed", failure="TimeoutError", reward=-1)
