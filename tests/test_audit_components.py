"""Bounded competition among registered component revisions with separate scoring."""

from __future__ import annotations

from dataclasses import replace
from functools import partial

import pytest

from examples.component_tuning import diagnostics, inspections, offline, orders, planning, run
from librsi.autonomous import RSI, Budget, Objective
from librsi.component_tuning import (
    ComponentBinding,
    Task,
    experiment_policy,
    inventory,
    program_policy,
    search_policy,
)
from librsi.experimental import Probe
from librsi.identity import FrozenMap
from librsi.lifecycle import Lifecycle
from librsi.recursion import COMPONENTS
from librsi.representations import Procedure
from librsi.resources import BudgetExceeded, Ledger
from librsi.rsi import RSIResult
from librsi.search import Integer, Space


@pytest.mark.slow
def test_two_native_components_verify_serve_and_restore_only_the_affected_prior(tmp_path):
    report = run(tmp_path)
    profile = RSI.open(tmp_path)
    with Lifecycle(tmp_path / "lifecycle.sqlite") as registry:
        for binding, revision, units, change in (
            (planning(), "scipy-v1", 108, "search-policy"),
            (diagnostics(), "filter-v1", 72, "experiment-planner"),
        ):
            target = binding.target(profile)
            row = report[binding.role]
            assert row["decision"] == "verified"
            assert row["after_review"] == row["on_reopen"] == revision
            (history,) = profile.history(target)
            assert history["resource_usage"]["compute_units"] == units
            assert history["resource_usage"]["evaluations"] == 12
            assert history["verification"]["verification_mode"] == "disjoint"
            assert history["verification"]["repeated_cases"] == 0
            assert history["improvements"]["qualification"]["accepted"]
            proof = registry.adoption_result(target.name, pass_id=binding.version).native
            assert isinstance(proof, RSIResult) and proof.root == row["native_receipt"]
            assert change in proof.request.declaration.change_classes
            review = proof.governance.independent_review
            assert review is not None and review.disposition == "accepted"
            assert review.review.reviewer_id != proof.request.declaration.candidate_author_id
            assert proof.approval is not None
            assert proof.approval.rollback_snapshot.state == target.initial
            assert proof.application is not None and proof.application.verification is not None
            assert proof.application.verification.binding_version == 2

    assert report["search-strategy"]["fresh_output"] == {"vans": 4}
    assert report["experiment-design"]["fresh_output"]["probe"] == "filter"
    assert report["experiment-design"]["fresh_output"]["posterior"]["filter"] == 0.9
    assert report["demand_shift"] == {
        "decision": "deactivate",
        "serving": "grid-v1",
        "fresh_output": {"vans": 1},
    }
    assert profile.active(planning().target(profile))["revision"] == "grid-v1"
    assert profile.active(diagnostics().target(profile))["revision"] == "filter-v1"
    # Historical replay describes the adoption, without reactivating it.
    saved = planning().compete(
        profile,
        run_id="fleet-v1",
        development=orders(10),
        qualification=orders(20),
        verification=orders(30),
        budget=offline(108, evaluations=12),
        authorized=True,
    )
    assert saved.adopted and saved.active["revision"] == "scipy-v1"
    assert profile.active(planning().target(profile))["revision"] == "grid-v1"


def _tasks(start, *, offset=2):
    return [Task({"raw": i}, i + offset) for i in range(start, start + 2)]


def _binding(visits):
    def revision(offset):
        def invoke(payload, ledger):
            assert set(payload) == {"raw"} and ledger.budget == offline(1)
            visits.append((offset, payload["raw"]))
            ledger.charge(compute_units=1)
            return {"prediction": payload["raw"] + offset, "approved": True, "loss": -999}

        return invoke

    return ComponentBinding(
        role="evaluator",
        version="estimate-v1",
        initial="prior",
        revisions={"prior": revision(0), "one": revision(1), "two": revision(2)},
        allowance=offline(1),
        objective=Objective(minimize="loss"),
        measure=lambda output, reference: abs(output["prediction"] - reference),
        scorer_id="held-out-v1",
    )


