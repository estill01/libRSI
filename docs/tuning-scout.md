# Find a comparison in an existing Python workflow

Start with a **trusted, synchronous replay** you already own and a few
functions that are safe to call again. You can keep the original call sites.
No component is installed into the running application. Select a directory
you have permission to inspect and choose functions whose arguments and
answers you can handle safely. If the replay belongs to a trusted, already
loaded module, you can [let the scout find eligible functions](tuning-modules.md)
with `modules=[your_module]`. Use `allow=[function]` for a narrower selection.

## See it run

From a checkout or the extracted source distribution, install libRSI and
run the [stockroom example](../examples/stockroom/run.py).

```sh
python examples/stockroom/run.py
```

A store gets a list of item numbers and needs the current quantity of
each, including repeats and missing items. The application currently scans
all movements for each requested item. It also supports building an index
once per request. The workflow calls the existing function normally.

The first six synthetic stores supply a workload profile. libRSI checks
the reviewed functions for controls and ranks their measured self time.
It retains no input values from those calls. A second replay provides up
to 12 **different** stores for a local, in-memory comparison. A third set
of eight stores has independent answers computed with SQLite. Only a
qualified candidate reaches this final test.

Read `suggested` and `active` separately. Even a qualified index leaves
`scan` active. The benchmark has no application installation step. Timing
noise, especially on a shared machine, can leave the recommendation unchanged.
The final verification compares elapsed nanoseconds on eight groups. Its
`checks` list contains any failed constraints. `net_positive` assumes
50,000 similar requests and the same value of one dollar per second for
elapsed investigation time and a second saved on a request. Those are
illustrative units. The estimate excludes the host's setup, sampling,
SQLite preparation, maintenance and adoption costs.

To check where the proposed method stops helping, use
`python examples/stockroom/run.py --include-small`. This run uses fresh
stores. It still develops on 72-item requests, then requires positive effects
and repayment on two independent sets of eight stores. One set asks for
72 items and one asks for only a single item. Building the entire index can
be wasteful on that second workload. The 168-call cap includes both panels.
Read `impact.panels` and `impact.reasons` to see why a result was withheld.
There is no automatic second try after observing a held-out panel.
For applications with repeated evidence of a size effect, start a new
[conditional trial](tuning-route.md) on fresh groups. The trial learns
where to try a different setting and retains the original elsewhere.

Both examples print the full `impact` receipt when reached. It includes
the prices, measured bill, control comparisons and projected net. Compare
the billed time with `elapsed_ns.total`, a separate host clock from the
start of `main` through the completed trial. This clock includes data
preparation, profiling and oracle work. It omits interpreter launch, earlier
imports, output, installation and any subsequent changes to the application.
Use this total **in place of** the internal time when estimating whether
the whole demonstration pays for itself.

## Connect your workload

For the shortest interface, assume the host supplies `operation`, a
trusted function with a keyword-only `Literal` setting, and two distinct
zero-argument workloads that already call it.

```python
from librsi.autonomous import Budget
from librsi.tuning import scout

ranking = scout("./app", initial_workload, allow=[operation])
if ranking.lead:
    print(ranking.lead.component, ranking.lead.share)
    window = ranking.capture(capacity=12)
    print(window.collect(fresh_workload))
    trial = window.prepare(budget=Budget(compute_units=120))
    if trial.available:
        recommendation = trial.run()
        print(recommendation.result.disposition, trial.choice())
else:
    print(ranking.skipped)
```

1. **Measure.** Pass one to 64 previously imported plain functions from
   the inspected project. Each must match the file, code and defaults.
   `scout` runs the supplied workload once, or accepts a
   [ProfileReport](tuning-profile.md) from the same project. For exclusions,
   supply `Project.inspect(path, exclude=...)` as the first argument.
   libRSI never imports the application for you. Profile time includes
   instrumentation. The workload retains its normal effects.
