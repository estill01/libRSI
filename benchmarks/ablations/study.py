"""Change a single computation while holding the rest of each policy fixed."""

from __future__ import annotations

import time
from collections.abc import Callable
from random import Random
from statistics import fmean

from librsi.evaluators import EvaluatorPlan, develop_evaluator
from librsi.experimental import paired_effect
from librsi.identity import FrozenMap, digest
from librsi.objectives import Objective
from librsi.resources import Budget, Ledger
from librsi.search import (
    Bayesian,
    ConstraintStrategy,
    Integer,
    Quadratic,
    Real,
    SearchContext,
    Space,
    Trial,
)
from librsi.search.portfolio import Portfolio, reward
from librsi.symbolic import Expression, SymbolicRegression, verify

from .work import (
    ARMS,
    CELLS,
    FORMULA,
    PRIOR,
    SEARCH,
    STAGES,
    VERSION,
    Row,
    baseline,
    batches,
    measure,
    pole,
    references,
    reserve,
    seed,
)

LIMIT = Budget(evaluations=32, compute_units=4096, model_calls=0, max_cost_usd=0, tokens=0)
NUMERIC = Space({"x": Integer(0, 32), "y": Integer(0, 32)})
WARM = 8
REDUCED = 6
DRAWS = 32


def bill(ledger: Ledger) -> Row:
    values = ledger.usage
    return {key: values[key] for key in ("evaluations", "compute_units")}


def _legal(cell: str, point: Row) -> bool:
    return cell != "constraint" or point["x"] + 2 * point["y"] == 48


def _search(
    cell: str, label: str, arm: str, ledger: Ledger, observe: Callable[[Row], float], score: float
) -> Row:
    """Shared random warm-up. Only the final proposal uses the switch."""
    trials: list[Trial] = []
    seen = [FrozenMap(baseline(cell, label))]
    proposals = ledger.child("proposals")
    warmup = 0 if cell == "constraint" else WARM
    attempts = 0
    for i in range(DRAWS):
        if len(trials) == warmup:
            break
        attempts += 1
        draw = seed(label, f"warm-{i}")
        proposals.charge(compute_units=1)
        point = FrozenMap(NUMERIC.sample(draw))
        if point in seen:
            continue
        value = observe(point.to_dict())
        trials.append(
            Trial(point, (value,), "random", draw, reward((value,), (score,)), FrozenMap())
        )
        seen.append(point)
        score = max(value, score)
    if len(trials) < warmup:
        raise RuntimeError("could not finish a distinct warm-up")
    log: Row = {"warm": len(trials), "attempts": attempts}
    # One fresh proposal. An abstention or collision gets the ordinary fallback.
    chosen = None
    if arm != "off":
        account = ledger.child("acquire")
        account.charge(compute_units=1)
        context = SearchContext(
            NUMERIC, tuple(trials), seed(label, "proposal"), account, 1, (seen[0],)
        )
        if cell == "hybrid":
            policy = Portfolio(NUMERIC, "adaptive", {}, None, "ablation")
            policy.ranking(trials, seed(label, "induction"), ())
            if policy.programs:
                program = next(iter(policy.programs.values()))
                log["program"] = program.to_dict()
                chosen = program.propose(context)
        elif cell == "constraint":
            solver = ConstraintStrategy(lambda p: p["x"] + 2 * p["y"] == 48)
            try:
                chosen = solver.propose(context)
            except RuntimeError as error:
                if not str(error).startswith("constraint search unresolved"):
                    raise
                log["unresolved"] = str(error)
        elif cell == "quadratic":
            chosen = Quadratic().propose(context)
        elif cell == "polynomial":
            chosen = SymbolicRegression(max_degree=2).propose(context)
            log.update(
                fit=bill(account.child("symbolic-fit"))["compute_units"],
                optimizer=bill(account.child("symbolic-optimize"))["compute_units"],
            )
        else:
            chosen = Bayesian().propose(context)
        log["acquired"] = None if chosen is None else NUMERIC.validate(chosen).to_dict()
        if chosen is not None and not _legal(cell, log["acquired"]):
            raise ValueError("solver returned an infeasible point")
        log["collision"] = chosen in seen
    if arm == "on" and chosen is not None and chosen not in seen:
        observe(dict(chosen))
        log["draws"] = 0
    else:
        for i in range(DRAWS):
            proposals.charge(compute_units=1)
            point = FrozenMap(NUMERIC.sample(seed(label, f"fallback-{i}")))
            if point not in seen and _legal(cell, point.to_dict()):
                observe(point.to_dict())
                break
        log["draws"] = i + 1
    return log


