"""A development-only search followed by independent frozen comparisons."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ..discovery import DiscoveryLibrary
from ..identity import FrozenMap, digest
from ..recursion import SelectorProblem, optimize_selector
from ..resources import Budget, BudgetExceeded
from ..rsi import RSIResult
from ..search import Strategy, Trial, characterize, pareto, search
from . import adaptation
from .calibration import CalibratedEvaluator
from .contracts import Config, Result
from .qualification import Survey, govern

if TYPE_CHECKING:
    from ..lifecycle import Lifecycle


def _selector(survey: Survey, initial: Config, available: int) -> FrozenMap:
    journal = survey.journal
    request = survey.request
    if "recursion" not in journal.state:
        result: dict[str, Any] = {"selector": initial, "levels": [], "stop_reason": "disabled"}
        if request.recursive:
            result["stop_reason"] = "insufficient-budget-or-independent-problems"
            # Use the first member of each independent development family.
            # The final protected cohorts never reach a selector experiment.
            groups = request.groups(request.development)
            independent = list(dict.fromkeys(groups))
            examples = (
                [request.development[groups.index(k)] for k in independent]
                if groups
                else list(request.development)
            )
            if request.contextual is not None:
                result = adaptation.select(survey, initial, available, examples)
            elif available and len(examples) >= 3 and request.search == "adaptive":
                account = journal.ledger.child("recursion", Budget(evaluations=available))
                tasks = []
                for i, case in enumerate(examples):

                    def evaluate(config: Config, case: Any = case) -> tuple[float, ...]:
                        row = survey.sample(config, case, account, development=True)
                        return request.objective.scores([row])

                    base = survey.measure(journal.baseline, case, "development")
                    tasks.append(
                        SelectorProblem(
                            digest(case),
                            request.target.domain,
                            evaluate,
                            request.objective.scores([base]),
                            trials=request.recursion_policy.downstream_trials,
                            seed=request.seed + i,
                            gain_index=int(bool(request.objective.constraints)),
                            cost_weight=request.recursion_policy.cost_weight,
                        )
                    )
                study = optimize_selector(
                    tasks[:-2],
                    tasks[-2:],
                    initial=initial,
                    policy=request.recursion_policy,
                    ledger=account,
                    seed=request.seed,
                )
                result = {
                    "selector": study.selector,
                    "levels": study.levels,
                    "stop_reason": study.stop_reason,
                    "cumulative_gain": study.cumulative_gain,
                }
            elif request.search != "adaptive":
                result["stop_reason"] = "fixed-search"
        result["method_source"] = journal.state.get("method_source")
        journal.state["recursion"] = result
        journal.save()
    return FrozenMap(journal.state["recursion"])


def _trial(row: Mapping[str, Any]) -> Trial:
    return Trial(
        FrozenMap(row["config"]),
        tuple(row["scores"]),
        row["strategy"],
        row["seed"],
        row["reward"],
        FrozenMap(row["forecast"]),
        FrozenMap(row["dimensions"]),
        FrozenMap(row.get("provenance", {})),
    )


def _development(
    survey: Survey,
    library: DiscoveryLibrary,
    strategies: Mapping[str, Strategy],
    selector: Config,
    dependencies: Mapping[str, str],
) -> tuple[Trial, ...]:
    request = survey.request
    target = request.target
    journal = survey.journal
    account = journal.ledger
    state = journal.state
    if "trials" in state:
        return tuple(_trial(t) for t in state["trials"])
    plan = request.plan()
    selector = journal.selector(selector, request)
    if "source" not in state:
        proposal = None
        if request.transfer and request.contextual is None and plan["search_evaluations"] > 1:
            for entry in library.recommend(
                kind="configuration",
                family=target.family,
                features=characterize(target.domain),
                dependencies=dependencies,
            ):
                if entry.procedure != journal.baseline and journal.inherit(
                    entry.run_id, entry.root
                ):
                    proposal = {
                        "root": entry.root,
                        "config": entry.procedure,
                        "run_id": entry.run_id,
                    }
                    break
        state["source"] = proposal
        journal.save()
    journal.evidence.expose("development", "optimizer", purpose="development")
    account.charge(evaluations=1, operation_id="baseline")

    def evaluate(config: Config) -> tuple[float, ...]:
        return request.objective.scores(survey.cohort(config, "development"))

    baseline = evaluate(journal.baseline)
    if request.contextual is not None:
        state["learning"]["baseline"] = baseline
    info = _selector(survey, selector, plan["recursive_evaluations"])
    # Release unused recursive allowance while retaining all independent gates.
    if "available" not in state:
        available = account.remaining_evaluations - plan["reserved_evaluations"] + 1
        units = account.remaining_compute_units
        if request.contextual and units is not None:
            spare = int(units) - request.assessment_units
            available = min(available, spare // len(request.development))
            if available < (2 if request.automatic else 1):
                raise BudgetExceeded("insufficient compute for search and independent checks")
        state["available"] = available
        journal.save()
    allowance = state["available"]
    if request.contextual is not None:
        state["learning"]["allowance"] = allowance
        state["learning"]["context"] = adaptation._context(
            request, state["learning"]["scope"], allowance
        ).to_dict()
    methods = account.child("search", Budget(evaluations=allowance))
    exclude = [journal.baseline]
    trials = []
    if state["source"] is not None:
        source = state["source"]
        config = target.domain.validate(source["config"])
        methods.charge(evaluations=1, operation_id="transfer")
        scores = evaluate(config)
        axis = int(bool(request.objective.constraints))
        gain = scores[axis] - baseline[axis]
        trials.append(
            Trial(
                config,
                scores,
                "transfer",
                request.seed,
                gain,
                FrozenMap({"source": source["root"]}),
            )
        )
        exclude.append(config)
    result = search(
        target.domain,
        evaluate,
        ledger=methods,
        selector=info["selector"],
        family=target.family,
        strategy=request.search,
        strategies=strategies,
        checkpoint=journal.directory / "search.json",
        problem_id=state["identity"],
        baseline=baseline,
        seed=request.seed,
        exclude=exclude,
        max_trials=allowance - len(trials),
    )
    trials.extend(result.trials)
    state["trials"] = [t.to_dict() for t in trials]
    state["stop"] = result.stop_reason
    state["selector"] = _retained(result.selector)
    journal.save()
    return tuple(trials)


def _retained(selector: dict[str, Any]) -> dict[str, Any]:
    """Cap inherited programs. The search checkpoint still retains every trial."""
    programs = selector["programs"]
    if len(programs) > 16:
        histories = selector["history"]

        def gain(name: str) -> float:
            samples = [x for arms in histories.values() for x in arms.get(name, ())]
            return sum(samples) / (len(samples) + 1)

        for name in sorted(programs, key=lambda k: (gain(k), k))[:-16]:
            del programs[name]
            for arms in histories.values():
                arms.pop(name, None)
    return selector


def _rank(survey: Survey, trials: Sequence[Trial]) -> list[Trial]:
    request = survey.request
    eligible = [t for t in trials if not request.objective.constraints or t.scores[0] == 0]
    return sorted(eligible, key=lambda t: t.scores, reverse=True)


def run(
    survey: Survey,
    library: DiscoveryLibrary,
    lifecycle: Lifecycle,
    strategies: Mapping[str, Strategy],
    selector: Config,
) -> Result:
    request = survey.request
    journal = survey.journal
    goal = request.objective
    target = request.target
    dependencies = {
        "domain": target.domain.root,
        "objective": goal.root,
        "scorer": request.scorer,
        "binding": digest([request.group_key, request.calibration, target.dependencies]),
    }
    trials = _development(survey, library, strategies, selector, dependencies)
    ranked = _rank(survey, trials)
    best = ranked[0].config if ranked else None
    assessed = None
    reason = "no-eligible-proposal"
    verification: dict[str, Any] = {}
    comparisons: dict[str, Any] = {}
    native = None
    uncertain = []
    if best is not None:
        assessed = best
        if request.validation:
            comparisons["validation"] = survey.compare(best, "validation")
        if request.validation and not comparisons["validation"]["accepted"]:
            reason = "validation-rejected"
        elif request.automatic and len(ranked) < 2:
            reason = "insufficient-competing-hypotheses"
        elif request.automatic:
            native, report = govern(survey, tuple(t.config for t in ranked[:2]))
            verification = report.to_dict()
            reason = native.disposition
            if isinstance(native.native, RSIResult):
                assessed = FrozenMap(native.native.request.candidate.snapshot.state)
                if native.native.governance.forward_shadow is not None:
                    comparisons["qualification"] = goal.compare(
                        [
                            survey.measure(journal.baseline, c, "forward-shadow")
                            for c in request.qualification
                        ],
                        [
                            survey.measure(assessed, c, "forward-shadow")
                            for c in request.qualification
                        ],
                        comparisons=2,
                        groups=request.groups(request.qualification),
                    )
            if native.adopted:
                # The isolated native store is never a serving pointer.
                if request.validation and assessed != best:
                    reason = "unvalidated-alternate"
                else:
                    lifecycle.adopt(
                        target.name,
                        expected=journal.baseline,
                        expected_head=journal.state["head"],
                        context=journal.state["context"],
                        configuration=assessed,
                        result=native,
                        authorized=True,
                        dependencies=target.dependencies,
                    )
                    if not request.verification:
                        uncertain.append("Verification repeated the qualification cases")
        else:
            comparisons["qualification"] = survey.compare(best, "qualification")
            reason = "qualified" if comparisons["qualification"]["accepted"] else "rejected"
    independent = comparisons.get("qualification")
    gain = None
    if independent:
        gain = independent["metrics"][goal.priorities[0]]["mean"]
    else:
        uncertain.append("No independent qualification was established")
    if reason != "verified":
        uncertain.append("No new active revision")
    discoveries = []
    if assessed is not None:
        entry = library.record(
            kind="configuration",
            family=target.family,
            procedure=assessed,
            gain=gain,
            run_id=journal.run_id,
            features=characterize(target.domain),
            dependencies=dependencies,
            description=goal.description,
            limitations=("Measured on the recorded cases only",),
            evidence=() if native is None else (native.native.ref,),
            failure=None if reason in ("verified", "qualified") else reason,
        )
        discoveries.append(entry.root)
    source = journal.state.get("source")
    if source:
        discoveries.append(source["root"])
        transferred = trials[0]
        if transferred.config != assessed:
            # A losing transfer is still new evidence. Do not keep proposing
            # a harmful configuration simply because a different method won.
            transfer = library.replicate(
                library.get(source["root"]),
                family=target.family,
                run_id=journal.run_id,
                features=characterize(target.domain),
                dependencies=dependencies,
                gain=transferred.reward,
                cost=1.0,
                failure="protected failure"
                if goal.constraints and transferred.scores[0] < 0
                else None,
            )
            discoveries.append(transfer.root)
    active = lifecycle.active(target.name)
    result = Result(
        journal.run_id,
        reason,
        assessed,
        FrozenMap(comparisons),
        tuple(FrozenMap(t.to_dict()) for t in trials),
        tuple(discoveries),
        tuple(dict.fromkeys(t.strategy for t in trials)),
        FrozenMap(journal.ledger.usage),
        tuple(
            t.config
            for t in trials
            if t.config != assessed or reason not in ("verified", "qualified")
        ),
        FrozenMap(verification),
        tuple(uncertain),
        tuple(t.config for t in pareto(ranked)),
        FrozenMap(journal.state["recursion"]),
        FrozenMap(journal.evidence.to_dict()),
        active,
        native.native.root if native else None,
        FrozenMap(survey.evaluator.result.to_dict())
        if isinstance(survey.evaluator, CalibratedEvaluator)
        else None,
    )
    return journal.finish(result)
