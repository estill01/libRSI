# Investigate an existing system

Use [Discovery](../src/librsi/discovery/client.py) to inspect a project locally
or to work with a host registered by its owner. Inspection reads allowed
metadata and parses source without importing the project. An eligible proposal
still needs independent evidence, and a recommendation leaves serving state
alone.

## Try a local project

Install the package and its dependencies into a fresh Python environment.
The reference runner requires Linux, CPython and `libseccomp.so.2`. From a
source distribution with the installed package, use a new scratch directory.

```bash
python examples/discovery_project.py ./selector-study
```

The [example](../examples/discovery_project.py) creates an original project,
a journal, a private bundle, a patch and its inverse, plus verified and
restored copies. The owner supplies existing tests. The adapter replaces
sorting an integer list to find one endpoint with a linear scan. It measures
ordering comparisons per call, including the original selector on matched
inputs. It preserves the original behavior on empty lists.

For an existing project, set `source` to its directory and `profile` to a
separate, private state directory. Review the plan, especially the authorized
tests, objective, caps and required evidence, before calling `run`.

```python
from librsi.discovery.client import Discovery

client = Discovery.project(profile, source)
request = "Reduce comparisons. Preserve existing behavior."
plan = client.preview("project", request)
if not plan["ready"]:
    raise ValueError(plan["questions"])
report = client.run("project", request, request_id="first", plan_root=plan["root"])
bundle = client.export("project", "first")
```

The reference project adapter supports a single plain function returning
`sorted(values)[0]` or `sorted(values)[-1]`. It recognizes Python test
modules importing that function directly and containing test functions with
literal assertions such as `assert lowest([3, 1, 2]) == 1`. Supply 8–512
distinct nonempty integer-list cases of at most 4,096 elements each. The
adapter does not run arbitrary test suites. Complex imports, unsupported
expressions or absent trusted measurements lead to questions. Authorize only
projects with trustworthy expected answers and no private data in source.

Cases are assigned by stable input digest to four disjoint panels. Development
has two baseline repetitions. Search, confirmation, verification and audit
each compare two versions. The reference grant covers ten local panel
evaluations and zero model calls. A successful result establishes a gain
on the finite registered tests. Wall-clock speed, untested behavior, wider
populations and production safety remain unmeasured.

## Interpret and check the handoff

Use `client.report("project", "first")` after restarting with the same
registration. `review.measured` contains signed raw changes, favorable gains,
units, targets, subgroup rules and uncertainty. `review.hypothetical` holds
forecast options and their prices. Check `review.pending` and the invoice in
`client.replay("project", "first")` before interpreting any spend. A missed
milestone, rejected alternative or unknown ceiling limits what the experiment
established.

A qualified local export contains a manifest root, activation configuration
root, separate source artifact root, dependency pins, named tests, evidence
digests and reversible snapshots. Retain the manifest root independently.
Store the private bundle in `bundle.json` and replace `ROOT` below with that
trusted value. Each destination must be new and outside its source.

```bash
python -m librsi.discovery.consumer verify bundle.json original verified-copy --root ROOT
python -m librsi.discovery.consumer undo bundle.json verified-copy restored-copy --root ROOT
```

The [consumer](../src/librsi/discovery/consumer.py) re-derives the allowed
rewrite, checks the registered source and runtime, and compares both versions
on all four panels. It copies admitted project files only. Each command adds
eight local panel evaluations outside the investigation grant. These are
reproducibility checks on the same tests. The operator controls deployment
separately. A `no-change` bundle explains the blockers and next steps.
If inspection used `exclude`, repeat each pattern as `--exclude PATTERN`
when verifying the original. The consumer checks the inventory digest before
creating the copy.

## Register another system

Existing `RSI.improve` calls, ordinary [sessions](session-interfaces.md) and
the [discovery library](discovery.md) remain available. Opt in on a new
profile with `discovery=DiscoverySpec(environment, actor, ...)` on a trusted
`Host`. Supply `Discovery(directory, {"app": host})` to the Python client or
`LibRSIService.local(directory, discovery_targets={"app": host})` to the
service. Each registered name is bound to a host-selected actor and profile.
Change the registration revision when its executable semantics change.

