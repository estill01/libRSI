# Plan and control an improvement session

A session binds a goal, a particular system, its evaluator, independent case sets and spending authority. The host registers executable code once. A caller supplies a goal or delegates it to the host and may narrow the registered budget. Planning produces a decision and specific questions before paid work starts.

## Run the offline example

From the source checkout with libRSI installed, run the bundled support simulator. Its costs are simulated dollars and its surveys are simulated responses. This experiment cannot establish the effect on live customers.

```sh
python -m librsi.cli --data-dir .support-demo session plan support \
  --factory examples.session_support:service_factory --input - --human <<'JSON'
{"request":{"objective":"Improve customer satisfaction without increasing response latency.","caps":{"dollars":100}}}
JSON

python -m librsi.cli --data-dir .support-demo session start support \
  --factory examples.session_support:service_factory --input - --human <<'JSON'
{"session_id":"service-1","request":{"objective":"Improve customer satisfaction without increasing response latency.","caps":{"dollars":100}}}
JSON
```

The first command previews the measurement definitions and required reserve. The second authorizes a bounded investigation. Inspect the structured result by omitting `--human`. In this fixture the survey rate rises from 35% to 80% and p95 latency drops from 204 to 169 ms. The evidence covers the finite simulated population. The original serving configuration remains active.

A second registered host demonstrates a minimum gain followed by a review pause.

```sh
python -m librsi.cli --data-dir .support-demo session start routing \
  --factory examples.session_support:service_factory --input - --human <<'JSON'
{
  "session_id": "accuracy-1",
  "request": {
    "objective": "Increase accuracy by at least 10% relative to the current system. Keep improving while the gains are worthwhile. When further progress becomes small, show what changed, how far we might get and what another round would cost. Wait for my decision."
  }
}
JSON
```

The minimum is 88% from an 80% baseline. The simulator qualifies a 90% recommendation. It preserves that recommendation while testing further changes. A pause stops spending. Issue `report` with `{"session_id":"accuracy-1"}` to inspect the forecast, alternatives and current checkpoint. Replaying the same start request does not buy another round.

The `combined` host measures all three outcomes on simulated tickets. It ranks customer satisfaction first and routing accuracy second. Meeting the combined target requires the minimum accuracy gain and protection of p95 response latency. Preview the combined request with the same factory.

```sh
python -m librsi.cli --data-dir .support-demo session plan combined \
  --factory examples.session_support:service_factory --input - --human <<'JSON'
{
  "request": {
    "objective": "Here is my support agent, ticket history and a $100 limit. Improve customer satisfaction without increasing response latency. Increase accuracy by at least 10% relative to the current system. Keep improving while the gains are worthwhile. When further progress becomes small, show what changed, how far we might get and what another round would cost. Wait for my decision."
  }
}
JSON
```

## Bind a request in Python

The example registration supplies a finite population, approved evaluation logic, available changes, a protected metric catalog and a hard cap. Replace this registration with your own [measurement contract](session-metrics.md) and [policy](session-policies.md) for a deployed system. Use a separate profile for independent investigations with fresh evidence.

```python
from dataclasses import replace
from examples.session_support import registration
from librsi.sessions import Request, Sessions

host = registration(accuracy=True)
request = Request(
    objective="Increase accuracy by at least 10% relative to the current system.",
    caps={"dollars": 100},
)
with Sessions(".routing-demo", host) as sessions:
    preview = sessions.plan(request)
    if preview["ready"]:
        pinned = replace(request, expected_plan=preview["root"])
        report = sessions.start("routing-1", pinned)
        print(report["status"], report["spent"], report["recommended"])
    else:
        print(preview["questions"])
```

`Sessions.plan` reads registered metadata without opening the session database, performing model calls or executing evaluations. The surrounding service can initialize its own local stores at startup. The optional `expected_plan` pins the preview to admission. A revision change to the evaluator, cohort, target, metric, policy or limits invalidates that approval. Use a new session ID for a materially changed request. Never change an executable binding without updating its registered version.

The five inputs resolve independently.

