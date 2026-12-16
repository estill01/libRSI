"""Find analogous graph shapes and derive candidate tests from competing predictions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import product
from math import prod

from ...exchange.contracts import fingerprint, number, symbol, timestamp
from ...exchange.portable import Fact, Knowledge, Receipt, scoped
from ...experimental import Intervention, Probe
from ...identity import FrozenMap, digest
from ...resources import Ledger
from ._review import Document, review


def structure(document: Document) -> str:
    """A label-independent lookup key. Never use this key to bind facts or grant access."""
    # Walk in claim and operand order. Assign one slot per node so that
    # sharing, fan-out and repeated operands survive without unfolding a DAG.
    slots: dict[str, int] = {}
    units: dict[str, int] = {"1": 0, "bool": 1}
    nodes: list[tuple[object, ...]] = []
    scoped_nodes = {n.id: n for n in document.nodes} if isinstance(document, scoped.Claim) else {}

    def visit(key: str) -> int:
        if key in slots:
            return slots[key]
        entry: tuple[object, ...]
        if isinstance(document, Knowledge):
            if key in document.inputs:
                row = document.inputs[key]
                entry = ("input", row["type"], units.setdefault(row["unit"], len(units)))
            else:
                op, *args = document.nodes[key]
                operands = tuple(
                    ("ref", visit(arg)) if isinstance(arg, str) else ("literal", type(arg).__name__)
                    for arg in args
                )
                entry = (op, operands)
        else:
            node = scoped_nodes[key]
            entry = (
                node.op,
                node.sort,
                units.setdefault(node.unit, len(units)),
                node.scale,
                tuple(visit(name) for name in node.args),
            )
        slots[key] = len(nodes)
        nodes.append(entry)
        return slots[key]

    if isinstance(document, Knowledge):
        family = "portable"
        outputs = [(c.kind, visit(c.node)) for c in document.claims]
    elif isinstance(document, scoped.Claim):
        family = "scoped"
        outputs = [
            (kind, visit(c.node))
            for kind, group in (
                ("assumption", document.assumptions),
                ("exception", document.exceptions),
                ("failure", document.failures),
            )
            for c in group
        ]
        outputs.append(("conclusion", visit(document.conclusion)))
    else:
        raise TypeError("expected a portable graph or a scoped claim")
    return digest(["librsi.knowledge-shape.v1", family, outputs, nodes])


@dataclass(frozen=True, slots=True)
class Contrast:
    """Predictions under an unmeasured intervention. None means a withheld prediction."""

    intervention: Intervention
    predictions: FrozenMap
    receipts: FrozenMap

    def __post_init__(self) -> None:
        if (
            not isinstance(self.intervention, Intervention)
            or not isinstance(self.predictions, FrozenMap)
            or not isinstance(self.receipts, FrozenMap)
            or not 2 <= len(self.predictions) <= 16
            or self.predictions.keys() != self.receipts.keys()
        ):
            raise ValueError("require a receipt and prediction per model")
        for name, value in self.predictions.items():
            fingerprint(self.receipts[symbol(name)])
            if value is not None and type(value) is not bool:
                raise ValueError("predictions are Boolean or unknown")

    @property
    def separates(self) -> bool:
        return set(self.predictions.values()) == {False, True}

    def probe(
        self,
        *,
        family: str,
        fidelity: str,
        cost: float,
        when_true: float,
        when_false: float,
    ) -> Probe:
        """Let the host supply calibration and price for an existing BayesianDesign."""
        if not self.separates or number(when_true, 0, 1) <= number(when_false, 0, 1):
            raise ValueError("require opposing predictions and distinct calibrated rates")
        return Probe(
            name=self.intervention.root,
            family=family,
            fidelity=fidelity,
            cost=cost,
            predictions={k: when_true if v else when_false for k, v in self.predictions.items()},
        )


def contrasts(
    models: Mapping[str, Knowledge],
    facts: Mapping[str, Fact],
    *,
    expected_roots: Mapping[str, str],
    levels: Mapping[str, Sequence[int | bool]],
    now: int,
    ledger: Ledger,
) -> tuple[Contrast, ...]:
    """Cross host-approved settings and ask which would distinguish two or more models.

    Each standalone graph must predict the same binary outcome. Missing
    conditions block the probe. Each projected graph evaluation is charged.
    """
    timestamp(now)
    if not isinstance(ledger, Ledger):
        raise TypeError("require a local evaluation ledger")
    if not 2 <= len(models) <= 16 or models.keys() != expected_roots.keys():
        raise ValueError("pin two to sixteen models")
    hypotheses = {k: models[k] for k in sorted(symbol(name) for name in models)}
    pins = {k: fingerprint(expected_roots[k]) for k in hypotheses}
    if len(set(pins.values())) != len(hypotheses):
        raise ValueError("require distinct model identities")
    baseline = next(iter(hypotheses.values()))
    question = None
    for name, graph in hypotheses.items():
        if not isinstance(graph, Knowledge) or graph.package or graph.root != pins[name]:
            raise ValueError("require a pinned standalone graph for each prediction")
        tests = [(c.id, c.statement) for c in graph.claims if c.kind == "requirement"]
        if len(tests) != 1 or graph.inputs != baseline.inputs or question not in (None, tests):
            raise ValueError("predict one common outcome on the same input definitions")
        question = tests
    if not levels or not levels.keys() <= baseline.inputs.keys():
        raise ValueError("name the allowed controls")
    observed = dict(facts)
    if observed.keys() != baseline.inputs.keys() or any(
        not isinstance(f, Fact) or f.status != "observed" for f in observed.values()
    ):
        raise ValueError("start from observed controls and context")
    names = sorted(levels)
    choices = []
    for name in names:
        options = levels[name]
        if not isinstance(options, (tuple, list)) or not 1 <= len(options) <= 128:
            raise ValueError("provide a bounded menu of settings")
        values = tuple(options)
        for v in values:
            if type(v) is not type(observed[name].value):
                raise ValueError("a setting has the wrong scalar type")
            replace(observed[name], value=v)
        if len(set(values)) != len(values):
            raise ValueError("omit duplicate settings")
        choices.append(values)
    if prod(map(len, choices)) * len(hypotheses) > 256:
        raise ValueError("at most 256 projected evaluations")
    control = {k: observed[k].value for k in names}
    objective = digest(["librsi.contrast.v1", pins, {k: f.to_dict() for k, f in observed.items()}])
    result = []
    for point in product(*choices):
        changes = {k: v for k, v in zip(names, point, strict=True) if v != control[k]}
        if not changes:
            continue
        intervention = Intervention(hypothesis=objective, control=control, changes=changes)
        scenario = {
            **observed,
            **{
                k: replace(observed[k], value=v, revision="scenario", status="forecast")
                for k, v in changes.items()
            },
        }
        predictions = {}
        receipts = {}
        for key, graph in hypotheses.items():
            check = review(graph, scenario, expected_root=pins[key], now=now, ledger=ledger)
            receipt = check.receipt
            assert isinstance(receipt, Receipt)
            receipts[key] = check.root
            predictions[key] = (
                receipt.verdict == "clear"
                if check.verdict in ("forecast", "refuted", "supported")
                and receipt.verdict in ("clear", "violated")
                else None
            )
        result.append(Contrast(intervention, FrozenMap(predictions), FrozenMap(receipts)))
    return tuple(result)
