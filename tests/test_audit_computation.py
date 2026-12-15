"""Exercise interchangeable development algorithms and the fixed evidence boundaries."""

from __future__ import annotations

import sys
from statistics import linear_regression
from typing import Any

import pytest

from librsi import StructuredReasoner, reasoning_result_from_action_result
from librsi.evaluators import EvaluatorPlan, Proxy, ReferenceCase, develop_evaluator
from librsi.experimental import BayesianDesign, EvidenceLedger, Probe
from librsi.fitting import Design, LinearSolver, Vector
from librsi.identity import canonical_json
from librsi.objectives import Objective
from librsi.reasoning import ReasoningBackend
from librsi.reasoning.dspy import (
    DSPyBackend,
    DSPyProposer,
    Feedback,
    GEPAProposer,
    dspy_program,
)
from librsi.reasoning.inference import Model, Reply
from librsi.reasoning.jaz import Explorer, JAZBackend, JAZProposer
from librsi.representations import Procedure
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.search import (
    Bayesian,
    Choice,
    ConstraintStrategy,
    Integer,
    Proposal,
    Quadratic,
    Real,
    SearchContext,
    Space,
    Strategy,
    search,
)
from librsi.symbolic import Expression, SymbolicRegression, fit_polynomial, verify
from tests.test_block9_reasoning_dispatch import _FakeBackend, _fixture


def test_space_order_matches_networkx_generations_and_preserves_condition_checks() -> None:
    import networkx as nx  # type: ignore[import-untyped]

    dependencies = {"a": ("z",), "b": ("a", "c"), "z": (), "c": ("x",), "x": (), "f": ()}
    dimensions = {
        key: Choice((0, 1), when=dict.fromkeys(parents, 1)) for key, parents in dependencies.items()
    }
    graph = nx.DiGraph()
    graph.add_nodes_from(dependencies)
    graph.add_edges_from((p, k) for k, parents in dependencies.items() for p in parents)
    ordered = tuple(k for wave in nx.topological_generations(graph) for k in sorted(wave))
    assert ordered == ("f", "x", "z", "a", "c", "b")
    first, second = Space(dimensions), Space(dict(reversed(dimensions.items())))
    assert tuple(first) == tuple(second) == ordered
    assert first.root == second.root == Space.from_dict(first.to_dict()).root
    assert tuple(first.grid()) == tuple(second.grid())
    assert first.sample(113) == second.sample(113)
    with pytest.raises(ValueError, match="cycle"):
        Space({**dimensions, "z": Choice((1,), when={"b": 1})})
    with pytest.raises(ValueError, match="unknown parent"):
        Space({k: dim for k, dim in dimensions.items() if k != "x"})
    with pytest.raises(ValueError, match="canonical type"):
        Space({"x": Real(0, 1), "y": Choice((0,), when={"x": 1})})


def test_information_gain_matches_scipy_entropy_with_dependent_probes() -> None:
    from scipy.stats import entropy  # type: ignore[import-untyped]

    probe = Probe("read", "device", "low", 1, {"a": 0.2, "b": 0.9})
    other = Probe("redo", "device", "high", 3, {"a": 0.1, "b": 1})
    design = BayesianDesign({"a": 0.4, "b": 0.6}, [probe, other])
    expected = entropy([0.62, 0.38], base=2) - (
        0.4 * entropy([0.2, 0.8], base=2) + 0.6 * entropy([0.9, 0.1], base=2)
    )
    assert design.information_gain("read") == pytest.approx(expected)
    assert design.choose(1) == probe
    assert design.observe("read", True).posterior["a"] == pytest.approx(0.08 / 0.62)
    assert design.choose(3) is None


def _reference(stage: str, n: int, flip: bool = False) -> list[ReferenceCase]:
    return [
        ReferenceCase(
            f"{stage}-{i}",
            {"private": stage, "i": i},
            {"signal": 0.25 + 0.5 * (i % 2)},
            float(1 - i % 2 if flip else i % 2),
        )
        for i in range(n)
    ]


