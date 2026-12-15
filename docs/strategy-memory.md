# Learning a search selector from earlier tasks

`StrategyMemory` turns recorded development trials into candidate settings for libRSI’s adaptive search. A revision changes how future searches allocate trials across methods. It carries the incumbent settings, the proposed settings, the identities of contributing tasks and a historical utility estimate. Generating it does not evaluate the new problem or publish a revision.

## A small reproducible example

This deliberately favorable example uses a catalog where an early entry works well. Each search gets three trials. The history includes four grid searches and four unsuccessful random searches. Acquisition consumes 24 evaluations. Both subsequent searches together consume six more.

```python
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from librsi.recursion import SelectorProblem, evaluate_selector
from librsi.resources import Budget, Ledger
from librsi.search import Space, search
from librsi.strategy_memory import StrategyMemory

space = Space({"x": list(range(64))})
ledger = Ledger(Budget(evaluations=30))
memory = StrategyMemory()
prototype = SelectorProblem(
    "catalog", space, lambda point: (float(point["x"] == 0),), (0.0,), trials=3
)
scope = {"family": "catalog", "version": "scorer-v1"}

for method in ("grid", "random"):
    for seed in range(4):
        task = replace(prototype, name=f"{method}-{seed}", seed=seed)
        result = search(
            task.space, task.evaluate, ledger=ledger, strategy=method,
            seed=task.seed, max_trials=task.trials, baseline=task.baseline,
        )
        memory.observe(task, result.trials, selector=result.selector, **scope)

assert memory.total_cost == ledger.usage["evaluations"] == 24
target = replace(prototype, name="new-development-task", seed=9)
revision, = memory.propose(target, limit=1, **scope)
before = evaluate_selector(revision.initial, target, ledger=ledger)
after = evaluate_selector(revision.selector, target, ledger=ledger)
assert before["cost"] == after["cost"] == 3
assert before["utility"] == 0 and after["utility"] == 1

with TemporaryDirectory() as directory:
    path = Path(directory) / "memory.json"
    memory.save(path)
    restored = StrategyMemory.load(path)
    assert restored.root == memory.root
    assert restored.propose(target, limit=1, **scope) == (revision,)
```

The example establishes how the history can change the first method selected under a fixed allowance. A catalog with a different ordering can reverse that result. Repeated simulations on one synthetic objective are useful for testing mechanics. A claim of genuine transfer needs independent representative problems.

## Choose the scope before measuring

| Input | Purpose |
| --- | --- |
| `problem.name` | Stable identity of one versioned workload. A lifted task also carries its child task identities. |
| `family` | The host’s semantic grouping of related tasks. Keep unrelated applications in separate families. |
| `version` | Compatibility boundary for objective, metric units, scoring code, references and other dependencies. |
| `features` | Optional predeclared metadata that must match exactly. Never derive it from unseen outcomes. |
| `native_family` | Namespace used by native search for its empirical history. Match the actual `search(..., family=...)` value. Its default is the empty string. |
| `evidence_ids` | Stable identifiers supplied to `observe` for source cases, groups or receipts. Include them when tasks share upstream data. |

Task characterization uses dimension types, choice sizes, grid cardinalities, conditional and structural parameters, score-vector shape, protected prefix length, search depth, trial budget and cost weight. Dimension names and concrete parameter values can differ. Structural or scoring mismatches exclude a task. A greater than fourfold difference in any corresponding cardinality or trial budget excludes it as well. Smaller scale differences discount the prior according to the mean absolute log ratio. Call `TaskContext.from_problem(...).relatedness(other)` to inspect that weight.

`propose` removes the target identity, its children and any identities listed in `exclude` before fitting. It returns an empty tuple if there are fewer than two matching tasks or no supported method has positive credit. Similar shapes alone cannot establish that two objectives behave alike. Supply meaningful family and version boundaries, then qualify the proposed changes independently.

## Record successes, costs and failures

