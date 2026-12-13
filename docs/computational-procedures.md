# Versioned procedures and model-driven discovery

The [instrument calibration demo](../examples/discovery_lab.py) runs the actual
JAZ, DSPy and GEPA packages with deterministic, local model callbacks. It
needs no credentials and makes no provider requests.

```bash
python examples/discovery_lab.py --data-dir ./calibration
python examples/discovery_lab.py --data-dir ./calibration
```

One development reading has a bad reference. JAZ reads that record and
calculates a correction of +10. A DSPy predictor combines demonstrations
and proposes +6. GEPA reflects on individual signed errors and proposes
a robust correction of +4. Each method has one proposal and uses the same
downstream metric. GEPA also pays for its internal evaluations. Candidates
undergo separate validation, qualification and post-application checks.
A reopened profile estimates a new reading. The second invocation reuses the
saved decision.

This demonstrates the control flow with known synthetic data. The model
callbacks implement three different algorithms. Results do not establish a
performance ordering for real language models or optimization methods.

## What runs

A `Procedure` describes data and capabilities. It contains no Python callable.
The `Environment` supplies host bindings and the `Ledger` enforces resource
limits across all nested steps.

```python
from librsi.representations import Procedure
from librsi.resources import Budget, Ledger
from librsi.search import Integer, Space

procedure = Procedure(
    "calibration", "algorithm", "expression",
    inputs={"reading": "integer"},
    outputs={"estimate": "integer"},
    config={"offset": 0, "expressions": {"estimate": "reading + offset"}},
    parameters=Space({"offset": Integer(-10, 10)}).to_dict(),
    preconditions=("reading >= 0",),
    postconditions=("estimate < 100",),
)
candidate = procedure.revise(offset=4)
assert candidate.parent == procedure.root
assert Procedure.from_dict(candidate.snapshot.state) == candidate
assert candidate.run({"reading": 12}, ledger=Ledger(Budget()))["estimate"] == 16
```

The `name`, `kind` and typed interface identify the target. The full document
determines the revision, including dependencies, budgeted compute units,
parent, conditions and children. Supported field types are `text`, `integer`,
`number`, `boolean`, `array` and `object`. Use `dependencies` for host-verified
identities such as library versions, model revisions, operating environments
and the roots of required evidence. Bump host and scorer identities whenever
the corresponding implementation or behavior changes.

For a custom implementation, bind an explicit identifier to
`function(procedure, inputs, ledger) -> mapping` in `Environment.bindings`.
An execution requires every declared capability and an exact dependency
match. Bindings are a host trust boundary. Grant only authorized
implementations and make them enforce their own input and privilege checks.
Declarations alone cannot constrain a Python callback.

Use `implementation="pipeline"` with `stages=(first, second)` to compose
procedures including nested pipelines. Each adjacent output and input
signature must agree exactly. The complete pipeline is checked for grants
before the first stage starts. `substitute` and `replace_stage` preserve
outer contracts and forbid expanded capabilities. Restrict
`transformations` to the allowed subset of `tune` and `substitute`.
Preconditions see configuration and inputs. Postconditions also see outputs,
which supersede inputs of the same name. Invariants run at both boundaries.

Use a parameterized procedure as the target of `RSI.improve`. For external
bindings pass `Target.procedure(procedure, environment=host)`. Alternatively,
`ProcedureAdapter` accepts a host allowlist of compatible programs in an
`AdaptiveLoop`. Store a full `procedure.to_dict()` as its configuration.
Register callable bindings again on restart. Only the registered revisions
can execute. An independent reviewer, measurements, application receipt
and verification remain necessary for native adoption.

## Exploratory JAZ sessions

`Explorer` uses `jaz.invoke` with a private protocol and a command REPL.
The agent can read explicitly supplied development records, calculate,
write session artifacts, define or revise functions, try arguments, ask for
an authorized experiment and return a proposal. Functions support arithmetic,
bounded integer powers, comparisons, conditionals and numeric functions.
The interpreter accepts at most 1,024 source characters and 128 syntax nodes
per expression. It has no imports, loops, object access or dynamic execution.
A host controls the supplied model and experiment callbacks, including
timeouts, external isolation and cancellation during blocking calls.

