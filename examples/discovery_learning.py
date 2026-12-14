"""A controlled acceptance example. Run with python examples/discovery_learning.py.

All measurements are local. A fixture credit is one quoted computation unit.
The session's dollar meter models a tariff of one credit per unit. No real
money, external requests, production authority or customer data are involved.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from random import Random
from typing import Any

from librsi.discovery.acquisition import Inquiry, Snapshot
from librsi.discovery.contracts import Action, DiscoverySpec
from librsi.discovery.knowledge import Catalog, Template
from librsi.discovery.learning import ResearchMemory, ResearchPolicy, ResearchTask
from librsi.identity import digest
from librsi.representations import Environment, Procedure
from librsi.resources import Budget, Ledger
from librsi.sessions import (
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Goal,
    Host,
    Metric,
    Policy,
    Request,
    Route,
    Scope,
    Sessions,
)

type Report = dict[str, Any]
_FEATURES = {"input": "signed"}
_RECIPIENT = "classifier"
_OWNER = "local"
_RULE = "threshold"
_PRICE = {"dollars": 8, "compute_units": 8}
_METHODS = {"direct": 8, "adaptive": 8, "reuse": 8, _RULE: 8}


def _points(name: str) -> tuple[float, ...]:
    """Independent balanced panels with four disjoint ranges per input."""
    rng = Random(name)
    samples = [rng.uniform(a, b) for a, b in ((-1, -0.8), (-0.4, -0.2), (0.2, 0.4), (0.8, 1))]
    rng.shuffle(samples)
    return tuple(samples)


def _label(x: float, direction: int) -> int:
    return int(x * direction > 0)


def _cohort(key: str) -> Cohort:
    return Cohort(key, tuple(Case(f"{key}-{i}", {"x": x}) for i, x in enumerate(_points(key))))


def _host(name: str, spec: DiscoverySpec, evaluate, *, training: bool) -> Host:
    metric = Metric(
        "accuracy",
        "fraction",
        "maximize",
        "mean correct",
        "balanced inputs",
        "classification-1",
        "independent labels",
        bounds=(0, 1),
    )
    panels = Cohorts(
        _cohort(name + "-dev"),
        (_cohort(name + "-confirm"),),
        (_cohort(name + "-verify"),),
        (_cohort(name + "-audit"),),
    )
    methods = [_RULE] if training else ["direct", _RULE]
    return Host(
        name,
        {"method": "baseline"},
        Scope({"method": ["baseline", *methods]}),
        panels,
        evaluate,
        {"accuracy": metric},
        {"dollars": 40, "compute_units": 40},
        {k: _PRICE for k in ("search", "confirmation", "verification", "audit")},
        candidates=[{"method": k} for k in methods],
        routes=[Route(k, expected_gain=0.25 if k == "direct" else 0.2) for k in methods],
        policy=Policy(on_target="stop"),
        goal=Goal((Criterion(metric, kind="relative", target=0.1),)),
        census=True,
        discovery=spec,
        max_rounds=1,
    )


def _execute(directory: Path, host: Host) -> Report:
    """Use the real session contract and verify the receipts after reopening."""
    with Sessions(directory, host, clock=lambda: 1) as sessions:
        plan = sessions.plan(Request())
        completed = sessions.start(host.target_id, Request(expected_plan=plan["root"]))
    with Sessions(directory, host, clock=lambda: 1) as reopened:
        replay = reopened.replay(host.target_id)
        assert replay["invoice"]["complete"]
        assert reopened.start(host.target_id, Request())["spent"] == completed["spent"]
    event = replay["decisions"][0]
    return dict(
        action=event["chosen"],
        selected=completed["recommended"],
        policy=event["policy"],
        invoice=replay["invoice"],
        cost=completed["spent"]["dollars"],
        gain=completed["rounds"][0]["search"]["gain"],
    )


def _acquire(
    directory: Path,
    memory: ResearchMemory,
    catalog: Catalog,
    name: str,
    direction: int,
    pins: dict[str, str],
) -> Report:
    # The local annotator holds only a calibration batch, disjoint from all
    # observations the evaluator uses to score the proposed method.
    calibration = tuple((x, _label(x, direction)) for x in _points(name + "-annotate"))
    references = {digest(calibration): calibration}
    source = Snapshot("adjudicator", {name: digest(calibration)}, actual={"dollars": 2})
    request = Inquiry(
        "calibration",
        source.version,
        "adjudication",
        respondent=source.respondent,
        maximum={"dollars": 2},
        expires_at=100,
        retention=10,
        permitted=True,
        allow=("document",),
        fields={"document": name},
        handler=source,
    )
    spec = DiscoverySpec(
        "local",
        "operator",
        profile=_OWNER,
        family=name,
        features=_FEATURES,
        dependencies=pins,
        actions={_RULE: Action("acquisition", source=request.source, diagnostic=True)},
        sources={request.source: source.version},
        inquiries={_RULE: request},
        memory=memory,
    )
    learned = []

    def measure(point, group, information=None):
        choice = point["method"]
        if choice == _RULE:
            pairs = references[information["reference"]]
            learned.append(1 if sum((2 * y - 1) * x for x, y in pairs) > 0 else -1)
        return [
            {
                "accuracy": int(
                    (_label(c.payload["x"], learned[-1]) if choice == _RULE else 0)
                    == _label(c.payload["x"], direction)
                )
            }
            for c in group.cases
        ]

    result = _execute(directory, _host(name, spec, measure, training=True))
    episode = next(row for row in memory.episodes() if row.family == name)
    assert result["selected"] is None and episode.cost == result["cost"]
    finding = catalog.capture(
        kind="algorithm",
        family=episode.family,
        method=episode.choice,
        operations=("calibrate", "threshold"),
        parameters={"orientation": learned[0]},
        features=episode.features,
        dependencies=pins,
        run_id=episode.run_id,
        lineage=(*episode.lineage, episode.root),
        gain=episode.reward,
        cost=episode.cost,
    )
    return {**result, "development_root": episode.root, "finding": finding.root}


def _environment(pins: dict[str, str]) -> Environment:
    def apply(rule, inputs, ledger):
        return {"y": _label(inputs["x"], rule.config["orientation"])}

    return Environment({"calibrated": apply}, dependencies=pins)


def _predict(method: str, x: float, procedure: Procedure, env: Environment, ledger: Ledger) -> int:
    if method == _RULE:
        return int(procedure.run({"x": x}, environment=env, ledger=ledger)["y"])
    if method == "baseline":
        return 0
    return int(x > {"direct": 0.5, "adaptive": -0.5, "reuse": 0.7}[method])


def _accuracy(
    name: str, method: str, direction: int, procedure: Procedure, env: Environment, ledger: Ledger
) -> float:
    return (
        sum(
            _predict(method, x, procedure, env, ledger) == _label(x, direction)
            for x in _points(name)
        )
        / 4
    )


def _transfer(
    catalog: Catalog,
    tpl: Template,
    program: Procedure,
    env: Environment,
    name: str,
    direction: int,
    ledger: Ledger,
) -> Report:
    def measure(panel, arm, account):
        method = _RULE if isinstance(arm, Procedure) else arm
        score = _accuracy(panel, method, direction, program, env, account)
        return score, {"valid_fraction": 0 <= score <= 1}

    return catalog.replicate(
        tpl,
        program,
        family=_RECIPIENT,
        features=_FEATURES,
        dependencies=env.dependencies,
        evaluation_id=name,
        cases=[f"{name}-{i}" for i in range(12)],
        evaluate=measure,
        ledger=ledger,
        quotes={"candidate": 8, "direct": 8, "reuse": 8},
        adaptation=1,
    )


def _qualification(
    memory: ResearchMemory,
    name: str,
    direction: int,
    program: Procedure,
    env: Environment,
    ledger: Ledger,
) -> tuple[ResearchPolicy, Report]:
    eligible = [e for e in memory.episodes() if e.family.startswith(name + "-training-")]
    policy = ResearchPolicy.fit(
        eligible, scope=_RECIPIENT, dependencies=env.dependencies, ledger=ledger, setup_cost=2
    )
    tasks = [
        ResearchTask(
            f"{name}-qualification-{i}",
            f"unseen-{i}",
            "generation",
            _FEATURES,
            _METHODS,
            "direct",
            "adaptive",
            "reuse",
            8,
        )
        for i in range(12)
    ]

    def measure(task, method, account):
        return _accuracy(task.task_id, method, direction, program, env, account)

    report = memory.qualify(
        policy, tasks, evaluation_id=name, evaluate=measure, ledger=ledger, setup_cost=1
    )
    assert report["qualified"]
    memory.approve(name, approval_id=name + "-approval", expires_at=99)
    return policy, report


def _apply(
    directory: Path,
    name: str,
    memory: ResearchMemory | None,
    revision: str,
    direction: int,
    program: Procedure,
    env: Environment,
) -> Report:
    def measure(point, group, *, ledger):
        return [
            {
                "accuracy": int(
                    _predict(point["method"], c.payload["x"], program, env, ledger)
                    == _label(c.payload["x"], direction)
                )
            }
            for c in group.cases
        ]

    spec = DiscoverySpec(
        "local",
        "operator",
        profile=_OWNER,
        family=_RECIPIENT,
        features=_FEATURES,
        dependencies=env.dependencies,
        actions={"direct": Action("search"), _RULE: Action("transfer")},
        memory=memory,
        policy_root=revision if memory is not None else None,
    )
    return _execute(directory, _host(name, spec, measure, training=False))


def run(directory: Path) -> Report:
    """Run two local generations in an empty disposable directory."""
    db = directory / "learning.sqlite"
    if db.exists():
        raise ValueError("use an empty directory for an independent replication")
    account = Ledger(Budget(evaluations=300, compute_units=2500, max_cost_usd=0, model_calls=0))
    outputs: Report = {}
    invoices: list[Report] = []
    for phase, direction in (("initial", 1), ("fresh", -1)):
        pins = {"source": phase, "evaluator": "balanced-1"}
        env = _environment(pins)
        with (
            ResearchMemory(db, profile=_OWNER, clock=lambda: 1) as memory,
            Catalog(db, profile=_OWNER) as catalog,
        ):
            training = [
                _acquire(
                    directory / "train", memory, catalog, f"{phase}-training-{i}", direction, pins
                )
                for i in range(3)
            ]
            invoices.extend(r["invoice"] for r in training)
            (pattern,) = catalog.principles(dependencies=pins)
            tpl = Template(
                pattern, "calibrated", {"x": "number"}, {"y": "integer"}, (), ("valid_fraction",)
            )
            target = Procedure("classify", "classifier", "direct", tpl.inputs, tpl.outputs)
            program = tpl.instantiate(
                target,
                family=_RECIPIENT,
                features=_FEATURES,
                environment=env,
                parameters={"orientation": pattern.parameters["orientation"][0]},
            )
            transfer = _transfer(catalog, tpl, program, env, phase + "-test", direction, account)
            assert transfer["qualified"]
            p, proof = _qualification(memory, phase, direction, program, env, account)
        with (
            ResearchMemory(db, profile=_OWNER, clock=lambda: 2) as memory,
            Catalog(db, profile=_OWNER) as catalog,
        ):
            assert memory.active(scope=_RECIPIENT, dependencies=pins) == p
            # Matched controls use separately authorized profiles to see the same cases.
            control = _apply(directory / "control", phase, None, p.root, direction, program, env)
            adapted = _apply(directory / "learner", phase, memory, p.root, direction, program, env)
            invoices.extend([control["invoice"], adapted["invoice"]])
            outputs[phase] = dict(
                training=training,
                sources=pattern.sources,
                procedure=program.root,
                policy=p.root,
                qualification=proof,
                transfer=transfer,
                control=control,
                adapted=adapted,
            )
            if phase == "initial":
                harm = _transfer(catalog, tpl, program, env, "reversal", -1, account)
                assert harm["status"] == "rejected"
                # A separate fresh panel drives the independent monitoring decision.
                direct = _accuracy("monitor", "direct", -1, program, env, account)
                account.charge(evaluations=2, compute_units=8)
                transferred = _accuracy("monitor", _RULE, -1, program, env, account)
                reversal = memory.monitor(
                    scope=_RECIPIENT,
                    dependencies=pins,
                    expected=p.root,
                    task_id="monitor",
                    gain=transferred - direct,
                    cost=16,
                )
                assert memory.active(scope=_RECIPIENT, dependencies=pins) is None
                fallback = _apply(
                    directory / "fallback", "shifted", memory, p.root, -1, program, env
                )
                invoices.append(fallback["invoice"])
                outputs["reversal"] = dict(
                    transfer=harm,
                    monitor=reversal,
                    fallback=fallback,
                    withdrawn=catalog.change_dependency("source", "fresh"),
                )
    billed = sum(row["spent"]["dollars"] for row in invoices)
    outputs["accounting"] = dict(
        sessions=billed,
        research=account.usage["compute_units"],
        total=billed + account.usage["compute_units"],
        invoices=[row["root"] for row in invoices],
        unit="local fixture credits",
        external_charges=0,
    )
    return outputs


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(run(Path(work)), indent=2, sort_keys=True))
