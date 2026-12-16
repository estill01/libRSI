# Ask for advice under an owner budget

Use `Advisor` when an application wants a second opinion at one step of an
investigation. It compares the registered options with stopping, discloses
only approved fields and accounts for the answer. The application supplies
the measurements, judge and authority to change anything.

## A complete local call

This example compares a projected saving with the cost of looking up and
checking a suggestion. All figures are illustrative. No network or
credentials are involved.

```python
from librsi.identity import digest
from librsi.intelligence.contracts import Reply, adapter
from librsi.intelligence.dispatch import Advisor, Consent, Route
from librsi.intelligence.selection import Offer
from librsi.resources import Budget, Ledger


def lookup(question):
    assert set(question.fields) == {"batch"}
    return Reply(
        request_root=question.root,
        status="answered",
        content={"reference": "group-reads/v2"},
        actual={"cost_usd": 0.02},
        expires_at=question.expires_at,
    )


route = Route(
    offer=Offer("index", "knowledge", ("index/v1",), 1, 0.05, verification=0.1),
    send=adapter(lookup),
    external=False,
    contract="references/v1",
    stages=("retrieval",),
    fields=("batch",),
    terms=digest(["lookup", "USD", 0.05]),
    expires_at=2_000_000_000,
)
grant = Consent(route.root, "owner-1", route.expires_at, ("consult", "observe", "spend"))
advisor = Advisor(
    [route],
    ledger=Ledger(Budget(max_cost_usd=1)),
    authorize=lambda r, stage: grant if r.root == grant.route_root else None,
)
inputs = {"batch": 100, "raw_records": ["kept here"]}
context = {"queue": "routine"}
plan = advisor.preview("retrieval", inputs, context=context)
response = advisor.consult(
    "retrieval",
    inputs,
    context=context,
    operation_id="queue-17",
    expected=plan.root,
    check=lambda value: value == {"reference": "group-reads/v2"},
)
assert response.read()["reference"] == "group-reads/v2"
assert response.receipt.actual == {"cost_usd": 0.02}
assert advisor.ledger.remaining_cost_usd == 0.98
```

The reference names an idea to investigate. Measure the current approach
and challenger on independent cases. Pass the comparison identity, benefit,
inclusive cost and uncertainty to `response.assess`. Acceptance needs a
usable answer and a positive conservative return after the owner's costs
and margin. A linked [computational review](intelligence-understanding.md)
must be supported with no omitted premise. Keep the actual observations
and the measurement procedure. A hash by itself cannot prove their truth.

## Choose the boundary

* Provide one `Route` per independently priced choice. An unavailable
  binding uses `send=None`. Set `required` on preview and consultation
  when the host needs that specific source. An absent mandatory verifier
  leaves the decision held. Use the [wire contract](intelligence-contracts.md)
  to substitute an independent transport for the local callback.
* Supply [public pre-decision features](intelligence-selection.md) as
  `context`. They stay with the selection. Only values named in
  `route.fields` cross the boundary, **including nested values**. Project
  and redact them first. Prices, source IDs, contract, terms digest, stage,
  operation digest, limits and expiry also reach the source. Keep private
  receipts private. A digest of a small input may identify it.
* Set `external=True` across a disclosure boundary. Keep the binding,
  provider authentication, clock and terms validation under host control.
  Resolve the live owner grant in `authorize`. The preview binds its exact
  revision, the projections, price and contract. Use a fresh revision for
  every permission change. The advisor rechecks before sending and at use.
* Quote each combined route as a whole and declare the corresponding kind
  of each source in `components`. Their requirements accumulate. Include
  token and call limits for a model. Permission to consult cannot buy a
  license, commission a study, publish a result, train or deploy. The
  host must authorize each effect separately. Use `requires` to tighten
  the rules. No permission on an advisory call can grant deployment.
* For training, use `response.record_development` only on eligible development
  comparisons. It requires a current `train` grant. The operation identifies
  the episode across aliases. The owner run, assessment and evidence join
  its lineage. Rejected gains and unmet conditions cannot earn positive
  credit. Use separate protected comparisons to qualify a policy. Its
  evidence matches the stage, interface, eligible sources and time limits.
  A preview binding containing volatile inputs stays out of the features.

## Survive interruption

The [ledger](resources.md) covers the current operation. Admission protects
the acquisition ceiling plus the downstream checks and implementation while
the call is in flight. Only actual provider usage debits this step. Fund
and account for each later action separately. Never charge a model invoice
again by attaching the same account to both sides of a transport.

For multiple callers or restarts, supply a shared
`CallBook("acquisitions.sqlite", profile="team-2026-12", limit_usd=100)`.
Every worker in that period must use the same file, profile and ceiling.
The book totals acquisition fees only. Without a book the advisor uses
one in-memory profile, with paid work disabled unless the ledger has a
monetary limit. Keep operation IDs stable across retries. Admission precedes
dispatch and duplicates cannot send. Protect the database and back up its
heads independently. Journal checks detect corruption but cannot detect
wholesale rollback of the file.

An overrun charges actual usage and cancels the ledger. An unknown bill
retains the full reservation. Inspect `book.history()` after a crash. Only
after independently confirming termination and cost may the owner call
`book.reconcile` with the operation digest, request root, actual meters,
evidence root and `terminated=True`. This settles the period allowance.
The original live ledger remains conservative and no answer becomes usable.
The record never contains the request or reply body.

Expiry, withdrawal and cancellation prevent further use once observed.
They cannot recall bytes, kill a blocked callback or prove that another
process stopped. Bound transport latency, enforce limits at the worker,
deduplicate operation IDs there and verify any external settlement. Keep
this journal scoped to one bounded budget period. Its integrity check
replays the profile before admission.
