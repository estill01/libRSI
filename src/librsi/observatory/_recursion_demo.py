"""Challenge a learned search selector against direct search and a shifted workload."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .contracts import Context, Demo, Outcome


def run(ctx: Context) -> Outcome:
    from librsi.contextual import ContextualStudy, ReuseEconomics, optimize_contextual
    from librsi.experimental import EvidenceLedger
    from librsi.recursion import FixedProbes, SelectorProblem
    from librsi.resources import Budget, Ledger
    from librsi.search import Space, search
    from librsi.strategy_memory import StrategyMemory

    ctx.checkpoint()
    ledger = Ledger(Budget(evaluations=200, model_calls=0, tokens=0, max_cost_usd=0))
    evidence = EvidenceLedger()
    space = Space({"slot": list(range(64))})
    first = FixedProbes(
        name="first", source="catalog-order/v1", space=space, configurations=[{"slot": 0}]
    )
    price = 0.1
    calls = 0

    def usage() -> dict[str, float]:
        observed = ledger.usage
        if calls != observed["evaluations"]:
            raise RuntimeError("Selector ledger and actual slot checks disagree.")
        return {k: v for k, v in observed.items() if k in DEMO.limits}

    def problem(name: str, seed: int, open_slot: int = 0) -> SelectorProblem:
        def evaluate(config: Mapping[str, Any]) -> tuple[float]:
            nonlocal calls
            ctx.checkpoint()
            calls += 1
            return (float(config["slot"] == open_slot),)

        return SelectorProblem(
            name, space, evaluate, (0.0,), trials=3, seed=seed, cost_weight=price
        )

    ctx.emit(
        "experiment",
        "Can libRSI learn a better way to search?",
        "Find an open delivery slot among 64 with up to three checks. Each success earns one unit. Each check costs 0.1.",
        source="search",
        evidence={"per_check_units": price, "direct_control": first.root},
    )
    history = StrategyMemory()
    for method in ("grid", "random"):
        successes = 0
        for seed in range(4):
            ctx.checkpoint()
            task = problem(f"{method}-{seed}", seed)
            result = search(
                task.space,
                task.evaluate,
                strategy=method,
                ledger=ledger,
                baseline=task.baseline,
                seed=task.seed,
                max_trials=task.trials,
            )
            history.observe(task, result.trials, selector=result.selector)
            successes += any(t.scores[0] > 0 for t in result.trials)
        ctx.emit(
            "stage",
            f"{method.title()} search found the slot on {successes} of 4 tasks",
            "Save all outcomes, including misses, as development experience.",
            source="StrategyMemory.observe",
            usage=usage(),
            evidence={"method": method, "tasks": 4, "successes": successes, "memory": history.root},
        )
    snapshot = ctx.workdir / "strategies.json"
    history.save(snapshot)
    ctx.emit(
        "checkpoint",
        "Saved experience from eight searches",
        "Start a new investigation from the saved record. Keep the earlier checks on the bill.",
        source="StrategyMemory.save",
        usage=usage(),
        evidence={"memory": history.root, "searches": len(history), "checks": history.total_cost},
    )
    retained = StrategyMemory.load(snapshot)
    if retained.root != history.root or retained.total_cost != calls:
        raise RuntimeError("The loaded selector history differs from the paid searches.")
    proposals = retained.propose(problem("new-catalog", 9), limit=1)
    if not proposals:
        raise RuntimeError("The matching search history produced no proposal.")
    revision = proposals[0]
    ctx.emit(
        "stage",
        "Reloaded history suggests changing how libRSI chooses a search",
        "Test the same frozen proposal against the current selector, then challenge it with simpler methods.",
        source="StrategyMemory.propose",
        usage=usage(),
        disposition="proposed",
        evidence={
            "loaded_memory": retained.root,
            "revision": revision.root,
            "historical_gain": revision.expected_gain,
            "support": revision.sample_count,
        },
    )

    def compare(
        name: str,
        offset: int,
        uses: int,
        *,
        controls: tuple[str | FixedProbes, ...] = (),
        shift: bool = False,
    ) -> ContextualStudy:
        ctx.checkpoint()
        # Separate task identities and seeds. The shift starts on qualification.
        tasks = [
            problem(f"{name}-{i}", offset + i, 63 if shift and i >= 2 else 0) for i in range(8)
        ]
        study = optimize_contextual(
            tasks[:2],
            tasks[2:5],
            tasks[5:],
            proposals=proposals,
            ledger=ledger,
            evidence=evidence,
            direct_controls=controls,
            economics=ReuseEconomics(
                uses_per_period=uses, periods=1, value_per_unit=1, cost_per_evaluation=price
            ),
        )
        if study.failure:
            raise RuntimeError("The selector evaluation failed.")
        return study

    def record(study: ContextualStudy) -> dict[str, Any]:
        return {
            "study": study.root,
            "revision": revision.root,
            "stop": study.stop_reason,
            "forecast_uses": study.forecast["discounted_uses"],
            "forecast_net": study.forecast["expected_net"],
            "max_checks": study.forecast["required_evaluations"],
            "checks": study.cost,
            "illustrative_cost": study.effort_cost,
            "opened": {
                stage: {"seal": panel["seal"], "checks": panel["cost"]}
                for stage, panel in (
                    ("development", study.development),
                    ("qualification", study.qualification),
                    ("confirmation", study.confirmation),
                )
                if panel is not None
            },
        }

    def sample(label: str, value: float, phase: str) -> dict[str, str | float]:
        return dict(
            label=label,
            metric="Learned policy advantage",
            value=value,
            unit="units/search",
            phase=phase,
            direction="max",
        )

    short = compare("short", 300, 1)
    if short.stop_reason != "not-worthwhile" or short.cost:
        raise RuntimeError("The one-use comparison should have been declined before opening tasks.")
    ctx.emit(
        "finding",
        "One future search cannot cover the comparison",
        f"The forecast is {short.forecast['expected_net']:+g} units. No new checks were charged.",
        source="optimize_contextual",
        usage=usage(),
        disposition="hold",
        evidence=record(short),
        next_step="Test the same proposal with 100 expected uses.",
    )
    familiar = compare("familiar", 10, 100)
    if not familiar.qualified or familiar.qualification is None or familiar.confirmation is None:
        raise RuntimeError("The synthetic selector comparison did not qualify.")
    ctx.emit(
        "finding",
        "The learned selector beat the current selector",
        f"Both fresh panels passed. The final gain was {familiar.cumulative_gain:+g} unit per search.",
        source="optimize_contextual",
        usage=usage(),
        disposition="qualified",
        evidence={
            **record(familiar),
            "qualification": familiar.qualification["effect"].to_dict(),
            "confirmation": familiar.confirmation["effect"].to_dict(),
        },
        sample=sample("Vs current", familiar.cumulative_gain, "qualification"),
        limitation="Only the current selector competed. Every task favored the first slot.",
        next_step="Add grid search and a single check of the first slot as direct alternatives.",
    )
    direct = compare("direct", 100, 100, controls=("grid", first))
    if direct.development is None or direct.stop_reason != "direct-control":
        raise RuntimeError("Direct controls did not reproduce the selector challenge.")
    contrasts = direct.development["direct_means"]
    if contrasts["first"] >= 0 or contrasts["grid"] != 0:
        raise RuntimeError("The evidence did not support the direct comparison.")
    ctx.emit(
        "finding",
        "A single direct check beat the learned policy",
        f"Grid search tied. The learned policy scored {contrasts['first']:+g} units per search "
        "against checking just the first slot. Stop before spending on held-out comparisons.",
        source="optimize_contextual",
        usage=usage(),
        disposition="rejected",
        evidence={**record(direct), "development_differences": contrasts.to_dict()},
        sample=sample("Vs one check", contrasts["first"], "candidate"),
        limitation="Direct alternatives competed only on development tasks.",
        next_step="Move the open slot to the end on the next qualification panel.",
    )
    shifted = compare("shift", 200, 100, shift=True)
    if shifted.qualification is None or shifted.stop_reason != "qualification-failed":
        raise RuntimeError("The changed workload did not trigger reassessment.")
    effect = shifted.qualification["effect"]
    ctx.emit(
        "finding",
        "The earlier advantage disappeared after the change",
        f"The selector gained {effect['mean']:+g} against the incumbent. Confirmation stayed closed.",
        source="optimize_contextual",
        usage=usage(),
        disposition="rejected",
        evidence={**record(shifted), "qualification": effect.to_dict()},
        sample=sample("After shift", effect["mean"], "qualification"),
        limitation="This is a deliberately shifted synthetic workload.",
        next_step="Retain the existing selector and both unsuccessful attempts.",
    )
    return Outcome(
        title="The learned policy failed the stronger tests",
        summary="The proposal beat the current selector, lost to a single check and failed "
        f"after a shift. The exercise used {calls} checks including history and failed attempts.",
        decision="hold",
        limitation="Tiny synthetic panels with an engineered advantage. General benefits remain unproven.",
        next_step="Compare directly on representative independent tasks before investing in recursion.",
        baseline="Current search selector",
        observed=f"Checking only the first slot beat the learned selector by "
        f"{-contrasts['first']:g} units per search on development tasks.",
        verified="Familiar tasks passed. Direct competition and changed conditions blocked reuse.",
        approved="No selector change",
        active="Original selector",
        usage=usage(),
        source="optimize_contextual",
        evidence={
            "memory": retained.root,
            "revision": revision.root,
            "history_checks": retained.total_cost,
            "total_units": round(calls * price, 2),
            "studies": [s.root for s in (short, familiar, direct, shifted)],
        },
    )


DEMO = Demo(
    key="recursion",
    title="Can search improve itself?",
    capability="Recursive improvement",
    summary="Reload past searches and challenge a learned strategy with a simpler alternative.",
    objective="Test whether changing how libRSI selects searches repays the extra work.",
    method="Learn from eight searches, run fresh comparisons and move the open delivery slot.",
    constraints=("Three checks per search", "Separate test panels", "Illustrative utility"),
    limits={"evaluations": 200, "model_calls": 0, "tokens": 0, "cost_usd": 0},
    workload="Synthetic delivery-slot searches with measured outcomes",
    run=run,
)
