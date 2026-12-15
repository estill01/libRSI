# Durable session accounting and scheduling

`librsi.sessions.Sessions` uses `sessions.sqlite` under the selected profile. A session has one account, even when different workers run preparation, search, assessment, verification, publication and monitoring. The controller keeps its baseline, checkpoints and decisions in that account. Use the controller for normal work so its scorer, cohort and publication checks remain in force.

`librsi.sessions.store.SessionStore` is the lower-level host interface. Its constructor opens no files. Only `create` can create a database. Inspection uses read-only connections, and an absent session raises `KeyError`. The optional `:memory:` database lives for one store instance and supports simulations.

## Large checkpoints and upgrades

Controller state smaller than 32 KiB in canonical UTF-8 stays in the account.
For larger states the account holds the current phase and a digest of a
checkpoint in the same database. The account, checkpoint, receipts and lease
changes for one operation commit together. The checkpoint belongs to one
session. Billing and lease renewal still read and hash its bytes, but skip
decoding and rewriting the history. A controller update that changes the state
replaces the checkpoint. Full snapshots still return the complete history.
These checks detect accidental damage. Protect the file against unauthorized
changes and rollback.

Older inline accounts remain readable. A successful write can move a large
state into the new representation. Older releases reject a split account.
Before upgrading, stop workers and services, reconcile pending effects,
close the stores and back up the **whole profile**. Keep all databases,
artifacts and owner metadata together. For a database with a live write-ahead
log, use SQLite's backup API. Verify the backup and upgrade all readers and
writers together. To revert before any new work, stop all owners and restore
the complete pre-upgrade copy to its original path. If the new installation
has authorized or billed work, keep its current records. Restoring an older
copy could repeat an effect or erase a charge.

### Reproducing the write comparison

Run `python -m benchmarks.session_storage --rounds 2 12 20 --samples 7`
from a checkout. Run the same script with each version under test. It creates
temporary profiles with a deterministic evaluator and completes the requested
rounds before timing monitoring reservations, dispatches and settlements.
Each sample covers all three transactions. The benchmark reopens the file
and checks the state, costs and receipts. Compare the output digests across
versions.

One Linux run using CPython 3.12.14 and SQLite 3.53.1 gave these medians.
The account size excludes the separately stored checkpoint. The final
column counts SQLite page payload written to the log per sample.

| Rounds | Writer | Account bytes | CPU ms | WAL page bytes |
| ---: | --- | ---: | ---: | ---: |
| 2 | Inline | 14,500 | 3.169 | 40,960 |
| 2 | Updated | 14,500 | 3.404 | 40,960 |
| 12 | Inline | 77,927 | 11.360 | 45,056 |
| 12 | Updated | 691 | 1.723 | 32,768 |
| 20 | Inline | 119,452 | 18.224 | 40,960 |
| 20 | Updated | 692 | 1.953 | 32,768 |

All three pairs produced identical digests. The two-round case remained
inline and took slightly longer in this run. At 20 rounds, the separate
checkpoint held 118,853 bytes. SQLite already avoids many unchanged page
writes, so the largest saving was CPU time. Timings depend on local load,
history and hardware.

## Admit work and reconcile the bill

The following example uses a disposable database. It records a failed trial, protects a final audit and pays only its actual price.

```python
from librsi.resources import BudgetExceeded
from librsi.sessions.store import SessionStore

with SessionStore(":memory:") as store:
    token = store.create(
        "search-1",
        target="router",
        binding="goal-and-scorer-v1",
        state={"rounds": []},
        caps={"dollars": 100},
        mandatory={"dollars": 15},
    )
    store.reserve("search-1", "trial-1", {"dollars": 80}, stage="search")
    if store.dispatch("search-1", "trial-1", revision=token["revision"]):
        store.settle("search-1", "trial-1", {"dollars": 80}, failed=True)

    try:
        store.reserve("search-1", "trial-2", {"dollars": 6}, stage="search")
    except BudgetExceeded:
        assert store.load("search-1")["available"]["dollars"] == 5

    store.reserve(
        "search-1", "audit-1", {"dollars": 15},
        stage="audit", final=True, evidence=["router/independent-1"],
    )
    if store.dispatch("search-1", "audit-1"):
        store.settle("search-1", "audit-1", {"dollars": 12}, result={"passed": True})

    account, receipts = store.snapshot("search-1")
    assert account["spent"]["dollars"] == 92
    assert account["remaining"]["dollars"] == 8
    assert [row["status"] for row in receipts] == ["failed", "settled"]
```

Use stable session and action IDs across retries. The host chooses the binding and must include the goal, target version, scoring contract, workload and permissions. The controller computes that binding from the plan. Repeating an identical creation returns the current account. Changing the declaration under the same ID raises an error.

| Field | Meaning |
| --- | --- |
| `caps` | Immutable lifetime limits. A positive dollar authorization requires a lifetime dollar cap. |
| `allowance` | Currently approved ceiling for each capped meter, initially the lifetime limits unless restricted. |
| `spent` | Reconciled usage including failed work. |
| `reserved` | Maximum charges for pending actions. These continue across restarts and period boundaries. |
| `remaining` | Lifetime headroom after usage and outstanding reservations. |
| `mandatory` | Outstanding funding earmarked for final checks. Only eligible work marked `final=True` draws from it. |
| `available` | Capacity for ordinary work after the allowance, period limits, pending actions and mandatory checks. It remains visible while paused. |
| `renews_at`, `renewed_available` | Next authorized period boundary and projected capacity if there is no further spending. A missing boundary means no further renewal under this grant. |

