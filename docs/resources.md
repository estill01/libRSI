# Shared budgets and spending decisions

A Ledger meters an investigation tree under one owner. Pass the same root, or
a named child of that root, into search, JAZ, DSPy and GEPA. Each real provider
call consumes one model call even inside a single high-level backend invocation.

```python
import json
from librsi.resources import Budget, Ledger

ledger = Ledger(Budget(evaluations=40, model_calls=12, tokens=8192, max_cost_usd=1.00))
optimizer = ledger.child("search", Budget(evaluations=30, model_calls=9))
model = optimizer.child("reflection")
with model.reserve(model_calls=1, tokens=2048, cost_usd=.15) as hold:
    # Invoke a provider that enforces these maxima, then enter its actual bill.
    hold.settle(model_calls=1, tokens=623, cost_usd=.04)
assert optimizer.remaining_model_calls == 8 and ledger.remaining_model_calls == 11

assert optimizer.charge(evaluations=1, operation_id="case-a:revision-5:seed-9")
assert not ledger.child("reuse").charge(evaluations=1, operation_id="case-a:revision-5:seed-9")
saved = json.dumps(ledger.checkpoint())
restored = Ledger.resume(json.loads(saved))
assert restored.child("search").remaining_evaluations == 29
```

- Count evaluations, tokens and model calls as whole numbers. Use the same
  explicit unit for compute across participating methods. Monetary amounts
  use decimal accumulation. Memory is the largest reported working set in MB.
  Concurrent memory reservations share the cap. A ledger observes the amounts
  the host supplies and cannot impose an OS memory limit.
- Check time and cancellation at operation boundaries with `check()`. Elapsed
  time uses one monotonic clock, including pauses within a running process.
  Suspending at a checkpoint excludes offline time. Enforce external deadlines
  and process limits in the executor. Cancelling an ancestor stops descendants
  at their next check. Siblings of a cancelled branch remain eligible.
- Charge known work before dispatch. Use a reservation when a call has a
  variable bill. A failed operation without settlement retains the maximum.
  Settlement replaces **all** reserved amounts, including the call count.
  An overrun records the actual bill and cancels the tree. A cap requires a
  credible upper bound that the provider enforces. Absent telemetry is unknown.
  Totals for uncapped meters include reported usage only.
- A repeated operation ID with the same charge returns false. Reuse the saved
  output at that point. Different charges at one ID fail. Keep operation IDs
  unique across the whole investigation. Owner checkpoints preserve the tree,
  deduplication and caps and carry a digest for accidental damage. Save them
  atomically with the matching progress, between operations. Resume a trusted
  snapshot with a single owner. Distributed execution has its own
  [transactional coordinator](distributed.md).
- Preserve integer amounts as JSON integers in storage and transit.
  A named bill of `2**53 + 1` compute units must still differ from a bill
  of `2**53` after recovery. Older checkpoints that already rounded an
  operation cannot recover the lost digit from the digest. Reconcile
  those with the original invoices before resuming. Fractional meter
  totals in `usage` are display numbers. The ledger checks the full
  decimal totals, and rounds an unrepresentable remaining amount down
  so it can be spent without exceeding the cap. Recheck on dispatch,
  since other branches can spend concurrently.
- `Budget.runtime_budget()` projects additive limits into a native RunBudget.
  `ledger.account_result(action_result)` imports an already incurred, fully
  metered native invoice once by action root. For another trusted receipt use
  `ledger.account_usage(operation_id=receipt_id, tokens=actual)`. Apply these
  methods only to work with independent admission controls. Late charges are
  recorded before cancellation or timeout is reported. An overrun cancels
  the whole tree. Catch `BudgetExceeded`, withhold the result and persist the
  settled checkpoint. An identical replay returns `False` and confers no
  authority. Avoid importing work already charged
  directly against the tree. A legacy `calls` unit counts backend invocations
  and carries no information about nested model calls. A participating adaptive
  backend exposes `ledger` and charges the request under `ledger.child(request.root)`.
  Its inclusive report survives replay as `ActionResult.metadata["reasoning_usage"]`.
  Sum disjoint accounts only.

## Check a native run

Read `state.exact_resource_usage` for a read-only mapping of meter names
to `Decimal` amounts settled by the native runtime. Use `str(amount)`
to save one as exact text. This view excludes pending work. The next
request must fit alongside every pending reservation. A retry also pays
for the failure that made the retry necessary.

