# Discover controls in loaded Python modules

Use `scout(..., modules=[orders])` when you trust an entire module for
discovery. The host loads it and chooses a representative workflow.
For narrower permission, use [an explicit list of functions](tuning-scout.md).

Suppose `orders.py` contains an existing operation and a replay.

```python
from typing import Literal

def highest(order, charges, *, method: Literal["sort", "scan"] = "sort"):
    return sorted(charges)[-1] if method == "sort" else max(charges)

def replay(first=0):
    for order in range(first, first + 6):
        charges = [(item * 869 + order) % 1013 for item in range(1200)]
        highest(order, charges)
```

Run this host script with the example in its own directory.

```python
from pathlib import Path
import orders
from librsi.autonomous import Budget
from librsi.tuning import scout

ranking = scout(Path(orders.__file__).parent, orders.replay, modules=[orders])
print(ranking.controls, ranking.skipped)
if ranking.lead and ranking.lead.component == "orders:highest":
    # Authorize local collection for this operation on six new orders.
    window = ranking.capture(group="order", capacity=6)
    print(window.collect(lambda: orders.replay(10)))
    trial = window.prepare(budget=Budget(compute_units=36))
    if trial.available:
        # Authorize a bounded comparison. The application keeps its default.
        answer = trial.run()
        print(answer.result.disposition, trial.choice())
```

Scouting runs the first workload once and retains timing and counts.
To reuse an existing measurement, pass its [profile](tuning-profile.md)
in place of the workload. Inspect `ranking.skipped` for reasons such as
`no-literal-controls` or `insufficient-calls`. If nothing qualifies for
profiling, `NoEligibleControls.skipped` gives reasons before any replay.
The two host workloads have separate costs. The 36-call budget covers
two configurations on six orders, with up to three timing repeats.
For a custom metric, supply an objective and measurement function to
`prepare`. Use [fresh verification](tuning-impact.md) to check value
and correctness beyond the sampled answers.

## What module permission covers

- Pass one to 64 distinct, already loaded plain modules from the inspected
  project. libRSI looks up inspected names directly. It never imports
  application code, searches dynamic exports or walks module attributes.
  A module without `__file__` needs the inspected module name. Functions
  must still match the exact file, source, defaults and local binding.
- Eligible operations are fixed-signature, undecorated, synchronous
  top-level Python functions with keyword-only `Literal` choices. To
  specify a menu, pass e.g. `spaces={orders.highest: {"method": ["sort", "scan"]}}`.
  This replaces inferred choices for that function and must include its
  default. Narrow the scope if more than 64 functions have candidate
  controls. Imported functions and aliases do not expand the set.
- `match_tests=True` prechecks supported literal project assertions.
  Comparing substitutes requires individual `allow` entries. Collection
  and experiments require separate decisions even after profiling.
- Use stable trusted code. A changed module binding stops subsequent
  trial calls once detected. An in-flight call can finish. Checks cannot
  catch transient changes between observations or validate arbitrary
  globals and side effects. The same [annotation and alias limitations](tuning-scout.md#changing-an-application-between-replays)
  apply. Review choices and keep privileged or unsafe operations out of
  replay.
