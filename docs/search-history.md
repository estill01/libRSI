# Try the strongest configurations from past searches

When several development jobs have tested the same small menu, reuse the
highest individual scores as a simple [search strategy](search.md). The
[scheduling study](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/scheduling/README.md)
found that two rules picked this way beat a more expensive search for a
complementary pair on that workload. Check the rule on fresh data before
relying on it. A change in traffic can make the omitted choice the best one.

## Start with two completed searches

This example uses invented scores. Each source search checks every lane.
A higher score is better. South has a fallback worth 9, so scoring only
0 on lane A there still leaves the host with 9. Lane A averages 9.5
across the two groups and lane B averages 9.

```python
from librsi.resources import Budget, Ledger
from librsi.search import search
from librsi.search.history import Development, shortlist

space = {"lane": ["A", "B", "C"]}
plan = dict(context="routing-v1", maximize="on-time-points")

def measured(group, scores, fallback, seed):
    result = search(
        space, lambda c: (scores[c["lane"]],), strategy="grid", seed=seed,
        ledger=Ledger(Budget(evaluations=3)),
    )
    return Development(group, result, fallback=fallback, **plan)

north = measured("north", {"A": 10, "B": 9, "C": 7}, 0, 11)
south = measured("south", {"A": 0, "B": 8, "C": 5}, 9, 12)
method = shortlist([north, south], target="west", limit=2, **plan)

fresh = {"A": 0, "B": 1, "C": 10}
result = search(
    space, lambda c: (fresh[c["lane"]],), baseline=(4,),
    strategy=method.name, strategies={method.name: method},
    ledger=Ledger(Budget(evaluations=2, model_calls=0)),
)
assert [trial.config["lane"] for trial in result.trials] == ["A", "B"]
assert result.best is not None and result.best.scores == (1.0,)
```

West is different. Both measured scores lose to its incumbent of 4 and
the untried lane would have earned 10. `baseline` informs search progress.
The host must still compare against the incumbent, respect protected
outcomes and independently qualify any change. The strategy supplies
proposals only. It grants no authority to collect data or deploy a winner.

## Compare a proposed pair with a cheaper search

For a fixed budget of two probes, try the strongest individual first.
Then pick the configuration that adds the most to that leader. In each
development group keep the best score among the two probes and that
group's fallback. Maximize the equally weighted mean, breaking ties by
grid order. Even a zero gain selects a second point. The one-probe
leader is a separate control that can return the cost of the second call.

Using `measured` and `plan` above, suppose a new search proposes C and A.
The numbers here are invented.

```python
from fractions import Fraction
from librsi.search.history import complement, screen_pair

sources = [
    measured("east", {"A": 10, "B": 9, "C": 0}, 0, 31),
    measured("southwest", {"A": 0, "B": 6, "C": 10}, 6, 32),
]
options = dict(target="central", max_cells=6, **plan)
method = complement(sources, **options)
assert [c["lane"] for c in method.configs] == ["A", "C"]
assert method.means == (8, 5)  # Each on its own, with fallback.

report = screen_pair(
    sources, [{"lane": "C"}, {"lane": "A"}], **options,
    costs={"proposal": 1.3, "leader": 0.1, "top_two": 0.2, "complement": 0.2},
)
assert report.method.root == method.root
assert report.proposal_mean == report.complement.mean == 10
assert report.leader.net == Fraction(4, 5)
assert report.top_two.net == Fraction(9, 10)
assert report.complement.same_actions and report.complement.gross == 0
assert report.complement.net == Fraction(-11, 10)
```

Call `complement` alone to build a strategy. Register it with `search`
under `method.name` just like a shortlist. When screening, use
`report.method` directly to avoid computing the ranking twice. Each
control exposes `configs`, its fitted `mean`, and its `cost`. Positive
`gross` favors the proposed pair on development. Its `net` subtracts the
proposal cost and adds back the control cost. The immutable report keeps
exact fractions and a `root` binding the proposal, direct strategy,
evidence and comparison. Costs affect this report only. The strategy has
its own checkpoint identity even when its order matches a shortlist.

Supply all four **total costs per future job** in score units. Include
execution, prior work that must be purchased, qualification, failed
attempts and monitoring. Spread setup over a defensible use count.
Avoid charging sunk observations twice. Nonnegative integers, finite
floats, `Decimal` and `Fraction` values are accepted. Use `Fraction` for
exact amortization. Float prices use their decimal representation.

