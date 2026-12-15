# Tune an operation written in another language

Use `prepare_operation` when a trusted host can call one operation with a JSON
input and a few adjustable settings. The host supplies a synchronous
`invoke(request: bytes) -> bytes` callback. It may use an in-process library
or an existing transport. libRSI has no command, endpoint or project loader
in this interface.

## Run the JavaScript example

From a checkout with libRSI installed and Node.js on PATH, run the
[telemetry example](../examples/operation_tuning.py).

```sh
python examples/operation_tuning.py
```

The JavaScript encoder represents each sensor reading as a value and count.
It can merge adjacent equal readings. The Python host decodes every result,
checks that it restores the complete original log and counts the encoded
bytes. This lets the two implementations produce different representations
while preserving a hard correctness check.

```python
from examples.operation_tuning import invoke, measure
from librsi.autonomous import Objective
from librsi.tuning import Case, prepare_operation

logs = [Case([i] * 8 + [i + 1] * 8, group=f"device-{i}") for i in range(4)]
trial = prepare_operation(
    "telemetry.pack",
    logs[:2],
    qualification=logs[2:],
    invoke=invoke,
    version="rle-v1",
    initial={"merge": False},
    space={"merge": [False, True]},
    objective=Objective(minimize="bytes", constraints=("errors <= 0",)),
    measure=measure,
    trials=1,
)
print(trial.plan["operation"], trial.plan["maximum_calls"])
result = trial.run()
print(result.result.disposition, trial.choice())
```

Preparation validates the study without calling the encoder. Running it
compares the two settings on two development logs, then checks both on
two fresh logs. On these deliberately repetitive inputs, merging reduces
the encoded payload from 97 to 13 bytes per log. All eight calls include
the host round-trip check. This measures payload size only. The example
launches a fixed Node program with a three-second timeout for each call.
It makes no claim about startup cost, throughput or other log distributions.
The recommendation leaves the active configuration unchanged.

## Implement the wire protocol

The callback receives exactly one UTF-8 JSON object. Here is a complete
request. Its bytes end immediately after the closing brace.

```json
{"config":{"merge":true},"input":[4,4,1],"operation":"telemetry.pack","schema":"librsi.operation/v1","version":"rle-v1"}
```

The peer checks the schema, fixed operation ID, version and supported
inputs. Return exactly one UTF-8 JSON object with these three fields.

```json
{"output":[[4,2],[1,1]],"request_sha256":"6b8ca6a45d30e04215b434e3402fd454a0b9eeabfdf21d6971ee8072ff29a104","schema":"librsi.operation.result/v1"}
```

Hash the **original request bytes** with SHA-256 and encode the digest
as lowercase hexadecimal. Re-encoding parsed JSON can change key order,
number formatting or escaping. A different request digest, extra field
or invalid response stops the trial before the host judges that answer.
The digest detects a crossed reply. Anyone who sees a request can compute
its digest, and identical requests have identical digests. The host must
authenticate its peer and guarantee fresh execution where required.

* Use a fixed printable operation name and version of up to 256 characters.
  Use one ordinary JSON value as `Case.value`. Represent multiple arguments
  as an object or array. Python tuples, bytes, non-string keys and
  `Case.call` are unsupported here.
* The byte ceiling is 1 MiB per request and reply. The input has a 512 KiB
  allowance and the encoded search space has a 256 KiB allowance. Data must
  also pass the native case limits. The adapter bounds traversal to depth
  32 and rejects duplicate object keys and invalid UTF-8.
* Use finite numbers between −9,007,199,254,740,991 and
  9,007,199,254,740,991. JavaScript uses binary64 numbers. It can round
  decimal fractions and serialize `1.0` as `1`. Typed reference checks
  distinguish floats, integers and booleans. Use strings for exact decimal
  values or large identifiers, or supply an explicit host comparison.
* Give an explicit baseline and 1–32 named settings. Use keyword-compatible
  identifiers with up to 256 choices per setting or bounded native
  `Integer` and `Real` dimensions. Only active, validated settings are sent.

## Choose a measured workspace target

Pass the exact ID from [workspace inspection](tuning-workspace.md) to both
the activity window and the adapter. This example expects a Node project
under `web/` declaring a `test:unit` script. The host explicitly registers
a callable for that ID and supplies cases with expected answers.

```python
from librsi.tuning import prepare_operation, select, workspace

def choose_check(root, activity, cases, invoke, *, current_version=None):
    report = workspace(root, python=False)
    trial = prepare_operation(
        "node:web:script:test:unit", cases, workspace=report,
        version="unit-check-7", current_version=current_version, invoke=invoke,
        initial={"workers": 1}, space={"workers": [1, 2, 4]},
    )
    return select(activity, [trial], application=report, focus="time")
```

The host records actual observations with `Activity.record` or
`Activity.record_total`. Selection can return `None`. Review the chosen
plan before calling `run()`. Inspection supplies a name and a report
fingerprint. It neither runs the manifest command nor establishes which
foreign binary handled a request.

## Withhold advice when a deployment changes

A workspace report captures one inspection. By default `prepare_operation`
binds this snapshot, the declared version and visible callback code.
It does not watch the filesystem or check which build is serving traffic.
The host must invalidate queued studies and advice when a deployment changes.

If a local deployment manager already tracks the active version, supply
`current_version` to compare it with the reviewed version. In this example
the host updates a local record when it switches builds.

```python
active = {"unit-check": "unit-check-7"}
selected = choose_check(
    root, activity, cases, invoke, current_version=lambda: active["unit-check"]
)
if selected is not None:
    receipt = selected.run()
    active["unit-check"] = "unit-check-8"
    # The receipt still describes build 7. This lookup now raises ValueError.
    selected.trial.choice()
```

