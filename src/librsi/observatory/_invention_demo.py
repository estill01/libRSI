"""Compare supplied, composed, edited and reformulated integer carton counters."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Any

from ._demo_session import interrupted
from .contracts import Context, Costs, Demo, Document, Outcome, require

if TYPE_CHECKING:
    from ..discovery.invention import Artifact
    from ..representations import Procedure
    from ..resources import Ledger

_GOAL = "fewest-six-item-cartons"
_ENV = "integer-cartons-v1"
_X = {"x": "integer"}
# Host-supplied order sizes and labels precede the four disjoint trial panels.
# Only evaluation can consult the independent, metered oracle.
_EXAMPLES = ((0, 0), (1, 1), (2, 1), (3, 1), (4, 1), (5, 1))
_PREPARE = dict(evaluations=32, compute_units=512)
_PANEL = dict(evaluations=2, compute_units=128)
_ROUTES = {
    "direct": ("Supplied control", "Use the supplied integer ceiling rule directly."),
    "composition": (
        "Procedure synthesis",
        "Search one- and two-step pipelines built from adding one, adding five and floor division by six. Include a duplicate and an incompatible output.",
    ),
    "architecture": (
        "Reversible graph edit",
        "Try removing a required check, then insert an offset before division. Compare offsets of one and five.",
    ),
    "reformulation": (
        "Problem reformulation",
        "Solve for the smallest feasible capacity. Decode the result and check both capacity and minimality against the original order.",
    ),
}


def _oracle(items: int) -> int:
    """Independent of the host's candidate procedures and feasibility predicate."""
    full, loose = divmod(items, 6)
    return full + int(bool(loose))


def _rule(name: str, expression: str) -> Procedure:
    from ..representations import Procedure

    return Procedure(name, "algorithm", "expression", _X, _X, {"expressions": {"x": expression}})


def _checked_copy(artifact: Artifact, ledger: Ledger) -> Document:
    """Apply and undo the sealed proposal on a disposable snapshot."""
    from ..discovery.invention import Artifact

    ledger.charge(compute_units=2)
    copy = Artifact.from_dict(artifact.to_dict())
    candidate = copy.apply(copy.baseline, environment=_ENV, goal=_GOAL)
    restored = copy.undo(candidate, environment=_ENV, goal=_GOAL)
    require(restored == copy.baseline.to_dict(), "Inexact artifact reversal")
    return candidate


def _compose(ledger: Ledger) -> tuple[Procedure, Document]:
    from ..discovery.invention import Sample, synthesize
    from ..representations import Procedure

    operations = [
        _rule("plus-one", "x+1"),
        _rule("plus-five", "x+5"),
        _rule("divide", "x//6"),
        _rule("divide-again", "x//6"),
        Procedure(
            "valid", "algorithm", "expression", _X, {"x": "boolean"}, {"expressions": {"x": "x>=0"}}
        ),
    ]
    result = synthesize(
        _rule("count", "x//6"),
        operations,
        [Sample(str(n), {"x": n}, {"x": expected}) for n, expected in _EXAMPLES],
        goal=_GOAL,
        environment_id=_ENV,
        ledger=ledger,
        depth=2,
        limit=30,
    )
    if result.artifact is None:
        raise RuntimeError("Synthesis produced no improving candidate")
    candidate = Procedure.from_dict(_checked_copy(result.artifact, ledger))
    counts = Counter(attempt["status"] for attempt in result.attempts)
    return candidate, dict(
        attempts=len(result.attempts),
        invalid=counts["invalid"],
        duplicates=counts["duplicate"],
        measured=counts["measured"],
        development_correct=result.correct,
        development_cases=result.cases,
        stages=[step.name for step in candidate.stages],
        undo_checked=True,
    )


def _edit(ledger: Ledger) -> tuple[Any, Document]:
    from ..discovery.invention import Artifact, Graph, Step
    from ..representations import Procedure

    divide = Step(_rule("divide", "x//6"), {"x": "$.x"})
    guard = Step(
        Procedure(
            "guard", "verify", "expression", _X, {"ok": "boolean"}, {"expressions": {"ok": "x>=0"}}
        ),
        {"x": "divide.x"},
    )
    graph = Graph((divide, guard), _X, {"x": "divide.x"}, mandatory=("guard",))
    ledger.charge(evaluations=1, compute_units=1)
    try:
        graph.edit(remove=("guard",))
    except ValueError as error:
        if "mandatory" not in str(error):
            raise
    else:
        raise RuntimeError("An illegal graph change escaped validation")
    choices = []
    for offset in (1, 5):
        ledger.charge(evaluations=1, compute_units=1)
        extra = Step(_rule("offset", f"x+{offset}"), {"x": "$.x"})
        edited = graph.insert(extra, rewire={"$.x": "offset.x"})
        correct = sum(
            edited.run({"x": n}, ledger=ledger)["x"] == expected for n, expected in _EXAMPLES
        )
        choices.append((correct, offset, edited))
    score, offset, chosen = max(choices, key=lambda item: item[0])
    artifact = Artifact.create(
        "graph", graph.to_dict(), chosen.to_dict(), environment=_ENV, goal=_GOAL
    )
    candidate = Graph.from_dict(_checked_copy(artifact, ledger))
    return candidate, dict(
        attempts=1 + len(choices),
        invalid=1,
        measured=len(choices),
        before=len(graph.steps),
        after=len(candidate.steps),
        mandatory_checks=len(candidate.mandatory),
        selected_offset=offset,
        development_correct=score,
        development_cases=len(_EXAMPLES),
        alternatives=[{"offset": n, "correct": hits} for hits, n, _ in choices],
        undo_checked=True,
    )


