# Compare construction methods under the original objective

In the demonstration catalog select **Build a carton-counting rule**.
The host asks for the fewest cartons, each holding six items. Rounding down
fails whenever the order has a remainder. A separate function uses quotient
and remainder to check each answer. No model, network access or deployment
grant is required.

## What the host supplies and what libRSI decides

All four routes use the existing Sessions controller, Discovery registration
and native receipt projection. The host supplies the objective, arithmetic
primitives, possible graph edits, solver bindings, baseline, direct control,
separate input panels, scope and budgets. The host's comparison rule admits
only routes reaching the target on both independent checks and the closing
audit, then chooses the least total measured work.

* The direct control uses a known integer ceiling rule. It has no construction
  charge.
* `synthesize` tries one- and two-step pipelines from five supplied operators.
  Of 30 attempts, 10 fail type checks, 8 are duplicates and 12 run against
  development examples. Adding five and then dividing by six with the
  remainder discarded solves all six examples. The host did not supply that
  ordered pair as a complete candidate.
* `Graph.edit` rejects removal of a mandatory nonnegative-output check.
  `Graph.insert` puts either a one-item or five-item offset before division.
  The first solves two construction examples and the second solves all six.
  The check remains present. `Artifact.apply` and `Artifact.undo` round-trip
  the winning graph on a disposable copy.
* `reformulate` pairs an encoder and decoder with two solvers. The host's
  original-domain checker rejects a relaxed result that leaves items out.
  The accepted solver searches for sufficient capacity. Its decoded count
  must fit all items and leave no spare carton. The same independent quotient
  and remainder check used for every route scores its answers.

## What the experiment measured

The host supplies six labeled construction examples for order sizes 0–5.
Only the metered comparisons consult the independent oracle, 192 times
across four routes and two arms per route. Development compares 6–11. Confirmation,
verification and closing audit use 12–17, 18–23 and 24–29 respectively.
The four independent investigations share these fixed panels for a matched
comparison. They are **one finite exercise**, with no claim about a wider
population or four independent replications. The original rule solves one
of six audit orders.

| Route | Preparation units | Comparison units | Total units | Evaluation tickets | Exact on audit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Supplied control | 0 | 96 | 96 | 8 | 6/6 |
| Procedure synthesis | 236 | 144 | 380 | 39 | 6/6 |
| Graph edit | 41 | 144 | 185 | 11 | 6/6 |
| Reformulation | 49 | 272 | 321 | 10 | 6/6 |

Total charged work is 982 compute units and 68 evaluation tickets within
ceilings of 3,584 and 128 respectively. The host counts procedure calls,
construction attempts, snapshot checks, search steps and oracle scoring.
An evaluation ticket covers an attempted construction, synthesis baseline
or one evaluation arm on a six-order panel. Preparation is metered by the
native ledger. A comparison includes baseline, candidate and checking costs.
These counters describe declared work and omit elapsed time, infrastructure
costs and costs of developing the host.

The supplied rule won on total work. The controller left the original active.
Changing just the oracle response for order 29 caused every route to miss
the audit target while retaining the earlier direct results and full costs.
The demonstration withheld its recommendation.

## Independent inspection

Read [the fixture](../../../src/librsi/observatory/_invention_demo.py),
[the native projection](sessions.md) and
[the focused assertions](../../../tests/test_observe_invention.py).
The demo journal retains public aggregates. Its temporary session databases
are removed at completion. To inspect the actual invoices and selected
scope independently, the focused test runs the same job with its own
directory and compares every route's finding with a fresh `Native.read`.
The example below preserves your own copy in a new empty directory.

```python
from pathlib import Path
from librsi.observatory._invention_demo import DEMO
from librsi.observatory.contracts import Context
from librsi.observatory.native import Native

root = Path("carton-inspection")
root.mkdir()
events = []
result = DEMO.run(Context("review", root, events.append, lambda: None))
print(result.to_dict())
for route in result.evidence["routes"]:
    reader = Native(root / route)
    [item] = reader.view()["journals"]
    evidence = reader.read(item["id"])["events"][-1]["evidence"]
    print(route, evidence["decision"]["invoice"])
```

This fixture is deliberately local and short-lived. The prepared program
lives in the bound callback for that run. A production host that supports
resuming a computation must also retain and revalidate the selected artifact.
The registered scope describes what a host allows. The fixture's construction
records show which operations actually ran.
