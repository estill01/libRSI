# When should libRSI spend more on search?

Two distinct decisions can improve a search. A session can spend some of
its current grant checking an untested part of the space. A profile can
test a change to the optimizer that might benefit many investigations.
Both paths are opt-in. They retain the existing budget and adoption rules.

## Run the examples

Use Python 3.12–3.14 and a fresh virtual environment. From a checkout
or unpacked source distribution, run

```bash
python -m pip install .
python examples/adaptive_stopping.py --directory ./buffer-demo
python examples/strategy_reuse.py --directory ./dispatch-demo
```

Both examples use local simulations. Rerunning with the same directories
reads the saved decisions. Use new directories for independent trials.

## Check a plateau

The [buffer example](../examples/adaptive_stopping.py) measures how often
messages fit in a bounded buffer. One workload has an unusually large
batch. The other has no further attainable improvement. Compare
`attempts`, `probes`, `spent`, `reason` and `audit_supported`.

```python
from librsi.sessions import Exploration, Policy

policy = Policy(
    increment=8,
    min_gain=0.01,
    bound=0.5,
    exploration=Exploration(reserve=16, max_probes=2),
)
```

Register this policy with the host only if its prices and gain scale match.
Here the reserve buys at most two probes for a total of 16 simulated
dollars. The plan also protects the final audit. On the delayed workload,
the original rule paused at 74 dollars. Exploration reached capacity 16 and
passed the audit at 98 dollars. On the exhausted workload, it spent an extra
16 dollars without reaching the target. Neither recommendation changed the
active buffer.

Check [the policy](exploration.md) for coverage, adaptive patience and
forecast support. See [session operations](exploration-sessions.md) for
invoices, approval, scheduled monitoring and recovery. A pause for review
requires an explicit decision. Reusing a receipt cannot renew probe credit.

## Test a learned strategy

The [dispatch example](../examples/strategy_reuse.py) starts two separate
profiles with the same eight historical investigations. In this favorable
fixture, grid search reaches the only punctual slot immediately. Random
search often misses. Each profile pays for 48 historical evaluations,
including baseline and final checks. Only the development trials inform
strategy proposals.

```python
from librsi.autonomous import ContextualPolicy
from librsi.contextual import ReuseEconomics

policy = ContextualPolicy(
    pool="dispatch-training",
    panel_size=3,
    economics=ReuseEconomics(
        uses_per_period=200,
        periods=2,
        value_per_unit=1,
        cost_per_evaluation=1,
    ),
)
```

1. Pass `contextual=policy` with `recursive=False` to `RSI.improve` on
   paid historical investigations. Keep the score units and versioned
   evaluator stable. Record unsuccessful attempts as well as successes.
   Ordinary runs without this setting do not join the pool.
2. Use `RSI.plan` with the recipient's fresh cases, `recursive=True`,
   `search="adaptive"` and the policy. Review the scoped history identifier,
   `recursive_evaluations`, `reserved_evaluations` and the remaining
   direct allowance. Planning does not inspect stored results. A ready
   plan alone cannot establish that comparable history exists. With a compute
   cap the plan reserves built-in samples for direct work and final checks.
   Budget extra provider and callback costs separately. They are unknown at
   admission and can still interrupt work.
3. Submit the same request to `RSI.improve`. The historical estimate and
   cost ceiling can veto a study before it spends any selector evaluations.
   Unused capacity returns to direct search. The example declines the
   comparison at one expected use per period. At 200 per period the
   comparison consumes 54 evaluations and the new selector starts with grid.
4. Inspect `result.recursion` for `stop_reason`, `cost` and `qualified`.
   When present, inspect the forecast assumptions, plan, per-stage costs,
   qualification and confirmation effects, and `study_root`. Check
   `result.resource_usage` for the overall invoice. The actual target still
   needs its own qualification. The example recommends zero wait while
   keeping the active setting of 63.

### Eligibility and trust

Default scope is a single target. A named pool authorizes related targets
inside one local profile. Family, version, component, dependencies,
objective, scorer and grouping must agree. The policy retains the most
recent 32 compatible source references by default. Each source contributes
the first trials up to its predeclared `downstream_trials` horizon or its
smaller direct allowance. This keeps early comparisons available even when
the source kept searching for much longer. Only this prefix is billed in
the proposal evidence. Each original run retains its entire invoice in
`profile.history()`. Supply `features` only from public
task characteristics known before search. Use stable case and group
identifiers. Never encode outcomes or protected information in metadata.
Use a new pool and version when the task distribution or score meaning changes.
Keep profile files private. Only trusted operators should change bindings.

Budget at least two independent development groups plus two panels of
`panel_size` groups each. The first case in each group represents that
problem. The last two panels test a single selected revision. All are
development cases for the eventual target. Keep validation, qualification
and verification cases separate. A shared group ID within a pool can
prevent accidental reuse. Only the host can establish real independence.

Contextual runs accept a direct evaluator and native search methods.
They replace ordinary method and configuration transfer for this request.
A registered `ImprovementBinding` can bind the same policy server-side.
A caller cannot supply new training data or override the economics by
changing the run ID. A successful selector is local to the investigation.
Separate approval is required to change a serving selector.

### Check funded reuse before comparing selectors

A use means one **future search**. A call to the selected application
does not count. This profile tests a selector on one representative
case per development group with a fixed
`downstream_trials` cap. It uses the chosen selector in one search over
the entire development cohort, with whatever trial allowance remains.
It schedules no further automatic uses. If you have no separately funded
plan for comparable searches, set `funded_searches=0`.

To check a proposal before reading history, attach a `SelectorPreflight`
to your `ContextualPolicy`. For example, extend the policy above with
illustrative bounds for a binary score and prepaid operating probes.

