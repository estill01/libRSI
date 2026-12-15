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