def _check() -> Procedure:
    from ..representations import Procedure

    return Procedure(
        "guard", "verify", "capacity", {"inputs": "object", "outputs": "object"}, {"ok": "boolean"}
    )


def _environment():
    from ..representations import Environment

    def solve(program, values, ledger):
        cartons = 0
        while 6 * cartons < values["demand"]:
            ledger.charge(compute_units=1)
            cartons += 1
        return {"count": cartons}

    def verify(program, values, ledger):
        demand, answer = values["inputs"]["x"], values["outputs"]["x"]
        return {
            "ok": answer >= 0
            and 6 * answer >= demand
            and (answer == 0 or 6 * (answer - 1) < demand)
        }

    return Environment(bindings={"capacity": verify, "minimum": solve})


def _reduce(ledger: Ledger) -> tuple[Any, Document]:
    from ..discovery.invention import Artifact, Reformulation, reformulate
    from ..representations import Procedure

    inputs, outputs = {"demand": "integer"}, {"count": "integer"}
    original = _rule("count", "x//6")
    candidates = reformulate(
        original,
        encoders=[
            Procedure(
                "encode", "encoder", "expression", _X, inputs, {"expressions": {"demand": "x"}}
            )
        ],
        solvers=[
            Procedure(
                "relaxed",
                "solver",
                "expression",
                inputs,
                outputs,
                {"expressions": {"count": "demand//6"}},
            ),
            Procedure("minimum", "solver", "minimum", inputs, outputs),
        ],
        decoders=[
            Procedure(
                "decode", "decoder", "expression", outputs, _X, {"expressions": {"x": "count"}}
            )
        ],
        goal=_GOAL,
        check=_check(),
        assumptions=("Nonnegative integer demand and six items per carton",),
    )
    accepted = []
    for proposal in candidates:
        ledger.charge(evaluations=1, compute_units=1)
        try:
            for n, _ in _EXAMPLES:
                proposal.run(
                    {"x": n}, ledger=ledger, environment=_environment(), goal=_GOAL, check=_check()
                )
        except ValueError as error:
            if "violates the original domain" not in str(error):
                raise
        else:
            accepted.append(proposal)
    [chosen] = accepted
    artifact = Artifact.create(
        "reformulation", original.to_dict(), chosen.to_dict(), environment=_ENV, goal=_GOAL
    )
    result = Reformulation.from_dict(_checked_copy(artifact, ledger))
    return result, dict(
        attempts=len(candidates),
        invalid=len(candidates) - len(accepted),
        measured=len(accepted),
        stages=[result.encoder.name, result.solver.name, result.decoder.name],
        original_checks=len(_EXAMPLES),
        undo_checked=True,
    )


