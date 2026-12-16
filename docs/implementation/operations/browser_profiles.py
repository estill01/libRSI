"""Generate fresh records through the exact offline producers under review.

Only this helper needs the development environment. The installed reader in
browser.py never imports a producer, test or model provider.
"""

from __future__ import annotations

import sys
from pathlib import Path


def reasoning(home: Path) -> None:
    from librsi.observatory import Observatory
    from librsi.observatory.goals import DEMO, Goals
    from librsi.observatory.service import Service
    from librsi.providers.connections import Completion
    from tests import test_observe_adaptive as learned
    from tests.test_observe_goals_models import _REPLY, _book

    for folder, generate in (
        (
            "debits",
            learned.test_followup_links_frozen_predecessor_and_separates_scoped_model_debits,
        ),
        ("unknown", learned.test_ambiguous_provider_charge_is_retained_but_never_declared_measured),
    ):
        path = home / folder
        path.mkdir()
        generate(path)

    def optional(disclose: bool) -> None:
        directory = home / ("optional" if disclose else "withheld")
        directory.mkdir()
        calls = []

        def answer(call):
            calls.append(call)
            if not disclose:
                book.update(
                    dict(action="disable", provider="fixture", revision=book.view()["revision"])
                )
            return Completion(_REPLY, model=call.model, tokens=42, cost_usd=0)

        book = _book(directory, answer)
        host = Goals(directory, connections=book)
        request = dict(
            target="classifier", goal=DEMO.objective, reflect=True, revision=book.view()["revision"]
        )
        preview = host.preview(request)
        assert preview["ready"] and not calls
        with Observatory(directory / "runs") as owner:
            reader = Service(owner, goals=host)
            spec = dict(submission="example", goal=dict(**request, root=preview["root"]))
            key = reader.submit(spec)
            result = owner.wait(key, timeout=45)
            assert result["outcome"]["decision"] == "qualified"
            assert bool(result["outcome"]["evidence"]["model_proposal"]) == disclose
            assert reader.submit(spec) == key and len(calls) == 1

    optional(True)
    optional(False)


def chronology(home: Path) -> None:
    from librsi import LocalLearningStore
    from tests.test_adaptive_loop import SHADOW, TRAIN, loop
    from tests.test_learning_followup import FRESH, FailedProvider
    from tests.test_learning_history import Unproductive

    with LocalLearningStore(
        home, profile_id="test-workspace", initial_configuration={"offsets": [1]}, compress=True
    ) as store:
        engine = loop(store, proposer=Unproductive())
        for case in TRAIN:
            engine.run_task(case)
        assert (
            engine.learn("a-private-original", shadow_cases=SHADOW).disposition
            == "no-supported-revision"
        )
        later = loop(store, proposer=FailedProvider())
        assert (
            later.learn(
                "z-private-followup", follow_up_to="a-private-original", shadow_cases=FRESH
            ).disposition
            == "failed"
        )


def interrupted(home: Path) -> None:
    from librsi import LocalLearningStore
    from tests.test_adaptive_loop import SHADOW, TRAIN, loop
    from tests.test_observe_incomplete import _Timeout

    adapter = _Timeout("verification", 2)
    with LocalLearningStore(
        home, profile_id="private-app", initial_configuration={"offsets": [1]}
    ) as owner:
        initial = owner.active
        engine = loop(owner, adapter=adapter)
        for item in TRAIN:
            engine.run_task(item)
        outcome = engine.learn("private-attempt", shadow_cases=SHADOW, activate=True)
        assert outcome.disposition == "rolled-back" and owner.active == initial
        assert len(adapter.attempted) == 16
        assert engine.history()[0].report()["planned_repeated_cases"] == 2


def controllers(home: Path) -> None:
    from dataclasses import replace

    from librsi.sessions import Request, Sessions
    from tests import test_dsc_controller as dsc
    from tests.test_observe_recursion import _nested
    from tests.test_session_routes import _host

    dsc.test_dsc_048_integrate(home)
    _nested(home / "nested")

    def timeout(*args):
        raise TimeoutError("private-diagnostic")

    with Sessions(home / "pending", replace(_host((0.8, 0.95)), evaluate=timeout)) as session:
        session.start("private-key", Request())
        session.cancel("private-key")