```python
from dataclasses import replace
from librsi.autonomous import SelectorPreflight
from librsi.reuse import ReuseBounds

fallback = ReuseBounds(source="retain incumbent", setup_cost=0, net_per_job=(0, 1))
guard = SelectorPreflight(
    source="authorized three-probe workload",
    funded_searches=1,
    trials_per_search=3,
    cases_per_search=1,
    maximum_gain=1,
    alternatives={"original": fallback, "reinvest": fallback, "grid": fallback},
)
guarded = replace(policy, preflight=guard, direct_controls=("grid",))
```

Pass `contextual=guarded` with `recursive=True` to `RSI.plan` and
`RSI.improve`. Inspect `plan["recursion"]["preflight"]`. A hold sets
`recursive_evaluations` to zero, bypasses selector history and leaves
the allowance available for ordinary search. Check top-level `ready`
separately. A funded comparison still needs compatible history, a
credible forecast, sufficient live budget and fresh qualification.
The profile records the quote under `result.recursion["preflight"]`.
Its actual selector charge is `result.recursion["cost"]` evaluations.
Changing the declaration requires a fresh request and evidence.

* Declare an upper limit on the proposed search's recurring **utility**
  over doing nothing in `maximum_gain`. Include downstream operating
  costs such as `RecursionPolicy.cost_weight`. The screen converts this
  limit using `value_per_unit`. For each alternative supply its setup
  ceiling and recurring net floor in **value units**, including its own
  costs. Include `original`, `reinvest` and each measured direct method.
  Doing nothing enters automatically at zero cost and value. Extra
  bounds can veto spending without adding measured arms.
* The quote prices whole candidates at `cost_per_evaluation`, plus
  `fixed_cost` once. Include prospective acquisition and other fees in
  those prices. The screen reduces positive differences by `risk` and
  uses the forecast's discounted timing mix. It limits the number of
  candidates to those whose full comparison could strictly repay that
  quote against every alternative, within the delegated budget. On a
  financial veto it shows the one-candidate quote. Early stops can cost
  less. With measured direct controls the comparison must also beat no
  change by more than `minimum_gain`. These assumptions cannot establish
  actual profitability.
* `first_possible` and `last_possible` use the [reuse ceiling](reuse.md#check-the-most-a-new-selector-could-save)
  for that quote with the same average discount per search. The
  discounted counts use the forecast's floating annuity. A margin within
  a few rounding units of break-even can still block spending. A missing
  first count means no common profitable window. Each control shows
  `one_search_net` at the end of period one, `forecast_net` for the
  declared forecast and `funded_net` for its covered portion at the
  same timing mix. A shorter funded horizon holds the selector study
  until you revise the forecast. A depth or case-count mismatch gets
  zero credit. The host must verify funding, independence and that the
  workload, scorer and price assumptions actually match.

For the earlier dispatch example, a 54-evaluation quote at one unit each
needs at least 55 comparable searches if the best possible incremental
value is one unit per search. One funded use leaves a shortfall of at
least 53 against doing nothing. The profile's own eight-case search
could receive 23 trials after that quote, a different task from the
three-probe selector tests. A direct rule already guaranteed to reach
the utility ceiling for free precludes a gain at any volume.

Run `python examples/selector_preflight.py` for three planning scenarios
including a measured grid arm in the quote. With 400 funded searches
and an uncertain direct method the 78-evaluation quote leaves room
for a gain. The example runs no jobs and supplies no effectiveness
evidence.

### Economics and interruption

Supply costs in the same unit as the value of gains. Count prospective
fixed expenses, model and provider charges, risk and discounted future
searches. Historical training is sunk for today's decision. Include it
again when comparing lifetime expenses against a system that would never
collect it. Reuse is a forecast. The profile does not promise future calls
or automatically deploy an accepted selector across targets.

A selector callback may meter compute, tokens, model calls, memory and
money on the supplied ledger. The comparison charges the evaluation itself.
Persist provider receipts independently. Use a local validation exception
only when the charges are known and metered. Raise a separate provider
exception for ambiguous dispatches. After an interruption, retry the
identical run ID. A completed decision replays. An interrupted panel closes
and leaves the incumbent in place. If the dispatch is unresolved, the local
operator receives `UnresolvedEvaluation`. Confirm the provider's effect,
reconcile any missing amounts and abandon the result before resubmission.

```python
# Use the exception from this run and the verified, unrecorded bill.
profile.reconcile_selector(
    target, error.run_id, operation_id=error.operation_id,
    additional_usage={"cost_usd": 0.25},
)
```

Pass an empty mapping only after verifying no extra usage. The operation
is idempotent for the same receipt. Conflicting bills, mismatched targets
and charges beyond the account's authority fail closed. Never retry a
disputed provider operation just to recover a local result.

See [strategy memory](strategy-memory.md) for evidence and proposal rules
and [contextual recursion](contextual-recursion.md) for the cost model,
uncertainty assumptions and lower-level API.

## What the evidence supports

* In [the stopping study](exploration-study.md), audited successes on
  224 new delayed problems rose from 27 to 94. Wasted spending on exhausted
  problems rose by 4.66 simulated dollars on average. The numerical recovery
  estimator abstained on all 383 delayed probes. Coverage and bounded
  alternatives drove these decisions. Single isolated gains and noisy
  measurements remain difficult.
* In [the reuse study](contextual-study.md), learning did not reliably
  repay its full cost in the primary comparisons. A separate 512-use
  follow-up found gains on stable ranked workloads and losses when the
  ordering reversed. A cheaper transfer-only approach sometimes performed
  better. A conservative economic screen missed some profitable opportunities.

These experiments use synthetic tasks and explicit cost models. Live
validation is deferred. Keep both features opt-in and measure each
workload's own missed opportunities, failed attempts and total costs.