Within one service data directory, registrations with the same actor and
profile share the evidence ledger. A new name or target cannot turn a
previously protected case or its descendant into development data.
Use a common identity namespace for case IDs, entity IDs and ancestors.
Declare all relationships, including transformations of prior observations. Request
IDs and artifact references are scoped to the registration name within this
boundary. Use the same name, actor, profile and request ID after a restart.
Separate actors, profiles and directories have independent stores. The
operator must keep related investigations in one boundary or coordinate
evidence use outside the service. Grant access only to trusted callers of
the registrations installed on that instance.

For an incomplete local project, only the Python owner with the `apply`
role sees the file inventory and parser diagnostics. Other callers see an
inventory digest and a request for owner review. A read-only caller can
preview the draft. Supplying a target path, evaluator or case collection
cannot complete the registration.

The five session inputs can be typed, partially supplied or delegated.
Use `Request` with a typed `Goal` or bounded natural language, registered
target, evaluator, case IDs and caps within the host grant. For example,
a request to increase accuracy by 10% relative to baseline and preserve
existing behavior requires a registered accuracy metric, independent truth
and a case-level behavior rule. A 10% gain without units triggers a question.
For spending after diminishing returns, register the round price and useful
minimum gain in the host policy. Separate direct references from any
exploratory proxy.

For a custom host, define allowed `Scope` changes and a disjoint `Cohorts`
study. Bind execution and direct measurement in the trusted evaluator.
Identify actions and dependencies with `DiscoverySpec.actions` and uniquely
named routes. To require owner review before a particular change, set both
`review_risks` and `review_checks` on its `Action`. Each takes a nonempty
sequence of public descriptions. Keep labels and private prompts in the host. Expose public
configuration identifiers, metric definitions and aggregate evidence only.
The host can wrap an inspection in `DiscoveryTarget(host, inspection)` when
`host.discovery.dependencies["project"]` matches the inventory root.
A custom exporter receives the selected configuration and goal digest and
must return a checked `Artifact` under the same environment and dependencies.

See [structural proposals](discovery-invention.md) and
[conditional routing](discovery-routing.md) for ways to expand the space of
changes. The [decision guide](discovery-decisions.md) explains how the host
chooses among investigations. [Research memory](discovery-learning.md)
covers reuse across compatible tasks.

Use the [adapter kit](../src/librsi/discovery/bindings.py) to smoke-test
snapshot, variation, scoring, export, replay and restoration. `Binding`
wraps trusted local callables, `Binding.workflow` composes named stages,
`Binding.procedure` runs an authorized procedure, `Binding.python` uses
the isolated runner, and `Binding.external` accepts only an operator-trusted
executable and fixed argument sets. Its trusted-tool permission runs with
the host's privileges. Use a separate isolation backend for untrusted binaries.

```python
from librsi.discovery.bindings import Binding, conform
from librsi.sessions import Scope

adapter = Binding("offset", {"bias": 0}, Scope({"bias": [0, 1]}),
                  lambda config, x: x + config["bias"], "1")
check = conform(adapter, {"bias": 1}, 4, float, goal="higher")
assert check["conforms"] and check["candidate"] == 5
```

`RegressionSuite.run` belongs inside authorized preparation. Quote every
repetition and regression test. Its interval describes repeated environmental
variation on fixed development cases under the stated normal approximation.
`Trace` records named `Span` dependencies, retries, observed and inferred
edges, missing observations and receipt totals. Use public opaque identifiers.
Only allowlisted development features available at stage start may be exported.
A separate retention and access policy is required for any raw recording.

## Share a registered workflow

A trusted service factory selects the targets and profile directory. Remote
clients cannot supply paths, implementations, role grants or source data.
All projections share version 1 payloads and request IDs. A plan uses
`mode="recommend"`. No discovery run applies its recommendation implicitly.

| Operation | Payload in addition to `request_id` |
|---|---|
| `preview` | `request` only, omit `request_id` |
| `run` | `request` and approved `plan_root` |
| `report`, `status`, `replay`, `export` | None |
| `pause`, `cancel`, `monitor` | None |
| `trigger` | Durable `trigger_id` for an authorized scheduled event |
| `run_due` | `worker` identifier for one eligible scheduled slot |
| `resume` | `checkpoint`, unique `approval_id` and positive `amount` |
| `review_scope` | `checkpoint`, changed `plan` digest, unique `approval_id` and boolean `accept` |
| `decline` | `checkpoint` |
| `reconcile` | `action_id` and operator-confirmed `actual` invoice |
| `answer` | `question_id`, `source`, `version`, `respondent`, opaque `reference` or null, `actual`, optional `disposition` |
| `apply` | `artifact_root`, current `target_root` and `approval_id` |
| `rollback` | `artifact_root` and `approval_id` |

