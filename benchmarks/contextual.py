"""Prospective matched study of context-conditioned optimizer reuse.

Keep the design pinned, acquisition fully charged, and the target panel
unavailable until every selector and its spending decision have frozen.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from itertools import product
from pathlib import Path
from random import Random
from statistics import fmean, stdev
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

from librsi.experimental import EvidenceLedger, paired_effect, paired_power, sample_size
from librsi.identity import digest
from librsi.recursion import SelectorProblem
from librsi.resources import Budget, Ledger
from librsi.search import Integer, Space, search, selector_defaults

if TYPE_CHECKING:
    from librsi.strategy_memory import SelectorRevision

type Row = dict[str, Any]
type Token = tuple[str, int]
VERSION = "contextual-reuse-v1"
DIRECTORY = Path("docs/benchmarks/contextual")
ARMS = ("adaptive", "transfer", "contextual", "economic")
PAIRS = (
    ("transfer", "adaptive"),
    ("contextual", "adaptive"),
    ("economic", "adaptive"),
    ("contextual", "transfer"),
    ("economic", "contextual"),
)
REGIMES = ("matched-cap", "matched-depth")
HISTORY = ("grid", "random", "adaptive") * 4
SPLITS = {"history": len(HISTORY), "development": 4, "qualification": 12, "confirmation": 12}
TRIALS = 3
REVISIONS = 2
VALUE = 10.0
PRICE = 1.0
ALPHA = 0.05
EFFECT = 1.0
POWER = 0.90
DISCOVERY_CAP = TRIALS * (
    (1 + REVISIONS) * SPLITS["development"] + 2 * (SPLITS["qualification"] + SPLITS["confirmation"])
)
HISTORY_CAP = TRIALS * len(HISTORY)
CATALOG = Space({"route": list(range(24))})
BUFFER = Space({"units": Integer(0, 31)})


@dataclass(frozen=True)
class Design:
    root: str
    settings: tuple[str, ...]
    seeds: range
    horizons: tuple[int, ...]
    planned_sd: float

    @property
    def family_size(self) -> int:
        return len(self.settings) * len(PAIRS) * len(self.horizons) * len(REGIMES)

    def tokens(self) -> Iterator[Token]:
        return product(self.settings, self.seeds)


PRIMARY = Design(
    "705a06f69d5b49e1c6cc4173b85b3fa321b9bc28532c25763db20e9a09943f66",
    ("ranked", "early-reversal", "late-reversal", "capacity", "unrelated"),
    range(1, 105),
    (8, 32, 128),
    2.0,
)
FOLLOWUP = Design(
    "1c7362d15c0d486163d9153518f448708dcc1f2ca2dc5791d6ec7c069a25c0fe",
    ("ranked", "late-reversal"),
    range(1001, 1129),
    (512,),
    2.5,
)


def protocol(plan: Design = PRIMARY) -> Row:
    """Each study fixes its entire design before opening that study's outcomes."""
    settings: Row = {
        "version": VERSION,
        "seeds": list(plan.seeds),
        "block": "one independent history, selector experiment and held-out workload panel per setting and seed",
        "settings": list(plan.settings),
        "generators": {
            "identity": "sha256 canonical [version,setting,block,split,index], independent Random streams by suffix",
            "availability": "3% whole task outage, then 6% failure per candidate, zero return on failure",
            "ranked": "24 ordered delivery plans, peak uniform 0..4, linear loss to zero over 3..7 places",
            "early-reversal": "ranked history then invert ranks in every subsequent split",
            "late-reversal": "ranked until the final test, then invert ranks",
            "capacity": "integer stock 0..31, demand 4..25, lost utility per short unit 100..160 and per excess 30..60 thousandths",
            "unrelated": "ranked dispatch history and capacity tasks after history, incompatible semantic families",
            "scale": "task peak uniform 800..1000 thousandths, integer grid, floor loss at zero gain",
            "baseline": "retain current service at zero gain if no useful alternative",
        },
        "splits": {**SPLITS, "test": max(plan.horizons)},
        "history_strategies": list(HISTORY),
        "trials": TRIALS,
        "max_proposals": REVISIONS,
        "selection": "one frozen revision screened by gain then qualified and independently confirmed by optimize_contextual, alpha=.05, minimum_gain=0",
        "arms": list(ARMS),
        "transfer": "first compatible learned revision without qualification, otherwise default",
        "economic": "native conservative forecast from history, one period of H uses, zero risk and discount, acquisition already paid",
        "reuse": list(plan.horizons),
        "panels": "nested test prefixes, no updating from test",
        "max_history": HISTORY_CAP,
        "max_discovery": DISCOVERY_CAP,
        "regimes": {
            "matched-cap": "spend at most history cap + discovery cap + 3H, evenly reinvest all remaining calls in direct test search, earlier tasks receive remainders",
            "matched-depth": "three calls per test search, charge every upstream call to the arm using it",
        },
        "unused": "return unused calls after exhaustion or stagnation, no reallocation",
        "value_per_unit": VALUE,
        "cost_per_evaluation": PRICE,
        "endpoint": "simulated net value per use = (10 * sum of realized task gains - all evaluations) / H, including failures",
        "cost_scope": "one black-box evaluation is one effort unit, no wall time or deployment inference",
        "contrasts": [list(pair) for pair in PAIRS],
        "analysis": {
            "test": "two-sided paired Student on block means with Bonferroni across all contrasts, settings, regimes and horizons",
            "family_size": plan.family_size,
            "alpha": ALPHA,
            "minimum_relevant": EFFECT,
            "planning_paired_sd": plan.planned_sd,
            "target_power": POWER,
            "decision": "positive if lower > 0, negative if upper < 0, otherwise inconclusive. Meaningful if lower >= 1",
            "sensitivity_sd": [1, 2, 3, 4],
        },
    }
    if plan == FOLLOWUP:
        settings["followup_of"] = PRIMARY.root
        settings["motivation"] = (
            "Exploratory follow-up to the primary study. Does a longer horizon cover acquisition and qualification on a stable ranking or after unexpected reversal?"
        )
        settings["contextual"] = (
            "unchanged statistical-only control, explicit unit prior over 128 uses"
        )
        settings["analysis"]["sensitivity_sd"] = [1, 2, 2.5, 3, 4]
    return settings