Use a public token covering the manifest, executable, configuration and
scoring rules, such as a digest of a reviewed build record. Publish a
fresh token for any relevant change. The operation receives the declared
`version` as usual. The getter stays local.

* Supply a cheap, synchronous, side-effect-free read of a host-maintained
  value. Keep I/O, polling, locks and calls back into libRSI out of it.
  A persistent trial can own its profile target during a read.
* The getter runs during preparation, around proposals and application
  calls, and on checked advice or replay. It can run several times per
  measurement. The operation call limit and compute charges count application
  calls. Include the cost of maintaining and checking the version in host
  overhead. The getter has no authority to start work.
* A changed or missing string raises `ValueError`. Exceptions from the
  getter propagate. An in-flight call can finish, but a detected change
  stops later dispatch and prevents using the result as fresh advice.
  The guard is part of the trial revision, so removing it cannot silently
  reuse a guarded study.
* Selection alone cannot guarantee freshness. Use `trial.choice_for(...)`
  or `trial.choices_for(...)` when serving advice. Check the version at the
  actual point of use as well, since deployment can change after any lookup.
  Reinspect and start a new activity window and study after a change.

### Withdraw a study while checking a version

Use `pilot.cancel()` to stop sampling, `trial.cancel()` to withdraw a
trial, or `review.cancel()` to stop its follow-up and further advice
through that review. Withdrawing any participating trial stops the pilot.
Cancelling a pilot alone leaves the host free
to authorize a main comparison separately.

The framework rechecks cancellation after a local version read. If an
owner cancels during that read, the next operation or advice handoff
stops, including a request for previously priced advice. A call already
running can finish. Historical receipts remain available for review,
and the host remains responsible for any settings already in use.

Inspect `pilot.report` or `trial.followup_record()` for interrupted work.
A [persistent pilot](tuning-pilot.md#resume-a-pilot-after-a-restart)
can record a dispatch before the final check. An unresolved reservation
remains charged against the allowance even when the operation never ran.
Use host records to reconcile the actual external bill.

## Use the same proposal sources as a Python study

Pass `strategies`, `search` and an explicit `Budget` to use a host
proposer. The operation still receives only its five request fields.
With built-in search you can omit all three arguments. The default
budget allows no model calls, tokens or external spend.

For example, the [sensor study](tuning-providers.md) uses a knowledge
calculation, a worker and an offline model. To reuse its proposer from a
checkout, supply an operation that takes an integer reading and returns
that reading plus the configured `setting`. Give the host a local SQLite
path for the worker queue.

```python
from examples.provider_tuning import DEVELOPMENT, QUALIFICATION, SETTINGS, Providers
from librsi.resources import Budget
from librsi.tuning import Case, prepare_operation

def sensor_trial(invoke, queue_path):
    sources = Providers(queue_path)
    references = dict((*DEVELOPMENT, *QUALIFICATION))

    def rows(data):
        return [Case(x, group=f"sensor-{x}") for x, _ in data]

    return prepare_operation(
        "sensor", rows(DEVELOPMENT), qualification=rows(QUALIFICATION),
        invoke=invoke, version=sources.version,
        initial={"setting": 1}, space={"setting": list(SETTINGS)},
        objective="minimize loss",
        measure=lambda output, case: {"loss": abs(output - references[case.value])},
        trials=3, strategies={"custom": sources}, search="custom",
        budget=Budget(evaluations=6, compute_units=22, model_calls=1,
                      tokens=8, max_cost_usd=0.002),
    )
```

Inspect `trial.plan` before calling `trial.run()`. A fresh queue uses
20 operation calls, one graph calculation and one worker dispatch.
The worker has a separate bounded ledger. The host charges the model
through the proposal context's ledger. The setting of three ticks wins
on the two held-out readings and the active setting stays at one.

Register trusted synchronous `propose(context)` methods. Keep reference
answers and qualification data out of requests to proposal sources.
Only the host decides which measurements, external calls and later
reviews to authorize. The host must meter each provider call through
`context.ledger` and enforce any external limits. A proposal cannot
expand the registered controls or authorize deployment.

## Keep evidence and authority with the host

The request carries only the five fields above. Reference answers, group
names, split and panel labels, goals, budgets, private case keys and
deployment authority remain local. Inputs and settings are visible to the
peer. Avoid putting secrets, labels or group identifiers inside them.
A stateful peer may infer repeated inputs or study stages from call order.

The [ordinary study rules](tuning.md) apply. Use independent groups and
fresh inputs. For timing, supply `Case(value, expected)` for every case.
The timer includes the adapter, transport and response parsing. For custom
metrics, the host receives the decoded output and a fresh case copy. Verify
the result independently before assigning any benefit. For a paid comparison
against fixed alternatives, pass `impact=ImpactPolicy(...)` together with
`verification` containing fresh cases or named panels. Each invocation
uses a compute unit. Account separately for external time, fees and effects.

For persistent studies, supply a private `case_key` of at least 32 bytes
and a stable host version. The revision binds the operation, protocol,
workspace report when supplied and visible Python callback code and defaults,
including each registered `propose` method. The host must version the foreign
implementation, dependencies, transport, model, provider configuration,
state captured by callbacks and correctness rules. Use a new versioned
operation name or a fresh profile when these change. Replaying a completed
study can return its retained result without contacting the peer.

A host callback runs with the host's privileges. Bound reads and writes at
the transport, set timeouts, handle cancellation and isolate side effects.
The reply size check happens after the callback returns. Cancellation stops
subsequent calls and cannot interrupt host code already running.
