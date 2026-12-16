# When is it worth asking for help?

A remote search might find a better answer and still cost more than the
gain. `librsi.intelligence.selection.choose` compares **the owner's**
estimates for a common objective, baseline, currency and time horizon.
It can recommend a route or stop. It never contacts a source or grants
permission to spend, disclose, train, run a trial or deploy.

## Compare routes before a call

Run these examples in order with the [base installation](dependencies.md).
The figures are illustrative. Suppose we want to improve ranking quality
on the next batch of searches.

```python
from dataclasses import replace

from librsi.intelligence.selection import Offer, Selection, choose

local = Offer("local", "local", ("search-v1",), benefit=8, cost=1, verification=1)
model = Offer("model", "model", ("model-v1",), benefit=3, cost=1)
pair = Offer(
    "pair", "combined", ("model-v1", "index-v2"),
    benefit=7, cost=2, verification=1,
)
terms = dict(available=7, context={"task": "ranking", "language": "en"})
plan = choose([local, model, pair], **terms)

assert plan.choice == "local"
assert plan.ranking == ("local", "pair", "model", "stop")
assert plan.estimates["pair"]["net"] == 4
assert choose([pair], **{**terms, "available": 2}).choice is None
```

Each offer covers a complete route. For a combination, supply the total
incremental effect and fee once, with the source versions in execution
order. Use the same short identifiers as in the consultation request.
Adding gains from partially overlapping methods can overstate value.
Use `kind` to distinguish `local`, `model`, `computation`, `knowledge`,
`license`, `advice`, `research`, `experiment` and `combined`.
The [participation choices](intelligence-demand.md#price-each-participants-decision)
`evaluate`, `sponsor` and `contribute` are available for appraisal
only. Dispatch rejects them both alone and as parts of a combination.

| Input | Meaning |
| --- | --- |
| `cost` | Maximum charge for acquiring the proposed help |
| `verification`, `implementation` | Additional cash needed to check and use the result |
| `benefit` | Expected signed gain before these costs. Use `None` if unknown |
| `uncertainty` | Absolute downside allowance in the same monetary units |
| `risk` | Fraction of the positive benefit to discount. Losses count in full |
| `delay`, `delay_price` | Expected seconds and the owner's opportunity cost per second |
| `blocked` | Host restrictions such as `("disclosure",)` or `("unavailable",)` |

The [session economic policy](sessions.md) discounts upside, subtracts
uncertainty, then deducts all three cash components and priced delay.
Cash alone must fit the unreserved balance. The route must also satisfy
`max_delay` when set, have no restrictions and clear `margin` strictly.
A tie favors less spending, shorter delay, the local kind, then name.
No eligible option gives `choice=None`. The record preserves each exclusion
and exact ratios when a rounded amount would lose precision.

Supply only public, pre-decision scalar context. Recheck source availability,
permissions, funding and required verification at dispatch. A route with
`blocked=()` still needs the host's authorization. If a question can change
the next experiment, [Discovery](discovery-information.md) can value
its possible answers against the best already available action.

## Check predictions against outcomes

Keep the owner receipt and its root separately before acting. Only a local,
matched **development** comparison may supply a learning example here.
Measure before and after on the same units, with higher utility better.
Subtract priced latency by passing actual `elapsed` seconds. Include all
cash spent in `cost`. Keep assessment and monitoring cases out of training.

```python
saved, expected = plan.to_dict(), plan.root
forecast = plan.forecast(run_id="local-0")
episode = plan.episode(run_id="local-0", before=0, after=6, cost=2)
actual = plan.realized(episode)
assert actual["intent"] == forecast
assert actual["outcomes"] == {"local": 4, "model": None, "pair": None}
assert actual["regret"] is None
assert Selection.verify(saved, expected=expected) == plan
```

Here the local route yielded four units after expenses, two below forecast.
Untried outcomes remain unknown. Use
`librsi.discovery.calibration.summarize` on successive resolved records
to inspect bias, interval coverage, missing outcomes and drift.
A failed call retains its charge and has no invented score. An overrun
or late result cannot earn positive training credit.

## Test a change to the selector

Record episodes only under the owner's separate permission to learn.
[Discovery research policies](discovery-learning.md) group related evidence
by lineage. A policy ranks by the conservative gain after cost. The greater
of the current quote and historical spending per measured outcome applies,
including spending on failed attempts. Only eligible routes can enter.

The following **synthetic contract check** gives the pair a stronger
forecast on three development jobs. It measures whether the controller
will accept a better selection rule and account for the entire exercise.

```python
from librsi.discovery.learning import ResearchMemory, ResearchPolicy
from librsi.intelligence.selection import PolicyBinding
from librsi.resources import Budget, Ledger

pilot = choose([local, model, replace(pair, benefit=25)], **terms)
assert pilot.choice == "pair"
meter = Ledger(Budget(evaluations=48, compute_units=76))
pins = {"grader": "utility-v1"}
with ResearchMemory(profile="ranking", clock=lambda: 1) as memory:
    for i in range(3):
        memory.record(plan.episode(run_id=f"local-{i}", before=0, after=6, cost=2))
        memory.record(pilot.episode(run_id=f"pair-{i}", before=0, after=15, cost=3))
    memory.record(pilot.episode(run_id="late", failure="timeout", cost=2))
    policy = ResearchPolicy.fit(
        memory.episodes(), scope="ranking", dependencies=pins, price=1,
        setup_cost=2, ledger=meter,
    )
    tasks = [
        plan.task(task_id=f"fresh-{i}", adaptive="model", transfer="stop")
        for i in range(12)
    ]
    values = {"local": 4, "model": 1, "pair": 10, "stop": 0}
    report = memory.qualify(
        policy, tasks, evaluation_id="compare", ledger=meter,
        evaluate=lambda task, action, account: values[action],
        setup_cost=2, horizon=64,
    )
    assert report["qualified"] and report["total_cost"] == 93
    memory.approve("compare", approval_id="owner", expires_at=100)
    pin = PolicyBinding(memory, "ranking", pins, policy.root)
    revised = choose([local, model, pair], **terms, policy=pin)
    assert revised.default == "local" and revised.choice == "pair"
    assert revised.estimates["pair"]["evidence"]["failures"] == 1
    memory.monitor(
        scope="ranking", dependencies=pins, expected=policy.root,
        task_id="changed-traffic", gain=-1, cost=3,
    )
    assert choose([local, model, pair], **terms, policy=pin).choice == "local"
    revised.validate()
```

The 93 units cover development (17), fitting (2) and the matched assessment
(74). At five units of advantage per future use over the local control,
one use would lose 88 units. Sixty-four projected uses clear the cost gate.
Monitoring costs another three. These fixed scores demonstrate accounting
and governance. Establishing effectiveness requires real, independent
tasks and a host evaluator that measures utility after latency, before
the controller charges each quoted outlay.

Set `price=1` for this common-unit policy. An approval for a different
cost conversion cannot control acquisition. Each later policy must also
beat its active predecessor on fresh data. Keep the same memory profile,
supply case ancestry with `lineage`, and reserve each assessment once.
Use a fresh evaluation ID and panel after a failed test. Prior costs carry
forward. Refresh the dependency pins and policy root only after approval.

The ordinary ranking survives an absent, expired or retired approval.
A changed context, eligible menu, source order or version, uncertainty,
risk or time assumptions can also remove applicable support. Fees are
repriced at each choice. A learned proposal still faces the owner's veto
at or below the minimum gain. Read `selection.policy` for the advice
and `selection.choice` for the final recommendation.

`selection.validate()` checks the recorded arithmetic and decision shape
offline. `Selection.verify(saved, expected=expected, policy=pin)` also
asks the current local memory for the pinned approval when one was used.
Neither check authenticates a provider or repeats the experiment.