def _study(solver: LinearSolver, ledger: Ledger, evidence: EvidenceLedger, flip: bool = False):
    return develop_evaluator(
        EvaluatorPlan(Objective(maximize="quality"), "quality", "oracle-v1"),
        incumbent=Proxy("inverse", {"signal": -2}, 1.5),
        development=_reference("development", 4),
        validation=_reference("validation", 6),
        qualification=_reference("qualification", 16, flip),
        ledger=ledger,
        evidence=evidence,
        solver=solver,
    )


def test_host_proxy_replaces_numpy_fit_but_never_sees_held_out_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[Design] = []

    def fit(design: Design, targets: Vector) -> Vector:
        calls.append(design)
        assert design == ((1, 0.25), (1, 0.75)) * 2 and targets == (0, 1, 0, 1)
        slope, intercept = linear_regression([row[1] for row in design], targets)
        return intercept, slope

    monkeypatch.setitem(sys.modules, "numpy", None)
    solver = LinearSolver("stdlib-v1", fit)
    ledger, evidence = Ledger(Budget(evaluations=6)), EvidenceLedger()
    report = _study(solver, ledger, evidence)
    assert report.active == Proxy("fit:stdlib-v1:signal", {"signal": 2}, -0.5)
    assert report.disposition == "qualified" and ledger.usage["evaluations"] == 6
    assert evidence.exposures[0].recipient == "fit:stdlib-v1"
    failed = _study(solver, Ledger(Budget()), EvidenceLedger(), flip=True)
    assert failed.proposed == report.proposed
    assert failed.disposition == "qualification-failed" and failed.active == failed.previous
    with pytest.raises(BudgetExceeded):
        _study(solver, Ledger(Budget(evaluations=0)), EvidenceLedger())
    assert len(calls) == 2


def test_invalid_solver_cannot_open_protected_splits() -> None:
    with pytest.raises(ValueError, match="identity"):
        LinearSolver(" ", lambda *_: ())
    for result in ((1.0,), (False, 1.0), (float("inf"), 0.0), (0.0, float("nan"))):
        evidence, ledger = EvidenceLedger(), Ledger(Budget())
        solver = LinearSolver("bad-v1", lambda *_, values=result: values)
        with pytest.raises(ValueError, match="coefficient"):
            _study(solver, ledger, evidence)
        assert ledger.usage["evaluations"] == 1
        assert [event.stage for event in evidence.exposures] == ["development"]


def test_host_polynomial_fit_matches_sklearn_and_preserves_rank_error_and_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import numpy as np
    from scipy.linalg import lstsq  # type: ignore[import-untyped]
    from sklearn.preprocessing import PolynomialFeatures  # type: ignore[import-untyped]

    rows = [{"y": float(y), "x": float(x)} for x in range(3) for y in range(3)]
    values = [2 + r["x"] * r["y"] - r["y"] / 2 for r in rows]
    original = fit_polynomial(rows, values)
    assert original is not None and "solver" not in original.record.value
    calls: list[Design] = []

    def fit(design: Design, targets: Vector) -> Vector:
        calls.append(design)
        reference = PolynomialFeatures(len(calls)).fit_transform([[r["x"], r["y"]] for r in rows])
        assert tuple(map(tuple, reference)) == design
        return tuple(map(float, lstsq(np.asarray(design), np.asarray(targets))[0]))

    solver = LinearSolver("scipy-v1", fit)
    monkeypatch.setitem(sys.modules, "sklearn.linear_model", None)
    monkeypatch.setitem(sys.modules, "sklearn.preprocessing", None)
    ledger = Ledger(Budget(compute_units=81))
    fitted = fit_polynomial(rows, values, solver=solver, ledger=ledger)
    assert fitted is not None and fitted.degree == original.degree == 2
    assert fitted.data_root == original.data_root
    assert fitted.expression == original.expression and fitted.development_rmse == 0
    assert fitted.record.value["solver"] == "scipy-v1"
    assert ledger.usage["compute_units"] == 81
    assert fit_polynomial([rows[0]] * 3, values[:3], solver=solver) is None
    with pytest.raises(BudgetExceeded):
        fit_polynomial(rows, values, solver=solver, ledger=Ledger(Budget(compute_units=26)))
    assert len(calls) == 2
    bad = LinearSolver("zeros-v1", lambda design, _: (0.0,) * len(design[0]))
    inaccurate = fit_polynomial(rows, values, solver=bad)
    assert inaccurate is not None and inaccurate.development_rmse > 1


