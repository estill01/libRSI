# Managed service, HTTP, and MCP

`LibRSIService` is the single transport-independent service facade. It delegates
target admission, durable run state, canonical actions/results, outcomes, and
knowledge storage to `ExternalAgentController`; `ManagedServiceRunner` is only a
bounded dispatcher over that same controller. HTTP and MCP call the facade and do
not own sessions, workflow state, scheduling, semantic decisions, or application
authority.

## Installation and entrypoints

The [computational stack](dependencies.md) ships with the core library.
Install the desired transport from a checkout using its named extra.

```console
python -m pip install -e '.[server]'
python -m pip install -e '.[mcp]'
python -m pip install -e '.[service]'
```

The corresponding executables are `librsi-http` and `librsi-mcp`. HTTP uses
FastAPI/Uvicorn. MCP uses the maintained MCP Python SDK and supports local stdio
and stateless Streamable HTTP. Neither executable starts a model, coding agent,
provider, scheduler, or another app-server process. An embedding host supplies
capability implementations and owns any such provider process exactly once.

## Service lifecycle

For plain-language goals, configure the optional [goal intake agent](goal-intake.md).
`POST /v1/intake` (or MCP `librsi_intake`) selects a registered target adapter,
collects observations, establishes measurable criteria, generates competing
hypotheses, and submits the canonical admission and workflow request. It returns
either a durable run ID or specific questions. The HTTP/MCP executables accept
`--factory module:callable` to configure intake and provider implementations once.
Intake does not execute experiments or grant application authority; started runs
continue through the lifecycle below.

Every run begins from a canonical `TargetAdmission`, which binds its exact target
snapshot, objective, evaluation contract, capability route and posture, application
governance requirement, evidence baseline, and resource ceilings. A caller then:

1. starts validation, investigation, improvement, or governed RSI and retains the
   explicit canonical run ID;
2. reads status or the exact next action and result schema;
3. either submits an externally produced typed result or asks the managed runner for
   one explicitly bounded pass; and
4. reads the canonical v1 outcome projection only after the run is terminal.

The SQLite admission, runtime, and knowledge stores are reopened on every process
restart. Transport sessions are never state authority. Duplicate, divergent,
out-of-order, or stale submissions are rejected by the shared controller and workflow
validators before a transition is appended.

Managed execution requires `ManagedBounds(max_actions=...)`. It resolves only exact
admitted routes that also match the process registry, executes only configured
automatic providers, and submits the resulting `ActionResult` through the same
canonical transition path used by external hosts. It stops with a structured reason
on terminal outcome, action bound, unavailable capability, external/human authority,
or application authority. Application is disabled unless the embedding caller passes
`allow_application=True`; that flag does not replace the request's identity-bound
governance approval or currentness checks. A managed composition that permits
application must also supply `current_snapshot_resolver`; libRSI calls it immediately
before apply, verify, and rollback provider effects. A missing resolver stops at
`currentness-unavailable`, and a live snapshot that differs from the persisted exact
frontier stops at `currentness-gate` with zero provider calls.

The managed improvement path can carry multiple competing hypotheses through
discriminating experiments and counterexamples, classify supported, rejected, and
inconclusive branches, construct and compare interventions, select one/many/none, and
iterate under the request's evaluation and resource contracts. Governed RSI reuses
that result and the ordinary historical replay, forward shadow, independent review,
application, produced-state verification, and rollback owners rather than introducing
a service-specific lifecycle.

### Typed input and spending limits

Pass a positive JSON integer for `max_actions`. Use an explicit JSON boolean for
`allow_application` on HTTP. Omission leaves it false. Text and numeric
substitutes are refused. The MCP managed operation checks its action count
and leaves application disabled. In every case the bound on work is separate
from approval of a change.