Here the proposed pair beats the two highest individual scores together,
yet costs 1.1 more than the same two actions in reverse order.
`same_actions` compares the unordered, typed configurations. **Same
actions imply equal gross quality only when both probes always run,
scores are independent of order and the host retains the maximum with
the same fallback.** Early stopping, exclusions, shared state or
order-dependent costs can change the comparison. Different actions can
tie on the table and diverge elsewhere.

For `G` groups and `P` configurations, both functions require at least
two of each and an explicit positive integer `max_cells` covering
`G × P`. The report gives `groups`, `cells` and `pairs`. After totaling the
table, the strategy scores only `P − 1` pairs across the groups. The
screen scores one more pair only if the proposal excludes the leader. It
checks configuration identities in one grid pass. Only source digests
are sorted to bind the evidence independently of group order. The cap
covers input cells, excluding snapshot construction and byte sizes.
Optional `ledger=` checks cancellation and elapsed time throughout.
Neither function calls an evaluator or charges evaluation or compute
units. The host supplies the actual costs.

The [development check](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/scheduling/complement.md)
found the same two actions with 13 additions as with all 91 pairs.
An exhaustive search can do strictly better on the same table only by
excluding the leader. Skip redundant work when identical actions have
no cost advantage. Fitted gains alone cannot establish a benefit.
Freeze any distinct policies, costs and scope before testing on fresh
independent workloads with [direct comparisons](reuse.md).

## What counts as evidence

* Use at least two independent development groups. Freeze the context,
  scalar objective and rules for measuring the fallback before looking at
  scores. Include the evaluator version, units, eligibility rules and
  relevant workload assumptions in the context. Use one finite maximized
  score per trial and one measured fallback per group on the same scale.
  For a loss, negate both the loss and the fallback loss.
* Every completed source search must cover every configuration exactly
  once. Use the same finite `Choice` or `Integer` dimensions, order and
  conditions throughout. Continuous spaces, discovered dimensions, paused
  searches, duplicate trials and missing cells fail validation. Coverage
  checking visits at most one more grid point than the observed trial count.
* Each group contributes one value per configuration, the larger of the
  trial score and that group's fallback. Ranking uses the exact mean of
  the recorded integers and decimal representations of ordinary floats.
  At magnitudes of `2**53` and above a finite float represents a whole
  number. Ranking uses that exact stored integer to preserve the source
  comparison when a score or fallback uses an integer. Ties follow
  `Space.grid()` order. For counts, use built-in Python integers consistently
  for trials and fallbacks. [Search](search.md) preserves adjacent large
  integers. Rounding in a float input or an older checkpoint is irreversible.
  `method.configs` and `method.means` hold the selected configurations and
  their local `Fraction` means in rank order.
* Use a distinct group ID for every source and the target. Repeated sets
  of configuration, trial seed and score are rejected even under different
  labels, timings, trial order or fallback. For legitimate independent
  runs that may have identical outcomes, assign different per-group seeds
  **before** collecting them. Retain the original records. Identifiers and
  seeds cannot prove independence or prevent a dishonest relabeling.

## Run and replay safely

Declare the target context and objective anew when building each shortlist.
They must exactly match the sources. The strategy verifies the live space
at proposal time. `SearchContext` carries no task ID or metric name, so
the host must bind the declaration to the actual target and evaluator.
There is no registry of prior calls. Keep qualification and terminal data
out of development history.

The list stays fixed. Explicit `exclude` entries, completed trials and
pending parallel tickets skip that point without adding a replacement
below the cutoff. With `search`, the engine also skips points blocked by
`feasible` and `equivalent`. An empty remainder produces `abstained` when
this is the only strategy. Keep those checks deterministic and free of
side effects. The host may call them more than once per configuration.

The strategy checks the remaining trial allowance, cancellation and
deadlines. Search charges the chosen meter before running any evaluation.
Pass an optional `ledger=` to `Development` and `shortlist` for cancellation
and deadline checks while preparing history. Neither function calls an
evaluator. Account separately for acquiring history, measuring fallbacks
and computing the ranking when [comparing costs](reuse.md).

The snapshots and ranking stay in memory. The proposal contains the
configuration and a provenance record with a schema, rank, limit and
digests of the source evidence, context and target, space, order and
binding. Raw group names and source scores stay local. Keep sensitive
data out of configurations. Digests can be guessable and do not establish
authorship.

For [checkpoint resume](search.md#resume-after-interruption), use
`method.name` for both registration and selection. It includes
`method.root`, which changes with the source results, declarations or
limit. Version the evaluator, target and filters in `problem_id` too.
Search rejects a direct shortlist registered under an alias before
reading a checkpoint. Wrapping a proposer yourself removes that check.
Version custom wrappers and preserve the original inputs and evaluator.
Restoring a completed search does not call the proposer again.
