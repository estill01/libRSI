# From a reasoning call to a measured proposal

## Inspect a scoped provider in an ordinary AdaptiveLoop

Pass a `Connections.session(...)` as the loop's `proposer`. Use an exact
reviewed settings revision, a host-owned `Ledger`, the permitted roles and
explicit disclosure authority. A pass with reflection may need both
`reflection` and `hypothesis-generation`. Keep the ordinary adapter, reviewer,
held-out cases and activation policy. A provider cannot grant itself a trial
or approval.

```python
attempt = loop.history(limit=1)[0]
report = attempt.report()
for receipt in report["model_receipts"]:
    print(receipt["role"], receipt["request_root"], receipt["status"])
    for route in receipt["attempts"]:
        print(route["requested"]["model"], route["status"],
              route["charged_tokens"], route["token_source"],
              route["charged_usd"], route["cost_source"])
print(attempt.disposition, len(attempt.measurements))
```

- A native `reason` action counts an invocation of a backend. One invocation
  may dispatch zero, one or several model attempts. Only the direct action
  owns its route usage. `report["reasoning_usage"]` and a corresponding
  receipt's `usage` describe the **same** spend. Never add the two, the
  individual attempts, enclosing workflow timings or the parent ledger.
- `Connections` binds a receipt to the exact call, even when another thread
  is sending an identical request. Each receipt records the settings revision,
  routing policy root, selection basis, eligible count and dispatched attempts.
  The learning projection replaces requested and reported identifiers with
  `librsi.identity.digest(identifier)` and marks `identity_format="sha256"`.
  Compare known IDs locally. Digests are linkable and guessable, so they still
  belong inside the host's data boundary. The host's in-memory
  `session.receipts` retains the original IDs.
- A retained allowance can exceed real spend. An unconfirmed send keeps
  the reservation, leaving reported amounts absent and their sources
  `unknown`. A known token count can support an estimated cost. A refusal
  before dispatch creates no provider receipt. Missing historical receipts
  alone do not prove that a backend did no work.
- An `answer` passed the model envelope check. Check the native action's
  disposition for host acceptance, the measurements for actual testing,
  and the independent review, verification and activation outcomes for any
  stronger claim. A reflection is advisory. Receipt details never enter the
  next proposer context, which retains the existing aggregate usage channel.
  Native requests and results can contain sensitive inputs and outputs.

The operation metadata binds `model_receipt_root` to
`digest([operation.root, operation.metadata["model_receipt"]])`. Replay of a
cached call and history reconstruction check that binding, the role, the
canonical request and the usage copy. This detects inconsistent records.
Metadata lies outside semantic identity and does not authenticate an external
invoice against a hostile writer. Durable reuse begins at the host's result
write. A process lost between external dispatch and that write still needs
host-side reconciliation. A hard interrupt propagates, retaining conservative
in-process accounting.

## Preview a text request without disclosure

```python
preview = connections.preview_completion(
    "candidate-generation", prompt, revision=reviewed_revision, complexity=0.75
)
```

Preview uses the same UTF-8 size, output allowance, role restrictions,
complexity and model eligibility as `Session.complete`. It neither invokes a
provider nor checks out an allowance. The returned indexes refer to the
pinned settings. They describe initial eligibility under that policy's
full budget. They do not predict later consumption, a learned monitor's
routing choice or authority at send time. Supply reviewed indexes through
`allowed_choices` when binding the session. Dispatch still needs explicit
disclosure, an authorized role, a live budget and an independent host
validator. Structured calls use `preview_reasoning` and `respond`.

## Focused evidence

- [AdaptiveLoop receipt cases](../../../tests/test_learning_model_receipts.py)
  use a deterministic local provider. Its 128-token invoice is a fixture,
  not a measured LLM benchmark. A crash after caching and before submission,
  followed by reopen and replay, produced six actual training measurements,
  one provider dispatch and two routing compute units. A separate follow-up
  charged 19 tokens for reflection and 17 + 128 for an invalid proposal and
  successful fallback. Concurrent identical requests retained 31 and 79
  tokens separately. The tests also cover withheld calls, cancellation,
  uncertain transport, overrides, nested accounting and altered metadata.
- [Completion preview cases](../../../tests/test_provider_completion_preview.py)
  compare all six text roles against actual dispatch, including a pinned
  role, changed complexity, a multibyte prompt, stale settings, wrong
  request types, typed-only providers, unavailable context and low budgets.
