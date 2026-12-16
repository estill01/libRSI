# Improve an existing function locally

Install libRSI on Python 3.12 to 3.14. Register a trusted, side-effect-free
function and independent examples. No account, model or external endpoint
is needed. For a function with keyword-only `Literal` choices, the smallest
timing comparison is `tune(function, cases)`. Each `Case(value, answer)`
supplies a required exact result. A result of `None` for the recommended
configuration means keep the baseline.

Already have a trusted workload? [Find a comparison](tuning-scout.md)
by profiling allowed functions and collecting a bounded, separate window
of original calls. You can keep your existing call sites.

## A complete comparison

This example optimizes encoded size and checks every decoded payload.
The six development and four qualification inputs represent different
messages. Use real independent families for consequential decisions.

```python
from typing import Literal
import zlib

from librsi.autonomous import Objective
from librsi.tuning import Case, prepare

def encode(payload, *, level: Literal[0, 1, 6, 9] = 0):
    return zlib.compress(payload, level)

def measure(encoded, case):
    return {
        "bytes": len(encoded),
        "correct": int(zlib.decompress(encoded) == case.value),
    }

def messages(labels):
    return [Case((word.encode() + b"\n") * (9000 // (len(word)+1)))
            for word in labels]

trial = prepare(
    encode,
    messages(["opened", "found", "waiting", "priority", "public", "done"]),
    qualification=messages(["private", "checked", "shown", "meeting"]),
    objective=Objective(minimize="bytes", constraints=["correct == 1"]),
    measure=measure,
)
assert trial.plan["ready"] and trial.plan["maximum_calls"] == 32
report = trial.run()
print(report.config, report.result.disposition, report.result.resource_usage)
print(trial.choice())
```

`prepare` validates the plan without invoking the function, scorer or
proposal sources. Calling `run` authorizes the local comparison. The
baseline, development attempts and two final arms share a single native
budget. The plan permits four × six development calls and two × four
qualification calls. Only the frozen winner and baseline reach the last
four cases. A failure there cannot trigger another choice. The host
decides whether to act. No source, serving configuration or running
application is changed.

## Other interfaces

* Use `tune(fn, cases, **options)` for `prepare(fn, cases,
  **options).run()`. Inspect `report.result.improvements` for the matched
  differences and intervals. `report.fallback` is the incumbent.
  `trial.choice()` rechecks the callable before returning the qualified
  configuration or the fallback. A failed or cancelled comparison has
  no choice.
* Use `space={"size": [1, 2, 4]}` for explicit knobs. Defaults define
  the incumbent unless `initial` is supplied. `parameters(fn)` discovers
  only simple finite keyword-only `Literal` options with valid defaults.
  Boolean switches, continuous bounds, operational permissions and
  missing defaults need host input. Keep operational flags out of tuning.
  Controls use JSON values, including lists for sequences. A default or
  initial setting whose type would change in that conversion is refused.
* Alternatively pass `alternatives={"linear": faster_fn}` for direct
  substitutes with compatible arguments. The result uses `method`
  with the baseline label `current`. The binder checks for inputs that become
  duplicates after each substitute applies its defaults. Persistent runs
  require the same parameter names, modes and defaults across alternatives.
  The same applies to automatic frame capture. After a trial, use
  `trial.choice_for(*args, **kwargs)` to check the recommendation for a
  particular request. With different signatures this requires the same
  positional count and keyword names as a development example.
  This check also applies to the calls used in qualification and impact
  review. Planning stops before dispatch if the reported change would
  have fallen back to the incumbent for one of those requests.
  See [conditional settings](tuning-route.md) to limit changes by size.
  Wrap an incompatible implementation behind that public signature.
  Use `Case.call((a, b), {"mode": 1},
  expected=answer)` for several arguments. Simple built-in literals,
  dictionaries with plain string or integer keys and bytes are supported,
  with bounded depth
  and total size. Every call receives a fresh copy.
* Set `group` on each case to keep related inputs together. Or pass
  `prepare(..., group="account")` to derive labels from that input
  argument. This includes values supplied by default. Explicit labels
  must match. An integer and its decimal text count as the same family.
  Use this option with an inspected project to exclude **all** requests
  in its test families from the study, including pilots, impact panels
  and follow-ups. For example, testing a refund from account 17 means
  an unrelated purchase by account 17 cannot count as fresh evidence.
  With arbitrary case labels alone the library can only check project
  tests for matching inputs. The host is responsible for related groups.
  A change of grouping argument changes the saved measurement contract.
* Integer keys are limited to 1,024 bits. A local part number `7` and the
  string `"7"` remain distinct. Boolean, floating and custom keys are
  rejected. The [JSON operation adapter](tuning-operation.md) still requires
  string keys. Reordering a dictionary cannot buy an independent example.