```python
import json
from librsi.reasoning.inference import Model, Reply
from librsi.reasoning.jaz import Explorer

commands = iter([
    {"op": "define", "name": "curve", "kind": "algorithm",
     "inputs": ["x"], "expressions": {"y": "x**2 + 1"}},
    {"op": "try", "name": "curve", "inputs": {"x": 3}},
    {"op": "finish", "name": "curve", "proposal": {"description": "Quadratic fit"}},
])
model = Model("offline-v1", lambda messages: Reply(json.dumps(next(commands))))
ledger = Ledger(Budget(model_calls=3))
session = Explorer(model, path="exploration.sqlite")
result = session.explore("curve-v1", "Propose a curve", ledger=ledger)
evidence = result.validate(
    reviewer_id="reserved-check-v1",
    evaluate=lambda p, account: p.run({"x": 4}, ledger=account)["y"] == 17,
    ledger=ledger,
)
assert evidence.value["passed"]
```

The example uses a scripted model for repeatability. The callback receives
immutable chat messages including observations from completed commands.
Supply a pure `experiment(program, development_case, ledger)` callback and
a versioned `experiment_id` to permit measured trials. Keep qualification,
credentials and application authority out of all development grants.
The host is responsible for genuine reviewer independence and data origin.

A file-backed session journals each intent before issuing the call and
checks the hash chain on reopen. The same session ID resumes only with
matching inputs. If a call was interrupted, reconcile its effects and bill
before requesting `recover=True`. The unknown outcome consumes a turn.
Retain the shared ledger checkpoint separately to resume a budget across
processes. Use a single recovery owner. The default in-memory journal lasts
only for one invocation.

A JAZ agent can define a DSPy predictor with `kind="dspy"` and instructions
and demonstrations. `result.distill(instructions)` converts actual executions
of the final arithmetic revision into demonstration pairs. For a generated
numeric search rule wrap `result.candidate` in `DiscoveredStrategy`.
A rule can depend on the seed, sample count, remaining trials, best score,
coordinates prefixed with `best_` and fresh draws prefixed with `draw_`.
The search space still validates every point.

## DSPy, GEPA and accounting

`dspy_program` defines a versioned text signature, instructions and
demonstrations. Execute it via `dspy_environment(model)`. DSPy uses its
synchronous engine interface with automatic retries and caching disabled.
The model must return JSON keyed by the declared output fields.
`DSPyBackend` and `JAZBackend` accept native `ReasoningRequest` objects,
preserve lineage and validate the original response schema. To adapt an
existing single-interaction provider for a particular request, call
`reasoning_model(provider, request, model_id="provider-v1")`.
Instrument nested providers directly. A provider that silently performs
extra calls cannot be accounted for by its outer response alone.

`Model` preauthorizes each call against the same ledger. If a token or
currency cap applies, declare a conservative `max_tokens` or
`max_cost_usd` and enforce the bound inside the provider. Return actual
counts in `Reply`. Failed calls and missing bills consume their reserved
allowance. With no bound or report, ledger totals include only measured
amounts. A zero total alone cannot establish that a provider was free.

Use `optimize(program, development_cases, evaluate, ledger=..., reflection=...)`
from `librsi.reasoning.dspy` for GEPA. The evaluator returns
`Feedback(score, details)` with larger scores preferred. The reflection
model can revise parameters, instructions and demonstrations, or propose
a full DSPy pipeline with a compatible outer signature. The trace records
the development measurements, prompts, mutations, lineage and optimizer
version. Failed mutations cannot trigger a second paid reflection attempt.
The winner remains a development proposal.

`JAZProposer`, `DSPyProposer` and `GEPAProposer` also implement the shared
search strategy protocol. Provenance on trials contains compact references.
Persist the full GEPA record through `save_trace` when needed and protect
its raw development data. The demo stores records under `development/`
and JAZ turns in `jaz.sqlite`. Only the common, independent qualification
workflow can authorize a change to the serving configuration.
