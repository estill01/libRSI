# Choose one supported comparison from a workflow

A function that takes most of the time can have too few independent
examples to evaluate. `prepare_many` checks the whole collection. The
agent can price another eligible operation without discarding the first
one's hold reason. It can also report why nothing was worth running.

## Try it with a loaded application

Install libRSI and run this from the repository root with `python`.
The application is the [freight example](../examples/freight/run.py).
It creates synthetic shipment records. Both eligible functions accept
a consignment ID. SQL supplies independent answers for the final panel.

```python
from pathlib import Path
from examples.freight import run as shipping
from librsi.autonomous import Budget, ImpactPolicy
from librsi.resources import AllocationPolicy
from librsi.tuning import scout

def run_batch():
    initial = shipping.shipments(800_000, 12)
    ranked = scout(Path(shipping.__file__).parent, lambda: shipping.workflow(initial),
                   modules=[shipping], inline_generators=True)
    # The host approves only operations with a known answer generator.
    items, fees = shipping.witnesses(shipping.shipments(800_200, 10))
    answers = {"run:summarize": items, "run:top_charge": fees}
    chosen = [op.component for op in ranked.opportunities if op.component in answers]
    if not chosen:
        print("Nothing to capture", ranked.skipped)
        return

    batch = ranked.capture_many(chosen, group="consignment", capacity=12)
    fresh = shipping.shipments(800_100, 12)
    batch.collect(lambda: shipping.workflow(fresh))
    review = batch.prepare_many(
        budget=Budget(compute_units=132, seconds=5),
        verification={key: answers[key] for key in chosen},
        impact=ImpactPolicy(uses=24_000, value_per_unit=1e-9,
                            compute_unit_cost=1e-9, cost_per_second=1),
    )
    decision = batch.prioritize(available_ns=1_000_000_000, maximum_calls=132,
                                policy=AllocationPolicy(periods=2_000))
    for key, row in decision.report["trials"].items():
        print(key, review[key]["counts"]["groups"], row["decision"])
    if decision.investigation:
        # This separate call authorizes just the selected experiment.
        result = decision.run()
        print(result.result.disposition, result.config)
    batch.cancel()

run_batch()
```

The screen uses an illustrative period of 12 groups. A real host should
choose a representative observation period, define a meaningful group,
measure all overhead and [price the entire job](tuning-impact.md).
A projection is conditional on the assumed workload, time price and
future use. Use fresh cases for each investigation. The example has no
deployment step. The final cancellation releases outstanding authority.

## Inspect the result before spending

Each operation has one entry under `decision.report["trials"]`.
`capture` preserves counts at handoff and an initial state. The final
`decision` can still hold a prepared trial on coverage, cost, history,
call ceiling or availability. Only the selected trial can be started
through `decision.run()`. A decision with no selection has no trial
to run. Keep the receipt to distinguish abstention from failure.

Initial state | What to do
---|---
`prepared` | Inspect the quote and require separate permission before running it.
`blocked` | Read `capture["blockers"]` for constraints such as insufficient compute.
`insufficient-groups` | Collect a new, representative window with at least four independent groups. Do not split one group into aliases.
`incomplete-capture` | Review omitted, failed or overridden calls. Do not assume the rest are representative.
`conflicting-answers` | Check nondeterminism, missing state or incompatible call forms before trying again.
`no-observations` | Choose a workflow that actually uses this operation.

- Each component needs an eligible [profile](tuning-profile.md) and
  explicit permission for capture. A full capacity limit is a planned
  cutoff. Check `after_capacity` separately. The library discards the
  retained inputs of a held window when it prepares the batch.
- Call `prepare_many` once for the whole collection. It uses elapsed time.
  Use [individual preparation](tuning-scout.md#collect-several-operations-in-one-replay)
  instead for a subset, a custom objective, conditional routing or
  deliberate review of a partial window. Do not mix these paths.
- `budget` and `impact` may be shared or mapped over every collected
  operation. Budgets are per trial. The same keys are required for
  per-operation cost floors, including held operations. `verification`
  and `impact` go together. Verification always maps each operation
  to its own fresh cases or named panels. An unsupported window never
  reaches verification. With neither option, the trial checks the
  replayed answers and has no independent impact review.
- Invalid options, overlapping verification cases on a planned
  comparison and application changes are errors. A failure during
  preparation cancels the batch and its prepared trials. An option error
  caught before preparation leaves the original windows intact. An
  in-flight application call can finish after cancellation.
- Opening and preparing several operations each uses a fresh project
  scan and checks again before returning. One planning phase can share
  the inspected source and literal examples among its approved operations.
  It cannot carry them through a replay, another task or a later decision.
  Keep code, dependencies and module bindings stable, including during
  application callbacks. Transient changes can escape detection.

On a local 17-file example, opening, collecting, preparing and pricing
four comparisons took 119 project file reads after profiling, down from
323 with separate scans. The [read-count test](https://github.com/estill01/libRSI/blob/main/tests/test_tuning_phase.py)
checks seven reads per file for both one operation and several. Elapsed
time and overall memory consumption were outside that check.
