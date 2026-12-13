# Session approvals and invoice recovery

Use [Sessions and SessionStore](session-storage.md) with one durable profile per
authority domain. For a restart, reopen that profile with the same registration
and session ID. Check the session report before taking action. Creating another
session would leave outstanding bills in the original account.

## Reading the numbers

| Field | What it answers |
| --- | --- |
| `spent` | What has been reconciled, including failed work? |
| `reserved` | What is still held at the quoted maximum? |
| `remaining` | What lifetime capacity remains after both of those amounts? |
| `available` | What can ordinary work use after approval, period limits and mandatory checks? |
| Receipt `minimum` | How much of this pending bill has already been observed? |

A receipt's minimum is part of its hold. Adding both to spend would double
count the same work. A positive balance during a pause or after expiry conveys
no authority to dispatch. Memory is a peak limit. Concurrent holds share it and
successive actions can reuse it.

## Recovering a provider call

The controller dispatches once per action. Where supported, provider adapters
should use the supplied arm-specific `operation_id` as an idempotency key and
keep a queryable invoice under that key. A fixed-price evaluation uses the
quote, including an ordinary failed call. For metered work, return
`Batch(..., actual=...)` on **every** arm, including an explicit dollar amount
for a paid quote. Use zero only when the provider confirms a zero charge.

Each arm's bill includes any charges from its nested ledger. The controller
keeps the larger of the invoice and measured usage per meter for that arm.
Before evaluating another arm it checkpoints the cumulative minimum to the
receipt. A timeout, connection error, explicit `UncertainCharge`, incomplete
invoice or interrupted worker leaves the dispatch outstanding. Adapters should
raise `UncertainCharge` whenever their own error type leaves billing uncertain.

For example, a control billed at $6 and a lost second response after $1.50 of
recorded nested work establish a minimum of $7.50 against an $8 reservation.
Keep the entire $8 reserved until the provider confirms the inclusive total.
If the confirmed total is $7.75, reconcile that amount once.

```python
receipt = sessions.store.receipt("trial", "search:0")
if receipt and receipt["status"] == "dispatched":
    sessions.reconcile("trial", "search:0", {"dollars": 7.75})
```

Reconciliation retains the cost as failed work and accepts no performance
claim. An identical invoice is safe to replay. The store rejects lower amounts
than it has already observed. A known overrun revokes further spending. Late
invoices still count against lifetime spend and their dispatch period, even
after cancellation. A process can die before it records a provider response,
so a missing minimum never establishes that a call was free.

## Approving a continuation

Use `sessions.resume(session_id, checkpoint, approval_id, amount)` with the
latest paused checkpoint and one stable ID for that decision. A numeric zero
declines, including when a paused scheduled worker left a disputed bill.
Declining releases unstarted reservations and keeps any dispatched debt.
An identical decision never reopens a later pause or buys another increment.

An increment covers new work and its required checks. Earlier holds remain tied
to those exact actions. For example, suppose the lifetime cap is $100, an older
call holds $60 and the user approves an additional $10. If that older call
settles for $20, lifetime headroom rises to $80. The continuation still has
only $10, of which a $3 required audit leaves $7 available for ordinary work.
Releasing an unused older reservation follows the same rule.

Scheduled workers reclaim an interrupted slot by its existing run ID with a
new lease. An approval deferred to renewal cannot run early through a trigger.
Renewing a period restores that period's limits alone. It leaves the original
lifetime cap, approval, pending bills and exposed evidence intact.

### Reconciling a partial receipt

If a call stops after a known component has been charged, dispatched receipts
can expose a `minimum` per meter. It is a lower bound inside the existing
reservation. Do not add it again to spend. Reconciliation cannot report less
than the known bill. A worker interrupted after reserving or settling the last
monitoring slot can reclaim that slot on restart without a second charge.

## Storage integrity

New reservations record an independent action key in the same SQLite
transaction as the hold. A missing receipt with a surviving key blocks
redispatch and the aggregate report. Restore a consistent backup and reconcile
provider activity before resuming. Historical receipts remain readable without
these keys. Checksums and keys detect accidental damage and assume trusted
storage. They cannot authenticate a provider bill or detect a complete rollback
of the database.