def branches(path: Path) -> None:
    from librsi import (
        InvestigationRequest,
        InvestigationWorkflow,
        Question,
        SQLiteKnowledgeStore,
        SQLiteRuntimeStore,
        persist_transitions,
    )
    from tests.test_block11_investigation_knowledge_dispatch import _bound_context, _stored_evidence
    from tests.test_block11_investigation_workflow import (
        _CompetingReasoner,
        _FalsifyFirstExperimenter,
    )

    question = Question(prompt="Which process limits service?")
    req = InvestigationRequest.for_question(
        investigation_id="branches",
        question=question,
        max_hypotheses=2,
        max_experiments=2,
        max_redesigns_per_hypothesis=0,
    )
    workflow = InvestigationWorkflow()
    first = workflow.start(req)
    result = workflow.run_managed(
        first.progress, reasoner=_CompetingReasoner(), experimenter=_FalsifyFirstExperimenter()
    )
    (path / "ordinary").mkdir()
    with SQLiteRuntimeStore(path / "ordinary" / "runtime.sqlite") as store:
        persist_transitions(store, (*first.transitions, *result.transitions))
    for name, limit in [("reuse", 1), ("unbound", 2)]:
        folder = path / name
        folder.mkdir()
        _, current, hypotheses, request = _bound_context()
        with SQLiteKnowledgeStore(folder / "knowledge.sqlite") as memory:
            for h in hypotheses[:limit]:
                for i in range(1, 4):
                    memory.put(_stored_evidence(h, current, "support", i))
            start = workflow.start(request, knowledge_store=memory)
            done = workflow.run_managed(
                start.progress,
                reasoner=_CompetingReasoner(),
                experimenter=_FalsifyFirstExperimenter(),
                knowledge_store=memory,
            )
        with SQLiteRuntimeStore(folder / "runtime.sqlite") as saved:
            persist_transitions(saved, (*start.transitions, *done.transitions))


def trials(path: Path) -> None:
    from tests.test_observe_opportunities import (
        test_bounded_evidence_pages_cover_all_registered_trials_and_fresh_comparisons as segmented,
    )
    from tests.test_observe_opportunities import (
        test_pilot_costs_stay_visible_and_separate_from_main_trial as pilot,
    )
    from tests.test_observe_opportunities import (
        test_unreturned_receipt_keeps_actual_dispatch_count_and_unknown_charges as interrupted,
    )

    segmented(path / "pages")
    pilot(path / "prior", "failed")
    interrupted(path / "unknown", "failure")


def later(path: Path) -> None:
    import tests.test_observe_followup as cases

    cases.test_page_order_bounds_redaction_and_full_digests(path / "many")
    cases.test_pending_and_cancelled_callback_preserve_uncertainty_and_first_debit(path / "pending")
    cases.test_historical_positive_result_never_claims_current_authority(path / "stale", "stale")
    cases.test_repricing_requires_separate_bound_publication_and_only_adds_holds(path / "price")


def accounts(path: Path) -> None:
    from pytest import MonkeyPatch

    from tests import test_learning_ledger_scope as cases

    cases.test_reflection_and_proposal_add_exact_counts_but_keep_the_peak(path / "large")
    cases.test_dispatch_only_never_permits_another_send_or_an_invented_bill(
        path / "lost", "before-cache"
    )
    with MonkeyPatch.context() as patch:
        cases.test_historical_account_balance_stays_in_history_without_new_pass_credit(
            path / "old", patch
        )
    cases.test_unassignable_charges_never_become_a_zero_or_partial_invoice(
        path / "ambiguous", "worker"
    )


def decisions(path: Path) -> None:
    from examples.discovery_learning import run
    from librsi.sessions import Request, Sessions
    from tests import test_dsc_information as info
    from tests import test_observe_diagnosis as diag
    from tests import test_observe_research_policy as learned

    run(path)
    learned.test_fallback_has_an_explanation_but_no_advice_or_private_data(
        path / "abstain", dict(features={"shape": "unseen"}), "abstained", "insufficient_overlap"
    )
    with Sessions(path / "dispute", info._adapter(info._inquiry(), []), clock=lambda: 1) as owner:
        report = owner.start("consult", Request())
        owner.answer(
            "consult",
            report["discovery"]["questions"][0]["id"],
            source="catalog",
            version="v1",
            respondent="owner",
            reference=None,
            actual={"dollars": 2},
            disposition="disputed",
        )
    diag.test_development_repairs_do_not_claim_a_single_solution_or_override_the_audit(
        path / "later"
    )
    diag.test_negative_control_prevents_recommendation_and_is_excluded_from_coverage(
        path / "confound"
    )
    diag._run(path / "paired", diag._probes(parallel=True, census=False))
    diag.test_nonadditive_quantiles_get_no_synthetic_contrasts(path / "quantile")


def targets(path: Path) -> None:
    from shutil import copytree

    from examples.strategy_reuse import investigation, populate
    from librsi.autonomous import RSI
    from librsi.contextual import ReuseEconomics
    from tests.test_observe_recursion import _nested
    from tests.test_observe_targets import _adopt, _case
    from tests.test_selector_preflight import _request

    _nested(path / "nested")
    _case(path / "weighted", "weighted")
    _case(path / "protected", "protected")
    _case(path / "constraint", "constraint")
    for name, args in (
        ("veto", _request("tie", method="grid")),
        ("passed", _request("selected", method="random", terms=ReuseEconomics(200, 2, 1, 5.25))),
        ("held", _request("held", method="grid", floor=1)),
    ):
        if name != "held" and not (path / "source").exists():
            assert populate(RSI.open(path / "source")) == 48
        if name != "held":
            copytree(path / "source", path / name)
        RSI.open(path / name).improve(**args)

    params = investigation("pending")
    original = params["evaluator"]

    def interrupted(config, case):
        if config["wait"] != 63:
            raise KeyboardInterrupt
        return original(config, case)

    params["evaluator"] = interrupted
    try:
        RSI.open(copytree(path / "source", path / "pending")).improve(**params)
    except KeyboardInterrupt:
        pass
    else:
        raise AssertionError("Expected unsettled callback")
    _adopt(path / "governed", False)