| Request field | Supplied value | Delegated behavior |
|---|---|---|
| `objective` | A registered metric phrase or typed `Goal` | Use `host.goal` or ask which outcome to improve |
| `target` | A registered target ID | Use the host's versioned target and allowed scope |
| `evaluator` | The exact evaluator ID | Use the registered evaluator and its independent reference |
| `cases` | The approved case source ID | Use the registered cohort manifest |
| `caps`, `policy` | Resource ceilings and a typed `Policy` | Use the host grant and policy, preserving every unsupplied cap |

A plan records input origins, revisions, assumptions and permissions under `sources`. The estimated minimum covers one quoted round with preparation and all mandatory checks. This figure describes required available funding. The report records actual charges separately. The budget is the upper spending limit. The `reserve` includes independent confirmation, verification and audit, plus a quoted adoption cost when requested. Only admitted work can execute the host's metered preparation callback. Proposed candidates must stay inside the declared scope. Preparation cannot change a protected field, evaluator, budget or application permission.

The `resolution` view explains partial delegation. It identifies typed, text or delegated goal input, the identities of supplementary typed rules, the supplied cap names and the policy's origin. These details are derived from the recorded inputs and excluded from the plan digest. Supplying a dollar limit leaves the host's other caps intact. A registered study and scorer must support the resolved measurements before the plan is ready.

### Verify an independent service audit

For ordinary sessions `live_claim` defaults to false. A true value supports an improvement on the audited live survey panel. It says nothing about deployment or other populations. The local operator must register the observer, its key identity and a maximum age before admitting the request. A client cannot add these fields to a request.

Start with a non-census host whose primary survey metric names the independent service as its reference. Keep historical tickets in development. Use fresh independent panels for the randomized study. The final panel cannot contain historical outcomes with a preset `outcome_time`. Synthetic and simulated panels are ineligible. This example assumes the owner authorized a matched design and chose the effect, deviation and response floor before collecting data.

```python
from dataclasses import replace
from librsi.sessions import OutcomeSource
from librsi.sessions.studies import bind_study

def register_service_audit(base, verify_signature, key_id):
    study_host = bind_study(
        base, outcome="satisfaction", effect=0.10, sd=0.25,
        permissions=("randomized",), protocol="matched-survey-v1",
        minimum_response=0.90,
    )
    source = OutcomeSource(
        reference=base.goal.primary.reference, key_id=key_id,
        max_age=3600, verify=verify_signature,
    )
    return replace(study_host, outcome_source=source)
```

The operator supplies a local `verify_signature(message, signature)` function that returns the boolean `True` only for a valid signature under the pinned key. Use a new key ID when rotating the key or changing verification logic. Keep signing authority with the independent observer, separate from the evaluator. Protect the profile database, the verifier and the host clock. The session process trusts these components.

Define the evaluator with an explicit `operation_id` keyword. Forward that ID, the executed configuration and the registered cohort to the authorized service. The observer must check the assignment and collect its own responses under the registered protocol. On each audit arm it signs the bytes from `outcome_message` over those observations, including the [study fields](session-inputs.md). It must never sign arbitrary rows submitted by the evaluator.

```python
from librsi.sessions import Batch, OutcomeReceipt, outcome_message

def sign_panel(sign, operation_id, configuration, cohort, rows, observed_at):
    message = outcome_message(
        operation_id=operation_id, configuration=configuration,
        cohort=cohort, rows=rows, observed_at=observed_at,
    )
    return sign(message)

def forward_audit(rows, observed_at, signature):
    return Batch(rows, outcome=OutcomeReceipt(observed_at, signature))
```

The first function runs at the observer. The second returns the observer's exact rows and detached signature from the evaluator. Include any itemized invoice through `Batch.actual` as usual. Timestamps use the same seconds and precision as the session clock. The observation must fall between dispatch and verification. The operation binds the session, plan, configuration and a fresh challenge, so a receipt from another profile cannot qualify even if the session IDs match.

Each audit arm must authenticate. The complete study must pass the response, target and protection checks. Both lower confidence bounds for the primary survey gain must be positive against the baseline and incumbent. Missing, stale or invalid receipts fail the audit and retain the charges. After verification the session keeps an aggregate receipt digest and the oldest observation time. Reopening a report checks freshness without collecting another survey. The claim lapses at the maximum age, on grant expiry or when the serving revision or monitoring evidence invalidates the result.