Send `{"request":{"objective":"Improve accuracy"}}` to preview. Read
`data.root` and add it as `plan_root` plus a durable `request_id` to run.
If the connection drops during scope review, repeat the exact decision,
including the checkpoint, plan and approval ID. A saved decision does
not grant more spending. If its status is still running and no receipt
is pending, repeat the original `run` with the same request ID to continue
an unscheduled investigation. For a pending external charge, reconcile
the original action first. Recover an interrupted application with its
original `apply` approval.

CLI usage for an operator-supplied factory follows.

```bash
librsi --data-dir ./state discovery preview app --factory integration:service_factory --input preview.json
librsi --data-dir ./state discovery run app --factory integration:service_factory --input approved.json --human
```

HTTP uses `POST /v1/discovery/{name}/{operation}` with the same JSON payload.
MCP uses `librsi_discovery` with `name`, `operation` and `payload`.
Anonymous HTTP is read-only. Configure bearer permissions before exposing
the service. MCP uses a host-configured role and defaults to mutation without
application rights. An owner role is required for answering, reconciliation,
scope review, application, rollback and scheduling. Monitoring also requires the owner role if the
registered profile can activate changes. For a trusted CLI factory the owner
adds `--apply` to such operations. A role never expands the registered grant.
The service hides textual candidate values behind digests, withholds
development features and returns scoped export references even to owners.
Obtain private material from the owning local Python profile and compare
the manifest identity. Pass the exact artifact and current target digests to
`apply` only after reviewing that material.

When a report pauses with `discovery.scope_review`, inspect the proposed
level, method, risks, checks, alternatives, price and reserve. Pass its
`plan` digest and the report checkpoint to `review_scope`. Acceptance
permits only the reviewed expansion within the current limits. Refusal
can still use the reserved final audit on the existing candidate. To
stop the entire grant instead, use `decline` at the same checkpoint.

For a host with a registered `Schedule`, `run` creates a durable request.
Use an owner worker to call `run_due` on the host cadence. Each call claims
at most one due slot. An owner can also enqueue an event with `trigger`.
Reuse the same event ID after an interruption. Duplicate events leave the
recorded authorization unchanged.

## Costs, trust and recovery

Inspection skips links, hidden files, common secrets, large files and unrelated
paths. Use `exclude` patterns for any additional private material. File-name
filters cannot detect every credential. Operate on an authorized sanitized
snapshot. The disposable worker starts with isolated interpreter flags,
an empty environment, private temporary output and no project imports.
It installs a Linux syscall allowlist before evaluating admitted code.
Filesystem access, network access and child creation are denied. Address
space, CPU time, wall time and output size are bounded. Cancellation kills
the worker process group. Missing or changed isolation blocks execution.
General candidate outputs remain untrusted. Keep direct scoring in the host.

Reopen the same profile and request ID after interruptions. Identical IDs
reuse durable results. A stale plan needs another preview. Inspect unknown
charges with `replay` and reconcile the actual invoice before continuing.
Do not retry an unresolved external effect. The host must quote setup,
failed calls, independent checks, monitoring and any application work.
Model calls can incur charges. A pending question consumes its reserved
authority until settlement. Keep the last qualified result while waiting.
Use a fresh checkpoint for bounded continuation, or decline. Expired grants
need a new plan. Adoption requires both explicit permission and the exact
verified artifact and live version, followed by fresh monitoring.

## Integration effort

The example emits elapsed time from the first inspection to an independently
audited recommendation, questions, manual bindings, spend, verification
receipts and restoration results. It inspects the ordinary `Host` constructor
to report required integration fields. The narrow reference adapter supplies
all eight, including the evaluator. This counts caller setup, without inferring
a labor or speed saving. Results depend on host resources and eligible tests.

One installed development wheel on Linux with CPython 3.12.14 completed
the example with `--seed 199991` in 1.93 seconds from inspection through
audit, excluding installation and subsequent consumer checks. After creating
the source fixture, the caller provided the source and state directories,
reviewed the preview and submitted the short goal with its plan digest.
That run required zero custom callbacks, zero clarification questions and
ten local panel evaluations at $0 external cost. Mean ordering comparisons
on the verification panel fell from 80.8 to 23. All twenty registered
assertions passed during consumer replay and restoration.
