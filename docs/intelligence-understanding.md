# Check a computational hypothesis as conditions change

A lookup service can fetch each requested row separately or preload its
whole table once. Which strategy reads fewer rows? A proposed rule can
answer that question for a **specific batch**, expose a counterexample
and suggest a test. The application still measures the actual service
and decides whether to use the result.

Run the three snippets together with the base installation. They use
synthetic batches, a local ledger and an in-memory development catalog.
They contact no service and publish nothing.

## Reconsider a rule

```python
from dataclasses import replace

from librsi.exchange.portable import Claim, Fact, Input, Knowledge
from librsi.intelligence.understanding import review
from librsi.records import Hypothesis
from librsi.resources import Budget, Ledger

subject = Hypothesis(statement="Preloading reduces row reads.")
graph = Knowledge(
    schema=1, version=1, package=None,
    inputs={"count": Input(type="int", unit="lookup", definition="Lookups per batch")},
    nodes={"cheaper": ("gt", "count", 10)},
    claims=(Claim(id="saves", kind="requirement", node="cheaper",
                  statement=subject.statement),),
)
fact = Fact(value=12, unit="lookup", definition="Lookups per batch",
            status="observed", revision="first")
ledger = Ledger(Budget(evaluations=10))
pins = {"table": "v1"}
context = dict(expected_root=graph.root, subject=subject.ref, dependencies=pins)
early = review(graph, {"count": fact}, now=100, ledger=ledger, **context)
later = review(graph, {"count": replace(fact, value=2, revision="second")},
               now=101, previous=early, ledger=ledger, **context)
assert early.verdict == "supported" and later.verdict == "refuted"
assert later.previous == early.root and later.changed == ("saves",)
assert later.counterexamples == ("saves",) and later.excludes("saves")
```

Here the owner wrote the rule. For a received graph, supply a digest
approved **independently** of the received bytes. Use the host's own
definitions, observation revisions, permissions and current Unix time
in seconds. Each check charges one evaluation when given a ledger.

- `questions()` lists missing or contradictory inputs, starting with the
  ones affecting the most conclusions. This count measures reach. It
  says nothing about information gain or the price of an observation.
- `excludes("saves")` only applies when the owner requires fewer reads.
  It needs a concrete violation within scope. Forecasts, unresolved
  inputs, conflicts, expired evidence and lossy projections cannot
  eliminate a candidate. A different objective may keep it viable.
- `changed` lists invalidated conclusions, including revisions with
  unchanged numeric values. A new dependency pin invalidates every
  conclusion. Use refreshed facts. Keep the same hypothesis and document
  pin for a series. A replacement document begins a new series.

## Derive a test that separates two explanations

Suppose the preload might cost six reads if some rows are already cached.
At two lookups both models predict a loss. At thirteen both predict a
gain. They disagree at eight, which gives us a useful place to measure.

```python
from librsi.experimental import BayesianDesign
from librsi.intelligence.understanding import contrasts, structure

cached = replace(graph, nodes={"cheaper": ("gt", "count", 6)})
models = {"full": graph, "cached": cached}
assert structure(cached) == structure(graph) and cached.root != graph.root
options = contrasts(
    models, {"count": fact}, expected_roots={k: v.root for k, v in models.items()},
    levels={"count": [2, 8, 13]}, now=102, ledger=ledger,
)
candidate, = [item for item in options if item.separates]
assert candidate.intervention.treatment == {"count": 8}
probe = candidate.probe(family="batch", fidelity="local", cost=1,
                        when_true=0.9, when_false=0.1)
design = BayesianDesign({"full": 0.5, "cached": 0.5}, [probe])
assert design.choose(1) == probe and not design.history
assert ledger.usage["evaluations"] == 8
```