def _reduce(label: str, arm: str, ledger: Ledger, observe: Callable[[Row], float]) -> Row:
    full = Space({"x": Integer(0, 8), "y": Integer(0, 8), "z": Real(0, 8)})
    space = full
    log: Row = {}
    if arm != "off":
        account = ledger.child("acquire")
        variables = ("x", "y", "z")
        proof = verify(
            Expression(FORMULA, variables), Expression("1 - (x-z)**2/64", variables), ledger=account
        )
        log.update(status=proof.status, proof=proof.record.root)
        if proof.status == "verified":
            reduced = proof.reduce_space(full, ledger=account)
            log["acquired"] = reduced.to_dict()
            if arm == "on":
                space = reduced
    # z is the observed input, never a knob. Both arms sample without replacement.
    menu = Space({k: space[k] for k in ("x", "y")})
    points = [point.to_dict() for point in menu.grid() if point != {"x": 0, "y": 0}]
    ledger.child("proposals").charge(compute_units=len(points) + 1)
    for point in Random(seed(label, "grid")).sample(points, REDUCED):
        observe(point)
    return log


def _proxy(label: str, arm: str, ledger: Ledger, observe: Callable[[Row], float]) -> Row:
    proxy = PRIOR
    log: Row = {}
    if arm != "off":
        account = ledger.child("acquire")
        account.charge(compute_units=96)
        fit = develop_evaluator(
            EvaluatorPlan(
                Objective(maximize="success"), "success", "routing-v1", nuisance_signals=("legacy",)
            ),
            incumbent=PRIOR,
            development=references(label, "development", 16),
            validation=references(label, "validation", 16),
            qualification=references(label, "qualification", 64),
            ledger=account,
        )
        log.update(
            status=fit.disposition,
            acquired=fit.active.to_dict(),
            fit=digest(fit.to_dict()),
            candidates=len(fit.candidates),
            qualified=len(fit.qualification),
            roots=fit.reference_roots.to_dict(),
        )
        if arm == "on":
            proxy = fit.active
    # Serialize only the frozen routing rule. The proxy cannot score itself.
    config = proxy.to_dict()
    del config["version"]
    observe(config)
    return log


def _rewrite(
    cell: str, label: str, arm: str, ledger: Ledger, observe: Callable[[Row], float]
) -> Row:
    prior = Expression(**baseline(cell, label))
    account = ledger.child("acquire")
    log: Row = {}
    if cell == "rewrite":
        if arm != "off":
            account.charge(compute_units=prior.operations)
            log["acquired"] = prior.simplify().source
            if arm == "on" and log["acquired"] != prior.source:
                observe({"source": log["acquired"]})
    else:
        k = pole(label)
        source = f"(x+{k})**2"
        if cell == "proof-hole":
            source += f"*(x-{k})/(x-{k})"
        observe({"source": source})
        if arm != "off":
            proof = verify(prior, Expression(source), ledger=account)
            log.update(
                status=proof.status, proof=proof.record.root, witness=proof.counterexample.to_dict()
            )
    return log


def run_arm(cell: str, label: str, arm: str) -> Row:
    if cell not in CELLS or arm not in ARMS:
        raise ValueError("unknown cell or arm")
    data = batches(cell, label)
    book, roots = reserve(cell, data)
    start = time.process_time_ns()
    ledger = Ledger(LIMIT)
    book.expose("development", "host", purpose="development")
    trace: list[Row] = []

    def observe(point: Row) -> float:
        batch = measure(cell, label, point, data["development"], ledger.child("development"))
        trace.append(batch)
        return fmean(batch["scores"])

    prior = baseline(cell, label)
    original = observe(prior)
    if cell in SEARCH:
        log = _search(cell, label, arm, ledger, observe, original)
    elif cell == "reduction":
        log = _reduce(label, arm, ledger, observe)
    elif cell == "proxy":
        log = _proxy(label, arm, ledger, observe)
    else:
        log = _rewrite(cell, label, arm, ledger, observe)
    selected = max(trace[1:], key=lambda item: fmean(item["scores"]), default=trace[0])
    candidate = selected["config"]
    assessments: Row = {}

    def assess(stage: str) -> list[float]:
        points = [prior] if candidate == prior else [prior, candidate]
        book.seal(stage, candidates=[digest(x) for x in points], scorer=digest([VERSION, cell]))
        book.expose(stage, "direct", purpose="assessment")
        raw = [measure(cell, label, x, data[stage], ledger.child(stage)) for x in points]
        assessments[stage] = raw
        return [y - x for x, y in zip(raw[0]["scores"], raw[-1]["scores"], strict=True)]

    validation = paired_effect(assess("validation"))
    veto = arm == "on" and cell.startswith("proof-") and log["status"] != "verified"
    accepted = not veto and fmean(selected["scores"]) > original and validation.lower > 0
    rollback = fmean(assess("verification")) < 0 and accepted
    retained = candidate if accepted and not rollback else prior
    # Neither terminal cohort can influence the choice or the other terminal cohort.
    for stage in STAGES[-2:]:
        assess(stage)
    return dict(
        cell=cell,
        label=label,
        arm=arm,
        cohorts=roots,
        evidence=book.to_dict()["root"],
        trace=trace,
        log=log,
        assessments=assessments,
        candidate=candidate,
        accepted=accepted,
        rollback=rollback,
        retained=retained,
        setup=bill(ledger.child("acquire")),
        proposals=bill(ledger.child("proposals")),
        usage=bill(ledger),
        cpu_ns=time.process_time_ns() - start,
        wall=ledger.usage["seconds"],
    )