def test_symbolic_strategy_calls_host_fitter_and_rescores_its_proposal() -> None:
    calls: list[int] = []

    def solve(design: Design, _: Vector) -> Vector:
        calls.append(len(design[0]))
        return (0.0, 0.0) if len(design[0]) == 2 else (2.0, 4.0, -1.0)

    strategy = SymbolicRegression(solver=LinearSolver("prior-v1", solve))
    result = search(
        Space({"x": Real(-8, 8)}),
        lambda c: (5 - (c["x"] - 2) ** 2,),
        ledger=Ledger(Budget(evaluations=4)),
        strategies={"prior-v1": strategy},
        strategy="prior-v1",
        seed=37,
    )
    assert calls == [2, 3]
    assert result.best is not None and result.best.config["x"] == pytest.approx(2)
    assert result.best.scores == pytest.approx((5,))


def test_custom_rewrite_must_pass_grammar_and_separate_domain_proof() -> None:
    original = Expression("(x*x - 1)/(x - 1)")
    candidate = original.simplify(rewrite=lambda text, names: names[0] + " + 1")
    assert candidate.source == "x + 1"
    proof = verify(original, candidate)
    assert proof.status == "counterexample"
    with pytest.raises(ValueError, match="verified"):
        proof.replacement()
    assert verify(original, candidate, assumptions=("x!=1",)).status == "verified"
    for bad in ("unknown", "x**9", "x()", "1/0"):
        with pytest.raises(ValueError):
            original.simplify(rewrite=lambda *_, source=bad: source)


def _reply(value: Any) -> Model:
    return Model("offline-v1", lambda _: Reply(canonical_json(value), tokens=1, cost_usd=0.0))


def test_host_and_two_program_backends_return_the_same_native_proposal() -> None:
    _, request, action, _ = _fixture()
    expected = _FakeBackend().respond(request)
    envelope = {"content": expected.content, "narration": expected.narration}
    ledger = Ledger(Budget(model_calls=2))
    backends: tuple[ReasoningBackend, ...] = (
        JAZBackend(Explorer(_reply({"op": "finish", "proposal": envelope})), ledger),
        DSPyBackend(
            dspy_program("explain", "Explain the issue."),
            _reply({"result": canonical_json(envelope)}),
            ledger,
        ),
        _FakeBackend(),
    )
    for backend in backends:
        result = reasoning_result_from_action_result(StructuredReasoner(backend).reason(action))
        assert result.request == request and result.content == expected.content
        assert result.narration == expected.narration and result.lineage == expected.lineage
    assert ledger.usage["model_calls"] == 2


