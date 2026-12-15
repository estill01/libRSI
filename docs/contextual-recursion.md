# Testing a learned search selector

Use `optimize_contextual` when a change to the search process might pay for itself over many future investigations. It compares actual downstream searches on independent problems. Its output is an investigation-local recommendation. Publishing a serving change requires the host's separate authorization and verification path.

For `optimize_selector` studies, see [how to price probes and handle exact ties](selector-thresholds.md) before deciding whether to open held-out tasks.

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

## Require a stronger direct comparison

A selector that learns to try the first item might be no better than
trying that item directly. The [512-use reanalysis](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/direct-results.md)
found exactly this limitation. If you have a plausible direct method,
include it before collecting outcomes.

For a second illustration using the objects from the example above, give
a **separate** ledger enough budget for the larger comparison. The new
names and seeds illustrate a separate panel in the same toy model. Keep
the earlier exposure record.

```python
fresh = [problem(f"direct-{i}", i + 100) for i in range(8)]
guarded = optimize_contextual(
    fresh[:2], fresh[2:5], fresh[5:],
    proposals=proposals, ledger=Ledger(Budget(evaluations=96)),
    evidence=evidence, direct_controls=("grid", "ordered"),
    economics=ReuseEconomics(
        uses_per_period=200, periods=2, value_per_unit=1, cost_per_evaluation=1,
    ),
)
assert guarded.forecast["required_evaluations"] == 96
assert guarded.stop_reason == "direct-control"
assert guarded.cost == 24 and guarded.qualification is None
assert guarded.development["direct_means"]["grid"] == 0
```

