# Check the charge for one learning pass

An AdaptiveLoop backend can expose a [Ledger](../../resources.md) and post
work under `self.ledger.child(request.root)`. The same request can recur
in another profile using that ledger. Its named account retains the shared
limit and lifetime balance. A pass needs only the postings from its call.

```python
attempt = loop.history(limit=1)[0]
report = attempt.report()
for item in report["reasoning_accounts"]:
    index = item["usage_index"]
    amount = report["reasoning_usage"][index] if index is not None else None
    print(item["request_root"], item["scope"], item["calls"], amount)
```

| Scope | How to use the amount |
| --- | --- |
| `invocation` | Debit for one call and its descendants. Count it once. A preflight refusal with zero calls records zero usage. |
| `model-receipt` | The corresponding [scoped provider receipt](provider.md) describes the same work. A missing bill can leave a retained allowance. |
| `legacy-account` | Historical balance that can include earlier calls. Kept for inspection and frozen follow-up history, excluded from Observatory pass totals. |
| `unattributed` | No distinct posting, an unscoped worker, or a reservation crossing the call boundary. Check the host ledger. |
| `interrupted` | A metered dispatch intent survived without a result. The call count and spend are unknown. |
| `unreported` | No accounting information was supplied. |

In a [watched profile](learning.md), inspect the reflection or hypothesis
event's `evidence.reasoning_usage_scope`. A metered action waiting for
native submission shows `pending` until the runtime receives a result.
Usage through that step excludes unsubmitted work. Compare the terminal
`unknown_charges` and the host's ledger before adding amounts. Count each
sequential charge once and take the maximum of the memory peaks.

## Reproduce without inference

```sh
python -m pytest -q tests/test_learning_ledger_scope.py
```

The [arithmetic fixture](../../../tests/test_learning_ledger_scope.py)
uses two fresh stores with the same request and one backend. Previously
the reports showed 7 then 14 compute units against a total of 14. They
now show 7 and 7. Interleaved reservations retain 100 tokens for one lost
reply and settle 31 for the other. The inclusive balance is 131.
These are synthetic debits. No model service is involved.

The [reasoning path](../../../src/librsi/facade/learning_reasoning.py)
saves an intent before invoking a metered backend. Recovery submits an
already cached result once. If the intent alone survives, the action ends
failed, with no retry or candidate. A caught hard interruption can preserve
the failure and known charges before propagating. Reconcile any external
invoice with the host before scheduling further work. Old pending calls
without a marker and plain unmetered callbacks retain their earlier recovery
behavior. The host still serializes each profile and owns external effects.

In the Costs & models tab, **Reasoning account** links the charge to its
stage. **Resource budget** lists cumulative postings through the selected
step. The browser reads integers above 9,007,199,254,740,991 from the
original JSON token, excludes them from chart arithmetic and directs
operators on older browsers without token access to the exact export.
The focused [browser check](browser.py) with `--only accounts` compares
9,007,199,254,740,993 compute units and a 7 MB peak with the native
record, text report and download. It also checks the absence of a
fabricated zero after interruption, ambiguous work and an old balance.