The rates here are illustrative host assumptions. The [experiment
designer](experimental-design.md#choose-a-discriminating-measurement) can
use independently calibrated rates and costs to choose among probes.
Only an actual measurement updates its posterior. `contrasts` crosses
host-specified controls, omits the unchanged setting and charges every
model check. It allows 2–16 pinned standalone graphs with identical input
contracts and one common binary question, up to 256 evaluations.
The host must validate that the question means the same thing in every model.

`structure` helps find analogies across domains by comparing operators,
operand sharing, types, unit equality patterns and claim roles. It ignores
names, literal values, interpretations, evidence and permissions. Two graphs
can have the same key and opposite answers. Use the full pin for decisions.

## Retain an independently measured loss

Check the two-lookup case against an instrumented table. Even with matching
outputs, the preloader reads eight extra rows. This measurement covers one
finite batch. The example assigns zero research cost in USD.

```python
from librsi.discovery.knowledge import Catalog
from librsi.exchange import Workload
from librsi.identity import digest
from librsi.intelligence.understanding import capture, measurement_screen

def measure(preload):
    ledger.charge(evaluations=1)
    table = list(range(10))
    calls = []
    def fetch(index):
        calls.append(index)
        return table[index]
    if preload:
        cache = [fetch(i) for i in range(len(table))]
        lookup = cache.__getitem__
    else:
        lookup = fetch
    return [lookup(i) for i in (1, 3)], len(calls)

baseline, before = measure(False)
candidate_rows, after = measure(True)
assert baseline == candidate_rows and (before, after) == (2, 10)
workload = Workload(
    family="lookup", metric="reads", definition=digest("Rows fetched per batch v1"),
    unit="row", direction="minimize", minimum=0, maximum=100,
    baseline="direct", dependencies=pins, features={"lookups": 2},
)
with Catalog(profile="demo") as owner:
    finding = capture(
        owner, later, workload=workload, stage="experiment", run_id="batch-1",
        method="preload", operations=("fetch-all", "index"),
        gain=before-after, uncertainty=0, cost=0,
        comparison_root=digest([baseline, before, candidate_rows, after]),
    )
    screen = measurement_screen(owner, finding.root, workload=workload,
                                stage="experiment", scale=1)
    assert screen.package is None and screen.nodes["above"] == ("gt", -8, "minimum")
    assert owner.change_dependency("table", "v2") == (finding.root,)
    assert not owner.history() and owner.history(historical=True)
```

`capture` accepts the host's **development** comparison and comparison
digest. Supply a favorable signed gain, uncertainty in the same metric
units, separate investigation cost in USD and all relevant case and
ancestor IDs through `lineage`. For an unsuccessful execution, set
`failure` to a code and both effect fields to `None`. A timeout carries
no estimate. The review itself supplies no measurements.

`measurement_screen` turns a current finding into a replication question.
It subtracts reported uncertainty, rounds down to integer ticks at the
specified scale and tests strict superiority to a local threshold. The
owner must check the source grant, metric, conditions and comparator.
This calculation supplies neither a sampling interval nor a forecast
of net benefit. [Test transfer independently](exchange-recipient.md).

## Representations and authority

| Input | What the check binds |
| --- | --- |
| [Standalone graph](exchange-portable.md) | `Knowledge.root` and recipient `Fact` values. A graph with no package stays standalone. |
| Attached graph | The package root and the complete `release=` snapshot, including replications. Pass the matching current `publication=` for a published graph. Refresh both from the trusted source. |
| [Scoped claim](exchange-scoped.md) | `Claim.id` and its typed `Mapping`, including scale, context, failure conditions and evidence. Check `conclusion` for a violation. Use the host-approved namespace when decoding both documents. |
| Richer representation | Supply a host-reviewed `Projection(schema, source, mapping, document, omissions)` by keyword. Retain the source and mapping separately. Any declared omissions withhold the aggregate verdict. Unsupported documents stay external. |

Keep the native document, observations and `report.receipt` private.
Save `report.to_bytes()` plus the trusted root, then repeat `review` with
the original inputs and check `fresh.matches(saved)`. Reconstruct the
preceding series in order. A matching replay verifies the computation at
that instant. Freshness, source authority and empirical support require
separate checks. Even input names and hashes can disclose private facts.

Sharing a finding requires host approval for **both** `disclose=True`
and `contribute=True`, a named `share_with` audience and finite
`expires_at`. Use opaque group identifiers. Recheck the issuer's grant
through `Catalog.shared` or pass `destination=` to `measurement_screen`
before any disclosure. For a graph derived from an imported finding,
set `Projection.source` to that finding's root or include it in
`capture(..., lineage=...)`. The catalog uses these links to prevent
onward sharing and invalidate derivatives when the issuer withdraws
the grant. Withdrawn grants can block future use but cannot
recall copies. The owner handles external rights, retention and corrections.
Use the separate [Exchange publication process](exchange.md) for a release.
No step grants training, licensing, deployment or spending authority.
