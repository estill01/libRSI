"""Learn an integer solver and dispatch threshold from a finite panel of binomial tasks.

Run from a checkout with "python -m examples.discovery_math --directory math-profile".
The objective counts executed work. Elapsed times are observations, with no promised speedup.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from statistics import fmean, median
from typing import Any

from librsi.discovery.contracts import Action, Development, DiscoverySpec, Proposal
from librsi.discovery.invention import Artifact, Reformulation, reformulate
from librsi.discovery.routing import (
    Decision,
    Expert,
    Observation,
    Reply,
    Router,
    Rule,
    Runtime,
    Trace,
    learn_router,
)
from librsi.discovery.routing import Request as Dispatch
from librsi.identity import FrozenMap
from librsi.representations import Environment, Procedure
from librsi.resources import Budget, Ledger
from librsi.search import Integer
from librsi.sessions import (
    Batch,
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Goal,
    Host,
    Metric,
    Request,
    Route,
    Scope,
    Sessions,
)

type Data = Mapping[str, Any]

GOAL = Goal(
    (
        Criterion(
            Metric(
                "work",
                "units",
                "minimize",
                "One per recurrence update, procedure call and check, plus metered dispatch",
                "All registered requests",
                "binomial-v1",
                "product over k terms",
            )
        ),
        Criterion(
            Metric(
                "exact",
                "fraction",
                "maximize",
                "Matches math.comb in the original integer domain",
                "All registered requests",
                "binomial-v1",
                "math.comb",
                aggregation="rate",
            ),
            role="constraint",
            kind="level",
            target=1,
            scope="case",
        ),
    )
)
_INPUT = {"n": "integer", "k": "integer"}
_OUTPUT = {"value": "integer"}
_DUAL = {"n": "integer", "length": "integer"}
_FACTOR = {"coefficient": "integer"}
_DIRECT = Procedure(
    "binomial", "algorithm", "product", _INPUT, _OUTPUT, preconditions=("0<=k", "k<=n", "n<=240")
)
_CHECK = Procedure(
    "exact", "verifier", "comb", {"inputs": "object", "outputs": "object"}, {"ok": "boolean"}
)
_ENVIRONMENT = "python-integers-v1"
_FEATURE = "balance"
_INITIAL = FrozenMap({"method": "direct", "solver": "product"})
_BASELINE = Expert("direct", revision=_DIRECT.root)


def _reductions() -> tuple[Reformulation, ...]:
    """Join the available representations, solver operators and output adapters."""
    complement = Procedure(
        "complement",
        "encoder",
        "expression",
        _INPUT,
        _DUAL,
        {"expressions": {"n": "n", "length": "n-k"}},
    )
    identity = Procedure(
        "decode",
        "decoder",
        "expression",
        _FACTOR,
        _OUTPUT,
        {"expressions": {"value": "coefficient"}},
    )
    return reformulate(
        _DIRECT,
        encoders=(complement,),
        solvers=tuple(
            Procedure(name, "algorithm", name, _DUAL, _FACTOR) for name in ("capped", "product")
        ),
        decoders=(identity,),
        check=_CHECK,
        goal=GOAL.root,
        assumptions=(
            "0 <= k <= n <= 240",
            "exact integer products and divisions",
        ),
    )


def _product(op: Procedure, inputs: FrozenMap, ledger: Ledger) -> Data:
    n = inputs["n"]
    length = inputs.get("length", inputs.get("k"))
    if op.implementation == "capped":
        length = min(2, length)
    value = 1
    for index in range(1, length + 1):
        ledger.charge(compute_units=1)
        value = value * (n - index + 1) // index
    return {next(iter(op.outputs)): value}


def _check(program: Procedure, values: FrozenMap, ledger: Ledger) -> Data:
    task = values["inputs"]
    return {"ok": math.comb(task["n"], task["k"]) == values["outputs"]["value"]}


_ENV = Environment(bindings={"product": _product, "capped": _product, "comb": _check})


def _experts(reduction: Reformulation) -> tuple[Expert, Expert]:
    return _BASELINE, Expert("alternative", revision=reduction.root)


def _policy(point: Data, reduction: Reformulation | None) -> Router:
    routes = _experts(reduction) if reduction else (_BASELINE,)
    if point["method"] == "route":
        return Router(
            routes,
            (Rule(_FEATURE, "le", point["cut"], "direct"),),
            "alternative",
            "direct",
            {_FEATURE: 0},
            dispatch={"compute_units": 2},
            mandatory=(_CHECK.root,),
        )
    fixed = "alternative" if point["method"] == "reduce" else "direct"
    return Router(routes, (), fixed, fixed, mandatory=(_CHECK.root,))


def _propose(view: Development) -> Sequence[Proposal]:
    """Use only the aggregate development work profiles released by the evaluator."""
    observed = {r["method"]: r["search"] for r in view.history if "error" not in r["search"]}
    if "profile" not in observed or not observed["profile"]["feasible"]:
        return ()
    direct = observed["profile"]["evidence"]["bins"]
    if len(direct) < 2:
        return ()
    options = []
    for reduction in _reductions():
        method = reduction.solver.implementation
        point = {"method": "reduce", "solver": method}
        if method not in observed:
            options.append(Proposal(point, Route(method)))
            continue
        report = observed[method]
        if not report["feasible"]:
            continue
        dual = report["evidence"]["bins"]
        traces = [
            Trace(
                key,
                {_FEATURE: int(key)},
                {
                    "direct": Observation(1, direct[key], True),
                    "alternative": Observation(1, dual[key], True),
                },
            )
            for key in direct
        ]
        policy = learn_router(
            traces,
            features={_FEATURE: 0},
            routes=_experts(reduction),
            fallback="direct",
            cost_weight=1,
            split_cost=1,
            min_support=2,
        )
        if policy.rules and policy.rules[0].route == "direct" and policy.default == "alternative":
            cut = int(policy.rules[0].value)
            config = {"method": "route", "solver": method, "cut": cut}
            gain = policy.training["utility"] - policy.training["static_utility"]
            options.append(Proposal(config, Route("dispatch", expected_gain=gain)))
    return options


def _runtime(ledger: Ledger, reduction: Reformulation | None) -> Runtime:
    experts = _experts(reduction) if reduction else (_BASELINE,)
    if reduction and (reduction.verifier != _CHECK.root or reduction.goal != GOAL.root):
        raise ValueError("reduction changed its validation contract")

    programs = {"direct": _DIRECT}
    if reduction:
        programs["alternative"] = reduction.procedure

    # Direct and reduced answers go through the same host-controlled checker.
    def solve(expert: Expert, inputs: FrozenMap, account: Ledger) -> Reply:
        program = programs[expert.name]
        return Reply(program.run(inputs, ledger=account, environment=_ENV)["value"])

    def verify(inputs: FrozenMap, value: Any, account: Ledger) -> bool:
        return _CHECK.run(
            {"inputs": inputs, "outputs": {"value": value}}, ledger=account, environment=_ENV
        )["ok"]

    return Runtime(
        ledger,
        {expert.root: solve for expert in experts},
        budget=Budget(compute_units=256, seconds=5),
        checks={_CHECK.root: verify},
        required=(_CHECK.root,),
    )


def _timing(records: Sequence[Decision]) -> dict[str, float]:
    elapsed = sorted(d.usage["seconds"] for d in records)
    return {"median": median(elapsed), "p95": elapsed[math.ceil(0.95 * len(elapsed)) - 1]}


def evaluate(config: Data, cohort: Cohort, *, ledger: Ledger) -> Batch:
    """Rebuild the frozen candidate, including the decoder, before measurement."""
    reduction = None
    evidence: dict[str, Any] = {}
    if config["method"] in ("route", "reduce"):
        ledger.charge(compute_units=1)
        reductions = {r.solver.implementation: r for r in _reductions()}
        artifact = Artifact.create(
            "reformulation",
            _DIRECT.to_dict(),
            reductions[config["solver"]].to_dict(),
            environment=_ENVIRONMENT,
            goal=GOAL.root,
            checks=(_CHECK.root,),
        )
        reduction = Reformulation.from_dict(
            artifact.apply(_DIRECT.to_dict(), environment=_ENVIRONMENT, goal=GOAL.root)
        )
        evidence.update(
            reformulation=reduction.root,
            artifact=artifact.root,
            assumptions=list(reduction.assumptions),
        )
    runtime = _runtime(ledger, reduction)
    policy = _policy(config, reduction)
    if config["method"] == "route":
        ledger.charge(compute_units=1)
        baseline = _policy(_INITIAL, None).to_dict()
        change = Artifact.create(
            "router",
            baseline,
            policy.to_dict(),
            environment=_ENVIRONMENT,
            goal=GOAL.root,
            parents=(evidence["artifact"],),
        )
        policy = Router.from_dict(change.apply(baseline, environment=_ENVIRONMENT, goal=GOAL.root))
        evidence["router_artifact"] = change.root
    rows = []
    records = []
    bins: dict[str, list[float]] = defaultdict(list)
    requests = []
    for case in cohort.cases:
        task = case.payload
        feature = 2 * task["k"] - task["n"]
        given = {} if case.stratum == "unknown" else {_FEATURE: feature}
        request = Dispatch(case.case_id, given, task, case.stratum, case.group)
        requests.append(request)
        result = runtime.run(policy, request)
        records.append(result)
        effort = result.usage["compute_units"]
        rows.append(dict(work=effort, exact=int(result.served)))
        if cohort.name == "development":
            bins[str(feature)].append(effort)
    evidence.update(
        policy=policy.root,
        counts=dict(Counter(r.route for r in records)),
        matched=sum(r.served for r in records),
        eligible=len(rows),
        elapsed_seconds=_timing(records),
        fallbacks=sum(r.fallback for r in records),
        dispatch_units=policy.dispatch["compute_units"],
        checks=list(policy.mandatory),
    )
    if bins:
        evidence["bins"] = {k: fmean(v) for k, v in bins.items()}
    if config["method"] == "route" and cohort.name == "audit":
        # The complete hindsight assignment is an extra, fully billed diagnostic.
        # It is invisible to proposal generation and cannot be selected.
        controls = {}
        for key, point in (("direct", _INITIAL), ("alternative", {"method": "reduce"})):
            fixed = _policy(point, reduction if key == "alternative" else None)
            controls[key] = [runtime.run(fixed, request) for request in requests]
        if any(not d.served for arm in controls.values() for d in arm):
            raise RuntimeError("cannot report an incomplete comparison")
        direct = [d.usage["compute_units"] for d in controls["direct"]]
        other = [d.usage["compute_units"] for d in controls["alternative"]]
        pairs = list(zip(direct, other, strict=True))
        floor = fmean(min(a, b) for a, b in pairs)
        measured = fmean(row["work"] for row in rows)
        evidence.update(
            direct_wins=sum(a < b for a, b in pairs),
            alternative_wins=sum(b < a for a, b in pairs),
            direct_units=fmean(direct),
            alternative_units=fmean(other),
            routed_units=measured,
            best_assignment_units=floor,
            gap_units=fmean(row["work"] - min(pair) for row, pair in zip(rows, pairs, strict=True)),
            control_seconds={k: _timing(v) for k, v in controls.items()},
            claim="Diagnostic gap to the better of these two measured fixed experts per audit case",
        )
    return Batch(rows, evidence=evidence, actual={"compute_units": ledger.usage["compute_units"]})


def _panel(name: str, n: int) -> Cohort:
    offsets = (
        (-104, -72, -24, -2, 0, 2, 4, 24, 68, 104)
        if name == "development"
        else (-132, -100, -32, -4, 0, 4, 6, 32, 100, 132)
    )
    return Cohort(
        name,
        tuple(
            Case(
                f"{name}-{size}-{offset}",
                {"n": size, "k": (size + offset) // 2},
                entity=f"n={size}",
                stratum="unknown" if offset == 6 and size == n else "available",
            )
            for size in (n, n + 2)
            for offset in offsets
        ),
    )


def registration() -> Host:
    panels = Cohorts(
        _panel("development", 128),
        (_panel("confirmation", 144),),
        (_panel("verification", 166),),
        (_panel("audit", 184),),
        source="finite-binomial-v1",
    )
    stages = ("search", "confirmation", "verification", "audit")
    scope = Scope(
        {
            "method": ["direct", "profile", "reduce", "route"],
            "solver": ["capped", "product"],
            "cut": Integer(-240, 240, when={"method": "route"}),
        }
    )
    spec = DiscoverySpec(
        _ENVIRONMENT,
        "math-owner",
        family="exact-integers",
        actions={
            "profile": Action("diagnosis", stage="diagnosis", diagnostic=True),
            "capped": Action("invention", level="reformulation", requires=("profile",)),
            "product": Action("invention", level="reformulation", requires=("profile",)),
            "dispatch": Action("routing", level="architecture", requires=("product",)),
        },
        propose=_propose,
        dependencies={"original": _DIRECT.root, "verifier": _CHECK.root},
    )
    quote = {"compute_units": 20_000, "seconds": 30}
    return Host(
        "binomial",
        _INITIAL,
        scope,
        panels,
        evaluate,
        {m.key: m for m in GOAL.metrics},
        {k: 8 * v for k, v in quote.items()},
        {s: quote for s in stages},
        goal=GOAL,
        census=True,
        discovery=spec,
        max_rounds=4,
        candidates=({"method": "profile", "solver": "product"},),
        routes=(Route("profile"),),
        evaluator_id="checked-binomial-v1",
        cases_id=panels.source,
    )


def demonstrate(directory: Path) -> dict[str, Any]:
    """Preview, approve that exact plan and reconcile the result on reopen."""
    request = Request(GOAL)
    with Sessions(directory, registration()) as client:
        plan = client.plan(request)
        if not plan["ready"]:
            raise ValueError(plan["questions"])
        result = client.start("binomial", replace(request, expected_plan=plan["root"]))
    with Sessions(directory, registration()) as reopened:
        replay = reopened.replay("binomial")
        if not replay["invoice"]["complete"] or replay["invoice"]["spent"] != result["spent"]:
            raise RuntimeError("the replayed bill does not match")
    return result


def summary(report: Data) -> dict[str, Any]:
    return {
        "status": report["status"],
        "audit_supported": report["audit_supported"],
        "active": report["active"],
        "recommended": report["recommended"],
        "spent": report["spent"],
        "development": {
            r["method"]: {
                "work": r["search"].get("candidate"),
                "elapsed_seconds": r["search"].get("evidence", {}).get("elapsed_seconds"),
                "feasible": r["search"].get("feasible"),
            }
            for r in report["rounds"]
        },
        "audit": (report.get("audit") or {}).get("evidence"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("math-profile"))
    args = parser.parse_args()
    print(json.dumps(summary(demonstrate(args.directory)), indent=2))