A signature authenticates the observer's statement. The operator is responsible for real customer participation, honest allocation, representative traffic, bias checks and permission to collect outcomes. Keep an independent archive of the signed statements if external verification is needed.

Preview prices alternatives to the registered initial configuration. The serving version can change which alternatives are eligible at execution. Scheduled work needs a route that satisfies both the lifetime grant and every period limit. Preparation can run before a renewal, while the search, independent checks and final obligations need to fit together. A `seconds` limit in either grant requires a positive time quote for each executed stage and search route, including any configured preparation, application or monitoring work. The schedule's `period_seconds` sets the renewal interval and is separate from the time charged to a task.

### Text and typed criteria

The offline intake accepts a bounded vocabulary of registered measurements, directions, explicitly relative gains, percentage points and strict non-regression. For example, `Improve customer satisfaction without increasing response latency` is equivalent to the following typed goal on the support registration.

```python
from librsi.sessions import Criterion, Goal, Request

metrics = registration().metrics
latency = Criterion(metrics["latency"], role="constraint")
typed = Request(Goal((Criterion(metrics["satisfaction"]), latency)))
mixed = Request("Improve customer satisfaction", constraints=(latency,))
```

Use `Request.to_dict()` for JSON transport. Ambiguous measurements, incompatible units, an unsupported utility or a missing cost quote yield `needs-information`. Text alone cannot supply an observation, authorize a new executable or lift a spending limit. More complex thresholds, subgroup protections and trade-offs use the typed contract.

### Mix supplied decisions with delegated work

Use the keyword-only `criteria` argument to supplement a plain-language goal with a registered objective, threshold or protection. The existing `constraints` argument accepts protections only. With no text, supplying an objective criterion defines the objective. Supplying only protections delegates the primary objective to the host. In both cases, registered protections remain in force.

```python
from examples.session_support import COMBINED, SUPPORT, registration
from librsi.sessions import Criterion, Request, Sessions

host = registration(combined=True)
accuracy = Criterion(host.metrics["accuracy"], kind="relative", target=0.10)
mixed = Request(SUPPORT, criteria=(accuracy,))
with Sessions(".combined-demo", host) as sessions:
    plans = [
        sessions.plan(request)
        for request in (Request(COMBINED), mixed, Request(host.goal))
    ]
    assert all(item["ready"] for item in plans)
    assert len({item["goal_root"] for item in plans}) == 1
    print(plans[1]["resolution"])
```

These requests bind the same measurements and priorities. Their individual plan identities preserve how those decisions were supplied. A typed binding can disambiguate a term such as “accuracy” when it identifies exactly one of the registered interpretations. Conflicting thresholds, changes to protected rules and unsupported qualifiers produce questions before preparation or evaluation.

An unranked multi-objective goal can return a frontier for review. Economic and diminishing-return policies also need one agreed measure of progress. Supply `Goal.optimize`, ordered `priorities` or bounded normalized `weights`. A text request can inherit the host's declared preference rule when the complete objective set matches. A typed `Goal` keeps its own rule. The report's `progress_unit` identifies the scale used for forecasts. A cost metric included in the primary objective or weighted utility cannot also provide estimated per-use savings.

Dollar-based stopping, least-cost and economic policies require a dollar grant and a dollar quote for each route. State zero explicitly for a free route. A fixed search can use compute-only limits. See [bounded exploration](exploration-sessions.md) for optional probes, delayed-gain forecasts and explicit review after a probe limit.

## Register a shared service

Create a trusted startup factory in an importable module. The example uses the same pattern as `examples.session_support:service_factory`.

```python
from librsi.service import LibRSIService

def service_factory(*, data_directory, limits):
    return LibRSIService.local(
        data_directory,
        limits=limits,
        session_hosts={"support": registration(), "routing": registration(accuracy=True)},
    )
```

All session transports are opt-in. Existing service operations remain available. Each host name has its own durable profile. Python callers can use `service.session("plan", "support", {"request": mixed.to_dict()})` to obtain the same public response as the network clients. A trusted process supplies `role="mutate"` or `role="apply"` when authorized. Keep factory loading and role selection outside all untrusted inputs.

