# Connect an optional model

Run `librsi observe` and open **Models**. Leave model use **off**
to inspect investigations, try the offline demos or preview a goal.
The [receipt routing demo](observatory-routing.md) exercises the real router
and monitor with synthetic responses. It needs no account.

## Make a first connection

1. Choose a source below. For a hosted API, make its named key available to
   the observatory process through the host's secret manager or environment
   **before startup**. For a local server, start it separately. No provider
   receives data when the dashboard opens or when you add its registration.
2. Add the connection and explicitly check it. The built-in check requests
   `GET /models`. It sends the configured authorization header where needed.
   It sends no task and requests no inference. Pick a model returned by the
   server or enter an exact ID if its list is absent or incomplete.
3. Start with **manual** selection. Set an output limit, a total token limit
   and a call limit. For a hosted model, also set an upper bound on dollars
   per million tokens and a dollar cap. Use an operator-approved rate that
   covers every billable token type. Check the current provider terms.
4. On a target that permits reflection, review the disclosure in the goal
   preview. The host checks the current settings against a representative
   typed request using `book.preview_reasoning(request, revision=...)`.
   This performs local eligibility checks without starting a session.
   Review the requested account, model, effort and any possible fallback.
   The actual inputs and remaining budget must still pass admission. The
   reviewed choices are a ceiling on disclosure, even if a shorter prompt
   could fit a different model.
   Starting that investigation with reflection enabled **can incur
   model charges**. After measurement the model may suggest a follow-up.
   The task includes the decision, check outcomes and pair counts with a
   fixed instruction and proposal schema. Raw examples, the goal text and
   private application settings stay on the host. The suggestion cannot
   alter the comparison, approve a change or trigger another investigation.
5. Inspect the routing receipt beside the outcome. Disable a connection to
   block further use. Removing a selected connection turns model use off
   and clears the selection so another account cannot inherit a role.

| Connection | Inference interface | Credential source |
| --- | --- | --- |
| OpenAI | `https://api.openai.com/v1/responses`, text responses, `store=false` | `OPENAI_API_KEY` |
| Anthropic | `https://api.anthropic.com/v1/messages`, text responses | `ANTHROPIC_API_KEY` |
| Ollama | `http://127.0.0.1:11434/v1/chat/completions` | None |
| LM Studio | `http://127.0.0.1:1234/v1/chat/completions` | None |
| Registered compatible endpoint | Operator-selected `/chat/completions` | Host-selected source |
| Registered Python backend | Host-supplied callable or structured backend | Host owns authentication |

**Ready** means the host has the configured source. **Unchecked** means
discovery has never run. **Available** and **empty** describe a model list
from the last check. **Manual** means the adapter offers no listing.
**Unavailable** can indicate an absent credential or a failed check.
**Changed** requires reviewing and registering the provider again. A list
shows at most the first 512 entries of the first page. An entry establishes
neither remaining quota nor fitness for a specific role, output length,
effort or quality requirement. A loopback endpoint may itself contact other
services. Verify its behavior before disclosing sensitive data.

## Choose a policy

| Mode | What happens |
| --- | --- |
| `off` | No model session can start. |
| `manual` | The first authorized account, model and effort apply unless the role has its own pin. Failure stops the task. |
| `auto` | Only explicitly listed choices compete, including several models or efforts on one account. A pinned role still uses exactly its selected entry. |

