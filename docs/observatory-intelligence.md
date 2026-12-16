# Was the advice worth its cost?

Use `record_intelligence` inside an application’s existing
[Observatory investigation](observatory.md#inspect-an-application). Publish
each decision as the owner makes it. The reader can follow a choice through
a paid or local consultation, a check of its premises and an independent
trial. Opening the history or exporting a step never calls the provider.

## Show a choice before acting

This example checks two possible ways to improve ranking. The host supplies
illustrative USD estimates for one workload and one period. Both routes
fit the budget. The local one has the larger expected return after checking
costs. No request has been sent.

```python
from librsi.intelligence.selection import Offer, choose
from librsi.observatory import record_intelligence, verify_intelligence

panel = "Improve ranking"
plan = choose(
    [
        Offer("local", "local", ("search-v1",), 8, 1, verification=1),
        Offer("lookup", "knowledge", ("index-v2",), 8, 3, verification=1),
    ],
    available=6,
    context={"task": "ranking"},
)
assert plan.choice == "local"


def show_choice(context):
    record_intelligence(context, plan, panel=panel)
```

Call `show_choice(context)` from your investigation callback. In **Decision
path**, expand each option to see the benefit, risk, uncertainty, delay,
fee ceiling, verification and implementation costs. **Inspect choice**
shows the default and any policy override. A learned choice includes the
support, failures and missing outcomes that informed it. **No action** has
zero expected return. The preview shows up to eight options. Retain the
full [selection](intelligence-selection.md) to check omitted alternatives,
exact prices, context and approvals.

## Follow the evidence

Call `record_intelligence` again with the same selection and the records
available at that step. Omit any arguments you don't have yet. For
multiple calls, publish each call separately.

| Argument | Owner record | What the reader can check |
| --- | --- | --- |
| `receipt` | `Consultation` | Whether the host sent a request, received a usable answer and knows the charge. An uncertain dispatch retains its full hold. |
| `review` | [`Understanding`](intelligence-understanding.md) | What kind of knowledge was checked, which verdict followed, how many premises were missing or contradicted, and whether conditions changed. |
| `outcome` | `LocalAssessment` | How the owner's measured or projected benefit compares with the inclusive cost and uncertainty. A supported claim can still lose money. |
| `usage` | Owner’s cumulative meter readings | The cost of the entire investigation so far. Repeated checkpoints may describe the same invoice. Never sum the checkpoints. |

When the host measures a challenger with `record_comparison`, pass
`librsi.identity.digest(result)` of its returned assessment as
`comparison_root` in the local decision. Include the selection, consultation
and review roots that apply. The reader links to the matching earlier
comparison and, for a recheck, to the earlier review in the same history.
Separate testing, adoption, rollback and deployment remain with the host.

```python
def show_decision(context, selection, receipt, review, outcome, totals):
    record_intelligence(
        context, selection, panel=panel, receipt=receipt,
        review=review, outcome=outcome, usage=totals,
    )


def recheck(event, selection, receipt, review, outcome):
    verify_intelligence(
        event["evidence"], selection, panel=panel,
        receipt=receipt, review=review, outcome=outcome,
    )
```

## Watch an existing learning pass

An `AdaptiveLoop` that uses `AdvisoryBackend` for candidate generation
or reflection already records the consultation on its reasoning action.
Open its [native history](observatory-native.md) with
`librsi observe --read-only --watch ./profile`. Choose a pass and open
**Step** under **Where the alternatives came from**. The receipt shows the
source category, the reason for choosing it, the number of eligible routes,
the reported bill and the host's validation decision. A usable answer can
still fail the host's configuration checks. The remaining steps show which
proposals reached local measurements.

**Costs & models** counts the direct invocation once. A failed call can
retain a full hold. A missing or inconsistent receipt, a charge outside
the ledger or an unresolved dispatch calls for reconciliation by the owner.
The compact receipt omits individual offers and source identities. Publish
a separate selection checkpoint only if the owner wants to share the
economic comparison too.

The programmatic summary is `attempt.report()["intelligence_receipts"]`
on passes with recorded consultations. To keep the original `Consultation`
objects, pass an owner callback as `on_receipt` to
`librsi.intelligence.adapters.AdvisoryBackend`. Index them by their
roots. Check individual actions against those trusted records.

```python
from librsi.intelligence.native import verify_consultation
from librsi.reasoning import reasoning_request_from_action


def recheck_native(attempt, originals):
    for action in attempt.operations:
        receipt = action.metadata.get("intelligence_receipt")
        if receipt is not None:
            request = reasoning_request_from_action(action.action)
            verify_consultation(
                action, request, receipt=originals[receipt["consultation_root"]],
            )
```

The native reasoning request identifies the host task. A separate
question hash identifies the disclosed content. The action binding
covers the result and the attributed debit. The observer never sends
either request or adds the receipt to learning feedback.

## Keep enough evidence to check the result

1. [Check the download](observatory.md#check-a-download) against a pinned
   file or the owner's history. Use **Measurements** to compare earlier
   decisions. Each saved prefix includes only the evidence available then.
2. Use `verify_intelligence` with exactly the source records supplied at
   that step. It rebuilds the projection and rejects any difference. It
   never contacts a provider or requires a policy store to remain open.
3. Verify the inputs, rights and trial separately. For a paired trial,
   use `verify_comparison` with the retained goal, cases and labels.
   Recheck current authority before spending or deploying anything.

Keep provider names, identifiers, context features, free-form vetoes,
questions, answers and underlying case rows in owner storage. The projection
omits them. Public captions, cost figures, aggregate counts and hashes can
still reveal sensitive information or link records. Review them before
sharing any export.