| Operation | JSON payload | Effect |
|---|---|---|
| `plan` | `{"request":{...}}` | Preview and ask for missing information |
| `start` | `{"session_id":"run-1","request":{...}}` | Admit a new run or reopen its durable state |
| `status` | `{"session_id":"run-1"}` | Inspect current status and spend |
| `report` | `{"session_id":"run-1"}` | Inspect direct measurements, proposals, forecast and alternatives |
| `pause` | `{"session_id":"run-1"}` | Stop new dispatches |
| `resume` | `{"session_id":"run-1","checkpoint":"...","approval_id":"decision-1","amount":13}` | Authorize a single additional allowance within the remaining grant |
| `cancel` | `{"session_id":"run-1"}` | End the session and retain the report |

On a review pause, copy the current checkpoint from a write-authorized report. A numeric `amount` of zero declines further work. A positive number authorizes dollars, including independent checks. The routing example needs $13 to cover the round and fresh audit. To authorize a compute-only or mixed grant, supply an object naming every capped resource and its approved increment, for example `{"evaluations":4,"model_calls":0}`. Include at least one positive value. Authorization always stays within the original lifetime caps. A stale checkpoint cannot authorize work. Reusing an approval ID cannot authorize another increment. A scheduled host still needs its operator's worker to execute due work. Scheduling, receipt reconciliation and manual monitoring are host operations.

Responses use the existing service envelope. Read the JSON decision under `data` and the plain-language rendering under `data.summary`. Compare `goal_root`, `policy_root` and the report's `outcome_root` across transports. A report includes the active and recommended configurations separately. The public view excludes raw observations, preparation notes and arbitrary evaluator evidence. Register only public metric definitions, scope descriptions and configuration values. Keep references to secrets and all held-out labels in private host storage.

For a shareable Python report use `sessions.public_report(session_id)`. It applies the registered service's read-only disclosure rules and excludes the approval checkpoint. Trusted local calls such as `sessions.start(...)` and `sessions.report(...)` include private operator metadata. Keep those results inside the host. Discovery registrations have their own public projection through the discovery service.

Compare `baseline_version`, `recommended_version` and `active_version` to determine whether a recommendation reached service. Each version binds the registered target revision and its configuration. A report can retain a verified recommendation after the user declines additional work. The checkpoint is a separate reference to the current spending decision. Reviewing a report consumes no additional evidence and cannot publish a candidate.

### HTTP

Install both HTTP and MCP with `python -m pip install '.[service]'`. The `server` extra supports HTTP alone and the `mcp` extra supports MCP alone. To use the simulator over HTTP, configure the process's `LIBRSI_HTTP_MUTATE_TOKEN` through its secret manager and start the service from the checkout.

```sh
python -m librsi.http --data-dir .support-demo --factory examples.session_support:service_factory
```

Send the same operation payload to `POST /v1/sessions/{name}/{operation}`. For example, a write-authorized client can inspect a paused run with its checkpoint.

```sh
curl --fail --silent --show-error \
  --header "Authorization: Bearer $LIBRSI_HTTP_MUTATE_TOKEN" \
  --header 'Content-Type: application/json' \
  --data '{"session_id":"accuracy-1"}' \
  http://127.0.0.1:8000/v1/sessions/routing/report
```

Without a configured token policy, session operations are read-only. With bearer authentication, read-only callers can plan, inspect status and read reports without approval IDs or checkpoints. Mutation requires a write grant. Automatic application additionally requires the host's `allow_adoption`, explicit `mode="automatic_if_qualified"`, an application grant and successful verification. For the CLI, opt in with `--apply`. Public requests may narrow caps and select registered inputs. The process owner fixes the stopping policy for public transports.

### MCP

Launch `python -m librsi.mcp --data-dir .support-demo --factory examples.session_support:service_factory` with the same trusted startup configuration. The `librsi_session` tool accepts three arguments.

```json
{"name":"routing","operation":"report","payload":{"session_id":"accuracy-1"}}
```

The tool permits recommendation and checkpoint control. It cannot authorize or resume automatic application. Public requests accept JSON data only. Unknown bindings, callback fields and attempts to expand the host grant fail before dispatch.
