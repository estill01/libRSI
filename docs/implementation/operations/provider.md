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

## Meter generation inside a session

Run the [offline comparison](../../../examples/session_generation.py) from
a checkout with libRSI installed. Repeating the command uses the same two
durable sessions.

```sh
python -m examples.session_generation --directory /tmp/libRSI-routing-study
```

Each arm uses the existing support simulator. The host evaluates dictionary
coverage on 50 development tickets at 12 registered depths. The direct arm
chooses the shallowest maximum. The provider arm sends only depth/count pairs
to a deterministic local protocol fixture using `candidate-generation`.
It can propose one approved depth. Separate session evaluators then measure
routing accuracy on development, confirmation, verification and audit panels.
No ticket text, reference answer or protected observation goes to the
provider. Neither arm deploys a change.

| Observed in the finite simulator | Direct control | Provider fixture |
| --- | ---: | ---: |
| Recommended depth | 2 | 2 |
| Correct in a separate audit, out of 50 | 45 | 45 |
| Original correct, out of 50 | 40 | 40 |
| Simulated USD including session checks | 13 | 13.000128 |
| Metered preparation units | 600 | 602 |
| Model calls / fixture tokens | 0 / 0 | 1 / 128 |

Both arms improved simulated accuracy from 80% to 90%. The direct rule cost
less. This validates attribution and a no-additional-benefit control. It
provides no estimate of real model quality, traffic or pricing. Returning
depth 1 instead changed the audited result to 44 out of 50.

### Host contract

1. Keep proposal discovery during planning pure. Register a trusted
   `Host.prepare(*, ledger, ...)` callback and a maximum preparation quote.
   The optional `operation_id` parameter supplies a stable host operation ID.
   Bind provider and policy revisions to the host version. Preview and pin
   the session plan before executing.
2. Opt in with `preparation_meter="ledger"` only when the callback charges
   **all** work through the supplied ledger. Plain preparation keeps its
   existing fixed quote and historical identity. The ledger variant reserves
   the maximum and reports the inclusive debit once. Use the session's
   `receipts` to compare `maximum`, `actual` and `status`. A pre-send denial
   in this example retains the 600 local coverage checks and charges no
   model calls, tokens or dollars.
3. Return only allowed candidates and optional public notes. Changes to the
   spending grant during the call withhold candidates and retain incurred
   debits. Check provider-specific consent at dispatch. Revoke or cancel with
   the owning session controller when the session's permission changes.
   Cancellation cannot interrupt a third-party call already in flight.
4. Reserve costs before uncertain work. Raise `UncertainCharge` when an
   external invoice cannot be established. A lost reply or interrupted
   settlement leaves an outstanding dispatch, blocking another send. The
   operator must reconcile the original action with the authoritative
   debit through `Sessions.reconcile`. A recorded `minimum` is a floor for
   this local account, including any retained provider allowance. It can
   exceed a final external bill. Reconciliation without a result grants no
   approval. If a process dies before it records the floor, the full
   reservation stays open. Keep the provider's records separately.

[Focused regressions](../../../tests/test_session_generation.py) exercise both
methods, a changed valid proposal, replay, low budget, pre-send denial,
malformed answers, in-flight provider and session revocation, expiry, pause
and reauthorization, overrun, unknown spend and a crash immediately before
settlement.