Pass native `Trial` objects or their `to_dict()` records. Use the post-search selector to identify any generated hybrid programs. The memory rebuilds method rewards from measured scores. It ignores incoming reward claims and inherited reward histories. A violation of a protected score prefix earns zero credit. A configuration transferred from earlier work consumes budget without earning credit as a new search method.

The default cost is the number of observed trials. Supply the inclusive evaluation count in `cost` when work includes failed attempts, retries or nested search. If a provider fails before returning usable trials, call `memory.observe(problem, (), failed=True, failed_strategy="grid", cost=1)` with the actual method and charge. Omit `failed_strategy` when the failure cannot be attributed. A failed run receives zero gain even if partial scores arrived. Unattributed failures contribute cost and reduce overall confidence without inventing a method outcome.

A replay of the same record is idempotent. Conflicting versions of one task, repeated configurations within a search, duplicate trajectories, overlapping evidence identifiers and explicitly marked protected splits are rejected. The host must authenticate data sources and label development work correctly. The memory cannot detect a concealed relationship between independently named inputs.

## Understand the proposal and forecast

Each task supplies one bounded mean improvement per observed method. Non-improving attempts contribute zeros. The prior discounts extra evaluation cost and weaker relatedness. Large histories are compressed to at most 128 values per method using all matching tasks. An early failure remains represented even when subsequent tasks succeed. Only observed, validated hybrid programs with positive credit may enter the learned program set.

The selector varies transfer strength, exploration, patience and diversity according to reliability, the number of observations, where progress occurred and how often trials stalled. Up to three distinct proposals trade concentration on past successes against exploration. The native selector still updates its estimates from the new search.

`expected_gain` compares the proposed first method with the incumbent first method in historical task utility units. For separate single-method searches with an equal trial cap, utility is the best feasible gain over baseline less evaluation cost times the registered cost weight. For a mixed search, the estimate compares the same number of observed attempts by each method within that task. Single-method groups contribute the smaller of the two independent task counts and the sum of their sample variances. A mixed task contributes one paired contrast. The success probability uses one positive and one negative prior observation.

These estimates are observational. Search order, different task difficulty and earlier selection decisions can bias them. They cannot isolate the effect of every changed setting. A missing incumbent contrast gives zero estimated benefit and zero support. Pass proposals to `librsi.contextual.optimize_contextual` with the same context, explicit prospective economics and separate development, qualification and confirmation tasks. Historical acquisition cost is already incurred. Keep it visible when comparing total costs across approaches.

## Replay and storage

`StrategyMemory`, `TaskContext` and `SelectorRevision` each expose `to_dict()`, `from_dict()` and a versioned content digest named `root`. Snapshots retain reduced method outcomes, costs, context, program definitions and source fingerprints. They omit evaluator code and raw input configurations. Save from one coordinated writer. File replacement is atomic, and readers verify the snapshot before reconstructing it. Checksums detect accidental changes. Protect the snapshot and its provenance with the host’s access controls.

## Large measurements and old histories

Keep large counts as integers from the evaluator onward. A one-unit
difference near 10¹⁸ can look 128 times larger after conversion to a
floating-point number. An excessive forecast can then admit a study that
has no plausible way to cover its costs.

Where needed, `ratios` on a sample and `forecast_ratios` on revision
evidence preserve a reduced numerator and denominator. The
[contextual comparison](contextual-recursion.md) uses these values before
display rounding, including at the repayment threshold. An exact lower
limit of 10¹⁸ + 0.75 can pay a 10¹⁸ invoice even when both display as 10¹⁸.
Student interval widths and discounts remain numerical estimates.

Earlier snapshots remain readable. A relevant floating-point gain at or
above 2⁵³ without the information needed to verify precision prevents a
supported forecast. Such history can still suggest settings. Small gains
already rounded during subtraction and previously exported proposals
cannot reliably be identified from their values alone. Reconstruct any
affected history from the original scores before using it for admission.
An explicit host prior remains a separate assumption.