def test_search_swaps_library_program_and_host_strategies_under_one_scoring_contract() -> None:
    space = Space({"x": Integer(0, 4)})
    program = Procedure(
        "parameter",
        "calibration",
        "expression",
        {},
        {"value": "number"},
        config={"expressions": {"value": "x"}, "x": 0},
        parameters=space.to_dict(),
    )
    proposal = {"config": {"x": 2}}

    class Host:
        def propose(self, context: SearchContext) -> Proposal:
            assert not context.trials and context.space == space
            return Proposal({"x": 2}, provenance={"source": "host-v1"})

    strategies: dict[str, Strategy] = {
        "tpe-v1": Bayesian(),
        "quadratic-v1": Quadratic(),
        "sat-v1": ConstraintStrategy(lambda x: x["x"] == 2),
        "exploration-v1": JAZProposer(Explorer(_reply({"op": "finish", "proposal": proposal}))),
        "predict-v1": DSPyProposer(
            dspy_program("pick", "Choose a point."), _reply({"result": canonical_json(proposal)})
        ),
        "reflect-v1": GEPAProposer(
            program,
            [{"goal": 2}],
            lambda p, c, b: Feedback(-abs(p.run({}, ledger=b)["value"] - c["goal"])),
            _reply(proposal),
        ),
        "host-v1": Host(),
    }
    for name, method in strategies.items():
        ledger = Ledger(Budget(evaluations=5, model_calls=1))
        result = search(
            space,
            lambda point: (100 + point["x"],),
            ledger=ledger,
            max_trials=1,
            strategy=name,
            strategies={name: method},
        )
        (trial,) = result.trials
        assert trial.strategy == name and space.validate(trial.config) == trial.config
        assert trial.scores == (100 + trial.config["x"],)
        assert ledger.usage["evaluations"] == (5 if name == "reflect-v1" else 1)
        if name != "tpe-v1":
            assert trial.config["x"] == 2
        if name == "host-v1":
            assert trial.provenance == {"source": "host-v1"}


def test_pareto_front_keeps_equal_scores_like_optuna() -> None:
    import optuna

    values = ((0, 1), (1, 1), (1, 1), (2, 0), (0, 2), (0, 0))
    reference = optuna.create_study(directions=["maximize", "maximize"])
    for scores in values:
        reference.add_trial(optuna.trial.create_trial(values=scores))
    result = search(
        {"i": Integer(0, len(values) - 1)},
        lambda row: values[row["i"]],
        strategy="grid",
        ledger=Ledger(Budget(evaluations=len(values))),
    )
    expected = sorted(t.number for t in reference.best_trials)
    assert [t.config["i"] for t in result.front] == expected == [1, 2, 3, 4]


def test_session_saturation_amplitude_and_next_increment_match_scipy_nnls() -> None:
    import numpy as np
    from scipy.optimize import nnls  # type: ignore[import-untyped]

    from librsi.sessions.forecast import _fit

    x = np.arange(5.0)
    # Unit rate is an interior point on the fixed session grid.
    basis = 1 - np.exp(-x / x[-1])
    y = 4 * basis
    amplitude, residual = nnls(basis[1:, None], y[1:])
    _, exponential, _ = _fit(x.tolist(), y.tolist(), price=1, bound=None)
    assert exponential.level == pytest.approx(float(amplitude[0]))
    assert exponential.error == pytest.approx(residual / 2)
    assert exponential.gain == pytest.approx(amplitude[0] * (1 - np.exp(-1.25) - basis[-1]))
    _, capped, _ = _fit(x.tolist(), y.tolist(), price=1, bound=2.6)
    assert capped.level is None and capped.gain == pytest.approx(2.6 - float(y[-1]))


def test_independent_sem_and_cluster_quantile_match_mature_point_references() -> None:
    import numpy as np
    from scipy.stats import sem

    from librsi.comparison.statistics import mean_interval
    from librsi.sessions._estimation import Estimator

    sample = list(map(float, range(20)))
    interval = mean_interval(sample, confidence_multiplier=1.7)
    assert interval.upper == pytest.approx(float(np.mean(sample) + 1.7 * sem(sample)))
    assert interval.lower == pytest.approx(float(np.mean(sample) - 1.7 * sem(sample)))
    point = np.quantile(sample, 0.95, method="inverted_cdf")
    estimator = Estimator("p95", (0, 30), 0.05, (19, 1), False)
    estimate = estimator.estimate(sample)
    assert estimate.value == point == 18 and estimate.upper == 30
    assert estimator.effective_n == pytest.approx(400 / 362)
