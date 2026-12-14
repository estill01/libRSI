# Testing a learned search selector

Use `optimize_contextual` when a change to the search process might pay for itself over many future investigations. It compares actual downstream searches on independent problems. Its output is an investigation-local recommendation. Publishing a serving change requires the host's separate authorization and verification path.

## A complete finite example

A reward lies at a corner of a discrete space. Eight previous searches recorded their successes and misses. The next study screens a revision on two fresh tasks and tests one frozen finalist on two more panels of three tasks each. This is a controlled illustration of the mechanics on a deterministic example. It makes no claim about the prevalence of such tasks in production.

```python
from librsi.contextual import ReuseEconomics, optimize_contextual
from librsi.experimental import EvidenceLedger
from librsi.recursion import SelectorProblem
from librsi.resources import Budget, Ledger
from librsi.search import Space, search
from librsi.strategy_memory import StrategyMemory

space = Space({"x": list(range(64))})

def problem(name, seed):
    def evaluate(config):
        return (float(config["x"] == 0),)
    return SelectorProblem(name, space, evaluate, (0.0,), trials=3, seed=seed)

ledger = Ledger(Budget(evaluations=77))
memory = StrategyMemory()
for method in ("grid", "random"):
    for i in range(4):
        task = problem(f"{method}-{i}", i)
        result = search(
            task.space, task.evaluate, strategy=method, ledger=ledger,
            baseline=task.baseline, seed=task.seed, max_trials=task.trials,
        )
        memory.observe(task, result.trials, selector=result.selector)

panel = [problem(f"new-{i}", i) for i in range(8)]
proposals = memory.propose(panel[0], limit=1)
evidence = EvidenceLedger()
study = optimize_contextual(
    panel[:2], panel[2:5], panel[5:],
    proposals=proposals, ledger=ledger, evidence=evidence, reserve_evaluations=5,
    economics=ReuseEconomics(
        uses_per_period=200, periods=2, value_per_unit=1, cost_per_evaluation=1,
    ),
)
assert memory.total_cost == 24
assert study.qualified and study.cost == 48
assert ledger.remaining_evaluations == 5
assert study.confirmation["effect"]["lower"] == 1
assert study.cumulative_gain == 1
```

The original 24 evaluations remain on the ledger. The screening costs 12 and each protected comparison costs 18. Five evaluations remain available for the caller's target. The observed utility change is one unit per future search on this fixture. Adding the screening and confirmation effects would triple-count the same intervention.

## Deciding whether to spend

Supply versioned proposals from `StrategyMemory.propose`. The semantic `family`, `version` and public `features` must match the task context. Pass the same `native_family` at proposal, comparison and downstream execution. Native `search` and `evaluate_selector` call this field `family`. It defaults to the empty string. A mismatch can otherwise place learned rewards under an inactive history key.

The historical estimate uses comparable task-level utility contrasts including failures. A minimum of three independent contrasts supports the default forecast. The screen uses a lower Student bound with a correction for the number of distinct candidate selectors. These are planning assumptions about the comparability of tasks and variability of the estimated mean. They are separate from the two fresh comparisons. The recorded success probability is diagnostic. Multiplying it by the unconditional historical gain again would penalize failures twice.

When a host explicitly supplies `prior_gain`, that assumption replaces the historical bound for the spending decision. It must describe **unconditional net utility per future downstream search**, including unsuccessful attempts. The forecast records `source="explicit-prior"` and retains any historical estimate alongside it. A prior can never qualify a revision. Without a credible estimate or the conversion from utility to value, leave the prior absent and accept the refusal.

* Future uses occur at the end of each period. Sum `uses_per_period / (1 + discount_rate) ** t` for periods 1 through `periods`. Scale the estimated gain by this sum and by `value_per_unit`. Reduce positive benefits by the fraction `risk`.
* For K funded revisions, the maximum bill covers K + 1 development arms and two arms on both independent panels. A task's maximum includes nested searches. The gate prices these evaluations at `cost_per_evaluation` and adds the prospective `fixed_cost` once. Quote all incremental expenses in one value unit. A task's own `cost_weight` measures changes in the running cost of a future search. The historical acquisition bill is already sunk.
* Rank proposals by their frozen forecasts. Include each additional candidate only if its anticipated benefit exceeds the cost of the complete enlarged comparison. The least favorable admitted forecast supplies the reported expected net. No benefit is added across candidates or recursion depths. Too little budget for the comparison plus the requested reserve stops before the first downstream evaluation.

`study.forecast` records support, uncertainty, assumptions, evaluation ceiling and expected net. `study.cost` records evaluations actually charged, even on failed attempts. `study.effort_cost` values those evaluations and the fixed overhead when the study runs. A price forecast is only as credible as the host's estimates of workload mix, expected reuse and costs.

## Independence, failures and recovery

Every split needs at least two tasks. Match by workload, seed and evaluation ceiling within each comparison. Workloads may stop early and retain their actual costs. Separate tasks must have distinct versioned identities across the three splits and the training evidence, including nested task identities. Derive proposals using public development metadata only. The host must ensure those identities correspond to independent workloads and comparable score units.

Only development utility selects a finalist. It must exceed the incumbent by more than `minimum_gain`. A paired Student interval on downstream utility differences must have a lower bound strictly above that threshold in qualification and again in confirmation. Each gate receives half the supplied error budget. This model assumes independent, approximately normal task differences. Small samples and identical observed differences warrant particular caution when extrapolating to other tasks. A failed gate ends the comparison. It cannot choose an alternate revision. The confirmation evaluator stays unopened until qualification passes.

On refusal, `study.selector` is the incumbent. Inspect `stop_reason`, `failure`, and the stage reports. Each opened stage records its sealed candidate identities, costs, paired observations and task seeds. The contributing training IDs and revision roots are in `study.plan`. Preserve `study.to_dict()` with `study.root` in trusted storage. Reuse the saved recommendation only under matching task, version and authorization bindings.

For standalone use, retain the supplied evidence ledger across studies. Restore it with `EvidenceLedger.from_dict(study.evidence)`. The ledger conservatively reserves all panels when paid work begins, including a panel never opened after an early stop. Persist the registered identities and outstanding operations before invoking external systems. After an interrupted comparison, reconcile unresolved charges and use fresh tasks. Replaying the same held-out observations to select another candidate would invalidate the comparison.

For hosts that checkpoint the root ledger inside an evaluator, allocate a capped child ledger that already leaves the downstream allowance available and pass `reserve_evaluations=0`. An explicit positive reserve is an outstanding hold during the comparison. Such a ledger supports checkpoints between comparisons. The tests in the checkout's `tests/test_contextual_recursion.py` cover both approaches and cancellation.

For automatic checkpointing in a local profile, see [adaptive search](adaptive-search.md). The [matched study](contextual-study.md) reports results for different reuse horizons and for changes in task ordering.
