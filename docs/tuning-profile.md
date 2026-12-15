# Profile a trusted workload locally

Use `profile_workload` to find which functions in a [mapped Python
application](understand.md) spend the most time doing their own work.
It runs one synchronous callback in your process. Choose a representative
replay or benchmark that you already trust to execute with your current
permissions. The callback keeps its normal side effects. The profiler
provides no isolation, timeout, permission grant or rollback.

For the `selection.py` example in the mapping guide, put the following
driver beside that module and run it in the trusted application environment.
The host imports the application and supplies the inputs. The profiler
does not import the inspected project, execute code from a path or open a
saved profile.

```python
from pathlib import Path

from librsi.discovery.understand import understand
from librsi.tuning import profile_workload
from selection import highest

project = Path(__file__).resolve().parent
reviewed = understand(project)
samples = [list(range(n, 0, -1)) for n in (100, 1_000, 10_000)]


def replay():
    for values in samples:
        assert highest(values) == values[0]


report = profile_workload(project, replay, application=reviewed)
print(report.matched_calls, report.unmapped_calls, report.time_coverage)
for lead in report.hotspots:
    print(lead.component, lead.observed["calls"], lead.share, lead.leads)
```

For an initial measurement you can omit `application`. To bind execution to
a prior inspection, pass the reviewed `ApplicationMap` and the same
`exclude` patterns. A different map stops execution. The adapter scans
again after the callback returns and rejects changed inventory, a replaced
project directory or changed component files. Replacing a file with an
identical copy also invalidates the window. A failed callback propagates
its exception after monitoring cleanup. No partial report is published.

For keyword-only `Literal` controls, [scout](tuning-scout.md) can reuse
this report, rank the registered functions and collect examples from a
second workload without changing application call sites.

## Turn measured demand into a local comparison

Continue in the same driver. Bind a registered option to its source. This
example restricts inputs to nonempty integer lists and gives the trial
independent reference answers. The profiler sees the original workload
only. Its timings never count as qualification data.

```python
from librsi.tuning import Case, Project, prepare, select


def scan(values):
    return max(values)


snapshot = Project.inspect(project)
trial = prepare(
    highest,
    [Case([1, 8, 2], 8), Case([9, 8, 7], 9), Case([4, 4], 4), Case([-5, -1], -1)],
    qualification=[Case([5, 3, 7], 7), Case([0], 0)],
    alternatives={"scan": scan},
    project=snapshot,
)
plan = select(
    report, [trial], application=snapshot.application,
    maximum_calls=40, minimum_time_coverage=0.5,
)
if plan:
    print(plan.lead.component, plan.lead.share, plan.trial.plan["maximum_calls"])
    outcome = plan.run()  # authorize the selected comparison only
    print(outcome.result.disposition, plan.trial.choice())
```

With multiple registered trials the default is to choose the one accounting
for the largest share of mapped self time among affordable candidates.
Supply `focus="errors"` to prioritize exceptional exits. The profile has
no work units or tail samples. Use [Activity](activity.md) for those.

Selection rechecks the component inventory and recomputes shares using
**all** matched time in the denominator, including work outside the eligible
list. Each trial must be prepared with its inspected project. Use
`report.rank(application=snapshot.application)` to inspect the ranking
without authorizing a trial. The default threshold requires at least half
of measured self time to map to the application. It applies even if the
filtered list happens to account for all mapped time. An empty or poorly
covered window yields no selection. Changing the floor alters the evidence
digest. It cannot turn unsampled work into evidence.

The small cases demonstrate the interface. Timings of short functions
are noisy. Test representative sizes and orders, decide what to do with
empty inputs, and check the proposed change outside the profiler before
adoption. `plan.run()` leaves the application unchanged.

## Read the numbers

* `report.functions` contains one immutable `FunctionProfile` per matched
  component, including those below the ranking threshold. `calls` includes
  `recursive_calls`. `exceptional_exits` counts stack unwinds even when a
  caller later handles the exception.
* `row.outer_calls` and `lead.outer_calls` count one invocation per
  recursion tree. Ranking, scouting, economic selection and pilot plans
  use this count. For example, three fee calculations that each recurse
  50 times produce 153 entries and three potential replays. A per-use
  price applies three times. The measured ceiling divides the total
  self time by three. Separate calls can still share an account or
  another dependency. Group those cases before judging a change.
* `self_ns` is elapsed time in the function excluding other observed
  Python frames, except for explicitly included generator expressions.
  It can include native computation, I/O, scheduling delay
  and waits. `total_ns` also includes child frames. For recursive calls
  only the outermost active invocation contributes inclusive time. Adding
  inclusive times across different functions double counts nested work.