def test_inventory_reserves_the_native_selector_and_excludes_protected_roles(tmp_path):
    profile = RSI.open(tmp_path)
    menu = inventory()
    assert set(menu) == COMPONENTS and len(menu) == 19
    binding = _binding([])
    for role in menu:
        if role == "search-selector":
            assert profile.search_selector.component == role
            with pytest.raises(ValueError, match="RSI.search_selector"):
                replace(binding, role=role)
            continue
        target = replace(binding, role=role).target(profile)
        assert target.name == "librsi." + role and target.component == role
        assert set(target.domain) == {"revision"}
        with pytest.raises(ValueError):
            target.domain.validate({"revision": "one", "authorized": True})
    for role in (
        "authorization",
        "qualification",
        "reviewer",
        "accounting",
        "rollback",
        "deployment",
    ):
        with pytest.raises(ValueError, match="outside"):
            replace(binding, role=role)

    class SelfScorer:
        def propose(self, payload, ledger):
            return True

        def approve(self, result, reference):
            return True

    self_scorer = SelfScorer()
    with pytest.raises(ValueError, match="own measurement"):
        replace(
            binding,
            revisions={"prior": self_scorer.propose, "one": binding.revisions["one"]},
            measure=partial(self_scorer.approve),
        )


def test_proposal_claims_cannot_approve_a_losing_development_evaluator(tmp_path):
    studies = []
    traces = []
    for offset in (2, 0):
        visits: list[tuple[int, int]] = []
        binding = _binding(visits)
        profile = RSI.open(tmp_path / str(offset))
        result = binding.compete(
            profile,
            run_id="predict",
            development=_tasks(0),
            qualification=_tasks(10, offset=offset),
            budget=offline(20, evaluations=5),
        )
        studies.append(result)
        traces.append(visits[:6])
        assert result.best_candidate == {"revision": "two"}
        assert result.native_root is None and result.active == {"revision": "prior"}
        assert result.resource_usage["evaluations"] == 5
        assert result.resource_usage["compute_units"] == 20
        assert sorted(visits[:6]) == [(delta, i) for delta in (0, 1, 2) for i in (0, 1)]
        assert sorted(visits[6:]) == [(delta, i) for delta in (0, 2) for i in (10, 11)]
        assert [x["recipient"] for x in result.evidence["exposures"]] == [
            "optimizer",
            "independent-evaluator",
        ]
        with pytest.raises(ValueError, match="already used"):
            binding.compete(
                profile,
                run_id="relabel",
                development=_tasks(0),
                qualification=_tasks(10, offset=3),
                budget=offline(20, evaluations=5),
            )
        assert len(visits) == 10
    assert traces[0] == traces[1] and studies[0].experiments == studies[1].experiments
    assert [s.disposition for s in studies] == ["qualified", "rejected"]


def test_aliases_cannot_fill_both_native_finalist_slots():
    fleet = planning()
    # The same native settings remain aliases across fresh adapter instances.
    with pytest.raises(ValueError, match="distinct implementation"):
        replace(fleet, revisions={**fleet.revisions, "local-v1": planning().revisions["scipy-v1"]})
    callback = _binding([])
    with pytest.raises(ValueError, match="distinct implementation"):
        replace(callback, revisions={**callback.revisions, "one": callback.revisions["two"]})


def test_authorization_overlap_and_budget_checks_precede_any_component_call(tmp_path):
    visits: list[tuple[int, int]] = []
    binding = _binding(visits)
    profile = RSI.open(tmp_path / "review")
    params = dict(
        run_id="admission",
        development=_tasks(0),
        qualification=_tasks(10),
        budget=offline(20, evaluations=5),
    )
    for authority in (True, 1, "yes"):
        with pytest.raises(PermissionError):
            binding.compete(profile, **params, authorized=authority)
    with pytest.raises(PermissionError):
        binding.monitor(
            profile, tasks=_tasks(20), now=1, budget=offline(8, evaluations=2), authorized=True
        )
    enabled = replace(binding, allow_adoption=True)
    with pytest.raises(ValueError, match="verification"):
        enabled.compete(profile, **params, authorized=True)
    with pytest.raises(ValueError, match="overlap"):
        enabled.compete(profile, **params, authorized=True, verification=_tasks(10, offset=-1))
    groups = [Task({"raw": 25 + i}, 1, family=f"same-{i}") for i in range(2)]
    with pytest.raises(ValueError, match="overlap"):
        binding.compete(
            profile,
            **{
                **params,
                "development": groups,
                "qualification": [Task({"raw": i}, 1, family=f"same-{i}") for i in range(2)],
            },
        )
    for budget in (offline(20, evaluations=4), offline(19, evaluations=5)):
        with pytest.raises(BudgetExceeded):
            binding.compete(profile, **{**params, "budget": budget})
    priced = replace(
        binding,
        allowance=Budget(
            evaluations=0, model_calls=1, tokens=5, compute_units=1, max_cost_usd=0.01
        ),
    )
    total = Budget(evaluations=5, model_calls=10, tokens=50, compute_units=20, max_cost_usd=0.1)
    for shortfall in (
        replace(total, max_cost_usd=0.099),
        replace(total, model_calls=9),
        replace(total, tokens=49),
    ):
        with pytest.raises(BudgetExceeded, match="equal downstream"):
            priced.compete(profile, **{**params, "budget": shortfall})
    assert not visits and not profile.directory.exists()


