"""Independent settings, shared contexts and a real Bayesian test selection."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from librsi.exchange.portable import Claim, Fact, Input, Knowledge, scoped
from librsi.experimental import BayesianDesign
from librsi.intelligence.understanding import contrasts, structure
from librsi.resources import Budget, BudgetExceeded, Ledger

from .exchange_fixtures import NOW
from .test_exchange_scoped import thermal_claim


def _model(limit: int, left: str = "a", right: str = "b", unit: str = "ms") -> Knowledge:
    return Knowledge(
        schema=1,
        version=1,
        package=None,
        inputs={
            key: Input(type="int", unit=unit, definition=f"Allowance for {key}")
            for key in (left, right)
        },
        nodes={"success": ("ge", "sum", limit), "sum": ("add", left, right)},
        claims=(
            Claim(id="passes", node="success", kind="requirement", statement="Both stages finish"),
        ),
    )


def _options(**changes: Any) -> dict[str, Any]:
    models = {"light": _model(5), "heavy": _model(7)}
    facts = {
        k: Fact(
            value=1, unit="ms", definition=f"Allowance for {k}", status="observed", revision="day1"
        )
        for k in ("a", "b")
    }
    return {
        "models": models,
        "facts": facts,
        "expected_roots": {k: m.root for k, m in models.items()},
        "now": NOW,
        "levels": {"b": [2, 4], "a": [2, 4]},
        **changes,
    }


def test_structure_detects_analogous_shapes_without_equating_meanings_or_shared_slots() -> None:
    source = _model(5)
    analog = _model(17, "inbound", "outbound", "byte")
    assert source.root != analog.root and structure(source) == structure(analog)
    altered = replace(source, nodes={**source.nodes, "sum": ("sub", "a", "b")})
    assert structure(source) != structure(altered)
    repeated = replace(
        source, inputs={"a": source.inputs["a"]}, nodes={**source.nodes, "sum": ("add", "a", "a")}
    )
    assert structure(source) != structure(repeated)
    document = scoped.Claim.from_dict(thermal_claim())
    assert structure(document) == structure(
        replace(document, interpretation="Same shape, new statement")
    )
    assert structure(document) != structure(source)


def test_disagreement_proposes_a_metered_experiment_without_observing_an_outcome() -> None:
    controls = _options()
    account = Ledger(Budget(evaluations=9, compute_units=3))
    options = contrasts(**controls, ledger=account.child("screens"))
    assert account.usage["evaluations"] == 8
    assert [entry.separates for entry in options] == [False, True, True, False]
    assert options[0].predictions == {"light": False, "heavy": False}
    assert options[1].predictions == {"light": True, "heavy": False}
    assert options[1].intervention.control == {"a": 1, "b": 1}
    assert options[1].intervention.treatment == {"a": 2, "b": 4}
    assert options[-1].predictions == {"light": True, "heavy": True}
    assert len({root for item in options for root in item.receipts.values()}) == 8
    with pytest.raises(ValueError, match="opposing"):
        options[-1].probe(family="task", fidelity="full", cost=1, when_true=0.9, when_false=0.1)
    probes = [
        entry.probe(family="task", fidelity="full", cost=cost, when_true=0.9, when_false=0.1)
        for entry, cost in zip(options[1:3], (3, 1), strict=True)
    ]
    design = BayesianDesign({"light": 0.5, "heavy": 0.5}, probes)
    assert not design.history
    assert design.choose(3) == probes[1]
    assert design.information_gain(probes[1].name) == pytest.approx(0.5310044)
    (step,) = design.investigate(lambda probe: True, available=3, ledger=account.child("local"))
    assert step.probe == probes[1] and step.posterior["light"] == pytest.approx(0.9)
    assert account.usage["evaluations"] == 9 and account.usage["compute_units"] == 1
    assert design.choose(3) is None


def test_do_not_invent_a_prediction_or_widen_the_allowed_domain() -> None:
    account = Ledger(Budget(evaluations=2))
    options = _options(levels={"a": [1, 4]})
    options["facts"]["b"] = replace(options["facts"]["b"], expires_at=NOW)
    (blocked,) = contrasts(**options, ledger=account)
    assert not blocked.separates and blocked.predictions == {"light": None, "heavy": None}
    assert account.usage["evaluations"] == 2
    with pytest.raises(BudgetExceeded):
        contrasts(**_options(), ledger=account)

    for changes in (
        {"a": [True]},
        {"other": [1, 2]},
        {"b": [2, 2]},
        {"a": list(range(16)), "b": list(range(16))},
    ):
        with pytest.raises(ValueError):
            contrasts(**_options(levels=changes), ledger=account)
    frozen = _options()
    frozen["models"]["light"] = _model(5, unit="other")
    with pytest.raises(ValueError, match="pinned"):
        contrasts(**frozen, ledger=account)
    frozen["expected_roots"]["light"] = frozen["models"]["light"].root
    with pytest.raises(ValueError, match="common outcome"):
        contrasts(**frozen, ledger=account)
    assert account.usage["evaluations"] == 2