def rounds(path: Path) -> None:
    from librsi.sessions import Request, Sessions
    from tests.test_dsc_parallel import _host as parallel
    from tests.test_session_routes import _host

    seq = (0.8, 0.99, 0.751983, 0.97, 0.94, 0.87, 0.92, 0.88, 0.91, 0.94)
    for name, host in [("long", _host(seq)), ("parallel", parallel())]:
        with Sessions(path / name, host) as sessions:
            sessions.start("private-key", Request())
            assert sessions.replay("private-key")["invoice"]["spent"]["dollars"] == (
                90 if name == "long" else 4
            )


def observations(path: Path) -> None:
    """An ordinary host can reuse labels across unrelated cohorts."""
    from librsi.observatory import Context, Investigation, Observatory, Outcome

    def collect(ctx: Context) -> Outcome:
        for index, (stage, unit, scale, value) in enumerate(
            (
                ("baseline", "s", "min", 0.0000000031),
                ("candidate", "s", "min", 0.0000000062),
                ("baseline", "s", "min", 0.000000012),
                ("candidate", "s", "min", 0.000000001),
                ("monitor", "s", "max", -1.234567891234567),
                ("qualification", "ns", "min", 130),
            ),
            1,
        ):
            ctx.emit(
                "experiment" if index == 2 else "stage",
                f"Panel {index}",
                sample=dict(
                    label="Original" if stage == "baseline" else "Next",
                    metric="Wait_time",
                    unit=unit,
                    direction=scale,
                    value=value,
                    phase=stage,
                ),
                usage={"checks": index, "seconds": index * 1e-310},
            )
        ctx.emit(
            "finding", "Another study", evidence={"alternative": "Next"}, disposition="rejected"
        )
        return Outcome(
            "Unmatched observations",
            "Different cohorts.",
            "hold",
            "No common cases.",
            "Acquire paired evidence.",
            usage={"checks": 6, "seconds": 6 * 1e-310},
        )

    with Observatory(path) as station:
        job = Investigation(
            "archive",
            "Read observations",
            "Six separate panels",
            "Intake",
            "Read wait time",
            "Observe independent panels",
            (),
            {"checks": 6, "seconds": 1},
            "Context fixture",
            collect,
        )
        live = station.submit(job, submission="read")
        assert station.wait(live, timeout=10)["state"] == "completed"


def comparators(path: Path) -> None:
    """Real guide computation plus a small sample whose bounds are unavailable."""
    import json
    from dataclasses import replace

    from librsi.observatory import Context, Observatory, Outcome, record_comparison
    from tests.test_observe_comparisons import _case

    from .retrieval import guides

    recorded = json.loads((guides.HERE / "guide-results.json").read_bytes())
    run = json.loads(guides.execute(path / "guide"))
    assert run["outcome"] == recorded["outcome"]
    assert [r["evidence"] for r in run["events"] if r["kind"] == "experiment"] == [
        r["evidence"] for r in recorded["events"] if r["kind"] == "experiment"
    ]
    goal, baseline, candidate, options = _case()

    def sample(ctx: Context) -> Outcome:
        for current in ({}, dict(incumbent=baseline, active="Registered control")):
            decision = record_comparison(ctx, goal, baseline, candidate, **options, **current)
            assert decision["status"] == "inconclusive"
        return Outcome(
            "Keep monitoring", "Uncertain", "hold", "Sample", "Request more measurements"
        )

    with Observatory(path / "intervals") as viewer:
        trial = replace(
            guides.JOB,
            key="intervals",
            title="Measurement intervals",
            objective="Reduce delay",
            limits={},
            constraints=(),
            summary="Intervals",
            workload="Six requests",
            method="Compare registered alternatives",
            run=sample,
        )
        assert viewer.wait(viewer.submit(trial, submission="delays"))["state"] == "completed"


if __name__ == "__main__":
    name, directory = sys.argv[1:]
    path = Path(directory)
    path.mkdir()
    {
        "reasoning": reasoning,
        "controllers": controllers,
        "comparators": comparators,
        "interrupted": interrupted,
        "chronology": chronology,
        "branches": branches,
        "targets": targets,
        "observations": observations,
        "decisions": decisions,
        "rounds": rounds,
        "accounts": accounts,
        "later": later,
        "trials": trials,
    }[name](path)
