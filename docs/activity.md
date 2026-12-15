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