def _study(ctx: Context, route: str, previous: Costs) -> Document:
    from ..discovery import Action, DiscoverySpec
    from ..discovery.invention import Reformulation
    from ..sessions import (
        Batch,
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
    from .native import Native

    def panel(start: int) -> Cohort:
        return Cohort(
            f"orders-{start}", tuple(Case(f"order-{n}", n) for n in range(start, start + 6))
        )

    baseline = _rule("count", "x//6")
    supplied = route == "direct"
    candidate: Any = _rule("ceiling", "-(-x//6)") if supplied else None
    construction: Document = {"attempts": 0, "stages": ["ceiling"]} if supplied else {}

    def prepare(*, ledger: Ledger) -> Document:
        nonlocal candidate, construction
        ctx.checkpoint()
        build = {"composition": _compose, "architecture": _edit, "reformulation": _reduce}[route]
        candidate, construction = build(ledger)
        return {"candidates": [{"trial": True}], "notes": candidate.root}

    def evaluate(config, group, *, ledger: Ledger) -> Batch:
        ctx.checkpoint()
        procedure = candidate if config["trial"] else baseline
        ledger.charge(evaluations=1)
        rows = []
        for case in group.cases:
            ctx.checkpoint()
            args = {"x": case.payload}
            if isinstance(procedure, Reformulation):
                answer = procedure.run(
                    args, ledger=ledger, environment=_environment(), goal=_GOAL, check=_check()
                )
            else:
                answer = procedure.run(args, ledger=ledger)
            ledger.charge(compute_units=1)
            rows.append({"exact": answer["x"] == _oracle(case.payload)})
        return Batch(rows, actual={})

    metric = Metric(
        "exact",
        "fraction",
        "maximize",
        "fraction of exact minimum counts",
        "finite integer orders",
        _ENV,
        "independent quotient and remainder",
        aggregation="rate",
    )
    costs = dict.fromkeys(("search", "confirmation", "verification", "audit"), _PANEL)
    if not supplied:
        costs["preparation"] = _PREPARE
    level = "implementation" if route in ("direct", "composition") else route
    host = Host(
        target_id="cartons-" + route,
        initial={"trial": False},
        scope=Scope({"trial": [False, True]}),
        cohorts=Cohorts(panel(6), (panel(12),), (panel(18),), (panel(24),)),
        evaluate=evaluate,
        evaluator_id=_ENV,
        metrics={"exact": metric},
        caps={k: sum(cost[k] for cost in costs.values()) for k in _PANEL},
        costs=costs,
        goal=Goal((Criterion(metric, kind="level", target=1),)),
        policy=Policy(on_target="stop"),
        census=True,
        max_rounds=1,
        candidates=({"trial": True},) if supplied else (),
        routes=(Route(),) if supplied else (),
        prepare=None if supplied else prepare,
        preparation_meter="fixed" if supplied else "ledger",
        discovery=DiscoverySpec(
            "cartons-v1",
            "demo-host",
            actions={"search": Action("implementation" if supplied else route, level=level)},
        ),
    )
    profile = ctx.workdir / route
    with Sessions(profile, host) as session:
        proposal = session.plan(Request())
        require(proposal["ready"], "The route needs additional permission or funding")
        try:
            report = session.start("comparison", Request(expected_plan=proposal["root"]))
            invoice = session.replay("comparison")["invoice"]
            require(invoice["complete"], "A route has unresolved charges")
            if not supplied and candidate is not None:
                require(report["preparation"] == candidate.root, "The prepared procedure changed")
            require(report["active"] == report["baseline"], "No deployment is allowed")

            # The same checked aggregate projection is available to a normal watch.
            watcher = Native(profile)
            [item] = watcher.view()["journals"]
            checked = watcher.read(item["id"])
            decision = checked["events"][-1]["evidence"]["decision"]
            require(decision["invoice"]["spent"] == invoice["spent"], "Conflicting stage totals")
        except BaseException:
            interrupted(ctx, session, "comparison", _ROUTES[route][0], previous)
            raise
    outcome = (report["audit"] or {}).get("metrics", {}).get("exact", {})
    return dict(
        route=route,
        decision=decision,
        construction=construction,
        baseline=outcome.get("baseline"),
        observed=outcome.get("candidate"),
        audit_count=outcome.get("count"),
        usage=invoice["spent"],
    )


def _explain(route: str, build: Document) -> str:
    if route == "direct":
        return "The supplied rule rounds up by negating floor division of the negative order size. No search generated it."
    if route == "composition":
        operations = {
            "plus-five": "add five",
            "plus-one": "add one",
            "divide": "divide by six and round down",
        }
        steps = " then ".join(operations[name] for name in build["stages"])
        return (
            f"The search chose {steps}. Of {build['attempts']} pipelines, "
            f"{build['invalid']} failed type checks, {build['duplicates']} were duplicates and "
            f"{build['measured']} ran on development examples."
        )
    if route == "architecture":
        return (
            f"Removing the nonnegative check was blocked. Adding {build['selected_offset']} "
            f"before division matched {build['development_correct']} of {build['development_cases']} "
            "examples. Undo restored the original graph."
        )
    return (
        f"The original checker rejected {build['invalid']} solver for leaving items out. "
        "The accepted solver increases capacity until all items fit. The checker also rejects a spare carton."
    )


def run(ctx: Context) -> Outcome:
    """The host fixes the problem, ingredients and control. Each route must earn its evidence."""
    usage = dict.fromkeys(DEMO.limits, 0.0)
    ctx.emit(
        "plan",
        "How many cartons fit an order without wasting one?",
        "Each carton holds six items. Rounding down loses the remainder. Compare a supplied rule "
        "with three construction methods. The host provides six labeled examples. "
        "A separate quotient-and-remainder check scores every trial answer.",
        source="Sessions · finite integer panels",
        evidence=dict(
            capacity=6,
            construction_orders=[0, 5],
            trial_orders=[6, 11],
            confirmation_orders=[12, 17],
            verification_orders=[18, 23],
            audit_orders=[24, 29],
            model_calls_allowed=0,
            deployment_allowed=False,
        ),
        limitation="A finite arithmetic exercise. The host chooses the operators and eligible change levels.",
        next_step="Test the supplied rule first. Use the same panels for every route.",
    )
    summaries: Document = {}
    original = ""
    for route, (name, intent) in _ROUTES.items():
        ctx.emit(
            "experiment", name, intent, source="DiscoverySpec · host registration", usage=usage
        )
        row = _study(ctx, route, usage)
        for meter, amount in row["usage"].items():
            usage[meter] += amount
        decision = row["decision"]
        construction = row["construction"]
        cost = row["usage"].get("compute_units", 0)
        setup = decision["invoice"]["by_stage"].get("preparation", {}).get("compute_units", 0)
        cases = row["audit_count"]
        correct = round(row["observed"] * cases) if cases else None
        supported = bool(cases and decision["target_met"] and decision["audit_supported"])
        summaries[route] = dict(
            audit_correct=correct,
            audit_cases=cases,
            supported=supported,
            preparation_units=setup,
            total_units=cost,
            evaluations=row["usage"].get("evaluations", 0),
        )
        if cases and not original:
            old_correct = round(row["baseline"] * cases)
            original = f"Round down · {old_correct}/{cases} audit orders"
            ctx.emit(
                "finding",
                f"Rounding down solved {old_correct} of {cases} audit orders",
                "Only an exact multiple of six fits without a partially filled carton.",
                source="Sessions · closing audit",
                usage=usage,
                sample=dict(
                    label="Round down",
                    metric="Exact counts",
                    value=old_correct,
                    unit="orders",
                    phase="baseline",
                    direction="max",
                ),
            )
        action = (
            _explain(route, construction)
            if construction
            else "Preparation did not produce a candidate."
        )
        ctx.emit(
            "finding",
            f"{name} solved {correct} of {cases} audit orders"
            if cases
            else f"{name} has no qualifying audit",
            f"{action} Preparation used {setup:g} compute units. Comparisons including "
            f"the baseline used {cost - setup:g}.",
            source="Discovery · settled session",
            evidence=row,
            usage=usage,
            disposition="audit-supported" if supported else "hold",
            sample=dict(
                label=name,
                metric="Exact counts",
                value=correct,
                unit="orders",
                phase="qualification",
                direction="max",
            )
            if cases
            else None,
            limitation="The checks cover the fixed integer panels. Compute units count work under this host's meter.",
            next_step="Compare qualified routes by total work including preparation."
            if supported
            else "Inspect the failed or incomplete gate. This route cannot be recommended.",
        )
    # All eligible routes meet the same exact target. Include the work of
    # constructing a program and comparing it with the same baseline.
    eligible = [k for k, result in summaries.items() if result["supported"]]
    winner = min(eligible, key=lambda k: summaries[k]["total_units"]) if eligible else None
    title = "No strategy met the independent checks"
    verified = "No eligible replacement"
    if winner:
        best = summaries[winner]
        title = f"{_ROUTES[winner][0]} met the target at the lowest measured cost"
        verified = f"{_ROUTES[winner][0]} · {best['audit_correct']}/{best['audit_cases']} audit orders for {best['total_units']:g} compute units"
    return Outcome(
        title=title,
        summary=f"{len(eligible)} of {len(summaries)} routes passed the closing checks. "
        f"The investigations used {usage['compute_units']:g} units in total. The baseline remains active.",
        decision="recommend" if winner else "hold",
        source="Sessions · matched control and measured construction",
        baseline=original,
        observed=f"{len(summaries)} routes compared",
        verified=verified,
        approved="Evaluation only",
        active="Original counting rule",
        usage=usage,
        evidence=dict(routes=summaries, recommendation=winner, adopted=False),
        limitation="The routes share a finite test panel. The host counts procedure calls, construction, search steps and scoring. Production costs remain unknown.",
        next_step="Test new capacities and real order constraints before adopting a change."
        if winner
        else "Investigate the failed checks before attempting another change.",
    )


DEMO = Demo(
    key="cartons",
    title="Build a carton-counting rule",
    summary="Watch a program search, graph edit and problem reformulation compete with a supplied rule.",
    capability="Algorithm invention",
    objective="Find the fewest six-item cartons for each integer order and compare the work required.",
    method="Generate candidates with three bounded methods, verify against the original task and measure a direct control.",
    constraints=(
        "No model calls",
        "Separate construction, trial and audit inputs",
        "No deployment",
    ),
    limits={k: 3 * _PREPARE[k] + len(_ROUTES) * 4 * _PANEL[k] for k in _PANEL}
    | {"model_calls": 0, "tokens": 0, "cost_usd": 0},
    workload="Finite order sizes from zero to 29 items",
    run=run,
)