The CLI and HTTP readers reject duplicate member names and nonfinite values
before interpreting inputs. HTTP checks the bounded POST body before request
model parsing. When supplying Python mappings, or using an upstream parser
such as an MCP transport, reject duplicates during the first parse. A later
reader cannot recover names already overwritten by that parser.
[Canonical records](external-agent-protocol.md) preserve JSON number types,
including `1` versus `1.0`. Key order and insignificant whitespace do not matter.

## HTTP v1

`librsi-http --data-dir .librsi` binds to `127.0.0.1:8000` by default. The maintained
surface is:

| Method and path | Permission | Operation |
| --- | --- | --- |
| `GET /health` | public | process liveness only |
| `GET /ready` | read | store readiness |
| `GET /v1/capabilities` | read | workflows, routes, provider presence, and limits |
| `POST /v1/targets` | mutate | submit an exact admission |
| `POST /v1/runs/{validation,investigation,improvement,rsi}` | mutate | start a run |
| `GET /v1/runs/{run_id}` or `/status` | read | durable status |
| `GET /v1/runs/{run_id}/actions` | read | exact pending action |
| `POST /v1/runs/{run_id}/results` | mutate or apply | typed external/human result |
| `POST /v1/runs/{run_id}/resume` | mutate | canonical reconstruction |
| `POST /v1/runs/{run_id}/managed` | mutate or apply | bounded managed pass |
| `GET /v1/runs/{run_id}/outcome` | read | canonical terminal projection |
| `POST /v1/knowledge/query` | read | bounded canonical knowledge query |

Optional bearer tokens are supplied only through environment variables and remain
outside semantic records, stores, responses, capability reports, and error messages:

```console
export LIBRSI_HTTP_READ_TOKEN='...'
export LIBRSI_HTTP_MUTATE_TOKEN='...'
export LIBRSI_HTTP_APPLY_TOKEN='...'
librsi-http --data-dir .librsi
```

A read token cannot mutate; a mutate token cannot authorize application; an apply
token includes all three permissions. If any token is configured, protected endpoints
fail closed. Non-loopback binding is rejected unless bearer protection is configured.
Request bodies are bounded before canonical decoding. Pydantic request models reject
unknown fields, and service errors use the structured `librsi.external-error/v1`
envelope without echoing request bodies or secrets.

## MCP

`librsi-mcp --data-dir .librsi` starts the maintained local stdio transport. Use
`--transport streamable-http` for the current remote-capable transport. The server
publishes tools for target submission, all four workflow starts, status, next,
external result submission, resume, bounded managed execution, outcomes, knowledge,
and capabilities. It also publishes dynamic JSON resources at
`librsi://runs/{run_id}` and `librsi://runs/{run_id}/outcome`.

Generic MCP result submission accepts only external or human-reserved authority and
rejects application and rollback actions. MCP managed execution always sets
`allow_application=False`. Thus possession of MCP transport access cannot claim
automatic provider identity or application authority.

Every MCP tool/resource argument envelope is measured against the same
`ServiceLimits.max_request_bytes` ceiling before canonical record decoding or store
mutation. Streamable HTTP additionally applies that ceiling at the transport. Stdio
framing remains owned by the MCP SDK, but oversized decoded envelopes fail before they
reach libRSI state.

Loopback Streamable HTTP may be used without auth for disposable local composition.
Non-loopback binding requires all of `LIBRSI_MCP_TOKEN`, `--auth-issuer-url`, and
`--auth-resource-url`. Partial configuration is rejected. Issue a distinct
static bearer for this resource only. The CLI binds it to the configured URL
and enables the MCP SDK's resource check. A static bearer is a configured
secret and carries no independently signed audience. For federated tokens,
supply a verifier that validates the issuer and token audience.
The server uses stateless
Streamable HTTP, so protocol sessions do not become libRSI run state.

## Operational boundary

- Use disposable local stores and loopback binding for development.
- Put TLS, rate limiting, identity federation, audit retention, deployment, and public
  ingress in the owning host or gateway; they are not provided by libRSI.
