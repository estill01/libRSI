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
