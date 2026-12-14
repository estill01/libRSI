# Expanding a discovery search

Use [the discovery host](discovery-guide.md) to set the budget, protected
comparisons and permitted changes. The tools in
[`librsi.discovery.invention`](../src/librsi/discovery/invention.py) generate
candidate artifacts. A result measured on development still needs independent
qualification. The host owns publication and rollback.

## Choose the next change

A `ChangeSpace` has a level, version, optional finite size, required
capabilities, entry and exit costs, and an optional estimated gain. Convert
gain and transition costs to the same unit before supplying a gain.

| Level | Example | Relevant evidence |
| --- | --- | --- |
| `parameter` | Tune a threshold | Unique configurations tested in this version |
| `implementation` | Replace a solver | Matched measured outputs and costs |
| `architecture` | Insert retrieval, merge redundant computation | Whole-graph effects and verification |
| `reformulation` | Encode a dual problem and decode its answer | Independent checks in the original domain |

`recommend_space` returns the choice, exclusions, fraction inputs, trigger,
entry and return estimates, and the history digest. A plateau excludes the
current level. The adviser can skip an expensive intermediate level. Only
distinct configurations of the current version count toward a finite
coverage limit. Exhausting that limit says nothing about unseen spaces.

```python
from librsi.discovery.invention import ChangeSpace, recommend_space

spaces = (
    ChangeSpace("parameter", size=8, exit=1),
    ChangeSpace("implementation", entry=6),
    ChangeSpace("architecture", entry=2, requires=("retrieval",)),
)
advice = recommend_space(
    spaces, permitted=("parameter", "implementation", "architecture"),
    plateau=True, available=4, capabilities=("retrieval",),
    history=[{"level": "parameter", "config": {"threshold": 0.8}}],
)
assert advice["choice"] == "architecture"
assert advice["costs"]["architecture"] == 3
```

Use `Authority` when a host needs explicit scope consent. Initialize it from
the trusted plan, objective, evaluator, checkpoint, ledger root, prior
qualified configuration and protected checks. `request(space, risks=...,
checks=...)` describes one expansion with an alternative to retain the
incumbent. Present that document for review. After the host authenticates the
decision, pass its plan digest and unique approval ID to `decide`. Store the
returned immutable state with the existing journal checkpoint in the same
transaction. Pass that state as `permitted` to enforce the exact approved
version and prices. Reusing a decision cannot add spend. A changed objective
or evaluator requires a new comparison. Even accepted expansions require
host-registered operations, valid scope, actual budget and independent gates.
A serialized consent document is private host state and must come from
trusted storage.

## Generate candidates from development evidence

A host can register a pure `DiscoverySpec.propose` callback. For example,
this callback combines nonoverlapping edits from different feasible methods
that improved the development measurements. Register the `combine` action
and allow both fields in the host scope.

```python
from librsi.discovery.contracts import Proposal
from librsi.discovery.invention import compose
from librsi.sessions import Route

def propose(view):
    points = compose(
        view.baseline, view.history,
        fields=("retrieval", "reasoning"), minimum_gain=0.01, limit=4,
    )
    return [Proposal(point, Route("combine")) for point in points]
```

Use `synthesize` in a paid host operation when construction requires execution.
It enumerates typed sequences of registered procedures up to the declared
depth and attempt limit. It also accepts trusted builders for model, tool,
prompt or code-backed operators. These builders receive frozen development
samples and the same ledger. Charge any provider, compilation or other
variable costs through that ledger. A preparation callback can reject
uncompilable candidates before evaluation. Uncertain external invoices still
require reconciliation through the host.

Each construction attempt consumes one evaluation and one compute unit, even
when an interface, authorization or preparation check fails. The baseline
consumes one evaluation. Execution also charges every stage. Declared
implementation aliases collapse duplicates while preserving configurations,
signatures and effects. Host bindings can read the entire procedure, so the
comparison keeps stage names and parent identities for those bindings. Only
declare aliases when a rewrite is valid in this environment. The score counts
exact matches to the supplied development
outputs. Inspect the per-attempt status and parents before deciding whether to
fund independent comparisons.

```python
from librsi.discovery.invention import Sample, synthesize
from librsi.representations import Procedure
from librsi.resources import Budget, Ledger

def operator(name, expression):
    schema = {"x": "integer"}
    return Procedure(name, "algorithm", "expression", schema, schema,
                     {"expressions": {"x": expression}})

source = operator("current", "x")
result = synthesize(
    source, (operator("shift", "x+1"), operator("scale", "2*x")),
    [Sample(str(x), {"x": x}, {"x": 2*(x+1)}) for x in (0, 1, 4)],
    goal="integer-contract-v1", environment_id="arithmetic-v1",
    ledger=Ledger(Budget(evaluations=7)),
)
assert result.artifact and result.correct == 3
```

## Compare whole architectures and reductions

A `Graph` connects `Step` inputs to references such as `$.query` or
`retrieve.passages`. Use `insert` or `edit(remove=..., add=..., rewire=...)`
to change several edges atomically. Cycles, incompatible ports, undeclared
effects, stale cache revisions, removed verification and changes to
independent checker references fail validation. When a stage computes the
reference, validation preserves its code, inputs and upstream dependencies.
The answer cannot read stages reserved for the independent reference.
Checkers inspect every returned port and must produce a true boolean `ok`.
Declare a step pure
only if it has no effects and the program name is incidental. Only then can
`simplify` remove or merge it, or `run(..., workers=...)` schedule independent
pure stages concurrently. All stages share the ledger. Measure graph-level
outcomes, peak resources and elapsed time on complete requests.

`reformulate` joins compatible encoders, solvers and decoders. It preserves the
original signature and conditions. A `Reformulation` records the assumptions,
optional approximation tolerance, objective and independent verifier root.
Call its `run` method with the pinned host checker, or enforce that checker as
a mandatory gate around the underlying procedure. The checker receives the
original inputs and decoded outputs. It must enforce every constraint and
any approximation tolerance. The empirical claim covers checked cases.
Algebraic identities may additionally use `librsi.symbolic.verify` with its
own domain and assumptions. A proof over real numbers leaves floating-point
behavior open.

## Reconstruct in a disposable host

`Artifact.create` stores complete before and after snapshots, source root,
dependencies, environment, objective, parent references and checks. Supported
kinds include `config`, `code`, `procedure`, `graph`, `reformulation` and `router`.
Keep a trusted digest independently. Reconstruct using `Artifact.from_dict`,
verify that digest, then call `apply` on the pinned baseline and match the
result to `candidate_root`. `undo` requires the exact candidate and restores
the baseline. These operations return data only. Python source receives
syntax checks. The host controls filesystem safety, isolation and execution.
See the [project handoff](discovery-guide.md) and the [integer routing
example](discovery-routing.md).

Run the [focused tests](../tests/test_dsc_invention.py) with
`python -m pytest -q tests/test_dsc_invention.py`.