* Omit
  `qualification` to hold out the last third of unique groups, at least
  two, in first occurrence order. Each side needs two groups at minimum.
  Development and qualification first average within each group, then
  compare [equally weighted groups](autonomous.md#define-the-evidence-boundary).
  Repeated inputs and cross-split family reuse are rejected. The host
  must still supply truly independent examples. Chronological or grouped
  data often warrants an explicit split and many more groups.
* For a request distribution, use `Case(value, answer, frequency=12)`
  or `Case.call(args, expected=answer, frequency=12)`. Supply a positive
  count for each distinct input. Once any count is supplied, missing counts
  default to one across all panels. Counts add a per-request
  [check for harm](tuning-capture.md#check-the-request-mix).
  They remain local when calling an operation. Supply measurements for
  one request, since the framework applies the frequency. A capture
  automatically records frequencies.
* Measured objectives can use `"minimize work"`, `"maximize quality"`
  or a native `Objective` with guardrails. For approximate predictions
  keep answers in the independent scorer. Supplying `Case.expected`
  requires exact literal types, dictionary iteration order and the sign
  of floating-point zero, including nested answers. This protects downstream
  uses such as CSV column order and billing adjustments. If order has no
  meaning in your application, normalize at its boundary or score explicitly
  without a reference label. With only labeled
  cases the default minimizes the median of three per-call elapsed
  times and requires every answer to match. Host timings include
  scheduler noise, cache and order effects. Recheck on representative
  workloads before acting. No noisy timing claim follows from a tiny
  difference.
* The default requests up to eight challengers. Finite grids use only
  available combinations. The plan can shrink to fit a native `Budget`.
  Custom proposers need a version and explicit budget. The default
  local plan allocates zero model calls, tokens or external spend.
  Host code is trusted, with cooperative limits. `trial.cancel()`
  stops later dispatch and cannot terminate arbitrary in-flight Python.
  A failed callback interrupts the experiment. Do not retry side effects
  as though they were pure measurements.
* For a fresh final comparison against fixed alternatives, register an
  [impact policy](tuning-impact.md) with separate verification inputs.
  Its cost and case-loss checks can veto a qualified setting.
* `report.net_lower(uses=100, value_per_unit=0.01, investigation_cost=20,
  per_use_cost=0.3)` prices the primary **qualification** lower limit.
  For later verification use [`report.reprice_impact(uses=100)`](tuning-impact.md#reprice-a-verified-result).
  This also includes every fixed comparison and the recorded investigation bill.
  Include unsuccessful work and independent verification in investigation
  cost. Use a common value unit. Account for implementation and monitoring
  and check the [recursion decision](reuse.md) separately.

## Evidence and replay

By default each trial runs in a fresh local directory with a private
temporary SQLite journal. The journal records issuance before dispatch
and saves compact checkpoints. SQLite can spill pages to temporary storage.
The connection closes and the directory is removed on return or error.
The trial object reuses its completed result in this process only.
An interrupted disposable trial cannot resume. See the
[comparison with the earlier disposable journal](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/disposable-results.md).

To keep a [durable journal](journal.md), pass
`profile=RSI.open(directory)`, a stable `name`, an explicit `version`
covering all callbacks and dependencies, and a private `case_key` of at
least 32 random bytes managed by the host. Preserve the same key and
profile across restarts. The binding rejects a changed key. A matching
request reuses its saved measurements. Changing the workload requires
fresh independent evidence. The existing native journal owns exposure
and recovery. Interrupted host calls may have to run again.

The `answer_rule` shown in the plan is `tuning-v2`. Earlier comparisons
could accept a change in dictionary order or the sign of zero. Keep their
journals for inspection. To investigate under the revised rule, use a new
versioned target name and fresh groups, even for the same host code.
Do not count earlier observations as independent evidence. The scorer
binding prevents silent reuse of an earlier decision.

Inputs, groups and answers are represented by keyed commitments. The
local journal still stores metric values, labels, options and provider
provenance. Keep these and any exported result private unless authorized.
The checks cannot discover hidden mutation in a closure or a remote
dependency. Version changes explicitly and review them before registration.

If you already have representative traffic and permission to retain a few
examples in memory, [capture a replay window](tuning-capture.md) around
one function. A separate planning step keeps observation and experimentation
independently controllable.

Follow [the project example](tuning-project.md) to use existing tests as
vetoes and select one of several measured leads. Find candidates with
[application inspection](understand.md),
[local activity](activity.md) and [workload profiles](tuning-profile.md).

See the [replaceable provider example](tuning-providers.md) for local
proposals from typed computations, a model and a worker using the same
independent qualification. [Mixed workspace inspection](tuning-workspace.md)
can locate named operations outside Python. Use a [host-owned operation
adapter](tuning-operation.md) to compare settings across that boundary.