The initial automatic policy uses owner-supplied estimates. **Economy**
minimizes the stated rate. **Quality** prioritizes quality multiplied by
reliability. **Latency** minimizes the expected milliseconds. **Balanced**
prefers economy for ordinary tasks and quality when caller-supplied
complexity is at least 0.5 on a 0–1 scale. **Local** restricts candidates
to local sources and applies balanced ordering. A host can supply a
[qualified policy](#learn-from-outcomes) for automatic choices.

Disabled, missing, changed or unsupported providers are ineligible.
Automatic ranking also skips a provider whose last catalog check failed.
A manual ID remains useful when a provider lacks a working list. The
configured quality floor, context size, token and cost ceilings still
apply. A pin that fails any required check stops the task. For an alias,
set `revision` to the required reported snapshot when the provider returns
a dated model ID. The request sends `model`. A reported ID must match
that ID or the explicit snapshot. A requested revision requires a matching
reported revision or exact snapshot ID. The HTTP adapters require a reported
model and reject a conflicting reported provider. An unreported effort stays
unknown.

Automatic escalation is optional. If the first answer fails the proposal
contract, the native router can try one eligible fallback within the same
limits. A refusal, a truncated HTTP response, a transport failure with an
uncertain bill, a conflicting identity, a denied permission or an exhausted
allowance stops further attempts.
Missing external evidence should stop model work altogether. Set
`missing_evidence=True` on the Python call in that situation.

## Register compatible servers at startup

Use `librsi observe --connection-file /path/to/providers.json` to add trusted
OpenAI-compatible accounts. This is a host setting. The browser can select
only registered IDs. It cannot supply endpoints, environment variable names,
credentials, Python imports or file paths.

```json
{
  "schema": "librsi.providers/v1",
  "providers": [
    {
      "id": "desk",
      "label": "Local lab",
      "revision": "desk-v1",
      "base_url": "http://127.0.0.1:8080/v1"
    },
    {
      "id": "research",
      "label": "Approved research account",
      "revision": "account-v2",
      "base_url": "https://inference.example.invalid/v1",
      "credential": "RESEARCH_API_KEY",
      "efforts": ["default", "high"]
    }
  ]
}
```

Replace the example addresses with your approved servers. Use a small
regular file owned and writable only by the operator. Remote endpoints
require HTTPS and a host-approved environment variable name ending in
`_API_KEY` or `_TOKEN`. Only the literal loopback addresses `127.0.0.1`
and `[::1]` support plaintext HTTP or no credential. Redirects are refused.
Opt into non-default efforts only when the endpoint accepts
`reasoning_effort`. Discovery uses the same base URL and credential.

Keep **all credential values** out of this file, labels, model IDs, prompts,
URLs, command arguments and exported records. Restart after changing the
environment. Give distinct accounts distinct IDs and change the registration
revision when account ownership or backend behavior changes. A credential
value is never part of a persisted identity, so rotating it under the same
source name cannot identify an account change. The host must enforce this
boundary. Restrict access to both the local workspace and the running host.

## Use the same policy from Python

This complete example uses one deterministic local fixture. The model-use
switch, disclosure permission, role scope and shared budget are independent.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from librsi.providers.connections import Completion, Connections, Provider
from librsi.reasoning import ReasoningRequest
from librsi.records import Observation
from librsi.resources import Budget, Ledger


def propose(call):
    text = '{"content":{"summary":"Review costs","observations":["Two cases"],"open_questions":[]}}'
    return Completion(text, model=call.model, tokens=52, cost_usd=0)


with TemporaryDirectory() as scratch:
    fixture = Provider("demo", "Offline fixture", propose, local=True)
    book = Connections(Path(scratch) / "models.db", providers={"demo": fixture})
    added = book.update(dict(
        action="add", provider="demo", revision=book.view()["revision"]
    ))
    policy = dict(
        mode="auto", models=[dict(provider="demo", model="fixture-v1")],
        calls=1, tokens=4096, max_usd=0, output_tokens=256,
    )
    saved = book.update(dict(
        action="configure", revision=added["revision"], policy=policy
    ))
    ledger = Ledger(Budget(model_calls=1, tokens=4096, compute_units=2, max_cost_usd=0))
    session = book.session(
        ledger, revision=saved["revision"], roles=("reflection",), disclosure=True
    )
    observation = Observation(kind="case-count", value={"n": 2})
    request = ReasoningRequest(
        request_id="demo-1", kind="reflection", instruction="Suggest a next step.",
        input_refs=(observation.ref,), lineage=(observation.ref,), context={"n": 2},
    )
    proposal = session.respond(request)
    print(proposal.content["summary"], session.receipts[-1]["usage"])
```

Use `book.view()` for a read-only snapshot. Every `book.update` requires the
current revision. The actions `add`, `check`, `disable`, `enable` and `remove`
take `provider`. The `off` action takes just the revision and disables
inference even if registrations have changed. The `configure` action
replaces the full `policy`. A changed
revision invalidates pending sessions. Do a fresh review instead of retrying
an edit automatically. A host may pass `before_send` to check revocation or
cancellation immediately before each attempt. Already-sent data and external
work cannot be recalled. A stale result is withheld even if the call incurred
charges. If the settings change while the call is in flight, the validation
callback gets no answer. A change during validation also prevents the result
from being returned or entering `session.records` as a successful decision.

A policy accepts up to 32 entries. Each has `provider`, `model` and optional
`revision`, `effort`, `context`, `quality`, `reliability`, `latency_ms` and
`usd_per_million`. The global `preference`, `minimum_quality` and `escalate`
govern automatic choices. Map `roles` to zero-based model indexes, for example
`{"reflection": 1}` for the second entry. To try two reasoning efforts on
one model, list that model twice with different authorized efforts.
When editing a pinned entry in the browser, explicitly reassign or clear
its role before removing or replacing it. Check fresh model-specific rates
and version requirements after changing an account, model or effort.

For the same restriction as the goal form, pass the reviewed
`allowed_choices=preview["choices"]` to `book.session` with the same revision.
These are indexes into the pinned policy. This can only narrow the set.
A role pinned outside this subset is unavailable. The preview's primary
and conditional fallback use the initial settings and default complexity.
No fallback may spend resources the ledger no longer has.

The session implements `ReasoningBackend`. Supply it to an `IntakeAgent`
when the host has separately authorized disclosure of intake data and the
roles it needs. Use `respond` for native reasoning kinds such as
`intake-routing`, `goal-operationalization`, `hypothesis-generation` and
`reflection`. The structured result retains the exact request and input
lineage. For separate text tasks, use `session.complete("planning", prompt,
validate=check)` with a host acceptance check. Other text roles include
`candidate-generation`, `evaluation`, `independent-review`, `repair` and
`strategy-selection`. A role name grants no authority to verify its own
proposal. Keep labels, independent scoring and change approval outside the
model.

## Register a host backend

Use `librsi observe --provider-factory my_app.models:register` with a
trusted importable factory returning a `Provider`. See the
[local fixture](https://github.com/estill01/libRSI/blob/main/docs/implementation/observatory/fixture_models.py) and
[browser walkthrough](https://github.com/estill01/libRSI/blob/main/docs/implementation/observatory/browser-notes.md#optional-model-connections).

An operator can register any bounded `Provider` in Python. Its callable
receives an `Inference` with the approved model, effort, prompt, optional
structured request, output limit, token and dollar ceilings and timeout.
Return a `Completion` with only the metadata the service actually supplied.
Use `tokens` for the total and `output_tokens` for its output component
when the service reports it. Omit each unavailable counter.
Use a fresh revision when the implementation changes. The host must enforce
the deadline and the declared cost ceiling at the service boundary.

For a fixed structured backend use `backend_provider`. An embedding host
that already owns an authorized Codex executor can register it directly.

```python
from librsi.providers.codex import CodexAppServerBackend, CodexExecutor
from librsi.providers.connections import Connections, backend_provider


def register_codex(path, executor: CodexExecutor, model: str):
    provider = backend_provider(
        "lab", "Authorized host", CodexAppServerBackend(executor),
        model=model, revision="lab-v1",
    )
    return Connections(path, providers={provider.id: provider})
```

The host binds the executor to the exact account and fixed model, supplies
its authorized interface and enforces independent resource limits. This
adapter accepts structured requests only. Its listing is a declaration,
and the typed backend returns no provider usage receipt. A host needing
confirmed usage or model identity should implement `Provider` directly.
There is no automatic login, session discovery or dependency on a particular
host to install or use the observatory.

## Interpret resource use

`session.receipts` records the policy revision, selection basis, eligibility,
attempts and charges. Inspect `requested` and `reported` separately. A missing
reported account, model revision or effort is unknown. The provider name in
`requested` identifies the allowed account binding. The receipt omits raw
prompts, outputs, authorization headers and error bodies.

- A request reserves one token per UTF-8 prompt byte, 256 envelope tokens
  and the full output allowance. This deliberately conservative estimate can
  reject a request that a provider's tokenizer would fit.
- The ledger counts dispatch and verification work as well as model calls.
  Before each attempt, the native router enters the host's optional
  `admission(expert, ledger)` context. The model session uses it to check
  permissions and reserve tokens and dollars. If entry fails, the fixed
  call reservation is released. A denied fallback can therefore appear
  in the native trace without a second provider call. Admission callbacks
  must leave all provider work to the binding.
  Reopening a session on the same investigation ledger and settings revision
  cannot reset the allowance. The calling application owns any longer-term
  or cross-process budget.
- `token_source` and `cost_source` distinguish measured values from unknown
  ones. A price computed from reported tokens and a configured rate is
  `estimated`. `charged_tokens` and `charged_usd` show the ledger debit.
  If the provider reports neither, the full reservation remains charged.
  A zero local rate does not establish that hardware or time is free.
- Contradictory token counters invalidate the reply. The ledger keeps at
  least the reservation and uses the larger count if the provider reports
  more. A reported output count over the output limit stops the investigation
  even when the combined token count fits. The actual invoice remains.
- The provider remains responsible for enforcing the declared bounds.
  A reported overrun is recorded in full and cancels the ledger tree.
  A client timeout cannot prove that a remote service stopped work. Reconcile
  interrupted calls before authorizing more spend. When interrupted before
  a native decision, the receipt has no final `usage` and retains the maximum
  debit per interrupted attempt. A host that disappears before recording
  a response can leave an Observatory snapshot with `unconfirmed_model_use`.
  The previous totals are only a lower bound. Check the external invoice.
  The shared ledger remains authoritative.

## Learn from outcomes

Keep deterministic or cached methods in the comparison when they can solve
the task. Use [native routing](discovery-routing.md) to learn on development
cases, include collection and fitting costs, then compare with the incumbent,
best fixed expert and a simple rule on fresh cases. Supply independent labels,
the cost of required checks and a qualified fallback. The dashboard does
not train from private prompts or quietly change user settings.

For model-backed tasks a host may bind the exact `session.experts` and pass
an already qualified `RouteMonitor` as `monitor=` to `book.session`.
The available pre-dispatch features are `role`, `bytes`, `complexity` and
`output_tokens`. Feed independent feedback for `session.records` back to
`monitor.observe`. These private records hold the native request and decision
with digest references in place of prompt and answer text. Repeating the
same text task retains its case digest. Supply `group` and `cluster` when
requests share populations or sources of dependence. The next automatic
choice consults the current policy, including a restored incumbent after a
suspension. Changed expert roots, missing permissions or unsupported required
checks block use. Pins retain priority over learned choices.

[Connection tests](https://github.com/estill01/libRSI/blob/main/tests/test_observe_connections.py) cover registration,
loopback HTTP, persistence and discovery. [Routing tests](https://github.com/estill01/libRSI/blob/main/tests/test_observe_connections_routing.py)
exercise fixed endpoints through protocol fixtures, account and revision
checks, cancellation, shared budgets, escalation and monitored recovery.
They establish behavior with deterministic inputs. Live provider quality,
quota, cost and reliability still require separately authorized measurement.
