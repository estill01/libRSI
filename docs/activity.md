# Find useful places to investigate

Start with a short representative window on the host. Use stable public
operation labels. Keep user identifiers, request values, exception text
and URLs out of those labels. Observe only operations the host authorizes.
`Activity` keeps aggregate counters in memory. It never saves arguments,
return values or exception messages. There is no network client.

```python
from librsi.tuning import Activity

meter = Activity(limit=64)

@meter.track("ranking:best")
def best(values):
    return sorted(values)[-1]

for size in (100, 1000, 10000):
    best(range(size))

# An existing non-Python instrument can send a local aggregate instead.
meter.record_total("database:lookup", calls=80, elapsed_ns=40_000_000,
                   work=8000, failures=2)
for lead in meter.rank(focus="time"):
    print(lead.component, lead.observed["elapsed_ns"], lead.share)
```

Use `with meter.observe("load", work=bytes_read)` around a single
operation or `meter.record("load", elapsed_ns=n, work=bytes_read,
failed=False)` after measuring it elsewhere. A decorated async function
measures the awaited operation. For generators, observe consumption
explicitly. Counted time is inclusive, so nested timings can double count.
Make the work unit comparable, for example bytes, requests or tokens.

For recursive operations, measure each outer call once. If another
instrument reports all frame entries, pass the nested count as
`recursive_calls` in `record_total` and include those entries in `calls`.
The elapsed time and work totals must count each unit once. Report
complete recursion trees so each aggregate has at least one outer call.
The meter uses `lead.outer_calls` for the minimum sample count, tie
breaking and economic forecasts. Individual timers have no information
about recursion depth.

By default a lead needs three calls. Automatic ranking takes the largest
share of total observed elapsed time, work or failures for each operation,
requiring at least two failures for that signal. A rare but expensive
error needs an explicit policy. Set `focus` to `time`, `work`, `errors`
or `tail` to specify a priority. Filtering by `components` keeps the
original denominators. A large share indicates where to investigate.
It does not estimate the attainable improvement.

Ranking compares the original counts exactly. Two displayed shares can
both be `0.5` even when one operation recorded a little more work.
Use the returned order when choosing a trial. For an exact tie within
an operation, automatic ranking prefers time, then work, then failures.
For tied operations, more calls take priority, then the component name.
Similarly, [profile selection](tuning-profile.md) checks the declared
coverage threshold against the original durations before rounding.

Tail mode needs at least 20 individual observations per component.
It reports the lower endpoint of the power-of-two nanosecond bucket
containing the empirical 95th percentile. The share is relative to the
sum of the eligible endpoints. An aggregate observation makes tail
ranking unavailable for that component until the window rotates.

Pass `application=understand(directory)` to `rank` to attach
[static leads](understand.md) for matching module and function identifiers.
Application labels, filenames and aggregate usage can still be sensitive.
Keep the resulting report local unless there is explicit authority to share.

A [bounded replay window](tuning-capture.md) can also feed this meter
when you have permission to collect actual calls and their answers.
The meter itself keeps only aggregates.

The meter is thread-safe and bounded by operation count. Use
`meter.snapshot(reset=True)` for an atomic rotation. A call belongs to
the window in which it finishes. New labels beyond capacity, counter
overflow and broken clocks raise the dropped count. Check it before
relying on rankings. The evidence digest binds the window, application
root and filters. It does not establish the trustworthiness of observations.

## Choose one trial by expected value

`select` chooses by measured share subject to a call limit. If you can
estimate what a comparison costs, use `prioritize` to apply the same signal,
eligibility and coverage rules, then compare the expected benefit **after**
each price. The decision can leave the entire budget unspent.

In this example a host can batch a stream into fewer requests. Each operation
has a separate prepared comparison. The numbers are illustrative.