def _seed(*items: Any) -> int:
    return int(digest(items)[:16], 16)


def _domain(setting: str, split: str) -> str:
    capacity = setting == "capacity" or (setting == "unrelated" and split != "history")
    return "capacity" if capacity else "dispatch"


@dataclass
class Task:
    """Immutable potential outcomes per action shared across matched arms."""

    name: str
    domain: str
    rewards: tuple[int, ...]
    failures: frozenset[int]
    trace: list[list[int]] = field(default_factory=list)

    @classmethod
    def create(cls, token: Token, split: str, index: int) -> Task:
        setting, seed = token
        name = digest([VERSION, setting, seed, split, index])
        domain = _domain(setting, split)
        rng = Random(_seed(name, "response"))
        top = rng.randint(800, 1000)
        if domain == "capacity":
            demand = rng.randint(4, 25)
            short, excess = rng.randint(100, 160), rng.randint(30, 60)
            rewards = [
                max(0, top - short * max(0, demand - x) - excess * max(0, x - demand))
                for x in range(32)
            ]
        else:
            peak, span = rng.randint(0, 4), rng.randint(3, 7)
            rewards = [max(0, top * (span - abs(x - peak)) // span) for x in range(24)]
            if (setting == "early-reversal" and split != "history") or (
                setting == "late-reversal" and split == "test"
            ):
                rewards.reverse()
        availability = Random(_seed(name, "availability"))
        outage = availability.random() < 0.03
        failures = frozenset(
            i for i in range(len(rewards)) if outage or availability.random() < 0.06
        )
        return cls(name, domain, tuple(rewards), failures)

    def evaluate(self, point: Mapping[str, Any]) -> tuple[float]:
        x = point["units" if self.domain == "capacity" else "route"]
        failed = x in self.failures
        outcome = 0 if failed else self.rewards[x]
        self.trace.append([x, outcome, int(failed)])
        return (outcome / 1000,)

    def problem(self) -> SelectorProblem:
        return SelectorProblem(
            self.name,
            BUFFER if self.domain == "capacity" else CATALOG,
            self.evaluate,
            (0.0,),
            TRIALS,
            seed=_seed(self.name, "search"),
        )


def _freeze(plan: Design) -> Row:
    design = protocol(plan)
    if digest(design) != plan.root:
        raise ValueError("the prospective design has changed")
    return {"root": plan.root, "protocol": design}


def _evidence(token: Token, plan: Design) -> EvidenceLedger:
    registry = EvidenceLedger()
    for split, count in {**SPLITS, "test": max(plan.horizons)}.items():
        ids = [digest([VERSION, *token, split, i]) for i in range(count)]
        registry.reserve(split, ids, protected=split not in ("history", "development"))
    return registry


def _history(token: Token) -> tuple[Row, tuple[SelectorRevision, ...]]:
    from librsi.strategy_memory import StrategyMemory

    account = Ledger(Budget(evaluations=HISTORY_CAP))
    memory = StrategyMemory()
    attempts = []
    for index, strategy in enumerate(HISTORY):
        task = Task.create(token, "history", index)
        problem = task.problem()
        result = search(
            problem.space,
            problem.evaluate,
            baseline=problem.baseline,
            seed=problem.seed,
            max_trials=TRIALS,
            strategy=strategy,
            ledger=account.child(task.name),
        )
        memory.observe(
            problem,
            result.trials,
            family=task.domain,
            version=VERSION,
            selector=result.selector,
            failed=all(event[2] for event in task.trace),
            cost=len(task.trace),
        )
        attempts.append(task.trace)
    target = Task.create(token, "development", 0)
    revisions = memory.propose(
        target.problem(),
        family=target.domain,
        version=VERSION,
        limit=REVISIONS,
    )
    if target.trace:
        raise ValueError("proposal generation opened a development outcome")
    return {"calls": account.usage["evaluations"], "traces": attempts}, revisions


def _study(
    token: Token,
    revisions: Sequence[SelectorRevision],
    horizon: int | None,
) -> tuple[Row, Row]:
    from librsi.contextual import ReuseEconomics, optimize_contextual

    tasks = {
        stage: [Task.create(token, stage, i) for i in range(n)]
        for stage, n in SPLITS.items()
        if stage != "history"
    }
    ledger = Ledger(Budget(evaluations=DISCOVERY_CAP))
    # Force the statistical-only control to admit every possible revision
    # with a deliberately optimistic prior. No production gate is bypassed.
    economics = ReuseEconomics(
        uses_per_period=horizon or max(PRIMARY.horizons),
        periods=1,
        value_per_unit=VALUE,
        cost_per_evaluation=PRICE,
        prior_gain=1.0 if horizon is None else None,
    )
    result = optimize_contextual(
        development=[task.problem() for task in tasks["development"]],
        qualification=[task.problem() for task in tasks["qualification"]],
        confirmation=[task.problem() for task in tasks["confirmation"]],
        proposals=revisions,
        ledger=ledger,
        economics=economics,
        family=_domain(token[0], "development"),
        version=VERSION,
        alpha=ALPHA,
        minimum_gain=0.0,
    )
    if result.cost != ledger.usage["evaluations"] or result.failure is not None:
        raise ValueError(f"invalid contextual evaluation or unrecorded charge: {result.failure}")
    detail = result.to_dict()
    return {
        "root": result.root,
        "selector": digest(result.selector),
        "reason": result.stop_reason,
        "calls": result.cost,
        "forecast": result.forecast.to_dict(),
        "evidence": result.evidence["root"],
        "comparisons": {
            stage: {
                "traces": [task.trace for task in panel],
                "calls": detail[stage]["cost"] if detail[stage] else 0,
                "effect": detail[stage].get("effect") if detail[stage] else None,
                "seal": detail[stage]["seal"] if detail[stage] else None,
            }
            for stage, panel in tasks.items()
        },
    }, result.selector.to_dict()


def _schedules(block: Row, plan: Design) -> list[Row]:
    """A priori task allocations. Each arm pays its own full setup bill."""
    schedules = []
    for horizon in plan.horizons:
        for arm in ARMS:
            trial = block["studies"].get(str(horizon) if arm == "economic" else arm)
            selector = digest(selector_defaults())
            reason = "default"
            if trial is not None:
                selector, reason = trial["selector"], trial["reason"]
            elif arm == "transfer":
                if block["revisions"]:
                    selector = block["revisions"][0]["selector"]
                    reason = "unqualified-transfer"
                else:
                    reason = "no-proposals"
            history = 0 if arm == "adaptive" else block["history"]["calls"]
            setup = history + (trial["calls"] if trial is not None else 0)
            cap = HISTORY_CAP + DISCOVERY_CAP + TRIALS * horizon
            for regime in REGIMES:
                per_task, extra = (
                    divmod(cap - setup, horizon) if regime == "matched-cap" else (TRIALS, 0)
                )
                schedules.append(
                    {
                        "arm": arm,
                        "horizon": horizon,
                        "regime": regime,
                        "selector": selector,
                        "reason": reason,
                        "history": history,
                        "setup": setup,
                        "cap": cap,
                        "per_task": per_task,
                        "extra": extra,
                    }
                )
    return schedules


def _prefixes(schedules: Sequence[Row]) -> dict[str, list[int]]:
    limits: dict[str, list[int]] = {}
    for spec in schedules:
        counts = limits.setdefault(spec["selector"], [])
        for i in range(spec["horizon"]):
            if i == len(counts):
                counts.append(0)
            counts[i] = max(counts[i], spec["per_task"] + (i < spec["extra"]))
    return limits


def _test(task: Task, selector: Row, calls: int) -> list[list[int]]:
    problem = task.problem()
    ledger = Ledger(Budget(evaluations=calls))
    result = search(
        problem.space,
        problem.evaluate,
        ledger=ledger,
        seed=problem.seed,
        max_trials=calls,
        selector=selector,
        baseline=problem.baseline,
    )
    if not len(task.trace) == len(result.trials) == ledger.usage["evaluations"]:
        raise ValueError("unreconciled test work")
    return task.trace


def _counts(traces: Sequence[Sequence[Sequence[int]]]) -> tuple[int, int]:
    return sum(map(len, traces)), sum(event[2] for trace in traces for event in trace)


def _outcome(block: Row, spec: Row) -> Row:
    arm, horizon = spec["arm"], spec["horizon"]
    study = block["studies"].get(str(horizon) if arm == "economic" else arm)
    training = block["history"]["traces"] if arm != "adaptive" else []
    failures = _counts(training)[1]
    costs = {}
    for stage in ("development", "qualification", "confirmation"):
        traces = study["comparisons"][stage]["traces"] if study else []
        cost, failed = _counts(traces)
        if study and cost != study["comparisons"][stage]["calls"]:
            raise ValueError("discovery work mismatch")
        costs[stage] = cost
        failures += failed
    if spec["setup"] != spec["history"] + sum(costs.values()):
        raise ValueError("unreconciled acquisition or discovery work")
    prefix = block["test"][spec["selector"]]
    used = [prefix[i][: spec["per_task"] + (i < spec["extra"])] for i in range(horizon)]
    calls, test_failures = _counts(used)
    total = spec["setup"] + calls
    if total > spec["cap"]:
        raise ValueError("lifetime budget exceeded")
    gains = [max(event[1] for event in trace) for trace in used]
    gross = sum(gains) / (1000 * horizon)
    return {
        **spec,
        **costs,
        "test_calls": calls,
        "spent": total,
        "unused": spec["cap"] - total,
        "setup_failures": failures,
        "test_failures": test_failures,
        "zero_gain_tasks": gains.count(0),
        "gain": gross,
        "cost_per_use": PRICE * total / horizon,
        "net": VALUE * gross - PRICE * total / horizon,
    }


def _seal(evidence: EvidenceLedger, schedules: list[Row], plan: Design) -> str:
    evidence.seal("test", candidates=[digest(item) for item in schedules], scorer=plan.root)
    evidence.expose("test", "independent-audit", purpose="audit")
    return str(evidence.to_dict()["root"])


def trial(token: Token, plan: Design = PRIMARY) -> Row:
    """Use identical potential outcomes across arms, never across statistical blocks."""
    _freeze(plan)
    evidence = _evidence(token, plan)
    history, proposals = _history(token)
    baseline = selector_defaults()
    selectors = {digest(baseline): baseline}
    revisions = []
    for p in proposals:
        key = digest(p.selector)
        selectors[key] = p.selector.to_dict()
        revisions.append(
            {
                "root": p.root,
                "selector": key,
                "history": sorted(p.training_ids),
                "expected_gain": p.expected_gain,
                "variance": p.variance,
                "support": p.sample_count,
            }
        )
    studies = {}
    for horizon in (None, *plan.horizons):
        detail, selection = _study(token, proposals, horizon)
        studies[str(horizon) if horizon else "contextual"] = detail
        selectors[digest(selection)] = selection
    block: Row = {
        "setting": token[0],
        "seed": token[1],
        "history": history,
        "selectors": selectors,
        "revisions": revisions,
        "studies": studies,
    }
    schedules = _schedules(block, plan)
    block["seal"] = _seal(evidence, schedules, plan)
    # Native strategies depend on observations and the trial index. The same
    # selector and seed generate the same prefix at every requested allowance.
    block["test"] = {
        root: [
            _test(Task.create(token, "test", i), selectors[root], limit)
            for i, limit in enumerate(limits)
        ]
        for root, limits in _prefixes(schedules).items()
    }
    block["runs"] = [_outcome(block, spec) for spec in schedules]
    return block


def _validate(block: Row, token: Token, plan: Design = PRIMARY) -> None:
    """Check split ownership, selection lock and every invoice before inference."""
    if (block["setting"], block["seed"]) != token:
        raise ValueError(f"missing, reordered or duplicated block {token}")
    sources = {digest([VERSION, *token, "history", i]) for i in range(len(HISTORY))}
    history = block["history"]
    if (
        len(history["traces"]) != len(HISTORY)
        or any(len(trace) != TRIALS for trace in history["traces"])
        or history["calls"] != HISTORY_CAP
    ):
        raise ValueError("incomplete source acquisition")
    if len(block["revisions"]) > REVISIONS or any(
        not revision["history"] or not set(revision["history"]) <= sources
        for revision in block["revisions"]
    ):
        raise ValueError("revision trained outside declared source history")
    candidates = {revision["selector"] for revision in block["revisions"]}
    baseline = digest(selector_defaults())
    if set(block["selectors"]) != candidates | {baseline} or any(
        digest(config) != key for key, config in block["selectors"].items()
    ):
        raise ValueError("selector identity mismatch")
    if set(block["studies"]) != {"contextual", *map(str, plan.horizons)}:
        raise ValueError("missing or extra comparison")
    for study in block["studies"].values():
        eligible = candidates if study["reason"] == "qualified" else {baseline}
        if study["selector"] not in eligible:
            raise ValueError("failed comparisons must fall back to the default selector")
        if not 0 <= study["calls"] <= DISCOVERY_CAP:
            raise ValueError("discovery budget mismatch")
        for stage, comparison in study["comparisons"].items():
            if len(comparison["traces"]) != SPLITS[stage]:
                raise ValueError("missing comparison task")
    schedules = _schedules(block, plan)
    if block["seal"] != _seal(_evidence(token, plan), schedules, plan):
        raise ValueError("test seal differs from the chosen selectors and budgets")
    limits = _prefixes(schedules)
    if not set(block["test"]) == limits.keys() <= block["selectors"].keys():
        raise ValueError("test selectors differ from the frozen comparison")
    for key, allowances in limits.items():
        for trace, allowance in zip(block["test"][key], allowances, strict=True):
            if not 0 < len(trace) <= allowance or len({event[0] for event in trace}) != len(trace):
                raise ValueError("invalid downstream search trace")
    if block["runs"] != [_outcome(block, spec) for spec in schedules]:
        raise ValueError("reported results disagree with measured evaluation traces")


def _power(plan: Design) -> Row:
    sensitivity = {
        str(sd): paired_power(
            len(plan.seeds), effect=EFFECT, sd=sd, alpha=ALPHA, comparisons=plan.family_size
        )
        for sd in protocol(plan)["analysis"]["sensitivity_sd"]
    }
    return {
        "n": len(plan.seeds),
        "minimum_n": sample_size(
            effect=EFFECT,
            sd=plan.planned_sd,
            alpha=ALPHA,
            power=POWER,
            comparisons=plan.family_size,
        ),
        "power": sensitivity[f"{plan.planned_sd:g}"],
        "power_by_sd": sensitivity,
    }


def _arm(rows: Sequence[Row]) -> Row:
    means = {
        key: fmean(r[key] for r in rows)
        for key in (
            "gain",
            "net",
            "cost_per_use",
            "history",
            "development",
            "qualification",
            "confirmation",
            "setup",
            "test_calls",
            "spent",
            "unused",
            "setup_failures",
            "test_failures",
            "zero_gain_tasks",
        )
    }
    return {**means, "n": len(rows), "reasons": dict(Counter(r["reason"] for r in rows))}


def _contrast(left: Sequence[Row], right: Sequence[Row], plan: Design) -> Row:
    deltas = [a["net"] - b["net"] for a, b in zip(left, right, strict=True)]
    effect = paired_effect(deltas, alpha=ALPHA, comparisons=plan.family_size)
    status = "positive" if effect.lower > 0 else "negative" if effect.upper < 0 else "inconclusive"
    return {
        **effect.to_dict(),
        "paired_sd": stdev(deltas),
        "status": status,
        "meaningful": effect.lower >= EFFECT,
    }


def _rounded(value: Any) -> Any:
    """Keep full precision in records and stabilize presentation across SciPy releases."""
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    return round(value, 10) if isinstance(value, float) else value


def _line(block: Row) -> bytes:
    return (
        json.dumps(block, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def summarize(blocks: Iterable[Row], plan: Design = PRIMARY) -> Row:
    """Each row in a paired comparison is a full independently trained experiment."""
    _freeze(plan)
    source = hashlib.sha256()
    groups: dict[tuple[str, str, int, str], list[Row]] = {}
    for token, block in zip(plan.tokens(), blocks, strict=True):
        _validate(block, token, plan)
        source.update(_line(block))
        for run in block["runs"]:
            key = (token[0], run["regime"], run["horizon"], run["arm"])
            groups.setdefault(key, []).append(run)
    settings: Row = {}
    for setting, regime, horizon in product(plan.settings, REGIMES, plan.horizons):
        rows = {arm: groups[setting, regime, horizon, arm] for arm in ARMS}
        settings.setdefault(setting, {}).setdefault(regime, {})[str(horizon)] = {
            "arms": {arm: _arm(group) for arm, group in rows.items()},
            "effects": {f"{a} vs {b}": _contrast(rows[a], rows[b], plan) for a, b in PAIRS},
        }
    return {
        "protocol_root": plan.root,
        "jsonl_sha256": source.hexdigest(),
        "blocks": len(plan.settings) * len(plan.seeds),
        "runs": sum(map(len, groups.values())),
        "power": _rounded(_power(plan)),
        "settings": _rounded(settings),
    }


def _json(path: Path, content: Row) -> None:
    path.write_text(
        json.dumps(content, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


def write(directory: Path, blocks: Iterable[Row], plan: Design = PRIMARY) -> Row:
    """Publish only a complete, reconciled study."""
    registration = _freeze(plan)
    prior = directory / "protocol.json"
    if prior.exists() and json.loads(prior.read_text(encoding="utf-8")) != registration:
        raise ValueError("choose a separate output directory for a different protocol")
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as tmp:
        staging = Path(tmp)
        _json(staging / "protocol.json", registration)

        def save() -> Iterator[Row]:
            with gzip.GzipFile(staging / "runs.jsonl.gz", "wb", compresslevel=6, mtime=0) as stream:
                for block in blocks:
                    stream.write(_line(block))
                    yield block

        summary = summarize(save(), plan)
        _json(staging / "summary.json", summary)
        for name in ("protocol.json", "runs.jsonl.gz", "summary.json"):
            (staging / name).replace(directory / name)
    return summary


def retained(directory: Path = DIRECTORY) -> Iterator[Row]:
    with gzip.open(directory / "runs.jsonl.gz", "rb") as stream:
        for line in stream:
            block = json.loads(line)
            if line != _line(block):
                raise ValueError("invalid record encoding")
            yield block


def measure(workers: int, plan: Design = PRIMARY) -> Iterator[Row]:
    _freeze(plan)
    simulate = partial(trial, plan=plan)
    if workers == 1:
        yield from map(simulate, plan.tokens())
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            yield from pool.map(simulate, plan.tokens())


def verify(
    directory: Path = DIRECTORY, *, plan: Design = PRIMARY, replay: bool = False, workers: int = 1
) -> Row:
    if json.loads((directory / "protocol.json").read_text(encoding="utf-8")) != _freeze(plan):
        raise ValueError("different study protocol")
    report = summarize(retained(directory), plan)
    if report != json.loads((directory / "summary.json").read_text(encoding="utf-8")):
        raise ValueError("stored records or summary changed")
    if replay:
        for token, saved, rerun in zip(
            plan.tokens(), retained(directory), measure(workers, plan), strict=True
        ):
            if _line(saved) != _line(rerun):
                raise ValueError(f"native replay mismatch at {token}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--followup", action="store_true", help="use the separate exploratory long-horizon protocol"
    )
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument(
        "--check", action="store_true", help="check retained observations and analysis"
    )
    parser.add_argument("--replay", action="store_true", help="also repeat all native searches")
    args = parser.parse_args()
    if args.workers < 1 or (args.replay and not args.check):
        parser.error("use at least one worker and pass --replay together with --check")
    plan = FOLLOWUP if args.followup else PRIMARY
    directory = args.output or (DIRECTORY / "followup" if args.followup else DIRECTORY)
    report = (
        verify(directory, plan=plan, replay=args.replay, workers=args.workers)
        if args.check
        else write(directory, measure(args.workers, plan), plan)
    )
    print(json.dumps({k: v for k, v in report.items() if k != "settings"}, indent=2))


if __name__ == "__main__":
    main()
