"""What changes the intelligence acquisition decision, and what cannot?"""

from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.calibration import summarize
from librsi.discovery.learning import ResearchMemory, ResearchPolicy
from librsi.identity import FrozenMap, digest
from librsi.intelligence.selection import Offer, PolicyBinding, Selection, choose
from librsi.resources import Budget, Ledger

CONTEXT = {"task": "ranking", "language": "en", "window": 3}
LOCAL = Offer("local", "local", ("search-1",), 8, 1, verification=1)
MODEL = Offer("model", "model", ("model-1",), 3, 1)
COMBINED = Offer("combined", "combined", ("model-1", "knowledge-2"), 7, 2, verification=1)
PINS = {"objective": "v1", "grader": "v2"}
SCOPE = "application"


def _select(*offers: Offer, **options: Any) -> Selection:
    defaults = {"context": CONTEXT, "available": 7}
    return choose(offers or [LOCAL, MODEL, COMBINED], **{**defaults, **options})


def test_host_appraisal_removes_ineligible_options_before_ranking() -> None:
    advice = Offer(
        "advice",
        "advice",
        ("adviser-v1",),
        18,
        1,
        verification=2,
        implementation=1,
        uncertainty=1,
        risk=0.25,
        delay=4,
    )
    menu = [
        replace(LOCAL, benefit=4),
        replace(MODEL, benefit=None),
        COMBINED,
        advice,
        Offer("validate", "computation", ("compute",), 20, 2, delay=6),
        Offer("obtain", "knowledge", ("db",), 30, 3, blocked=("disclosure",)),
        Offer("buy", "license", ("catalog",), 40, 1, blocked=("license", "expenditure")),
        Offer("commission", "research", ("lab",), 50, 1, verification=5, implementation=2),
        Offer("compare", "experiment", ("run",), -2, 1, risk=1),
    ]
    result = _select(*menu, delay_price=0.5, max_delay=5)
    assert result.choice == result.default == "advice"
    assert result.ranking == ("advice", "combined", "local", "stop")
    rows = result.estimates
    row = rows["advice"]
    assert row["offer_root"] == advice.root
    assert row["total"] == advice.total == 4
    assert row["benefit"] == 12.5 and row["delay_cost"] == 2 and row["net"] == 6.5
    assert rows["model"]["reasons"] == ("insufficient_information",)
    assert rows["validate"]["reasons"] == ("cap:delay",)
    assert rows["obtain"]["reasons"] == ("disclosure",)
    assert set(rows["buy"]["reasons"]) == {"license", "expenditure"}
    assert rows["commission"]["reasons"] == ("cap:dollars",)
    assert rows["compare"]["net"] == -3 and rows["compare"]["reasons"] == ("low_value",)
    result.validate()
    with pytest.raises(ValueError, match="contradicts"):
        replace(result, choice="obtain").validate()
    with pytest.raises(ValueError, match="invalid"):
        replace(result, policy=FrozenMap({})).validate()
    assert Selection.verify(result.to_dict(), expected=result.root) == result
    assert _select(*reversed(menu), delay_price=0.5, max_delay=5).root == result.root
    assert _select(*menu, delay_price=2, max_delay=5).choice == "combined"
    assert _select(*menu, available=2).choice == "validate"
    assert _select(*menu, available=2, max_delay=5).choice == "local"
    # A modified digest does not make a blocked choice pass the native check.
    altered = result.to_dict()
    altered["choice"] = "obtain"
    with pytest.raises(ValueError, match="digest"):
        Selection.verify(altered, expected=result.root)
    with pytest.raises(ValueError, match="changed"):
        Selection.verify(altered, expected=digest(altered))
    with pytest.raises(ValueError, match="invalid selection"):
        malformed = {"schema": "intelligence.selection.v1"}
        Selection.verify(malformed, expected=digest(malformed))


