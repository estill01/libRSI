"""A development-only search followed by independent frozen comparisons."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ..discovery import Discovery, DiscoveryLibrary
from ..discovery.retrieval import consolidate
from ..errors import MeasurementStorageError
from ..identity import FrozenMap, digest
from ..lifecycle import Lifecycle, RequalificationRequired
from ..recursion import SelectorProblem, _TargetSearch, optimize_selector
from ..resources import Budget, BudgetExceeded
from ..rsi import RSIResult
from ..search import Grid, Proposal, SearchContext, Strategy, Trial, characterize, pareto, search
from . import adaptation
from .calibration import CalibratedEvaluator
from .contracts import Config, Result
from .impact import verify_impact
from .journal import Journal
from .qualification import Survey, govern
from .ranking import Development, ordinal


class _UnsupportedTrial(Exception):
    """A registered proposal cannot participate in an equal-allowance trial."""


@dataclass(frozen=True)
class _TrialStrategy:
    method: Strategy

    def propose(self, context: SearchContext) -> Config | Proposal | None:
        before = context.ledger.usage["evaluations"]
        try:
            proposal = self.method.propose(context)
        except NotImplementedError as exc:
            raise _UnsupportedTrial from exc
        if context.ledger.usage["evaluations"] != before:
            # Keep the charge, but do not compare a nested optimizer with a
            # different number of target evaluations in its matched arm.
            raise _UnsupportedTrial
        return proposal


def _selector(
    survey: Survey,
    initial: FrozenMap,
    available: int,
    strategies: Mapping[str, Strategy],
    exclude: tuple[FrozenMap, ...],
) -> FrozenMap:
    journal = survey.journal
    request = survey.request
    if "recursion" not in journal.state:
        result: dict[str, Any] = {"selector": initial, "levels": [], "stop_reason": "disabled"}
        if request.recursive:
            protocol = journal.state.get("selector_search_v1")
            target = None
            if protocol is not None:
                target = _TargetSearch(
                    request.target.family,
                    initial,
                    exclude,
                    tuple(
                        (name, method if isinstance(method, Grid) else _TrialStrategy(method))
                        for name, method in strategies.items()
                    ),
                )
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
                result = adaptation.select(survey, initial, available, examples, target)
            elif (protocol and protocol.get("started")) or journal.state.get(
                "legacy_selector_started_v1"
            ):
                result.update(
                    stop_reason="interrupted-comparison",
                    cost=journal.ledger.child("recursion").usage["evaluations"],
                )
            elif available and len(examples) >= 3 and request.search == "adaptive":
                account = journal.ledger.child("recursion", Budget(evaluations=available))
                tasks = []
                for i, case in enumerate(examples):
                    base = survey.measure(journal.baseline, case, "development")

                    def evaluate(
                        config: Config, case: Any = case, before: FrozenMap = base
                    ) -> tuple[float, ...]:
                        journal.issue("recursion", digest(["recursion", config, case]))
                        try:
                            row = survey.sample(config, case, account, development=True)
                        finally:
                            # Selector observations have no reusable case row.
                            # Persist their final bill before taking another step.
                            journal.save()
                        return survey.selector_scores(before, row)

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
                            _target=target,
                        )
                    )
                if protocol is not None:
                    protocol["started"] = True
                else:
                    # Freeze the old portfolio rule and still fence reopening
                    # its partly exposed panel after an upgraded dispatch.
                    journal.state["legacy_selector_started_v1"] = True
                journal.save()
                try:
                    study = optimize_selector(
                        tasks[:-2],
                        tasks[-2:],
                        initial=initial,
                        policy=request.recursion_policy,
                        ledger=account,
                        seed=request.seed,
                    )
                except _UnsupportedTrial:
                    result.update(
                        stop_reason="unsupported-strategy",
                        cost=account.usage["evaluations"],
                    )
                else:
                    result.update(
                        selector=study.selector,
                        levels=study.levels,
                        stop_reason=study.stop_reason,
                        cumulative_gain=study.cumulative_gain,
                    )
            elif request.search != "adaptive":
                result["stop_reason"] = "fixed-search"
            if target:
                result["target_search"] = target.identity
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


def _consolidation(
    journal: Journal, entry: Discovery, history: Sequence[Discovery], lifecycle: Lifecycle
) -> dict[str, Any] | None:
    """One representative per procedure. Additional records can only withhold it."""
    histories: dict[str, tuple[FrozenMap, ...]] = {}
    owner = journal.discovery_owner(entry, lifecycle, histories)
    if owner is None:
        return None
    # inherit() fences this donor's entire history. Never borrow support from
    # an independent target whose cases have not been reserved for this run.
    matched = []
    procedure, requirements = entry.procedure_id, digest(entry.requirements)
    for row in history:
        if (
            row.context != entry.context
            or row.dependencies != entry.dependencies
            or row.procedure_id != procedure
            or digest(row.requirements) != requirements
        ):
            continue
        target = (
            owner if row.root == entry.root else journal.discovery_owner(row, lifecycle, histories)
        )
        if target == owner and row.family == entry.family:
            matched.append(row)
        elif target == journal.name and not row.promising:
            # An unrelated donor's more recent success in the same family
            # cannot supersede a contrary measurement by this recipient.
            return None
    if not matched:
        return None
    (summary,) = consolidate(matched)
    if (
        entry.root not in summary.sources
        or summary.failures
        or summary.unresolved
        or summary.overlapping
    ):
        return None
    return {"records": len(summary.sources), "commitment": digest(summary.sources)}


def _check_transfer(journal: Journal, library: DiscoveryLibrary, lifecycle: Lifecycle) -> bool:
    """Recheck frozen evidence. Return true only for an already committed publication."""
    source = journal.state.get("source")
    if not source:
        return False
    current = lifecycle.history(journal.name)[-1]
    if (
        current["kind"] == "adopted"
        and current["previous"] == journal.state["head"]
        and current["pass_id"] == journal.run_id
        and journal.state["request"]["adoption"] == "automatic_if_qualified"
        and (
            "consolidation_v1" not in journal.state
            or current["native_root"] == journal.state["consolidation_v1"].get("native_root")
        )
    ):
        # Finish a publication committed before interruption. A preexisting
        # direct adoption can have the same pass ID as this new investigation.
        return True
    if current["root"] != journal.state["head"]:
        raise RequalificationRequired("the transfer target changed during investigation")
    history = library.history()
    entry = next((row for row in history if row.root == source["root"]), None)
    if entry is None:
        raise RequalificationRequired("the transfer source was invalidated")
    if (
        entry.run_id != source["run_id"]
        or digest(entry.procedure) != digest(source["config"])
        or journal.transfer_source(entry, lifecycle) is None
        or (
            "consolidation_v1" in journal.state
            and _consolidation(journal, entry, history, lifecycle) != source["consolidation"]
        )
    ):
        raise RequalificationRequired("the transfer source is no longer eligible")
    return False


def _development(
    survey: Survey,
    library: DiscoveryLibrary,
    lifecycle: Lifecycle,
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
                if digest(entry.procedure) == digest(journal.baseline):
                    continue
                summary = None
                if "consolidation_v1" in state:
                    summary = _consolidation(journal, entry, library.history(), lifecycle)
                    if summary is None:
                        state["consolidation_v1"]["withheld"] += 1
                        continue
                if journal.inherit(entry, lifecycle):
                    proposal = {
                        "root": entry.root,
                        "config": entry.procedure,
                        "run_id": entry.run_id,
                    }
                    if summary is not None:
                        proposal["consolidation"] = summary
                    break
        state["source"] = proposal
        journal.save()
    journal.evidence.expose("development", "optimizer", purpose="development")
    account.charge(evaluations=1, operation_id="baseline")
    initial = survey.cohort(journal.baseline, "development")
    scoring = Development(survey, initial)
    baseline = scoring.score(journal.baseline, initial)
    losses = journal.secondary_losses

    def evaluate(config: Config) -> tuple[float, ...]:
        rows = survey.cohort(config, "development")
        raw = scoring.score(config, rows)
        if losses is not None and scoring.regresses(config, initial, rows):
            # Persist the actual scores before search checkpoints the fallback
            # utility. A retry must never confuse a protected loss with a tie.
            losses[digest(config)] = list(raw)
            journal.save()
            return baseline
        return raw

    if request.contextual is not None:
        state["learning"]["baseline"] = baseline
    source = state["source"]
    transfer = target.domain.validate(source["config"]) if source is not None else None
    exclude = (journal.baseline,) if transfer is None else (journal.baseline, transfer)
    info = _selector(survey, selector, plan["recursive_evaluations"], strategies, exclude)
    # Release unused recursive allowance while retaining all independent gates.
    if "available" not in state:
        available = account.remaining_evaluations - plan["reserved_evaluations"] + 1
        units = account.remaining_compute_units
        if units is not None:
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
    trials = []
    if transfer is not None:
        _check_transfer(journal, library, lifecycle)
        config = transfer
        methods.charge(evaluations=1, operation_id="transfer")
        scores = evaluate(config)
        _check_transfer(journal, library, lifecycle)
        axis = int(bool(request.objective.constraints))
        gain = scores[axis] - baseline[axis]
        forecast = {"source": source["root"]}
        if "consolidation" in source:
            forecast["consolidation"] = source["consolidation"]
        trials.append(
            Trial(
                config,
                scores,
                "transfer",
                request.seed,
                gain,
                FrozenMap(forecast),
            )
        )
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
    if losses:
        trials = [
            replace(t, scores=tuple(raw)) if (raw := losses.get(digest(t.config))) else t
            for t in trials
        ]
    state["trials"] = [scoring.record(t) for t in trials]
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


def _recover_mix(survey: Survey, trials: tuple[Trial, ...]) -> tuple[Trial, ...]:
    """Finish interrupted frequency checks using only paid development samples."""
    journal = survey.journal
    state = journal.state
    losses = journal.secondary_losses
    if losses is None:
        raise MeasurementStorageError("missing development loss register")
    restored = list(trials)
    scoring = None
    for index, (trial, row) in enumerate(zip(trials, state["trials"], strict=True)):
        # Older runs could omit the comparison for choices equal under Python
        # but distinct in the search space. They stopped before qualification.
        if "request_mix" not in row:
            if scoring is None:
                initial = []
                for case in survey.request.development:
                    sample = journal.measurement(digest(["development", journal.baseline, case]))
                    if sample is None:
                        raise MeasurementStorageError("missing development baseline observation")
                    initial.append(sample)
                scoring = Development(survey, initial)
            rebuilt = scoring.record(trial)
            if "request_mix" not in rebuilt:
                raise MeasurementStorageError("missing development request mix")
            row["request_mix"] = rebuilt["request_mix"]
        if row["request_mix"]["accepted"]:
            continue
        key = digest(trial.config)
        if key not in losses:
            # An older search checkpoint may already have rewarded this loss.
            # Retain that observation but deny it finalist and transfer credit.
            losses[key] = list(trial.scores)
            row["prior_search_reward"] = trial.reward
            row["reward"] = 0.0
            restored[index] = replace(trial, reward=0.0)
            for field in ("history", "programs"):
                state["selector"][field] = state["starting_selector"].get(field, {})
    return tuple(restored)


def _check_verification(survey: Survey, candidate: Config) -> None:
    """Recheck raw evidence before publishing a possibly resumed native decision."""
    request = survey.request
    if not request.objective.constraints:
        return
    # Earlier native reports could assign the baseline's zero violations to
    # a distinct candidate. Read the actual rows without calling the host.
    for case in request.verification or request.qualification:
        row = survey.journal.measurement(digest(["verification", candidate, case]))
        if row is None:
            raise MeasurementStorageError("missing sealed verification measurement")
        if request.objective.violations(row):
            raise RequalificationRequired("saved verification violates a protected constraint")


def _finalists(survey: Survey, trials: Sequence[Trial]) -> tuple[list[Trial], FrozenMap | None]:
    """Keep the development frontier separate from direct adjudication."""
    request = survey.request
    losses = survey.journal.secondary_losses
    feasible = sorted(
        (t for t in trials if not request.objective.constraints or t.scores[0] == 0),
        key=lambda t: t.scores,
        reverse=True,
    )
    eligible = [t for t in feasible if not losses or digest(t.config) not in losses]
    if eligible:
        return eligible, eligible[0].config
    # When the primary is a proxy and every feasible option lost on a
    # secondary metric, the owner may have supplied a separate direct
    # validation panel. Freeze just one option before opening that panel.
    # It still has zero development credit and cannot enter automatic use.
    if (
        feasible
        and isinstance(survey.evaluator, CalibratedEvaluator)
        and request.validation
        and not request.automatic
    ):
        return [], feasible[0].config
    return [], None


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
    _check_transfer(journal, library, lifecycle)
    dependencies = {
        "domain": target.domain.root,
        "objective": goal.root,
        "scorer": request.scorer,
        "binding": digest([request.group_key, request.calibration, target.dependencies]),
    }
    if request.group_key is not None and "development_v2" in journal.state:
        dependencies["development"] = "equal-groups-v2"
    if request.frequencies:
        dependencies["frequency"] = "request-mix-v1"
    trials = _development(survey, library, lifecycle, strategies, selector, dependencies)
    _check_transfer(journal, library, lifecycle)
    if request.frequencies:
        trials = _recover_mix(survey, trials)
    ranked, best = _finalists(
        survey, ordinal(trials, journal.state["trials"], constrained=bool(goal.constraints))
    )
    assessed = None
    reason = "no-eligible-proposal"
    verification: dict[str, Any] = {}
    comparisons: dict[str, Any] = {}
    native = None
    uncertain = []
    if request.frequencies:
        uncertain.append("The request mix guard only describes the supplied frequency counts")
        if any(not r["request_mix"]["accepted"] for r in journal.state["trials"]):
            uncertain.append("A candidate harmed the observed development request mix")
        if any("prior_search_reward" in r for r in journal.state["trials"]):
            uncertain.append("A recovered request mix loss invalidated this run's selector update")
    if journal.state.get("consolidation_v1", {}).get("withheld"):
        uncertain.append("A transfer proposal lacked consistent consolidated donor evidence")
    if best is not None:
        if not ranked:
            uncertain.append("A secondary metric regressed during calibrated development")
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
                if request.validation and digest(assessed) != digest(best):
                    reason = "unvalidated-alternate"
                else:
                    _check_verification(survey, assessed)
                    guard = journal.state.get("consolidation_v1")
                    if guard is not None and journal.state.get("source"):
                        # Pin the independently verified decision before publication.
                        if (
                            guard.setdefault("native_root", native.native.root)
                            != native.native.root
                        ):
                            raise RequalificationRequired("the verified transfer decision changed")
                        journal.save()
                    _check_transfer(journal, library, lifecycle)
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
            if reason == "qualified" and request.impact is not None:
                verification = verify_impact(survey, best, request.impact)
                if not verification["accepted"]:
                    reason = "impact-hold"
                    uncertain.append("The candidate did not clear every independent impact check")
    independent = comparisons.get("qualification")
    gain = None
    if independent:
        gain = independent["metrics"][goal.priorities[0]]["mean"]
    else:
        uncertain.append("No independent qualification was established")
    if reason != "verified":
        uncertain.append("No new active revision")
    published = _check_transfer(journal, library, lifecycle)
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
    assessed_root = digest(assessed)
    if source:
        discoveries.append(source["root"])
        transferred = trials[0]
        if digest(transferred.config) != assessed_root:
            # A losing transfer is still new evidence. Do not keep proposing
            # a harmful configuration simply because a different method won.
            # After commit an archived source may provide lineage for the
            # original measurement, even if it is no longer eligible for reuse.
            history = library.history(include_invalid=published)
            parent = next((row for row in history if row.root == source["root"]), None)
            if parent is None:
                raise RequalificationRequired("missing original transfer record")
            transfer = library.replicate(
                parent,
                family=target.family,
                run_id=journal.run_id,
                features=characterize(target.domain),
                dependencies=dependencies,
                gain=transferred.reward,
                cost=1.0,
                failure="protected failure"
                if (goal.constraints and transferred.scores[0] < 0)
                or (
                    journal.secondary_losses
                    and digest(transferred.config) in journal.secondary_losses
                )
                else None,
            )
            discoveries.append(transfer.root)
    active = lifecycle.active(target.name)
    result = Result(
        journal.run_id,
        reason,
        assessed,
        FrozenMap(comparisons),
        tuple(FrozenMap(t) for t in journal.state["trials"]),
        tuple(discoveries),
        tuple(dict.fromkeys(t.strategy for t in trials)),
        FrozenMap(journal.ledger.usage),
        tuple(
            t.config
            for t in trials
            if digest(t.config) != assessed_root or reason not in ("verified", "qualified")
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
        pilot=FrozenMap(journal.state["pilot_work"]) if "pilot_work" in journal.state else None,
    )
    return journal.finish(result)