* `report.hotspots` uses `Activity.record_total` and `Activity.rank` on
  measured self time. The default `minimum_calls=3` requires three
  outer invocations. `lead.observed["calls"]` retains every entry.
  `lead.observed["recursive_calls"]` appears when any entries were recursive.
  A lead's `share` uses all matched self time, including filtered functions.
  Its `leads` tuple links static suggestions from the same application map.
  A share describes this window and makes no prediction about savings.
  Aggregates have no per-call tail measurement. `p95_floor_ns` is `None`.
* `call_coverage` is `matched_segments` divided by `matched_segments +
  unmapped_calls`. By default `matched_segments` equals `matched_calls`.
  Each Python frame entry or resumption counts once. `time_coverage` uses
  the same fraction over `matched_self_ns` and `unmapped_self_ns`. A
  missing denominator gives `None`. When coverage is low, inspect the
  workload boundary before acting on a large share.
* `wall_ns` covers the callback including instrumentation. Frame timings
  omit most callback bookkeeping. Dispatch costs still affect short
  functions. The clock reports nanoseconds and its actual resolution can
  be coarser. Validate improvements with independent, unprofiled workloads.

## Include directly consumed generator expressions

If your workload uses expressions like `sum(qty for sku, qty in items if
sku == key)`, much of the work can appear as unmapped time. To measure
these expressions within their enclosing operations, opt in when
profiling. The same setting is available on `scout`.

```python
report = profile_workload(project, replay, inline_generators=True)
for row in report.functions:
    if row.generator_segments:
        print(row.component, row.outer_calls, row.generator_segments, row.generator_self_ns)
```

When reusing a report with `scout`, supply the same `inline_generators`
setting. A prior profile cannot identify expression time retroactively.
The evidence digest binds this choice and the attributed measurements.

* libRSI recognizes a generator expression passed directly as the sole
  argument to the built-in `sum`, `min`, `max`, `list` or `tuple`. It checks
  the compiler's source positions, adjacent calls, exact nested code and
  actual built-in callable. It enables local call events only on code
  with a recognized site. The profiler ignores the arguments supplied by
  the monitor.
* A stored generator, a named generator, a helper that consumes the
  expression, a shadowed built-in, a branching call site or unavailable
  position information can leave the work unmapped. Keep the coverage
  threshold in place and inspect `report.unmapped_calls`. The source and
  runtime checks assume the trusted application described below.
* `generator_self_ns` is the portion of `self_ns` spent executing those
  segments. A yield stops the expression clock. Time spent by ordinary
  Python callees stays with those frames. A generator resume contributes
  to `generator_segments` and coverage. Function invocation counts,
  exceptional exits, sample thresholds and forecast uses still refer to
  the enclosing operation. An exception caught there leaves its exit
  successful.
* Extra events cost time. In a local shipping example with 38 function
  calls and 1,920 generator segments, median profiling time increased
  from 3.7–4.0 ms to 5.8–6.7 ms across CPython 3.12–3.14. An ordinary
  loop without generator expressions measured within 7% of the default.
  These are illustrative measurements of `wall_ns` on one host using 11
  alternating runs per setting per interpreter. They exclude project
  inspection. Compare both settings on your own replay before relying
  on a ranking.

## Scope and limitations

The profiler uses CPython's `sys.monitoring` profiler slot. An occupied
slot or a current-thread `sys.setprofile` hook prevents execution.
Monitoring is enabled interpreter-wide for this window, so other threads
can experience overhead. Only the calling thread contributes measurements.
Do not change profiling hooks during the run. A callback must consume any
streams or awaitables itself. Use explicit `Activity` instrumentation when
you need per-call samples, asynchronous spans or worker-thread work.

A match requires the absolute filename under the inspected project, the
definition line, the qualified name and the short name. Different code
objects claiming one location in the same window invalidate the report.
Relative and symlink aliases, ambiguous static definitions, decorated
functions, named generators, async functions, names over 256 characters and
out-of-project frames remain unmapped. Built-ins create no Python frame.
Native work inside a Python function is charged to that function. A
native-only callback can therefore yield an empty report.

These checks assume a stable trusted checkout and a fresh import of its
code. The map covers only files admitted by the static inventory. Matching
locations cannot detect a stale import with identical metadata, forged
code locations or every transient file change. Restart the host after
editing its source. Keep sensitive directories excluded and review names
and static leads before sharing a report. The result contains no source,
absolute project path, argument values, return values or raw frames.