- Configure the smallest capability set and explicit postures per admission.
- Never treat a successful provider call as evidence, candidate acceptance, or target
  mutation. Canonical workflow policy derives those meanings from typed results.
- Close the service or use its context manager so SQLite resources shut down cleanly.

## Registered autonomous operations

The service exposes autonomous investigations only when the process owner
supplies `improvement_bindings`. One binding describes one named profile.
Code, case sets, objectives, resource caps, search and recursion settings,
permissions and monitoring policy are frozen at startup. Remote calls cannot
load executable objects, choose paths, raise limits or change protected criteria.

A trusted process factory can bind the following local example.

```python
from librsi.autonomous import Budget, MaintenancePolicy, Objective, Target
from librsi.service import ImprovementBinding, LibRSIService

def service(*, data_directory, limits):
    correction = ImprovementBinding(
        name="correction",
        target=Target("correction", {"offset": 0}, {"offset": [0, 1, 2, 3]}),
        objective=Objective(minimize="error"),
        evaluator=lambda config, case: {"error": abs(case + config["offset"] - (case + 2))},
        development_cases=(1, 2, 3, 4),
        qualification_cases=(5, 6, 7, 8),
        verification_cases=(9, 10, 11, 12),
        budget=Budget(evaluations=20, model_calls=0, max_cost_usd=0),
        maintenance=MaintenancePolicy(qualification_cases=(13, 14, 15), now=1),
        search="grid",
    )
    return LibRSIService.local(
        data_directory, limits=limits, improvement_bindings=(correction,)
    )
```

Use the same `--factory module:service` with the CLI, HTTP or MCP executable.
This flag loads trusted process code. Keep it under operator control. The
binding above is recommendation-only. Set `recursive=True` and choose adaptive
search for bounded recursive experiments. Update `scorer_id` and target
`version` when their implementations change. Rotate protected cases and
monitoring ticks before new investigations.

| CLI operation | HTTP route under `/v1/autonomous/{name}` | MCP tool | HTTP permission |
|---|---|---|---|
| `plan` | `POST /plan` | `librsi_autonomous_plan` | read |
| `improve` | `POST /improve` | `librsi_autonomous_improve` | mutate or apply |
| `history` | `GET /history` | `librsi_autonomous_history` | read |
| `maintain` | `POST /maintain` | `librsi_autonomous_maintain` | mutate or apply |

Get binding names from the capabilities response. The improvement request
requires a durable `run_id`, e.g. `{"run_id":"study-1"}`. Use `{}` for other
POST requests. Names and run IDs start with an ASCII letter or digit and use
at most 128 letters, digits, dots, colons, underscores or hyphens. Replaying
the exact request returns the persisted result. History returns the most
recent reports up to the service query limit. These are operator reports and
can contain held-out results. Restrict access accordingly.

Adoption requires an explicit host declaration `allow_adoption=True`, a request
with `"adopt": true`, and an HTTP apply credential. A plan can preview this
budget with read permission. Monitoring that delegates changes likewise
requires both permissions and the request flag. The MCP projection has no
application permission. It can only request recommendations and non-applying
monitoring. A local CLI operator uses `--adopt` for delegated changes. Every
application still has to pass the native qualification and verification checks.

### Bundled CLI example

With no factory the CLI has one local, deterministic binding named `offline`.
Run the following commands in a fresh directory to verify local adoption,
restart and monitoring. They use no model calls.

```bash
librsi --data-dir ./offline-profile autonomous plan --adopt
librsi --data-dir ./offline-profile autonomous improve --run-id estimate-1 --adopt
librsi --data-dir ./offline-profile autonomous history
librsi --data-dir ./offline-profile autonomous maintain
```

The measured offset moves from 0 to 2. The monitoring tick compares the
new revision with its predecessor on fresh cases. Omit `--adopt` for a
recommendation only, using a separate fresh directory for that experiment.
The example intentionally fixes the split identities, so a new run cannot
present the same qualification cases as fresh proof.
