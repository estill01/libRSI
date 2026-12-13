"""Run delegated inputs through the same session and measurement gates as fixed inputs."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.evaluators import EvaluatorPlan, Proxy, ReferenceCase
from librsi.identity import digest
from librsi.objectives import Objective
from librsi.representations import Procedure
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.search import Integer, Proposal, SearchContext, Space
from librsi.sessions import Host, Request, Route, Sessions
from librsi.sessions.curation import CaseSource, exposure_manifest, generate_stress
from librsi.sessions.inputs import Case, Cohort, Cohorts, Extension, Scope
from librsi.sessions.metrics import Criterion, Goal, Metric, assess
from librsi.sessions.planning import plan
from librsi.sessions.studies import ScorerPreparation, bind_study, fit_scorer, plan_study

SCORE = Metric(
    "score", "fraction", "maximize", "correct / eligible", "all inputs", "check-v1", "labels-v1"
)
GOAL = Goal((Criterion(SCORE),))


def _cohorts() -> Cohorts:
    return CaseSource(
        "tickets",
        "v1",
        [Case(f"case-{i}", {"input": i}, time=i) for i in range(32)],
        permitted=True,
    ).curate(development=8, confirmations=(8,), verifications=(8,), audits=(8,))


def _host(
    scope: Scope, cohorts: Cohorts, evaluate: Any, candidates: Sequence[Mapping[str, Any]]
) -> Host:
    return Host(
        "routing",
        {"n": 0},
        scope,
        cohorts,
        evaluate,
        {"score": SCORE},
        {"dollars": 100, "evaluations": 32},
        {stage: {"dollars": 1} for stage in ("search", "confirmation", "verification", "audit")},
        goal=GOAL,
        candidates=candidates,
        census=True,
    )


def test_ext_005_scope(tmp_path: Path) -> None:
    class Expand:
        def propose(self, context: SearchContext) -> Proposal | None:
            assert context.best is not None and context.best.scores == (0.0,)
            assert context.space.keys() == {"n"}
            assert context.seed == 7 + context.attempt
            return (
                Proposal({"n": 0, "boost": 1}, {"boost": Integer(0, 1)})
                if context.attempt < 2
                else None
            )

    binding = Extension("boost", Integer(0, 1), 0, "v2", lambda x: x / 2)
    scope = Scope({"n": [0]}, (binding,), protected=("release",))
    previous = {"n": 0}
    ledger = Ledger(Budget())
    points = scope.proposals(
        3, development=[(previous, (0.0,))], strategy=Expand(), ledger=ledger, seed=7
    )
    assert points == ({"n": 0, "boost": 1},)
    assert points == scope.proposals(
        1, development=[(previous, (0.0,))], strategy=Expand(), ledger=ledger, seed=7
    )
    assert scope.validate(previous) == {"n": 0, "boost": 0}
    assert scope.execute(points[0]) == {"n": 0, "boost": 0.5}
    assert scope.proposals(4, exclude=[previous]) == points
    assert not scope.proposals(0)
    descriptor = json.loads(json.dumps(scope.to_dict()))
    assert Space.from_dict(descriptor["expanded"]).validate(points[0]) == points[0]
    assert descriptor["extensions"][0]["version"] == "v2"
    assert descriptor["extensions"][0]["origin"] == "registered-host"
    assert scope.root != replace(scope, extensions=(replace(binding, version="v3"),)).root

    calls = []

    def measure(config, cohort):
        calls.append(cohort.name)
        return [{"score": config["boost"], "_source": "labels-v1"} for _ in cohort.cases]

    cohorts = _cohorts()
    study = plan_study(
        cohorts.confirmations[0],
        outcome="known-label",
        reference="labels-v1",
        effect=0.5,
        sd=0.2,
        looks=3,
        comparisons=6,
    )
    host = replace(_host(scope, cohorts, measure, points), study=study)
    with Sessions(tmp_path, host) as session:
        result = session.start("scope", Request())
    assert result["audit"]["qualified"]
    assert result["plan"]["study"] == study.to_dict()
    assert result["plan"]["scope"] == descriptor
    assert result["recommended"] == points[0] and result["active"] == scope.validate(previous)
    assert result["best"]["candidate"] == 0.5
    assert set(calls) == {c.name for c in cohorts.all}
    calls.clear()
    restored = Scope(Space.from_dict(descriptor["space"]), (binding,), descriptor["protected"])
    with Sessions(tmp_path, replace(host, scope=restored)) as session:
        assert session.start("scope", Request())["recommended"] == points[0]
    assert calls == []

    with pytest.raises(ValueError, match="protected"):
        replace(scope, protected=("boost",))
    with pytest.raises(ValueError, match="protected"):
        scope.execute({**previous, "release": "yes"})
    with pytest.raises(ValueError, match="redefine"):
        replace(scope, extensions=(replace(binding, name="n"),))
    with pytest.raises(ValueError, match="side effects"):
        replace(binding, effects=("write",))
    with pytest.raises(ValueError, match="executable"):
        replace(binding, execute=None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="unconditional"):
        replace(binding, dimension=Integer(0, 1, when={"n": 0}))
    with pytest.raises(ValueError, match="execution semantics"):
        replace(scope, extensions=["missing"])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="sequence"):
        replace(scope, protected="release")
    with pytest.raises(ValueError, match="duplicate extension"):
        replace(scope, extensions=(binding, binding))
    for name in ("n", "boost", "unknown", "release"):
        with pytest.raises(ValueError, match="unregistered dimension"):
            scope.freeze([Proposal(previous, {name: Integer(0, 2)})])
    with pytest.raises(ValueError):
        scope.freeze([{**previous, "unknown": 0}])
    with pytest.raises(ValueError, match="duplicate candidate"):
        scope.freeze([previous, {**previous, "boost": 0}])
    with pytest.raises(ValueError, match="nonnegative"):
        scope.proposals(-1)
    with pytest.raises(ValueError, match="inconsistent"):
        scope.proposals(2, development=[(previous, (0,)), (points[0], (1, 0))])
    with pytest.raises(ValueError, match="shared ledger"):
        scope.proposals(2, strategy=Expand())


def test_component_substitution() -> None:
    original = Procedure(
        "model",
        "function",
        "expression",
        {"x": "number"},
        {"y": "number"},
        {"expressions": {"y": "x+1"}},
    )
    alternative = replace(original, config={"expressions": {"y": "x+2"}})
    binding = Extension.component("model", original, [alternative])
    scope = Scope({"n": [0]}, (binding,))
    assert scope.execute({"n": 0})["model"] == original.to_dict()
    (point,) = scope.proposals(1, exclude=[{"n": 0}])
    revised = Procedure.from_dict(scope.execute(point)["model"])
    assert revised.parent == original.root
    assert revised.run({"x": 2}, ledger=Ledger(Budget())) == {"y": 4}
    with pytest.raises(ValueError, match="incompatible"):
        Extension.component("model", original, [replace(alternative, inputs={"x": "integer"})])
    with pytest.raises(ValueError, match="registered implementation"):
        Extension.component(
            "model", original, [replace(alternative, implementation="unregistered")]
        )
    with pytest.raises(ValueError, match="effect-free"):
        Extension.component("model", replace(original, capabilities=("io",)), [alternative])
    with pytest.raises(ValueError, match="alternative"):
        Extension.component("model", original, [])


def test_ext_006_splits() -> None:
    customer = Case("past", {"ticket": 1}, "person", ancestors=("source",), time=1)
    train = Cohort("history", [customer])
    for match, case in [
        ("ancestor", Case("paraphrase", "rewritten", ancestors=("source",), time=2)),
        ("ancestor", Case("copy", "transformed", ancestors=("past",), time=2)),
        ("overlap", Case("repeat", "rewrite", "person", time=2)),
        ("overlap", Case("new", customer.payload, time=2)),
        ("later", Case("earlier", "event", time=0)),
        ("synthetic", Case("fake", "event", time=2, synthetic=True)),
    ]:
        with pytest.raises(ValueError, match=match):
            Cohorts(train, (Cohort("confirm", [case]),), ())
    future = Cohort("past", [replace(customer, outcome_time=4)])
    with pytest.raises(ValueError, match="future"):
        Cohorts(future, (), (), as_of=3)
    ledger = Ledger(Budget())
    stress = generate_stress(
        "stress-v1",
        lambda seed, i: Case(f"stress-{i}", [seed, i], ancestors=(f"template-{i}",)),
        count=2,
        seed=7,
        ledger=ledger,
    )
    assert stress.to_dict()["synthetic"] == 2
    assert ledger.usage["compute_units"] == 2
    with pytest.raises(ValueError, match="synthetic"):
        Cohorts(train, (stress,), ())
    source_rows = [
        customer,
        customer,
        Case("related", {"ticket": 2}, "person", time=1),
        *(Case(f"row-{i}", {"ticket": i}, time=i) for i in range(3, 9)),
    ]
    source = CaseSource("support", "v3", source_rows, permitted=True)
    calls = []

    def normalize(value):
        calls.append(value)
        return {"value": value["ticket"]}

    def collect(snapshot: CaseSource) -> Cohorts:
        return snapshot.curate(
            development=1,
            confirmations=(1,),
            verifications=(1,),
            audits=(1,),
            monitoring=(1,),
            stress=(stress,),
            seed=123,
            as_of=2,
            expected={"all": 1.0},
            ledger=ledger,
            transform=normalize,
            transform_id="normalize-v1",
        )

    selected = collect(source)
    assert selected.development.groups == ("person", "person")
    assert selected.provenance["duplicates"] == 1
    assert selected.provenance["balance"]["development"]["variation"] == 0
    assert ledger.usage["compute_units"] == 8 and len(calls) == 6
    assert selected.root == collect(replace(source, cases=tuple(reversed(source_rows)))).root
    assert "ticket" not in json.dumps(selected.to_dict())
    assert isinstance(selected.to_dict()["provenance"]["originals"], str)
    private = json.loads(json.dumps(exposure_manifest(selected)))
    new_rows = [
        Case("paraphrase", "new version", ancestors=("source",), time=8),
        Case("repeat", "later ticket", "person", time=9),
        Case("renamed", {"ticket": 1}, time=9),
        Case("different", {"value": 3}, time=9),
        Case("fresh", "fresh input", time=10),
    ]
    fresh = replace(source, cases=new_rows)
    resumed = fresh.curate(development=1, confirmations=(), previous=(private,))
    assert resumed.development.cases[0].case_id == "fresh"
    assert resumed.provenance["skipped_groups"] == 4
    with pytest.raises(ValueError, match="manifest"):
        fresh.curate(development=1, confirmations=(), previous=({**private, "sources": []},))
    with pytest.raises(ValueError, match="transformed"):
        fresh.curate(
            development=1,
            confirmations=(),
            previous=(private,),
            ledger=ledger,
            transform=lambda _: {"value": 3},
            transform_id="bad",
        )
    calls.clear()
    with pytest.raises(ValueError, match="future"):
        collect(replace(source, cases=[replace(customer, outcome_time=4), *source_rows[2:]]))
    assert not calls


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ancestors": "unverified"},
        {"ancestors": ("id",)},
        {"time": 2, "outcome_time": 1},
        {"synthetic": 1},
        {"entity": ""},
    ],
)
def test_invalid_source_rows(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        Case("id", 1, **kwargs)


def test_case_registration_and_linking() -> None:
    first = Case("id", {"question": "text"}, "customer", stratum="english")
    with pytest.raises(ValueError, match="identified"):
        Cohort("empty", [])
    with pytest.raises(ValueError, match="duplicate"):
        Cohort("twice", [first, first])
    cohort = Cohort("train", [first])
    assert cohort.rows([{"x": 1}]) == [
        {"x": 1, "_cluster": "customer", "_group": "english", "_id": "id"}
    ]
    with pytest.raises(ValueError, match="observation"):
        cohort.rows([])
    with pytest.raises(ValueError, match="identity"):
        cohort.rows([{"_group": "invented"}])
    with pytest.raises(ValueError, match="synthetic"):
        Cohorts(cohort, (), (), stress=(cohort,))
    with pytest.raises(ValueError, match="unique"):
        Cohorts(cohort, (cohort,), ())
    with pytest.raises(ValueError, match="integer"):
        Cohorts(cohort, (), (), seed=True)
    with pytest.raises(ValueError, match="registered"):
        Cohorts(cohort, ["bad"], ())  # type: ignore[list-item]
    ledger = Ledger(Budget(compute_units=1))
    with pytest.raises(ValueError, match="bounded"):
        generate_stress("bad", lambda s, i: first, count=0, seed=0, ledger=ledger)
    with pytest.raises(ValueError, match="ancestry"):
        generate_stress("bad", lambda s, i: first, count=1, seed=0, ledger=ledger)
    with pytest.raises(BudgetExceeded):
        generate_stress("bad", lambda s, i: first, count=2, seed=1, ledger=ledger)


def test_curation_requests_missing_permissions_or_evidence() -> None:
    with pytest.raises(ValueError, match="source cases"):
        CaseSource("source", "v1", [])
    rows = [Case("a", 1), Case("b", 2, time=1)]
    source = CaseSource("source", "v1", rows)
    with pytest.raises(PermissionError, match="permission"):
        source.curate(development=1, confirmations=())
    approved = replace(source, permitted=True)
    for match, kwargs in (
        ("transform", {"transform": lambda x: x}),
        ("implementation", {"transform_id": "v1"}),
        ("integer", {"seed": 1.5}),
        ("strata", {"expected": {"other": 1.0}}),
    ):
        with pytest.raises(ValueError, match=match):
            approved.curate(development=1, confirmations=(), **kwargs)
    with pytest.raises(ValueError, match="positive"):
        approved.curate(development=0, confirmations=())
    with pytest.raises(ValueError, match="2 additional independent"):
        approved.curate(development=1, confirmations=(3,))
    with pytest.raises(ValueError, match="requires one entity"):
        replace(approved, cases=[*rows, Case("c", 2)]).curate(development=1, confirmations=())
    with pytest.raises(ValueError, match="another entity"):
        approved.curate(
            development=1,
            confirmations=(1,),
            transform=lambda value: 3 - value,
            transform_id="swap",
            ledger=Ledger(Budget()),
        )
    with pytest.raises(ValueError, match="later independent"):
        replace(approved, cases=[*rows, Case("c", 3, "a", time=3)]).curate(
            development=1, confirmations=(1,)
        )


def _refs(stage: str, count: int = 8) -> tuple[ReferenceCase, ...]:
    return tuple(
        ReferenceCase(
            f"{stage}-{i}",
            [stage, i],
            {"signal": i % 2, "length": 1 - i % 2},
            i % 2,
            f"{stage}-family-{i}",
        )
        for i in range(count)
    )


def _fit_inputs(cohorts: Cohorts) -> dict[str, Any]:
    return dict(
        plan=EvaluatorPlan(
            Objective(maximize="score"), "score", "labels-v1", nuisance_signals=("length",)
        ),
        incumbent=Proxy("wrong", {"length": 1}),
        development=_refs("training"),
        validation=_refs("screen"),
        qualification=_refs("calibrate", 64),
        cohorts=cohorts,
        version="v1",
        signals=lambda config, payload: {"signal": config["n"]},
        direct=lambda config, payload: {"score": 1 - config["n"], "_source": "labels-v1"},
    )


def _paid_host(preparation: ScorerPreparation) -> Host:
    scope = Scope({"n": [0, 1]})
    host = _host(scope, preparation.cohorts, preparation.evaluate, [{"n": 1}])
    return replace(
        host,
        prepare=preparation.prepare,
        development=preparation,
        exploratory=preparation.exploratory,
        costs={**host.costs, "preparation": {"evaluations": 32, "dollars": 2}},
    )


def test_ext_007_proxy(tmp_path: Path) -> None:
    cohorts = _cohorts()
    args = _fit_inputs(cohorts)
    preparation = ScorerPreparation(directory=tmp_path / "private", **args)
    ledger = Ledger(Budget())
    with pytest.raises(ValueError, match="authorized"):
        preparation({"n": 1}, cohorts.development, ledger=ledger)
    host = _paid_host(preparation)
    with Sessions(tmp_path / "study", host) as sessions:
        assert sessions.plan(Request())["ready"] and not preparation.path.exists()
        result = sessions.start("demo", Request())
    assert (
        result["preparation"]
        == f"Qualified development scorer {preparation.scorer.calibration.root}"
    )
    assert result["spent"]["evaluations"] == 32
    assert result["spent"]["dollars"] == 4
    (trial,) = result["rounds"]
    assert trial["search"]["gain"] == 1 and trial["confirmation"]["gain"] == -1
    assert not trial["qualified"] and result["recommended"] is None
    assert result["active"] == {"n": 0} and not result["target_met"]
    fitted = preparation.scorer
    assert fitted.cohorts_root == cohorts.root
    quality = fitted.calibration.result
    assert quality.validation[0].sensitivity == 1
    assert set(quality.active.weights) == {"signal"}
    assert quality.qualification[1].sensitivity == 0
    confirm = cohorts.confirmations[0]
    with pytest.raises(ValueError, match="only in development"):
        preparation({"n": 1}, confirm, ledger=ledger)
    with pytest.raises(ValueError, match="unregistered"):
        preparation.evaluate({"n": 0}, Cohort("other", confirm.cases), ledger=ledger)
    restored = replace(preparation)
    assert restored.prepare(ledger=ledger)["notes"] == result["preparation"]
    assert restored.scorer.root == fitted.root
    assert ledger.usage["evaluations"] == 0
    baseline, candidate = [
        confirm.rows(restored.evaluate({"n": n}, confirm, ledger=ledger)) for n in range(2)
    ]
    assert candidate[0]["_source"] == "labels-v1"
    assert not assess(GOAL, baseline, candidate, alpha=0.05, census=True)["qualified"]
    assert fitted.check_drift(_refs("drift"), ledger=ledger).mean_absolute_error == 0
    bad = tuple(replace(case, outcome=1 - case.outcome) for case in _refs("new"))
    with pytest.raises(ValueError, match="drift"):
        fitted.check_drift(bad, ledger=ledger)
    with pytest.raises(ValueError, match="overlap"):
        fitted.check_drift(args["validation"], ledger=ledger)
    with pytest.raises(ValueError, match="families"):
        fitted.check_drift(bad[:1], ledger=ledger)

    unavailable = replace(preparation, direct=None)
    exploratory_host = _paid_host(unavailable)
    with pytest.raises(ValueError, match="exploratory"):
        replace(exploratory_host, exploratory=False)
    with Sessions(tmp_path / "explore", exploratory_host) as sessions:
        exploratory = sessions.start("preview", Request())
    assert exploratory["exploratory"] and not exploratory["target_met"]
    assert exploratory["recommended"] is None and exploratory["audit"] is None
    assert exploratory["rounds"][0]["search"]["gain"] == 1
    with pytest.raises(ValueError, match="exploratory"):
        unavailable.evaluate({"n": 1}, confirm, ledger=ledger)
    with pytest.raises(ValueError, match="no independent direct"):
        unavailable.scorer.calibration({}, 0, ledger=ledger)


def test_no_exposure_for_shared_references_or_denied_preparation(tmp_path: Path) -> None:
    cohorts = _cohorts()
    args = _fit_inputs(cohorts)
    ledger = Ledger(Budget())
    colliding = Cohort("dev", [Case("another", "rewrite", ancestors=("training-1",))])
    overlap = replace(cohorts, development=colliding)
    with pytest.raises(ValueError, match="ancestry"):
        fit_scorer(**{**args, "cohorts": overlap}, ledger=ledger)
    with pytest.raises(ValueError, match="executable"):
        fit_scorer(**{**args, "signals": None}, ledger=ledger)
    scalar = fit_scorer(**{**args, "direct": lambda config, payload: 0.25}, ledger=Ledger(Budget()))
    assert scalar.direct({}, cohorts.audits[0], ledger=ledger)[0] == {"score": 0.25}
    with pytest.raises(ValueError, match="ancestry"):
        replace(scalar, cohorts=overlap)
    originals = replace(cohorts, provenance={"originals": [digest(["training", 0])]})
    with pytest.raises(ValueError, match="original target inputs"):
        fit_scorer(**{**args, "cohorts": originals}, ledger=ledger)
    assert ledger.usage["evaluations"] == 0
    preparation = ScorerPreparation(directory=tmp_path, **args)
    with pytest.raises(BudgetExceeded):
        preparation.prepare(ledger=Ledger(Budget(evaluations=1)))
    assert not preparation.path.exists()
    preparation.prepare(ledger=ledger)
    record = json.loads(preparation.path.read_text())
    different = replace(preparation, validation=_refs("other"))
    different.path.write_text(
        json.dumps(
            {
                "binding": different.root,
                "report": record["report"],
                "digest": digest([different.root, record["report"]]),
            }
        )
    )
    with pytest.raises(ValueError, match="references"):
        different.prepare(ledger=ledger)
    record["report"]["active"] = "tampered"
    preparation.path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="invalid saved"):
        replace(preparation).prepare(ledger=ledger)
    record["digest"] = digest([preparation.root, record["report"]])
    preparation.path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="inconsistent saved"):
        replace(preparation).prepare(ledger=ledger)


def test_nuisance_only_model_fails_and_protected_axes_remain_direct() -> None:
    cohorts = _cohorts()
    args = _fit_inputs(cohorts)
    nuisance = {
        stage: tuple(replace(case, signals={"length": case.outcome}) for case in args[stage])
        for stage in ("development", "validation", "qualification")
    }
    with pytest.raises(ValueError, match="qualified calibration"):
        fit_scorer(**{**args, **nuisance, "incumbent": Proxy("flat", {})}, ledger=Ledger(Budget()))
    args["plan"] = replace(
        args["plan"], objective=Objective(maximize="score", constraints=["cost <= 2"])
    )
    with pytest.raises(ValueError, match="protected"):
        fit_scorer(**args, ledger=Ledger(Budget()))
    fitted = fit_scorer(
        **args, protected=lambda config, payload: {"cost": 2}, ledger=Ledger(Budget())
    )
    assert fitted({"n": 1}, cohorts.development, ledger=Ledger(Budget()))[0] == {
        "score": 1,
        "cost": 2,
    }


def test_ext_008_study() -> None:
    cohort = Cohort(
        "trial",
        [Case(f"row-{i}", i, f"person-{i // 2}", stratum="A" if i % 2 else "B") for i in range(16)],
    )
    args: dict[str, Any] = dict(effect=1, sd=0.01, reference="labels-v1")
    replay = plan_study(cohort, outcome="known-label", **args)
    assert replay.method == "paired-replay" and replay.ready
    assert replay.to_dict()["independent_groups"] == 8
    assert replay.to_dict()["observations"] == 16
    assert replay.root == digest(json.loads(json.dumps(replay.to_dict())))
    config = {"n": 1}
    data = [{"score": 1, "_source": "labels-v1"} for _ in cohort.cases]
    tagged = replay.observe(config, cohort, data)
    assert tagged[0]["_cluster"] == tagged[1]["_cluster"] and "_source" not in tagged[0]
    with pytest.raises(ValueError, match="source"):
        replay.observe(config, cohort, [{"score": 1} for _ in cohort.cases])

    blocked = plan_study(cohort, outcome="new-response", **args)
    assert not blocked.ready and "judge" in blocked.questions[0]
    judged = plan_study(cohort, outcome="new-response", permissions=("judge",), **args)
    assert judged.method == "blind-judgment" and judged.ready
    with pytest.raises(ValueError, match="fresh"):
        judged.observe(config, cohort, data)
    fresh = [{**row, "_candidate": digest(config)} for row in data]
    assert judged.observe(config, cohort, fresh) == tagged
    with pytest.raises(ValueError, match="fresh"):
        judged.observe({"n": 2}, cohort, fresh)
    with pytest.raises(ValueError, match="cohort changed"):
        judged.observe(config, replace(cohort, name="other"), fresh)
    assert judged.validate(config, replace(cohort, name="other"), fresh) == tagged

    unavailable = plan_study(cohort, outcome="satisfaction", effect=1, sd=0.01)
    assert not unavailable.ready and len(unavailable.questions) == 4
    survey = plan_study(
        cohort,
        outcome="satisfaction",
        permissions=("randomized",),
        protocol="survey-v1",
        minimum_response=0.85,
        **args,
    )
    assert survey.ready and survey.details["sampling_unit"] == "matched-pair"
    with pytest.raises(ValueError, match="protocol"):
        survey.observe(config, cohort, fresh)
    measured = [{**row, "_protocol": "survey-v1", "_response_rate": 0.9} for row in fresh]
    assert survey.observe(config, cohort, measured) == tagged
    with pytest.raises(ValueError, match="response rate"):
        survey.observe(config, cohort, [{**measured[0], "_response_rate": 0.8}, *measured[1:]])

    strict = plan_study(
        cohort,
        outcome="known-label",
        effect=0.3,
        sd=1,
        precision=0.03,
        reference="labels",
        comparisons=3,
        looks=2,
        strata={"A": 0.4, "B": 0.4, "other": 0.2},
    )
    assert strict.required_groups > 8 and not strict.ready
    assert strict.details["per_look_alpha"] == pytest.approx(0.05 / 6)
    assert "additional independent" in strict.questions[0] and "other" in strict.questions[1]
    assert strict.details["target_power"] == 0.8 and strict.details["effect"] == 0.3
    assert strict.details["attainable_power"] < 0.8 and strict.details["half_width"] > 0.03
    with pytest.raises(ValueError, match="adequate"):
        strict.validate(config, cohort, data)
    single = Cohort("single", cohort.cases[:2])
    assert plan_study(single, outcome="known-label", **args).details["attainable_power"] is None
    synthetic = Cohort("stress", [replace(case, synthetic=True) for case in cohort.cases])
    assert not plan_study(synthetic, outcome="known-label", **args).ready
    with pytest.raises(ValueError, match="synthetic"):
        replay.validate(config, synthetic, data)
    stratified = plan_study(cohort, outcome="known-label", strata={"A": 0.5, "B": 0.5}, **args)
    with pytest.raises(ValueError, match="strata"):
        stratified.validate(config, Cohort("subset", cohort.cases[::2]), data)


@pytest.mark.parametrize(
    "changes",
    [
        {"outcome": "unknown"},
        {"effect": 0},
        {"sd": 0},
        {"permissions": "judge"},
        {"precision": 0},
        {"precision": 1e-14},
        {"minimum_response": 1.1},
    ],
)
def test_invalid_study(changes: dict[str, Any]) -> None:
    args = dict(outcome="known-label", effect=1.0, sd=0.5)
    with pytest.raises(ValueError):
        plan_study(_cohorts().development, **{**args, **changes})


def test_ext_005_paid_discovery_and_restart(tmp_path: Path) -> None:
    binding = Extension("boost", Integer(0, 1), 0, "v3", lambda x: x / 2)
    scope = Scope({"n": [0]}, (binding,))
    events = []

    class Discover:
        def propose(self, context: SearchContext) -> Proposal:
            context.ledger.charge(evaluations=1)
            events.append("discover")
            return Proposal({"n": 0, "boost": 1}, {"boost": Integer(0, 1)})

    def prepare(*, ledger: Ledger):
        return {"candidates": scope.proposals(1, strategy=Discover(), ledger=ledger)}

    def evaluate(config, cohort):
        events.append(cohort.name)
        return [{"score": config["boost"]} for _ in cohort.cases]

    base = _host(scope, _cohorts(), evaluate, ())
    host = replace(base, prepare=prepare, costs={**base.costs, "preparation": {"evaluations": 1}})
    with Sessions(tmp_path, host) as sessions:
        assert sessions.plan(Request())["ready"] and not events
        first = sessions.start("registered", Request())
    assert first["recommended"] == {"n": 0, "boost": 1}
    assert first["spent"]["evaluations"] == 1
    assert first["audit"]["qualified"] and first["best"]["candidate"] == 0.5
    assert events[0] == "discover" and events.count("discover") == 1
    events.clear()
    with Sessions(tmp_path, host) as sessions:
        assert sessions.start("registered", Request())["spent"] == first["spent"]
    assert not events


def test_ext_006_transfer_retains_earlier_exposure_for_stress_and_scorers() -> None:
    source = CaseSource(
        "v",
        "1",
        [Case("seed", ["training", 0], "prior-person", ancestors=("origin",))],
        permitted=True,
    )
    first = source.curate(
        development=1,
        confirmations=(),
        transform=lambda _: "transformed",
        transform_id="normalize-v1",
        ledger=Ledger(Budget()),
    )
    second = replace(source, cases=[Case("next", "fresh")]).curate(
        development=1, confirmations=(), previous=[exposure_manifest(first)]
    )
    private = json.loads(json.dumps(exposure_manifest(second)))
    assert digest("origin") not in json.dumps(second.to_dict())
    successor = replace(
        source,
        cases=[
            Case("a", "copy", ancestors=("origin",)),
            Case("b", "reworded", "prior-person"),
            Case("c", "transformed"),
            Case("d", ["training", 0]),
            Case("e", "fresh"),
            Case("f", "unseen"),
        ],
    )
    third = successor.curate(development=1, confirmations=(), previous=[private])
    assert third.provenance["skipped_groups"] == 5 and third.development.groups == ("f",)
    stress = Cohort("challenge", [Case("generated", "test", synthetic=True, ancestors=("origin",))])
    with pytest.raises(ValueError, match="prior exposure"):
        successor.curate(development=1, confirmations=(), stress=[stress], previous=[private])
    ledger = Ledger(Budget())
    with pytest.raises(ValueError, match="prior target"):
        fit_scorer(**_fit_inputs(third), ledger=ledger)
    assert ledger.usage["evaluations"] == 0
    fitted = fit_scorer(**_fit_inputs(_cohorts()), ledger=Ledger(Budget()))
    with pytest.raises(ValueError, match="prior target"):
        replace(fitted, cohorts=third)


def test_ext_007_scorer_and_fresh_study_share_one_session(tmp_path: Path) -> None:
    cohorts = _cohorts()
    observed = []

    def judge(config, payload):
        observed.append(payload["input"])
        return {"score": config["n"], "_source": "labels-v1", "_candidate": digest(config)}

    args = _fit_inputs(cohorts)
    fit = ScorerPreparation(directory=tmp_path / "private", **{**args, "direct": judge})
    base = _host(Scope({"n": [0, 1]}), cohorts, fit.evaluate, [{"n": 1}])
    priced = replace(base, costs={**base.costs, "preparation": {"evaluations": 32, "dollars": 2}})
    settings: dict[str, Any] = dict(outcome="new-response", effect=0.8, sd=0.1, scorer=fit)
    denied = bind_study(priced, **settings)
    assert "authorize judge" in " ".join(plan(denied, Request()).questions)
    assert not fit.path.exists() and not observed
    host = bind_study(priced, permissions=("judge",), **settings)
    with Sessions(tmp_path / "sessions", host) as sessions:
        preview = sessions.plan(Request())
        assert preview["ready"] and preview["study"]["method"] == "blind-judgment"
        assert not observed and not fit.path.exists()
        result = sessions.start("paid", Request())
    assert result["recommended"] == {"n": 1} and result["audit"]["qualified"]
    assert result["spent"] == {"dollars": 6, "evaluations": 32}
    assert set(observed) == set(range(8, 32))
    with pytest.raises(ValueError, match="already registered"):
        bind_study(host, **settings)
    with pytest.raises(ValueError, match="cannot overwrite"):
        bind_study(_paid_host(fit), **settings)
    with pytest.raises(ValueError, match="register a goal"):
        bind_study(replace(base, goal=None), **settings)

    missing = bind_study(priced, **{**settings, "scorer": replace(fit, direct=None)})
    assert missing.exploratory and plan(missing, Request()).ready
    other = replace(SCORE, key="quality")
    changed = replace(priced, metrics={"score": SCORE, "quality": other})
    mismatch = bind_study(changed, permissions=("judge",), **settings)
    request = Request(Goal((Criterion(other), Criterion(SCORE, role="constraint"))))
    issues = " ".join(plan(mismatch, request).questions)
    assert "unprotected" in issues and "direct scorer" in issues and "reference" in issues
    wrong = replace(fit, plan=replace(fit.plan, reference_id="outdated"))
    assert "qualify the scorer" in " ".join(plan(_paid_host(wrong), Request()).questions)


def test_ext_008_session_design_preflight() -> None:
    cohorts = _cohorts()
    first = cohorts.confirmations[0]
    host = _host(Scope({"n": [0, 1]}), cohorts, lambda *_: [], [{"n": 1}])
    options: dict[str, Any] = dict(outcome="known-label", effect=0.5, sd=0.1)
    complete = bind_study(host, **options)
    preview = plan(complete, Request())
    assert preview.ready and preview.study is not None
    assert preview.study["per_look_alpha"] == pytest.approx(GOAL.alpha / (3 * 4 * 6))
    assert preview.study["schedule"] == tuple(c.root for c in cohorts.all[1:])
    other = replace(cohorts.audits[0], name="other")
    altered = replace(complete, cohorts=replace(cohorts, audits=(other,)))
    assert "changed evidence schedule" in " ".join(plan(altered, Request()).questions)
    assert complete.study is not None
    with pytest.raises(ValueError, match="schedule"):
        complete.study.validate({}, other, [])

    labeled = Cohort(
        "trial",
        [replace(c, stratum="rare" if i == 0 else "all") for i, c in enumerate(first.cases)],
    )
    stratified = replace(host, cohorts=replace(cohorts, confirmations=(labeled,)))
    unmet = bind_study(stratified, **options, strata={"rare": 0.1, "all": 0.9})
    assert "audit-1 cases for strata rare" in " ".join(plan(unmet, Request()).questions)
    satisfaction = replace(SCORE, key="satisfaction")
    survey = replace(
        host, goal=Goal((Criterion(satisfaction),)), metrics={"satisfaction": satisfaction}
    )
    assert "fresh survey" in " ".join(plan(bind_study(survey, **options), Request()).questions)
    sampled = replace(SCORE, bounds=(0, 1))
    sampled_host = replace(
        host, census=False, goal=Goal((Criterion(sampled),)), metrics={"score": sampled}
    )
    planned = bind_study(sampled_host, precision=0.5, **options)
    poor = plan(planned, Request())
    assert not poor.ready and poor.study and poor.study["bounded_gain_groups"] > 8
    assert "effective independent groups" in " ".join(poor.questions)
    manual = plan_study(first, reference="labels-v1", **options)
    assert "all registered gates" in " ".join(
        plan(replace(sampled_host, study=manual), Request()).questions
    )
    # Six raw entities satisfy the model's nominal requirement. Three rows
    # from one customer reduce the effective size of the audit to 64/14.
    unequal = Cohort(
        "unequal",
        [replace(c, entity="repeat" if i < 3 else None) for i, c in enumerate(other.cases)],
    )
    registered = plan_study(first, reference="labels-v1", looks=3, comparisons=24, **options)
    assert registered.required_groups == len(set(unequal.groups)) == 6
    unbalanced = replace(
        sampled_host, study=registered, cohorts=replace(cohorts, audits=(unequal,))
    )
    assert "4.57 available" in " ".join(plan(unbalanced, Request()).questions)
    extreme = replace(sampled, bounds=(0, 1e308))
    overflow = replace(sampled_host, goal=Goal((Criterion(extreme),)), metrics={"score": extreme})
    with pytest.raises(ValueError, match="more groups"):
        bind_study(overflow, **options)
    tail = replace(sampled, aggregation="p95")
    latency = replace(sampled_host, goal=Goal((Criterion(tail),)), metrics={"score": tail})
    assert "quantile-specific" in " ".join(
        plan(bind_study(latency, **options), Request()).questions
    )


def test_ext_023_study_pins_and_powers_each_confirmation_panel(tmp_path: Path) -> None:
    cohorts = CaseSource(
        "panels",
        "v1",
        [Case(f"case-{i}", i, time=i, stratum=str(i % 2)) for i in range(256)],
        permitted=True,
    ).curate(development=64, confirmations=(64,), verifications=(64,), audits=(64,))
    measured = {}

    def evaluate(config, cohort):
        measured[cohort.name] = len(cohort.cases)
        return [{"score": config["n"], "_source": "labels-v1"} for _ in cohort.cases]

    score = replace(SCORE, bounds=(0, 1))
    base = replace(
        _host(Scope({"n": [0, 1]}), cohorts, evaluate, [{"n": 1}]),
        census=False,
        goal=Goal((Criterion(score),)),
        metrics={"score": score},
    )
    options: dict[str, Any] = dict(
        outcome="known-label", effect=0.9, sd=0.1, strata={"0": 0.5, "1": 0.5}
    )
    full = replace(base, routes=(Route(confirmation_groups=64),))
    assert bind_study(full, **options).study == bind_study(base, **options).study
    short = replace(base, routes=(Route(confirmation_groups=32),))
    assert "32.00 available" in " ".join(plan(bind_study(short, **options), Request()).questions)
    route = Route(confirmation_groups=48)
    host = bind_study(replace(base, routes=(route,)), **options)
    panel = host.route_cohort(route, cohorts.confirmations[0], "confirmation")
    preview = plan(host, Request())
    assert preview.ready and preview.study is not None
    assert preview.study["confirmation_panels"] == (panel.root,)
    assert preview.study["looks"] == 3
    changed = replace(host, routes=(Route(confirmation_groups=50),))
    assert "changed evidence schedule" in " ".join(plan(changed, Request()).questions)
    assert not measured
    with Sessions(tmp_path, host) as sessions:
        result = sessions.start("panels", Request())
    assert result["audit"]["qualified"]
    assert measured == {c.name: 48 if c.name == panel.name else 64 for c in cohorts.all}

    fit = ScorerPreparation(directory=tmp_path / "private", **_fit_inputs(cohorts))
    for choice in (route, Route(development_groups=32)):
        pinned = replace(_paid_host(fit), census=False, routes=(choice,))
        assert "full cohorts" in " ".join(plan(pinned, Request()).questions)
    assert not fit.path.exists()


@pytest.mark.parametrize(
    ("key", "alias", "role"),
    [
        ("satisfaction", "feedback", "objective"),
        ("support.csat", "feedback", "constraint"),
        ("rating", "Customer satisfaction", "objective"),
        ("rating", "CSAT", "constraint"),
        ("customer-satisfaction", "feedback", "constraint"),
    ],
)
def test_survey_protection_follows_metric_identity_in_mixed_goals(
    key: str, alias: str, role: str, tmp_path: Path
) -> None:
    rating = replace(SCORE, key=key, reference="survey-v2", missing="zero")
    goal = Goal((Criterion(SCORE), Criterion(rating, role=role)))

    def measure(config, cohort):
        return [
            {
                "score": config["n"],
                key: 1,
                "_source": "survey-v2",
                "_protocol": "fresh-v1",
                "_candidate": digest(config),
                "_response_rate": 0.9,
            }
            for _ in cohort.cases
        ]

    host = replace(
        _host(Scope({"n": [0, 1]}), _cohorts(), measure, [{"n": 1}]),
        goal=goal,
        metrics={"score": SCORE, alias: rating},
    )
    for outcome in ("known-label", "new-response"):
        stale = bind_study(
            host, outcome=outcome, permissions=("replay", "judge"), effect=0.9, sd=0.1
        )
        preview = plan(stale, Request())
        assert not preview.ready and "fresh survey" in " ".join(preview.questions)
    bound = bind_study(
        host,
        outcome="satisfaction",
        permissions=("randomized",),
        effect=0.9,
        sd=0.1,
        protocol="fresh-v1",
        minimum_response=0.85,
    )
    with Sessions(tmp_path, bound) as sessions:
        preview_data = sessions.plan(Request())
        assert preview_data["ready"] and preview_data["study"]["reference"] == "survey-v2"
        assert preview_data["study"]["survey_metrics"] == [key]
        assert sessions.start("fresh", Request())["audit"]["qualified"]
    cohort = host.cohorts.confirmations[0]
    config = {"n": 1}
    rows = measure(config, cohort)
    assert bound.study is not None
    with pytest.raises(ValueError, match="response rate"):
        bound.study.validate(config, cohort, [{**rows[0], "_response_rate": 1}, *rows[1:]])
    with pytest.raises(ValueError, match="respondent coverage"):
        bound.study.validate(config, cohort, [{**rows[0], key: None}, *rows[1:]])
    another = replace(rating, key="new_rating")
    changed = replace(bound, metrics={**bound.metrics, "csat.new": another})
    request = Request(Goal((*goal.criteria, Criterion(another, role="constraint"))))
    assert "additional survey" in " ".join(plan(changed, request).questions)


def test_survey_respondents_cover_independent_groups_and_required_strata() -> None:
    options: dict[str, Any] = dict(
        outcome="satisfaction",
        effect=1,
        sd=0.01,
        reference="survey-v1",
        permissions=("randomized",),
        protocol="protocol",
        minimum_response=0.8,
    )
    config = {"n": 1}
    tags = {
        "_source": "survey-v1",
        "_protocol": "protocol",
        "_candidate": digest(config),
        "_response_rate": 0.8,
    }
    cases = _cohorts().confirmations[0].cases
    stratified = Cohort(
        "strata", [replace(c, stratum="rare" if i == 0 else "common") for i, c in enumerate(cases)]
    )
    survey = plan_study(stratified, **options, strata={"rare": 0.1, "common": 0.9})
    with pytest.raises(ValueError, match="measured outcomes"):
        survey.observe(config, stratified, [tags] * len(cases))
    rows = [{**tags, "score": None if i == 0 else 1} for i in range(len(cases))]
    with pytest.raises(ValueError, match="respondents are missing"):
        survey.observe(config, stratified, rows)
    clustered = Cohort(
        "customers",
        [replace(c, entity="frequent" if i >= 3 else None) for i, c in enumerate(cases)],
    )
    with pytest.raises(ValueError, match="respondent coverage"):
        plan_study(clustered, **options).observe(config, clustered, rows)