For a limit of 0.3, two actions may reserve 0.1 and 0.2. After spending
the full 0.3 even a tiny further charge needs a larger authorized budget.
The runtime computes these decisions from the original amounts in each
action result. It checks that the displayed summary agrees with the
results during reconstruction. To preserve the digests of existing
ordinary runs the v1 `resource_usage` summary can still show binary
rounding, for example `0.30000000000000004` under a limit of 1.

Large integer invoices retain every unit. Legacy float invoices retain
their original JSON representation. The runtime uses the stated decimal
amount for both. SQLite recovery checks old binary summaries against the
ordered invoices and verifies the original state and transition bytes.
Use `exact_resource_usage` for arithmetic, especially when a small
fraction follows a large charge.

If an earlier runtime refused a retry because binary addition put
`0.1 + 0.2` above a `0.3` limit, that recorded failure stays terminal.
Recovery reconstructs the original refusal and grants no new work.
New submissions use the exact decimal comparison.

If a host reports an actual bill that exceeds the remaining authorization,
the proposed transition fails. Preserve the physical invoice separately
and reconcile it with `ledger.account_result` even if the native result
is inadmissible. Do not retry work just because a transition was rejected.
Old runs whose acceptance depended on rounding away an overrun may fail
replay. Retain the original events and reconcile them before further work.

## Budget an improvement cycle

A new `ImprovementBudget` uses `allocation_version=2`. It divides the
remaining amount among the initial attempt and all still-permitted retries,
using the original decimal prices from each settled result. For 10 units
and two retries, each attempt may spend at most `3.333333333333333`.
Rounding up would promise more than the cap. At the start of the next
cycle the planner deducts actual expenditure, including failed attempts.
If the unit is too small for even one positive share, rescale it.

A managed provider must quote the exact reserved amount before execution.
The provider can report a lower actual charge. Preserve the complete
`ActionResult` when crossing a process boundary. Use the same unit and
the same decimal interpretation at admission and dispatch. A large number
written as `1e25` means the stated decimal value. For consecutive integer
counts send integers using a transport that can preserve them.

Old records without the version field retain their original v1 quote
calculation and identity. Their forecasts could round upward and leave
insufficient funds for a retry. The exact native cap still applies. Never
edit the version on a pending request. Start a new request to change the
allocation rule.

A local learning pass makes a single native submission with no retries.
After an upgrade, the loop can reconstruct the earlier encoding from
the frozen pass when the complete native run matches. Resume with the
same pass ID and case assignments. An already recorded verification is
reused. A different unit allowance or input still stops recovery.

A pending learning pass that predates v3 can have a saved verifier failure
without an improvement journal. Only for the original one-unit submission
with zero retries, the loop reconstructs the v1 budget from the frozen
request. The recovered verification must match the exact action and the
currently applied snapshot. The original failure remains intact. Read
[the compatibility check](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/learning.md#resume-the-original-verifier)
before changing either encoding.

## Choose the next investigation or stop

```python
from librsi.resources import AllocationPolicy, Opportunity, Return

policy = AllocationPolicy(periods=3, window=4, patience=3, depth_discount=.9)
candidate = Opportunity(
    target="selector", strategy="simplify", depth=1,
    recent_uses=(400, 510, 480), next_cost=20, remaining_gain_per_use=.05,
    returns=(Return(gain_per_use=0, saving_per_use=.02,
                    investigation_cost=15, qualified=True),),
)
plan = policy.choose([candidate], available=30)
assert plan and plan.expected_net > 0
```

Express benefits, savings and costs in one utility unit. The forecast uses
mean recent traffic over equal periods, recent marginal returns bounded by
the remaining opportunity, and an explicit discount per recursive level.
Supply downstream changes for a recursive strategy. A cheaper equivalent
earns credit only after independent qualification. Unsuccessful attempts
contribute zero gain and retain their historical cost. A new strategy uses the
declared initial fraction of headroom. Recompute after each round. The policy
returns no selection on insufficient funds, low value or stagnation. These are
planning assumptions to calibrate with host data, without application authority.

The forecast reports the capped net change per use before discounting.
Enter added costs as negative savings. The discount applies only to the
positive part of the change. For example, suppose a faster method saves
0.20 per call in time and adds 0.15 in operating cost. At one level of
recursion and a survival rate of 0.5, the expected result is a loss of 0.05
per call before paying for the investigation. Earlier versions reduced
the reported cost as well.

`choose` compares the remaining budget, net benefit and margin in the
stated decimal units before rounding for display. Three uses at 0.10
exactly cover a cost of 0.30. A tie cannot authorize more work. A fractional
average or forecast can display the same value as a different one. Keep
the input records and use the policy decision. Very deep discount products
round down after 768 significant digits. A gain too small to report as a
positive number cannot justify spending.