Use `protect` on an individual reservation to check the additional cost of confirmation and verification at reservation and dispatch. Use `mandatory` or separate reservations for money that must stay unavailable to concurrent workers throughout an investigation.

Pass one inclusive bill to `settle`. For example, when a nested optimizer reports total provider spend, include that spend once. Additional meters such as `evaluations`, `tokens` and `model_calls` can be capped independently. The account adds costs using decimal arithmetic. `memory_mb` tracks peak usage, with simultaneous holds sharing the limit. A failed final attempt restores its earmark and charges the failure.

## Recover without repeating an uncertain effect

Each operation uses a short SQLite transaction. The caller runs external code only after `dispatch` returns true. The same action can win dispatch once. Keep a provider idempotency key tied to the session, action and request, and supply the actual provider limit as the reservation maximum.

| Receipt state | Restart behavior |
| --- | --- |
| `reserved` | The external call has not begun. Dispatch after checking current authority or release an unused hold. |
| `dispatched` | A provider may have billed the call. Keep the full hold. Query the provider and settle the known bill before retrying the work. |
| `settled` or `failed` | Recover the stored result. Replaying the identical invoice is harmless. Conflicting invoices are rejected. |
| `released` | No call occurred. Reuse the same action only with its original request and amount. |

A provider overrun is recorded at its full amount and cancels further authority. An interrupted or missing invoice cannot be assumed free. Provider-side maxima and reliable receipts are required for financial enforcement. A local transaction cannot guarantee delivery to an external system.

Use `reserve(..., evidence=..., development=...)` to commit split fingerprints and the hold atomically. Reuse is allowed only from development to development. `claim_evidence` also supports independent pre-registration. Fingerprints are database-wide, so include the relevant scope and identity kind in each hash. Include case IDs, payloads, ancestors and related group identities. Holding back a different cosmetic ID for the same input is insufficient. Session storage cannot infer related inputs that the host does not identify.

## Pause and authorize a bounded continuation

`cas(session_id, revision, state)` advances the controller checkpoint only if its revision still matches. Spending and receipts are independent of that revision. `snapshot(session_id)` reads the checkpoint and receipts together. Hosts should inspect both when recovering from an interruption after settlement.

`pause` and `cancel` can run while a provider call is in flight. They prevent the next dispatch. Cancellation and grant expiry automatically release undispatched holds. Read-only views reflect expiry immediately and the next successful write persists it. Reconcile a previously dispatched bill even after cancellation or expiry. A completed session accepts only monitoring actions. Pausing and resuming it preserves that restriction.

Only an explicit `resume` with the paused revision and an approval ID authorizes continuation. Supplying `increment={"dollars": 10}` limits new spending to $10 including the new mandatory checks, even if $32 of lifetime authority remains. Other meters retain their ceilings. The approval and updated checkpoint commit together. Replaying the approval ID cannot buy a second increment or undo a later pause.

## Run scheduled checks from a host worker

For a registered host with a `Schedule`, call `Sessions.run_due(session_id, worker=..., ttl=...)` from a timer. `Sessions.trigger(session_id, trigger_id)` queues a named event such as a drift alarm. A repeated trigger ID queues no second check. The host supplies each cohort of independent monitoring data.

The lower-level example below simulates a worker restart, with time measured in seconds.

```python
from librsi.sessions.store import SessionStore

now = [0]
with SessionStore(":memory:", clock=lambda: now[0]) as store:
    store.create(
        "weekly", target="router", binding="monitor-v1", state={},
        caps={"dollars": 100}, period_seconds=60, period_caps={"dollars": 15},
        cadence=10, expires_at=120,
    )
    first = store.claim_due("weekly", worker="first", ttl=3)
    assert store.claim_due("weekly", worker="second", ttl=3) is None
    now[0] = 3
    retry = store.claim_due("weekly", worker="second", ttl=3)
    assert retry["run_id"] == first["run_id"]
    assert retry["token"] != first["token"]
    key = retry["run_id"] + "/monitoring"
    lease = retry["token"]
    store.reserve(
        "weekly", key, {"dollars": 5}, stage="monitoring",
        lease=lease, evidence=["router/cohort-1"],
    )
    if store.dispatch("weekly", key, lease=lease):
        store.settle("weekly", key, {"dollars": 4})
    store.finish("weekly", lease)
    assert store.load("weekly")["next_at"] == 10
```

The database grants one lease per target. Pass its token to scheduled state changes, reservations and dispatches. Renew with `renew(session_id, token, ttl=...)` before expiry. Reclaiming an expired slot preserves its run ID and fences the old worker. A lease cannot extend a grant. `finish` requires all pending actions to be reconciled and advances past missed cadence intervals without a burst of catch-up calls.

Periods start at admission. Rollover renews period limits only. A late bill counts in its dispatch period and against lifetime spend. The default clock is Unix time. Supply a consistent clock across workers, keep the SQLite database on storage with reliable locking, protect access to the profile and use SQLite's backup API for live backups. Stored checksums detect accidental record changes. The host is responsible for authenticating approvals, invoices and worker access.
