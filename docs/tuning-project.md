# Connect an inspected project to a local experiment

The application owns the code to run and the evidence that a change is safe.
libRSI can find the controls, rank registered opportunities by measured demand
and qualify a single choice on fresh groups. Start in an empty directory with
libRSI installed. Save the three files below in that directory.

## 1. Use a trusted application function

The function in `rollup.py` returns the total and the number of pages used.
It models the work of a paged reader without making a network request.

```python
from typing import Literal


def rollup(amounts, *, page: Literal[1, 8, 32] = 1):
    total = pages = 0
    for start in range(0, len(amounts), page):
        total += sum(amounts[start:start + page])
        pages += 1
    return total, pages
```

A correctness example in `test_rollup.py` applies to every allowed page size.

```python
from rollup import rollup


def test_empty():
    assert rollup([]) == (0, 0)
```

## 2. Choose a place to investigate

Save `evaluate_rollup.py` and run `python evaluate_rollup.py`. In an existing
application, instrument calls you already make. This short example collects
a separate window of activity, then supplies fresh cases for investigation.
A page is the shared unit of work. One independent reference sums each input
without pagination.

```python
from pathlib import Path
from time import perf_counter_ns

from librsi.autonomous import Objective
from librsi.tuning import Activity, Case, Project, prepare, select
from rollup import rollup

project = Project.inspect(Path(__file__).parent)
activity = Activity()
for n in (35, 62, 49):
    start = perf_counter_ns()
    _, pages = rollup(list(range(n)))
    activity.record("rollup:rollup", elapsed_ns=perf_counter_ns() - start, work=pages)


def assess(result, case):
    total, pages = result
    return {"correct": int(total == sum(case.value)), "pages": pages}


trial = prepare(
    rollup,
    [Case(list(range(n))) for n in (80, 90, 110, 103, 88, 99)],
    qualification=[Case(list(range(n))) for n in (96, 100, 104, 108)],
    project=project,
    measure=assess,
    objective=Objective(minimize="pages", constraints=["correct == 1"]),
)
assert trial.plan["regression_cases"] == 1
assert trial.plan["maximum_calls"] == 31
plan = select(activity, [trial], application=project.application, maximum_calls=31)
if plan:
    print(plan.lead.component, plan.lead.focus)
    report = plan.run()
    print(report.result.disposition, trial.choice().to_dict())
    print(report.result.resource_usage["compute_units"])
```

The expected recommendation is `{"page": 32}`. It takes three or four pages
to sum each of the four qualification inputs. The installed default stays at
one. The 31-call ceiling includes 18 development calls, eight qualification
calls and five checks of the empty input, one per configuration and stage.
The five checks can veto a result. They contribute no extra sample size.
The nested ranges illustrate the mechanics. Measure representative,
independently sampled groups to estimate a real benefit.

For an application with many potential targets, pass a [workload
profile](tuning-profile.md) in place of the activity meter to select
among registered trials by self time and check measurement coverage.

## 3. Control authority and inspect the outcome

* Pass several prepared trials to `select` for autonomous prioritization.
  A lead reports a measured share in the current window. `focus="work"`,
  `"time"`, `"errors"` or `"tail"` sets a particular priority. No suggestion
  is returned when observations were dropped or no available trial qualifies.
  The requested cap covers calls to the tested operations. Model budgets,
  custom measurements, dispatch permissions and deployment are separate.
  For a fixed target, inspect `trial.plan` and use `trial.run()` directly.
* `Project.inspect` reads the bounded [Python inventory](understand.md).
  `prepare` matches the already imported plain function's location,
  bytecode and literal defaults to the inspected file. libRSI neither imports
  project code in the scanner nor executes test modules. It recognizes
  a limited set of direct literal assertions. Review `regression_cases`.
  Keep these inputs separate from every evaluation split. Supply
  independent checks for tests that require more complex setup. See
  [control-specific tests](#tests-that-select-a-control) below.
* `run` checks inventory freshness before and after measurement.
  `trial.choice()` rechecks before returning the qualified setting or the
  original one. Keep persistent profiles and generated logs outside the
  project. This check cannot freeze a changing filesystem or capture a
  modified global, dependency or external service. Use a freshly loaded
  application and version those dependencies explicitly. The receipts
  describe the completed experiment even after the code changes.
* Each check still enumerates the project, enforces exclusions and size
  limits, reads eligible files and compares the complete digest map. For
  an object created by `Project.inspect`, a file that matches its approved
  path, SHA-256 and content rules can reuse the earlier successful content
  check. No file bytes or modification times are cached. A new or
  previously excluded path must pass the ordinary checks. Reconstructing
  a `Project` from a supplied map cannot confer this reuse.
* For decorated functions, callable objects and implementations outside the
  inventory, use [direct registration](tuning.md). Callbacks must be trusted,
  synchronous and safe to run again. Wrap impure operations in a controlled
  offline replay. Use independent measurements of real application impact
  before deploying anything.

Read [activity](activity.md) for instrumentation options and
[workload profiling](tuning-profile.md) for locating hot functions.

## Tests that select a control

Consider two assertions in an application where `lookup` has exactly
two settings and both should return the same answer.

```python
def test_empty():
    assert lookup([], method="scan") == 0
    assert lookup([], method="index") == 0
```

For each input that specifies a control, the supported assertions must
cover every registered configuration and agree on the exact typed answer.
A call with the control omitted represents its declared default. The
planner keeps one check of the empty input per tested arm and phase.
That input can veto a change. It never counts as a fresh sample. The
original tests remain in the inspected project. A comparison can examine
only a subset of the settings. It does not run the project's test suite.

`trial.plan["regression_matrix"]` reports the source example count,
the number of distinct checks, the number of inputs with explicit controls
and the size of the settings menu. This summary is present when the plan
uses a control-specific assertion. Only independent keyword-only controls
with a finite menu of up to 256 scalar configurations qualify.

Incomplete tables, incompatible types or answers and settings outside
the declared menu fail before a project capture is opened. If the outputs
are legitimately different across settings, supply a separate direct
comparison and an independent correctness check appropriate for the
operation. Never drop an inconvenient assertion to make an option win.