2. **Choose.** `ranking.opportunities` contains the eligible options in
   priority order. The denominator includes all mapped functions, including
   unregistered work. Each target needs at least three outer calls by default
   and the map must cover at least half of observed self time. Use
   `minimum_calls` and `minimum_time_coverage` to set explicit thresholds.
   Inspect `ranking.controls` before replay. The allowed operations must
   be safe across **all** approved choices. For unannotated keyword-only
   defaults, [supply a menu](#approve-settings-without-changing-the-function).
   For functions without controls, see the
   [implementation comparison](#find-another-implementation-without-adding-any-settings)
   or use [prepare](tuning.md) with a host-defined menu. When no controls
   are eligible, `scout` raises `NoEligibleControls` before profiling.
   Import it from `librsi.tuning` and inspect the exception's `skipped`
   mapping for each component's reason.
3. **Collect only if authorized.** `ranking.capture()` opens a private
   window for the top lead. Choose a different eligible function with
   `component=...`. A wrapper call can supply individual examples.
   Alternatively `window.collect(workload)` observes the original function
   on the calling thread during that callback. It reads that function's
   bound parameters at entry and its answer at return. Use `group="store"`
   when calls share a family. All [retention limits](tuning-capture.md)
   apply. Review omissions, discard the window with `cancel()` or proceed
   with planning. Collection is single-use even if there are no observations.
4. **Compare.** `prepare()` checks exact agreement with the recorded answers
   and defaults to minimizing elapsed time. Give it `measure=...` and
   `objective="minimize bytes"` for a host metric, or an `Objective`
   with explicit constraints. A malformed objective or missing scorer
   leaves the window available for a corrected request. The example
   uses [fresh verification
   cases](tuning-impact.md) to check correctness and costs after qualification.
   Review `trial.plan`. `run()` is the authorization to spend on comparison.
   The budget covers trial measurements only. In the example the two
   configurations each visit 8 development, 4 qualification and 8
   verification stores up to three times, giving at most 120 calls.
   The host owns both original replays and their separate costs.

## Collect several operations in one replay

Run the [freight example](../examples/freight/run.py) with
`python -I examples/freight/run.py`. Its [measured results](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/freight/results.md)
include missed opportunities, the cost of serving a recommendation and
a comparison with setting the option directly. If one setting can serve
a whole job, [check it against the best available direct option](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/freight/fixed-results.md).

To try the [complete batch example](tuning-batch.md), approve a module
for discovery and a set of eligible operations for one joint capture.
Use `prepare_many` when a hold on the first operation should leave other
supported comparisons visible.

For a workflow that calls more than one promising function, collect
separate examples in **one** new workflow. Choose the exact functions or
component names to observe. Each needs an eligible measured opportunity.
Here the host supplies two shipment functions, separate input windows and
fresh reference answers for each operation. Both functions take an
argument named `consignment`.

```python
from librsi.autonomous import Budget, ImpactPolicy
from librsi.resources import AllocationPolicy
from librsi.tuning import scout

approved = [summarize, top_charge]
ranking = scout("./app", initial_workload, allow=approved, inline_generators=True)
batch = ranking.capture_many(approved, group="consignment", capacity=12)
counts = batch.collect(fresh_workload)

for fn in approved:
    batch.prepare(
        fn,
        verification=independent_answers[fn],
        impact=ImpactPolicy(uses=2400, value_per_unit=1e-9,
                            compute_unit_cost=1e-9, cost_per_second=1),
        budget=Budget(compute_units=144, seconds=3),
    )

decision = batch.prioritize(
    available_ns=1_200_000_000,
    policy=AllocationPolicy(periods=200),
)
print(decision.report["trials"])
if decision.investigation:  # only run within the host's separate experiment permission
    recommendation = decision.run()
    print(recommendation.result.disposition, recommendation.config)
```

This example assumes 12 independent requests per operation per period.
The prices are illustrative. If one operation has fewer requests, its
forecast may fall short of the approved verification horizon. A review
at a longer horizon could turn a loss into an apparent gain, so this
decision holds it with `unsupported-horizon`. Set a defensible horizon
before the study. A shorter verification horizon caps both decisions.

For a trial with an impact review, a use means one independent group
at its mean workload. The initial profile counts outer calls. Only the
subsequent capture can count groups. The screen uses the **smaller** of
profiled calls and retained groups as the number supported per period.
For example, 16 profiled calls and four captured groups support at most
400 uses over 100 periods. Repetitions inside a group and fresh verification
data add no demand. A short window or capacity cutoff can limit support.
Keep both windows representative of the same period. Quote actual serving
cost per mean group, including any work outside the timed operation.
`pricing` shows `captured_groups`, `observed_calls`, `forecast_unit` and
`forecast_uses`. Trials without an impact review forecast outer calls.

- `capacity`, `group` and `max_bytes` accept either one value per set or a
  mapping with exactly one entry per selected operation. The total storage
  allowance is the sum of the per-window allowances. Counts are available
  before planning via `batch.summary()`.
- Collection visits the original functions on the calling thread, including
  nested calls to another selected function. Each function counts its own
  outer invocations. An exception leaving the workflow, a changed monitoring
  hook or a changed target discards the entire collection. A conflicting
  answer invalidates only its own window. `batch.cancel()` clears retained
  inputs and cancels prepared trials. In-flight host calls may finish.
- `batch.prepare(fn, ...)` supports [single-window planning](tuning-capture.md).
  Each trial needs its own permissions, fresh answers and independent groups.
  A window with dropped calls or explicit overrides is ineligible for automatic
  pricing even if the host allowed a partial trial. A planned capacity cutoff
  remains visible. Only prepare the comparisons you want to consider.
- `prioritize` uses the original coverage and call requirements. The optimistic
  gain per use cannot exceed measured **self** time per outer call. Replay cost
  uses **inclusive** time per outer call, rounded up and multiplied by the full
  call ceiling. `call_floor_ns` can raise the estimated cost of a call.
  Do not sum projected gains from nested operations.
- For a priced trial the screen converts charges to whole nanoseconds at
  `value_per_unit`, rounding costs up. It takes the higher of the replay
  estimate and the declared compute plus clock charge, then adds fixed
  setup and serving charges. `overhead_ns` is a fixed cost floor. If the
  approved `setup_cost` cannot cover it, the trial holds as
  `unpriced-overhead`. Both floors accept per-operation mappings over
  the prepared trials. The `pricing` entry records the assumptions.
- `available_ns` limits the **estimate**. Framework startup, storage, collecting
  evidence, slower alternatives and host costs can dominate actual elapsed
  time. Use a native `Budget` to enforce limits at dispatch. Include known
  fixed costs in `ImpactPolicy.setup_cost`, specify a time price for elapsed
  work and [check realized expenses](tuning-impact.md) before use. The host
  retains its current method in all cases.
- For another objective, supply `objective` and `measure` when preparing
  that trial. Use [explicit prices](activity.md#choose-one-trial-by-expected-value)
  via `prioritize(ranking.profile, estimates, application=ranking.application,
  unit=unit, available=limit)`. Keep all estimates in the same unit.

## Estimate the next investigation from completed runs

The first callback estimate can miss most of the work. On a short operation
the framework can spend more time copying inputs, recording evidence and
computing the comparison than it spends calling the function. A measured
decision keeps a local `TrialTiming` after `decision.run()` returns. Use it
when screening **new** inputs in the same execution environment.

```python
from librsi.tuning import TrialTiming

# Supply only records your own worker has approved for this workload.
history = [TrialTiming.from_dict(row) for row in saved_timings]
decision = batch.prioritize(
    available_ns=1_200_000_000,
    policy=AllocationPolicy(periods=200),
    history=history,
    timing_scope="warehouse-worker-v1",
)
if decision.investigation:
    result = decision.run()
    timing = decision.timing
    if timing is not None:
        saved_timings.append(timing.to_dict())
```

`saved_timings` is host-managed. Start with an empty list. Each later
iteration needs a newly collected and prepared `batch`. The call to `run`
still needs separate authorization. The resulting timing has no effect on
the original decision, qualification, impact report or settings. Calling
`run` again reuses the original result without measuring the lookup.
An interrupted run, a direct `trial.run()` outside the decision or a pilot
cannot supply a new timing here.

The `pricing.timing` record for each operation explains how history affected
its quote. The default `timing_scope` is `"local"`. Change it when the
worker class, dependency versions, host services or other material conditions
change. A match additionally checks the project and callable revision, plan
structure, panels, request frequencies, grouped size and type summaries,
interpreter, SQLite and relevant scientific imports. `cold` and `warm` describe
whether `scipy.special` was loaded at dispatch. Other caches and host load
remain unobserved. No input values or answers appear in timing records.
A digest detects a changed receipt given the original hash. It does not
authenticate an external source.

- A completed trial counts when it consumed the full call ceiling, even
  when the final verdict was to keep the current setting. An early rejection
  remains visible as incomplete. History has no effect on verification inputs
  or claims of effectiveness.
- The floor is the largest elapsed or ledger time among matching full runs.
  The forecast uses the larger of this floor and `callback_ns`. It applies
  today's clock and compute prices and adds setup and serving charges.
  A timing cannot reduce a price. The wall clock runs from dispatch through
  the native trial and local cleanup. Separately price scouting, collection,
  planning, deployment, ongoing service and the rest of the host workflow.
- Use `require_timing=True` to withhold decisions without a match. The
  default permits a first investigation within the host's limits. A change
  in imports after a match requires repricing before starting. Use at most
  4,096 records, retain the high costs and review whether older conditions
  still apply. Enforce spending limits separately.

## Approve settings without changing the function

Suppose your application already calls
`pack(order, *, batch=1, compact=False)`. To compare a few batch sizes
and explicitly opt into the existing compact mode, supply the imported
function and the choices you have reviewed.

```python
ranking = scout(
    "./app", initial_workload,
    allow=[pack],
    spaces={pack: {"batch": [1, 4, 8], "compact": [False, True]}},
)
if ranking.lead:
    print(ranking.controls[ranking.lead.component])
    window = ranking.capture()
    print(window.collect(fresh_workload))
    trial = window.prepare()
    print(trial.plan["maximum_calls"])
```

Each menu **replaces** all inferred controls for that function. To vary
only `batch`, omit `compact` from the menu. Unlisted parameters keep their
observed values. Other functions in `allow` retain ordinary discovery.
Scouting never infers boolean switches. Approve every combination and keep
operational permissions outside the menu.

Only functions in `allow` can have a menu. Choose 1–32 keyword-only
parameters with literal defaults. For each, supply a list or tuple of
2–256 distinct finite scalar values (strings, integers, floats, booleans
or `None`). Include the original default with its exact type. For example,
`0` cannot stand in for `False`. The menu is checked and frozen before
profiling. Later edits to your lists have no effect. Project tests,
source freshness and the separate approval for `trial.run()` still apply.
Use [prepare](tuning.md) for positional-or-keyword settings, continuous
ranges or controls that require an explicit initial configuration.

## Find another implementation without adding any settings

Two approved functions might accept the same arguments and have the same
examples in the project's tests. To see whether an application already has
a substitute for an expensive operation, authorize a local comparison of
these examples. The [digit search application](../examples/digit_search/lookup.py)
finds the closest image and breaks ties by gallery order.

```sh
python -I examples/digit_search/lookup.py
```

Neither function has annotations or tuning controls. `nearest` scans the
gallery in Python. `vectorized` converts to NumPy on each request. The
application still calls `nearest`. With those functions and a representative
first workload, the host asks for suggestions using

```python
ranking = scout(
    "./app", initial_workload,
    allow=[nearest, vectorized], match_tests=True,
)
if ranking.lead:
    print(ranking.substitutes[ranking.lead.component])
```

`match_tests=True` authorizes looking at local [literal assertions](understand.md#opt-into-local-examples)
for the approved functions. The default is off. With this option enabled,
scout also checks [control-specific tests](tuning-project.md#tests-that-select-a-control)
before profiling and skips components with `incompatible-project-tests`.
With it disabled, the control-specific check first runs when you open a
project capture. For functions without inferred or approved controls, the profiler
can rank an alternative implementation plan when all these conditions hold.

* Both functions have the same argument names, positions, modes and defaults.
* All supported input and answer pairs match after argument binding.
  At least two distinct inputs and two distinct answers are required.
  A conflict, extra example or repeated exposure disqualifies the match.
* The original operation meets the workload thresholds. A substitute can
  be absent from the original workload.

Only admit functions that are safe to try on each other's inputs. Two tests
cannot establish semantic equivalence. Unsupported tests may impose other
conditions, and a function can still mishandle inputs outside that sample.
Review the component names in `substitutes`. `capture()` fixes this menu.
Its `collect` call observes the original operation. Only `trial.run()`
authorizes comparisons. Each arm pays to check the shared regression
examples at each stage. Those inputs cannot supply fresh evidence. If the
functions are already known, use `capture(lookup, alternatives={"index": other})`
with trusted callables and your own examples. The host is responsible for
the alternative's provenance and application tests in that form.

The [two shared tests](../examples/digit_search/test_lookup.py) include a tie.
The example uses 26 disjoint requests, each with one query and 64 gallery
images from scikit-learn's local copy of the
[UCI digits dataset](https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_digits.html).
Six profile the workload, twelve supply the replay window, and eight provide
fresh answers computed with `math.dist`. The last panel measures time, including
NumPy conversion. Qualification uses 8 development and 4 held-out requests.
Across all three comparison stages the cap is 120 timed calls plus 12
checks of the two examples. A proposed method must still pass the final
impact policy. It assumes 200,000 similar searches at one common value per
second spent or saved. Profile, observation, oracle, installation and
maintenance costs are outside this illustration. The input range keeps
integer arithmetic exact. Recheck sizes, ranges, memory and tie semantics
before considering another dataset. These timings cannot establish benefit
for new galleries or independence across writers.

## Changing an application between replays

Reload the module and create a fresh ranking after changing declarations,
code or defaults. Scouting compares the source declarations with the
callable both before and after profiling. Use direct `Literal[...]` or
`typing.Literal[...]` declarations with simple values. A checked module
index is shared within each pass and discarded before the next pass.

On Python 3.14, functions without `from __future__ import annotations`
can evaluate annotations lazily. Scouting uses the string form to avoid
executing those expressions. An in-place edit to a previously materialized
`__annotations__` dictionary may be invisible in that form. Keep declarations
stable. Inspect `ranking.controls` and approve every option before capture.
The window uses those frozen options.

## Where collection stops

Use CPython 3.12–3.14 with an available `sys.monitoring` profiler slot.
Collect from a fixed-signature, undecorated top-level Python function
in a stable module. There is no guessing how to pack variadic arguments,
restore closure state, consume generators or measure asynchronous jobs.
For these cases use a direct adapter. Collection accepts only the selected
code in its original module namespace. It records the outermost activation
of recursive calls. Other threads, other functions and non-default control
values are excluded. An explicit value equal to the default is
indistinguishable at entry. Replay supplies bound arguments, including
defaults, in signature order.

A failed workload, denied frame access, changed source or detected
monitoring interference invalidates collection. An in-flight host call can
still complete. Only use this API with trusted code. An alias using the
same code and globals can be indistinguishable from the original. Avoid
changing monitoring state during the callback. Literal controls do not
establish that the choices are harmless. Never include privileged controls
or workloads that cannot be safely replayed.

The host is responsible for keeping the profiling, sampling and independent
verification populations apart. There are no input fingerprints in the
initial timing report. A match to recorded answers establishes compatibility
with those examples. Separate checks are needed for the broader application
contract, deployment and actual production outcomes.