def test_stop_and_stable_ties() -> None:
    assert choose([], available=0, context={}).ranking == ("stop",)
    assert _select(LOCAL, available=1).choice is None
    assert _select(replace(LOCAL, blocked=("expired",))).reason == "no_eligible_offer"
    assert _select(replace(LOCAL, benefit=None)).reason == "insufficient_information"
    assert _select(replace(LOCAL, risk=1)).reason == "low_value"
    assert _select(LOCAL, margin=6).choice is None
    assert _select(LOCAL, replace(MODEL, benefit=7)).choice == "model"  # Equal net, cheaper.
    assert _select(LOCAL, replace(MODEL, name="a", cost=2, benefit=8)).choice == "local"
    assert _select(replace(LOCAL, benefit=1, cost=0, verification=0), available=0).choice == "local"
    with pytest.raises(ValueError, match="duplicate"):
        _select(LOCAL, LOCAL)
    with pytest.raises(ValueError, match="private"):
        _select(context={"holdout": True})
    with pytest.raises(TypeError):
        _select(LOCAL.to_dict())  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad",
    [
        {"cost": True},
        {"delay": -1},
        {"implementation": -1},
        {"verification": float("nan")},
        {"sources": ()},
        {"sources": ("wrong contract",)},
        {"blocked": "text"},
        {"sources": ("x", "x")},
        {"kind": "invented"},
        {"name": "stop"},
        {"benefit": float("inf")},
        {"risk": 1.01},
        {"uncertainty": -0.1},
    ],
)
def test_invalid_inputs_are_not_free_or_eligible(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        replace(LOCAL, **bad)


def test_exact_cash_limit_and_hurdle_despite_identical_displays() -> None:
    penny = replace(LOCAL, cost=0.1, verification=0.2, benefit=1)
    assert _select(penny, available=0.3).choice == "local"
    extra = replace(penny, implementation=1e-20)
    result = _select(extra, available=0.3)
    row = result.estimates["local"]
    assert row["total"] == 0.3 and result.choice is None
    assert row["reasons"] == ("cap:dollars",)
    assert Fraction(*row["total_ratio"]) == Fraction("0.30000000000000000001")
    # A tiny delay debit tips an apparent tie.
    result = _select(
        replace(penny, delay=1e-20),
        replace(penny, name="second"),
        available=0.3,
        margin=0.69,
        delay_price=1,
    )
    assert result.choice == "second"
    assert result.estimates["local"]["net"] == 0.7
    assert Fraction(*result.estimates["local"]["net_ratio"]) < Fraction("0.7")
    assert (
        _select(extra, available=1)
        .task(task_id="test", adaptive="stop", transfer="local")
        .alternatives["local"]
        > 0.3
    )


def test_realized_calibration_keeps_failures_censored_and_history_local() -> None:
    selection = _select(COMBINED, LOCAL, delay_price=0.5)
    records = []
    for i in range(3):
        intent = selection.forecast(run_id=f"app-{i}")
        episode = selection.episode(run_id=f"app-{i}", before=5, after=12, cost=1, elapsed=2)
        assert episode.reward == 6
        observation = selection.realized(episode)
        assert observation["intent"] == intent and episode.observation["forecast"] == intent["seal"]
        assert observation["regret"] is None and observation["outcomes"] == {
            "local": 5,
            "combined": None,
        }
        records.append(observation)
    table = summarize(records)
    (measured,) = (s for s in table["strata"] if s["measured"])
    assert measured["bias"] == -1 and measured["coverage"] == 0
    failure = selection.episode(run_id="timeout", failure="timeout", cost=2)
    assert failure.reward is None and failure.cost == 2
    assert selection.realized(failure)["outcomes"]["local"] is None
    records.append(selection.realized(failure))
    assert any(s["censored"] == 1 for s in summarize(records)["strata"])
    with pytest.raises(ValueError, match="differs"):
        selection.realized(replace(episode, reward=100))
    with pytest.raises(ValueError, match="another"):
        _select().realized(episode)
    overrun = selection.episode(run_id="overrun", before=5, after=500, elapsed=1, cost=3)
    assert overrun.cost == 3 and overrun.status == "invalid" and overrun.failure == "overrun"
    assert selection.realized(overrun)["outcomes"]["local"] is None
    timed = _select(LOCAL, max_delay=2)
    late = timed.episode(run_id="late", before=0, after=50, cost=1, elapsed=2.1)
    assert late.status == "invalid" and late.failure == "late" and late.reward is None
    assert timed.realized(late)["outcomes"]["local"] is None
    with pytest.raises(ValueError, match="priced time"):
        selection.episode(run_id="unpriced", before=5, after=12, cost=1)
    with pytest.raises(PermissionError):
        selection.episode(run_id="held", before=0, after=99, cost=1, role="qualification")
    with pytest.raises(ValueError, match="failed"):
        selection.episode(run_id="missing", before=0, after=0, cost=0, failure="missing")
    with pytest.raises(ValueError, match="stop"):
        _select(available=0).episode(run_id="stop", cost=1)
    assert _select(available=0).episode(run_id="none", cost=0).status == "stopped"


def _train(memory: ResearchMemory, ledger: Ledger, **options: Any) -> ResearchPolicy:
    # Same authorized sources, different prior estimates. No outcome is supplied
    # for a source that the application did not actually use on a given job.
    ordinary = _select(**options)
    combined = _select(LOCAL, MODEL, replace(COMBINED, benefit=25), **options)
    for i in range(3):
        memory.record(ordinary.episode(run_id=f"local-{i}", before=0, after=6, cost=2))
        memory.record(combined.episode(run_id=f"trial-{i}", before=0, after=15, cost=3))
    memory.record(combined.episode(run_id="timeout", failure="timeout", cost=2))
    return ResearchPolicy.fit(
        memory.episodes(), scope=SCOPE, dependencies=PINS, price=1, setup_cost=2, ledger=ledger
    )


def _qualify(
    memory: ResearchMemory,
    policy: ResearchPolicy,
    ledger: Ledger,
    name: str,
    horizon: int,
    **options: Any,
) -> dict[str, Any]:
    # Deliberately simple values exercise the independent controls, not utility
    # in a field deployment. Each arm is charged its quoted upper bound.
    menu = _select(**options)
    tasks = [menu.task(task_id=f"{name}-{i}", adaptive="model", transfer="stop") for i in range(12)]
    scores = {"local": 4, "model": 1, "combined": 10, "stop": 0}
    return memory.qualify(
        policy,
        tasks,
        evaluation_id=name,
        evaluate=lambda task, action, child: scores[action],
        ledger=ledger,
        horizon=horizon,
        setup_cost=2,
    )


def test_approval_costs_context_component_repricing_and_retirement(tmp_path: Path) -> None:
    path = tmp_path / "research.sqlite"
    ledger = Ledger(Budget(evaluations=96, compute_units=150))
    with ResearchMemory(path, profile=SCOPE, clock=lambda: 1) as memory:
        policy = _train(memory, ledger)
        assert _select(policy=PolicyBinding(memory, SCOPE, PINS, policy.root)).choice == "local"
        short = _qualify(memory, policy, ledger, "short", 1)
        assert not short["qualified"] and short["total_cost"] == 93
        with pytest.raises(PermissionError):
            memory.approve("short", approval_id="bad", expires_at=100)
        long = _qualify(memory, policy, ledger, "long", 64)
        assert long["qualified"] and long["total_cost"] == 167
        assert long["effects"]["fixed"]["net"] == 5 - 167 / 64
        assert ledger.usage["compute_units"] == 150
        assert memory.history()["accounting"]["known_total"] == 167
        assert not memory.active(scope=SCOPE, dependencies=PINS)
        memory.approve("long", approval_id="approved", expires_at=100)
        with pytest.raises(ValueError, match="protected"):
            memory.record(
                _select().episode(run_id="new", before=0, after=4, lineage=("short-1",), cost=1)
            )

    now = [2]
    with ResearchMemory(path, profile=SCOPE, clock=lambda: now[0]) as memory:
        pin = PolicyBinding(memory, SCOPE, PINS, policy.root)
        selected = _select(policy=pin)
        selected.validate()
        assert selected.default == "local" and selected.choice == "combined"
        assert selected.policy["status"] == "advised" and selected.policy["changed"]
        support = selected.estimates["combined"]["evidence"]
        assert support["attempts"] == 4 and support["support"] == 3
        assert support["failures"] == support["missing"] == 1
        assert support["historical_cost"] == 11 and support["cost"] == 11 / 3
        assert support["score"] == 15 - 11 / 3
        assert Selection.verify(selected.to_dict(), expected=selected.root, policy=pin) == selected
        # New fee changes the expected return. A new route or context needs new evidence.
        higher_price = replace(COMBINED, cost=11, benefit=20)
        expensive = _select(LOCAL, MODEL, higher_price, available=15, policy=pin)
        assert expensive.default == "combined" and expensive.choice == "local"
        # All informed calls would now lose or just break even. Native
        # ResearchPolicy can return its fallback on a tie with zero.
        for fee in (5, 6):
            stop = _select(
                replace(LOCAL, benefit=18, cost=fee),
                MODEL,
                replace(COMBINED, cost=16, benefit=18),
                available=18,
                policy=pin,
            )
            assert stop.default == "local" and stop.choice is None
            assert stop.ranking[0] == "stop" and stop.reason == "learned_stop"
            stop.validate()
        altered = selected.estimates.to_dict()
        altered["combined"]["evidence"]["score"] = -1
        with pytest.raises(ValueError, match="support"):
            replace(selected, estimates=FrozenMap(altered)).validate()
        for check in [
            _select(context={**CONTEXT, "language": "fr"}, policy=pin),
            _select(
                LOCAL, MODEL, replace(COMBINED, sources=("knowledge-2", "model-1")), policy=pin
            ),
            _select(LOCAL, MODEL, replace(COMBINED, blocked=("revoked",)), policy=pin),
            _select(available=2, policy=pin),
            _select(max_delay=0.01, policy=pin),
        ]:
            check.validate()
            assert check.choice == "local" and check.policy["status"] == "abstained"
        assert _select(policy=replace(pin, dependencies={"grader": "v9"})).choice == "local"
        assert _select(policy=replace(pin, expected="unapproved")).choice == "local"
        with pytest.raises(ValueError, match="funded"):
            _select(available=2).task(task_id="bad", adaptive="model", transfer="combined")
        now[0] = 101
        expired = _select(policy=pin)
        assert expired.policy["status"] == "unavailable"
        expired.validate()
        now[0] = 3
        retirement = memory.monitor(
            scope=SCOPE, dependencies=PINS, expected=policy.root, task_id="shift", gain=-1, cost=3
        )
        assert retirement["retired"] and memory.history()["accounting"]["known_total"] == 170
        assert _select(policy=pin).choice == "local"
        selected.validate()  # Offline integrity and current authorization differ.
        with pytest.raises(ValueError, match="changed"):
            Selection.verify(selected.to_dict(), expected=selected.root, policy=pin)


def test_no_learned_discount_for_unpriced_training_or_providers() -> None:
    ledger = Ledger(Budget(evaluations=48, compute_units=76))
    with ResearchMemory(profile=SCOPE, clock=lambda: 1) as memory:
        unpriced = replace(_train(memory, ledger), price=0)
        # This revision can qualify for a utility regime that ignores costs.
        assert _qualify(memory, unpriced, ledger, "free", 1)["qualified"]
        memory.approve("free", approval_id="free", expires_at=100)
        with pytest.raises(TypeError):
            _select(policy=unpriced)
        recommendation = _select(policy=PolicyBinding(memory, SCOPE, PINS, unpriced.root))
        assert recommendation.policy["status"] == "unavailable" and recommendation.choice == "local"


def test_repeated_source_does_not_qualify_the_provider_policy() -> None:
    ledger = Ledger(Budget(evaluations=48, compute_units=100))
    with ResearchMemory(profile=SCOPE, clock=lambda: 1) as memory:
        trial = _select(LOCAL, MODEL, replace(COMBINED, benefit=20))
        for i in range(4):
            memory.record(
                trial.episode(run_id=f"copy-{i}", before=0, after=18, cost=3, lineage=("common",))
            )
        policy = ResearchPolicy.fit(memory.episodes(), scope=SCOPE, dependencies=PINS, price=1)
        report = _qualify(memory, policy, ledger, "protected", 1000)
        assert not report["qualified"] and report["unexercised_stages"] == ["generation"]
        assert all(row["candidate"] == row["fixed"] for row in report["choices"])


def test_successor_must_pay_to_beat_the_approved_selector() -> None:
    solver = Offer("solver", "computation", ("solver-v2",), 2, 1)
    menu = [LOCAL, MODEL, COMBINED, solver]
    cold = _select(*menu)
    ledger = Ledger(Budget(evaluations=108, compute_units=158))
    scores = {"local": 4, "model": 1, "combined": 10, "solver": 15, "stop": 0}
    revisions: list[str] = []
    with ResearchMemory(profile=SCOPE, clock=lambda: 1) as memory:
        for i, winner in enumerate(("combined", "solver")):
            pilot = _select(*(replace(o, benefit=30) if o.name == winner else o for o in menu))
            for j in range(2):
                memory.record(
                    pilot.episode(
                        run_id=f"pilot-{i}-{j}",
                        before=0,
                        after=scores[winner],
                        cost=pilot.estimates[winner]["total"],
                    )
                )
            proposal = ResearchPolicy.fit(
                memory.episodes(),
                scope=SCOPE,
                dependencies=PINS,
                price=1,
                setup_cost=1,
                ledger=ledger,
            )
            tasks = [
                cold.task(task_id=f"fresh-{i}-{j}", adaptive="model", transfer="stop")
                for j in range(12)
            ]
            report = memory.qualify(
                proposal,
                tasks,
                evaluation_id=winner,
                ledger=ledger,
                horizon=64,
                evaluate=lambda task, action, child: scores[action],
            )
            assert report["qualified"] and all(c["candidate"] == winner for c in report["choices"])
            assert report["lineage"] == revisions
            if i:
                assert report["parent"] == revisions[0]
                assert all(c["incumbent"] == "combined" for c in report["choices"])
                assert report["total_cost"] == 166
                assert report["effects"]["incumbent"]["net"] == 7 - 166 / 64
            memory.approve(winner, approval_id=f"allow-{winner}", expires_at=100)
            revisions.append(proposal.root)
            binding = PolicyBinding(memory, SCOPE, PINS, proposal.root)
            assert _select(*menu, policy=binding).choice == winner
        assert _select(*menu, policy=replace(binding, expected=revisions[0])).choice == "local"


def test_live_retirement_between_selection_and_delivery_stops_use(tmp_path: Path) -> None:
    from librsi.intelligence.contracts import Question, Reply, adapter
    from librsi.intelligence.dispatch import Advisor, Consent, Route

    training = Ledger(Budget(evaluations=64, compute_units=150))
    with ResearchMemory(tmp_path / "policy.sqlite", profile=SCOPE, clock=lambda: 1) as memory:

        def handle(q: Question) -> Reply:
            assert q.sources == COMBINED.sources
            report = memory.monitor(
                scope=SCOPE,
                dependencies=PINS,
                expected=policy.root,
                task_id="shift",
                gain=-1,
                cost=3,
            )
            assert report["retired"]
            return Reply(
                request_root=q.root,
                status="answered",
                content={"reference": "x"},
                actual={"cost_usd": 2, "model_calls": 1, "tokens": 4},
                expires_at=90,
            )

        routes = [
            Route(
                offer=o,
                send=adapter(handle),
                contract="ideas/v1",
                fields=(),
                stages=("retrieval",),
                terms=digest(o.name),
                expires_at=100,
                components=("model", "knowledge") if o is COMBINED else (),
                limits={"model_calls": 1, "tokens": 4} if o is not LOCAL else {},
            )
            for o in (LOCAL, MODEL, COMBINED)
        ]
        baseline = Advisor(
            routes, ledger=Ledger(Budget(max_cost_usd=7)), authorize=lambda r, s: None
        )
        context = baseline.research_context("retrieval", CONTEXT)
        policy = _train(memory, training, context=context)
        assert _qualify(memory, policy, training, "qualified", 80, context=context)["qualified"]
        memory.approve("qualified", approval_id="approved", expires_at=100)
        pin = PolicyBinding(memory, SCOPE, PINS, policy.root)
        advisor = Advisor(
            routes,
            ledger=Ledger(Budget(max_cost_usd=7)),
            policy=pin,
            clock=lambda: 1,
            authorize=lambda r, s: Consent(r.root, "owner", 100, ("consult", "disclose", "spend")),
        )
        result = advisor.consult(
            "retrieval", {}, operation_id="plan", context=CONTEXT, check=lambda x: True
        )
        assert result.receipt.selection.choice == "combined"
        assert result.receipt.status == "revoked"
        assert advisor.ledger.usage["cost_usd"] == 2
        with pytest.raises(PermissionError):
            result.read()
        assert advisor.preview("retrieval", {}, context=CONTEXT).choice == "local"