```python
from typing import Literal
from librsi.tuning import Activity, Case, TrialEstimate, prepare, prioritize

def requests(items, *, batch: Literal[1, 2] = 1):
    return (items + batch - 1) // batch

def comparison(component):
    return prepare(
        requests,
        [Case(count) for count in range(1, 13)],
        name=component,
        objective="minimize work",
        measure=lambda result, case: {"work": result},
    )

activity = Activity()
activity.record_total("import", calls=100, elapsed_ns=10_000, work=900)
activity.record_total("export", calls=50, elapsed_ns=500, work=400)

decision = prioritize(
    activity,
    [
        TrialEstimate(comparison("import"), next_cost=88),
        TrialEstimate(comparison("export"), next_cost=4),
    ],
    unit="work",
    available=100,
    maximum_calls=24,
)
assert decision.report["selected"] == "export"
assert decision.report["trials"]["export"]["expected_net"] == 36
if decision.investigation:
    recommendation = decision.run()
    print(recommendation.config, recommendation.fallback)
```

The 100-call operation accounts for more work. At the default planning
assumption of 10% improvement it could save 90 requests, leaving 2 after
the investigation costs 88. The smaller operation could save 40 at a cost
of 4, leaving 36. The comparison still needs to beat the incumbent on new
cases. The example measures only request count. A real application should
check the returned records, latency, batching limits and other protected
properties as well.

* Use one representative window as a period and price a **complete**
  prospective investigation, including independent checks and host work.
  `available` filters options in that same unit. It does not reserve funds,
  validate the quote, change trial limits or confer any permission to run.
  An agent must have separate authority for `run()`.
* For a primary objective of minimizing `elapsed_ns` (the default) or
  `work` in the same units, the measured total divided by its outer call count
  caps the possible improvement per call. A [profile](tuning-profile.md)
  uses self time, while live activity timers are inclusive. Set
  `remaining_gain_per_use` to tighten the cap. For different units or an
  objective such as maximizing quality you must supply this value in the
  chosen unit. A call volume by itself supplies no conversion.
* Pass `policy=AllocationPolicy(...)` from `librsi.resources` to change
  the horizon, margin or gain assumption. A `TrialEstimate` can also
  include `returns=...` and `depth=...` for [repeated investigations](resources.md#choose-the-next-investigation-or-stop).
  Supply comparable observations including failed attempts. Do not count
  application requests as future searches when estimating recursive gains.
* The report records plan digests, counters, forecast inputs and the reason
  for each hold. A dropped observation blocks selection. No supported lead
  means there is no ranked evidence digest. `net_ratio` preserves a numerator
  and denominator if a displayed forecast net loses precision. At an exact
  tie the lower price wins, then measured order breaks the tie.
* A cancellation, stale binding or rejection cannot promote the runner-up.
  The host can make a new decision with fresh information and the remaining
  budget. Neither the selected plan nor its result authorizes deployment.

If the relative headroom is uncertain, a [paid pilot](tuning-pilot.md)
can compare one approved change per trial on separate cases. Include the
price of sampling every option and compare against a simple direct rule.

### Run a storage comparison on libRSI itself

From a checkout or source distribution, try this [local example](../examples/tune_runtime.py).

```sh
python -I examples/tune_runtime.py --periods 1
python -I examples/tune_runtime.py
python -I examples/tune_runtime.py --target trace
```

Each command authorizes a separate investigation in temporary storage.
The host registers the compression setting and measures actual SQLite
file lengths, first for short answers and then for full search traces.
One projected window is too short to justify either investigation.
The default forecast uses 400 windows. `--target trace` considers only
the trace trial. The script never replaces your storage defaults.

Look at `decision.trials` for the forecast, `qualification` for the
fresh comparison and `fresh` for six additional pairs if qualified.
Each pair must restore identical results through the normal reader.
`break_even_files` uses all database files created in the example and
the mean byte reduction in those six pairs. It omits CPU cost, file
retention, filesystem overhead and actual disk writes. See the
[comparison protocol](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/runtime-protocol.md) and
[measured results](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/runtime-results.md). On that
workload the forecast chose short answers, while the lower-volume full
traces would have saved more file bytes. Actual compression, latency and
break-even counts depend on the data and SQLite installation.