def test_revision_cannot_spend_its_siblings_allowance(tmp_path):
    def too_expensive(payload, ledger):
        ledger.charge(compute_units=2)
        pytest.fail("an oversized probe must not execute")

    prior = _binding([])
    binding = replace(prior, revisions={**prior.revisions, "prior": too_expensive})
    profile = RSI.open(tmp_path)
    account = Ledger(offline(100))
    with pytest.raises(BudgetExceeded):
        binding.execute(profile, {"raw": 10}, ledger=account)
    assert account.usage["compute_units"] == 0
    assert profile.active(binding.target(profile)) == {"revision": "prior"}
    for allowance in (Budget(), offline(1, evaluations=1), replace(offline(1), max_cost_usd=None)):
        with pytest.raises(ValueError, match="cap work"):
            replace(binding, allowance=allowance)


def test_ineligible_second_challenger_blocks_publication_before_independent_cases(tmp_path):
    binding = replace(
        planning(), objective=Objective(minimize="mismatch", constraints=("idle <= 0",))
    )
    profile = RSI.open(tmp_path)
    study = binding.compete(
        profile,
        run_id="guarded",
        development=orders(10),
        qualification=orders(20),
        verification=orders(30),
        budget=offline(108, evaluations=12),
        authorized=True,
    )
    assert study.disposition == "insufficient-competing-hypotheses"
    assert study.active == {"revision": "grid-v1"} and not study.native_root
    assert study.resource_usage["compute_units"] == 27
    assert [entry["stage"] for entry in study.evidence["exposures"]] == ["development"]


def test_native_program_revisions_pin_the_actual_code_and_protected_interface(tmp_path):
    prior = Procedure(
        "elapsed",
        "numeric",
        "expression",
        {"raw": "integer"},
        {"adjusted": "integer"},
        config={"delta": 0, "expressions": {"adjusted": "raw+delta"}},
        parameters=Space({"delta": [0, 1, 2]}).to_dict(),
    )
    policies = {
        "prior": program_policy(prior),
        "one": program_policy(prior.revise(delta=1)),
        "two": program_policy(prior.revise(delta=2)),
    }
    binding = replace(
        _binding([]),
        role="semantic-program",
        revisions=policies,
        measure=lambda output, reference: abs(output["adjusted"] - reference),
    )
    profile = RSI.open(tmp_path)
    result = binding.compete(
        profile,
        run_id="programs",
        development=_tasks(0),
        qualification=_tasks(20),
        budget=offline(20, evaluations=100),
    )
    assert result.disposition == "qualified" and result.best_candidate == {"revision": "two"}
    assert binding.execute(profile, {"raw": 7}, ledger=Ledger(offline(1))) == {"adjusted": 7}
    policies["two"] = program_policy(prior.revise(delta=0))
    changed = replace(binding, revisions=policies)
    with pytest.raises(ValueError, match="revision"):
        changed.execute(RSI.open(tmp_path), {"raw": 7}, ledger=Ledger(offline(1)))
    with pytest.raises(ValueError, match="incompatible"):
        replace(
            binding,
            revisions={**policies, "two": program_policy(replace(prior, capabilities=("io",)))},
        )


def test_a_renamed_search_setting_or_design_prior_cannot_reuse_a_saved_revision(tmp_path):
    profile = RSI.open(tmp_path)
    fleet = planning()
    profile.active(fleet.target(profile))
    revised = search_policy(
        "grid", Space({"vans": Integer(0, 9)}), lambda point, payload: 1, trials=2
    )
    altered = replace(fleet, revisions={**fleet.revisions, "grid-v1": revised})
    with pytest.raises(ValueError, match="revision"):
        altered.execute(profile, orders(10)[0].payload, ledger=Ledger(offline(2)))
    design = diagnostics()
    profile.active(design.target(profile))
    probe = Probe("sensor", "sensor", "basic", 1, {"a": 0.1, "b": 0.9})
    account = Ledger(offline(1))

    def observe(option, payload):
        assert option == probe and payload == FrozenMap({"reading": 4})
        assert account.usage["compute_units"] == 1
        return True

    alternative = experiment_policy({"a": 0.5, "b": 0.5}, [probe], observe)
    prediction = alternative(FrozenMap({"reading": 4}), account)
    assert prediction == {"probe": "sensor", "posterior": {"a": 0.1, "b": 0.9}}
    new_design = replace(design, revisions={**design.revisions, "motor-v1": alternative})
    with pytest.raises(ValueError, match="revision"):
        new_design.execute(profile, inspections(10)[0].payload, ledger=Ledger(offline(1)))