In a persistent profile use `ContextualPolicy(economics=..., direct_controls=("grid",))`.
The same methods are available to `librsi.recursion.evaluate_direct`.
The built-in controls are `grid`, `random`, `local`, `evolution` and `ordered`.
You can also [test a fixed list of probes](#test-a-fixed-list-of-probes).
Use `ordered` on a single `Choice` axis with meaningful order. It tests
the first and last eligible positions, then works inward from the better
end, preferring the first on a tie. To use it outside the comparison,
register `librsi.search.OrderedProbe()` under your own strategy name with
`search`. Use one worker to see both outcomes before proposing the third
point. Direct comparisons operate on target search problems. A lifted
problem that already optimizes a selector is ineligible.

The default empty control list preserves the original study protocol.
With direct controls the following rules apply.

1. `RSI.plan()` reports the added control allowance and minimum and maximum
   comparison quotes under `recursion`. Readiness at that level describes
   budget and group availability. A valid history, suitable proposals and
   an economic forecast are still needed. Ordinary search can continue if
   a comparison cannot start.
2. Add one arm per named method in every stage. The incumbent, controls
   and candidate share a target, exclusions, seed and per-task ceiling.
   Each comparison arm pays for the probes it actually makes. Doing
   nothing supplies an additional zero-utility reference at no cost.
   Test the development winner against every alternative. A tie or loss
   ends the study before any held-out measurement.
3. The `effects` for qualification and confirmation report the finalist
   minus each alternative. The incumbent contrast remains available in
   `effect`. With D direct methods each contrast uses `alpha / (2 × (D + 2))`.
   Every adjusted lower limit must exceed `minimum_gain`. The procedure
   cannot switch to the successful control or try another finalist.
4. If both panels pass, `confirmation["repayment"]` values the **smallest**
   lower limit using the declared future horizon, discount and risk.
   It subtracts actual investigation evaluations at their declared price
   and the one-time `fixed_cost`. A nonpositive net gives `unrecovered-cost`.
   Check `qualified` for the overall decision. A panel can pass while the
   investment fails this last check.

Include recurring costs through `SelectorProblem.cost_weight` or the
profile's `RecursionPolicy.cost_weight`. Otherwise extra evaluations on
future searches have zero price in utility units. Include prospective
acquisition, integration or support charges in `fixed_cost`. The measured
gates compare the chosen methods at the same **per-task** cap. They cannot
establish a gain over reinvesting the entire setup budget in direct search.
For that question use a [matched lifetime pilot](reuse.md).

### Check the cost of a shorter rule

Suppose three probes improve the score by 0.55 and a one-probe control
improves it by 0.35. At 0.10 per probe both net 0.25. The first such tie
in a constant panel stops the comparison. A development tie leaves both
held-out panels unopened. A tie in confirmation still costs the full bill.

Direct comparisons use the submitted decimal amounts for charges, score
changes, paired differences and repayment. Use the corresponding
`ratios` entry when a display cannot represent an observation, effect
or payment exactly. Each entry is a numerator and a denominator. Student
quantiles and discount factors remain numerical estimates. Treat older
reports as historical. When a decision depended on a narrow difference,
check the original scores and invoices before relying on it.

Price today's investigation separately. For example, two more probes
worth two units at a running price of 0.74 each leave 0.52 per future use.
With no discount, risk adjustment or fixed costs, a 56-evaluation comparison
priced at 0.74 costs 41.44. At 60 uses the net is −10.24. At 80 uses it is
+0.16. This example assumes the 0.52 advantage survives both gates against
every control and future usage matches the estimate.

## Test a fixed list of probes

If an expert can name two good settings, include that exact alternative.
The following example continues the catalog illustration above. The
direct arm tries the first two entries on each task. It returns the
third call even if both earlier attempts failed to improve the score.

```python
from librsi.recursion import FixedProbes

prefix = FixedProbes(
    name="first-two",
    source="catalog-order/v1",
    space=space,
    configurations=[{"x": 0}, {"x": 1}],
)
other = [problem(f"prefix-{i}", i + 200) for i in range(8)]
comparison = optimize_contextual(
    other[:2], other[2:5], other[5:],
    proposals=proposals, ledger=Ledger(Budget(evaluations=64)),
    evidence=evidence, direct_controls=(prefix,),
    economics=ReuseEconomics(200, 2, 1, 1),
)
assert comparison.forecast["required_evaluations"] == 64
assert comparison.development["direct"]["first-two"] == prefix.root
assert comparison.development["direct_means"]["first-two"] == 0
assert comparison.stop_reason == "direct-control"
assert comparison.cost == 16 and comparison.qualification is None
```

The incumbent and finalist each get up to three probes. The direct
arm gets two. A complete comparison would cost eight calls on each
of eight tasks. In this toy example the direct arm ties the finalist
on development, so the investigation only pays for two tasks. A probe
that raises an error ends the comparison and keeps its charge.

* Freeze the order, exact `Space` and source before seeing any panel.
  Use a unique name and a nonempty list of distinct valid points that
  fits every task's trial cap. Each point runs once, in order, even after
  a success. The usual feasibility checks, incumbent fallback and
  `cost_weight` apply. You can mix fixed lists and built-in names. Each
  list is one additional contrast in both protected comparisons.
* For a [history shortlist](search-history.md), use its `configs` as
  `configurations`, its `root` as `source` and the development group
  identifiers as `training_ids`. Keep all training tasks separate from
  the three comparison panels. Standalone studies check those identifiers
  against all current task names and earlier protected reservations in
  the supplied evidence ledger. Price any history you still need to acquire.
* In a profile, pass the same tuple to `ContextualPolicy.direct_controls`.
  Include the list's name in any [preflight bounds](adaptive-search.md#check-funded-reuse-before-comparing-selectors).
  Planning does not read the active incumbent. If a listed point is
  excluded at execution, `fixed-probe-excluded` holds the selector study
  and ordinary search can proceed. Standalone `optimize_contextual` and
  `evaluate_direct` reject a conflicting exclusion before measuring.
* A profile also checks declared training IDs against current case IDs,
  groups and payloads. When rebuilding history it looks for earlier
  protected matches on this target or in the shared contextual scope.
  A match must trace to development in a completed, pinned record with
  `recursive=False`. An earlier recursive run could contain selector
  holdouts. Such a match, a protected panel or a match outside the pinned
  history causes `fixed-probe-source-unverified` and zero selector calls.
  The host must verify independent data, permissions and workload fit.
  Unseen sources, other scopes, hidden aliases and future reuse of external
  data require separate custody. A source label cannot establish any of these.
* Keep the list with its source. `plan["fixed_probes"]` records the
  space digest, ordered point digests, name, source and declared training
  IDs. Those identifiers are visible in the record. The list itself
  stays with the host. Each stage binds the control root into its seal.
  Changing the list or source requires fresh evidence and a new run ID.
  Studies with fixed lists use schema 3 and profile policies use schema 4.
  Omitting fixed lists preserves the previous formats.

## Deciding whether to spend

Supply versioned proposals from `StrategyMemory.propose`. The semantic `family`, `version` and public `features` must match the task context. Pass the same `native_family` at proposal, comparison and downstream execution. Native `search` and `evaluate_selector` call this field `family`. It defaults to the empty string. A mismatch can otherwise place learned rewards under an inactive history key.

The [historical estimate](strategy-memory.md#understand-the-proposal-and-forecast) compares the first methods selected using task-level utility contrasts including failures. If only later decisions differ, this estimate provides no support. A minimum of three independent contrasts supports the default forecast. The screen uses a lower Student bound with a correction for the number of distinct candidate selectors. These are planning assumptions about the comparability of tasks and variability of the estimated mean. They are separate from the two fresh comparisons. The recorded success probability is diagnostic. Multiplying it by the unconditional historical gain again would penalize failures twice.

When a host explicitly supplies `prior_gain`, that assumption replaces the historical bound for the spending decision. It must describe **unconditional net utility per future downstream search**, including unsuccessful attempts. The forecast records `source="explicit-prior"` and retains any historical estimate alongside it. A prior can never qualify a revision. Without a credible estimate or the conversion from utility to value, leave the prior absent and accept the refusal.

* Future uses occur at the end of each period. Sum `uses_per_period / (1 + discount_rate) ** t` for periods 1 through `periods`. Scale the estimated gain by this sum and by `value_per_unit`. Reduce positive benefits by the fraction `risk`.
* Under the original protocol with K funded revisions, the maximum bill covers K + 1 development arms and two arms on both independent panels. A task's maximum includes nested searches. The gate prices these evaluations at `cost_per_evaluation` and adds the prospective `fixed_cost` once. Quote all incremental expenses in one value unit. A task's own `cost_weight` measures changes in the running cost of a future search. The historical acquisition bill is already sunk.
* Rank proposals by their frozen forecasts. Include each additional candidate only if its anticipated benefit exceeds the cost of the complete enlarged comparison. The least favorable admitted forecast supplies the reported expected net. No benefit is added across candidates or recursion depths. Too little budget for the comparison plus the requested reserve stops before the first downstream evaluation.

`study.forecast` records support, uncertainty, assumptions, evaluation ceiling and expected net. `study.cost` records evaluations actually charged, even on failed attempts. `study.effort_cost` values those evaluations and the fixed overhead when the study runs. A price forecast is only as credible as the host's estimates of workload mix, expected reuse and costs.

## Independence, failures and recovery

Every split needs at least two tasks. Match by workload, seed and evaluation ceiling within each comparison. Workloads may stop early and retain their actual costs. Separate tasks must have distinct versioned identities across the three splits and the training evidence, including nested task identities. Derive proposals using public development metadata only. The host must ensure those identities correspond to independent workloads and comparable score units.

Only development utility selects a finalist. It must exceed the incumbent by more than `minimum_gain`. A paired Student interval on downstream utility differences must have a lower bound strictly above that threshold in qualification and again in confirmation. With no extra controls each gate receives half the supplied error budget. This model assumes independent, approximately normal task differences. Small samples and identical observed differences warrant particular caution when extrapolating to other tasks. A failed gate ends the comparison. It cannot choose an alternate revision. The confirmation evaluator stays unopened until qualification passes.

On refusal, `study.selector` is the incumbent. Inspect `stop_reason`, `failure`, and the stage reports. Each opened stage records its sealed candidate identities, costs, paired observations and task seeds. The contributing training IDs and revision roots are in `study.plan`. Preserve `study.to_dict()` with `study.root` in trusted storage. Reuse the saved recommendation only under matching task, version and authorization bindings.

For standalone use, retain the supplied evidence ledger across studies. Restore it with `EvidenceLedger.from_dict(study.evidence)`. The ledger conservatively reserves all panels when paid work begins, including a panel never opened after an early stop. Persist the registered identities and outstanding operations before invoking external systems. After an interrupted comparison, reconcile unresolved charges and use fresh tasks. Replaying the same held-out observations to select another candidate would invalidate the comparison.

For hosts that checkpoint the root ledger inside an evaluator, allocate a capped child ledger that already leaves the downstream allowance available and pass `reserve_evaluations=0`. An explicit positive reserve is an outstanding hold during the comparison. Such a ledger supports checkpoints between comparisons. The tests in the checkout's `tests/test_contextual_recursion.py` cover both approaches and cancellation.

For automatic checkpointing in a local profile, see [adaptive search](adaptive-search.md). The [matched study](contextual-study.md) reports results for different reuse horizons and for changes in task ordering.
