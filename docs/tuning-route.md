# Test a setting only where it might help

A lookup that builds an index for every request may do less work for a
large order and more work for a small one. Use `Route` to compare
**conditional** settings against the unchanged application. Start with
a pure, synchronous function and approved local cases. Keep a new set
of cases for a separate final comparison.

## A complete example

Here the function returns an illustrative work count so that the example
is deterministic. In an application, use actual measurements and an
independent correctness check. Every warehouse gets one vote even though
it contributes four requests.

```python
from typing import Literal

from librsi.autonomous import ImpactPolicy
from librsi.tuning import Case, Route, prepare

def cost(warehouse, items, *, method: Literal["scan", "index"] = "scan"):
    if method == "scan":
        return 1000
    return 500 if len(items) >= 6 else 1250

def orders(start):
    return [
        Case.call((store, [store] * n), group=str(store))
        for store in range(start, start + 4)
        for n in (1, 3, 8, 14)
    ]

trial = prepare(
    cost,
    orders(0),
    route=Route("items"),
    objective="minimize work",
    measure=lambda result, case: {"work": result},
    qualification=orders(10),
    verification={"orders": orders(20)},
    impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=1),
)
assert trial.plan["routing"]["cutoffs"] == (3, 8, 14)
assert trial.available
review = trial.run()
assert review.config and review.config["route"]["minimum"] == 8
assert trial.choice_for(22, [5]) == {"method": "scan"}
assert trial.choice_for(22, [5] * 8) == {"method": "index"}
assert trial.choice_for(22, [5] * 15) == {"method": "scan"}
```

The result answers a narrow question about this mix. The inferred
interval covers lengths 8 through 14 inclusive. Sizes between observations
are interpolated. Verify them locally if the distinction matters. The
trial didn't establish a universal optimum at exactly eight.

Use `trial.choice()` to inspect the complete policy. Use
`trial.choice_for(*args, **kwargs)` with an ordinary call **without**
controls to resolve the recommendation to a setting or a named substitute.
This is an advisory lookup. It checks the trial's source and cancellation
state and calls no application function. No global setting changes. Keep
deployment authorization and live monitoring separate. An unqualified
comparison returns the incumbent for all calls.

A function substitute also has to accept that call. Prefer matching
parameter names, order, modes and defaults. With different signatures,
`choice_for` only offers the substitute for a positional count and keyword names
observed on its active development branch. Keyword order matters when any
registered function accepts `**kwargs`. A signature may
bind successfully and still swap two arguments or change an omitted
default. The planner rejects incompatible call forms in qualification
and verification, with or without a route. Automatic frame capture
requires matching signatures
because it sees bound arguments alone. An observed call form still needs
a separate correctness check on fresh inputs.

## Resolve a batch

For an already assembled list of requests, call `trial.choices_for`.
It accepts a list or tuple of 1 to 4,096 `Case` objects. The return
order matches the input. Argument values supply the route. Labels,
frequencies and group names play no role in the lookup.

```python
requests = [Case.call((70, [5])), Case.call((80, [5] * 8))]
settings = trial.choices_for(requests)
assert [s["method"] for s in settings] == ["scan", "index"]
```

The method checks the registered source before and after the batch,
including a project inventory check when a project is bound. It checks
cancellation between requests. A detected change or cancellation raises
an exception and returns no settings. Keep inputs and dependencies
stable throughout. This cannot detect a change reversed between checks
or establish continued freshness once the batch has been returned.
Charge the host for case construction, resolution and any batching delay.

## How proposals are bounded

- Name one ordinary argument. The default uses length on an exact built-in
  list, tuple, dictionary, string or bytes object. Use
  `Route("count", kind="integer")` for an integer value. Booleans do not
  count as integers. If omitted, the incumbent’s declared default must
  supply the same exact type. This applies to measurement and lookup.
- The default proposal menu uses up to eight values from the development
  cases in increasing order. For a fixed scope use
  `Route("items", cutoffs=(3, 8), maximum=14)`. Both endpoints must occur in
  development. An omitted maximum means the largest development value.
  The plan records these values, the type and the argument name. Choose
  a feature that you have permission to retain. Keep the plan private.
- Each setting is tried only between the proposed cutoff and the maximum.
  Outside the range the function receives its original settings. Each
  branch requires at least two groups in development, qualification and
  the combined final verification set. An individual panel may test just
  one branch. A group may have calls on both
  sides. A missing branch in a later split blocks the whole plan.
  The planner never derives new cutoffs from the held-out sets.
- Provide a finite menu of up to 32 scalar configurations including the
  existing one, or registered function substitutes. The planner accepts
  at most 32 explicit cutoffs and 128 setting/cutoff pairs. The grid
  tries all challengers at each cutoff before moving to the next.
  `trials` and the resource budget can stop it earlier. Inspect the
  proposal space and maximum calls before authorizing a run.
- You can also pass `route=` to `window.prepare` on a [captured
  workload](tuning-scout.md). Request frequencies, regression checks and
  [impact comparisons](tuning-impact.md) still apply. Compare a fixed
  route via `controls={"early": {"route": {"minimum": 3, "setting":
  {"method": "index"}}}}` inside `ImpactPolicy`. Only registered rules
  are available. Use independent groups and a separate authorization
  for a different population or a new menu.
- The timed measurement includes the candidate's routing check and
  dispatch on active and fallback requests. Each call counts toward
  the budget, even when the incumbent handles it. A custom measurement
  must cover the costs you care about. Include preparation, decision
  checks, installation and monitoring separately if your host pays them.
  Time for the outer advisory `choice_for` check is outside the measured
  operation. Measure your actual serving path before deploying.

An aggregate improvement can hide losses at particular sizes. Retain
per-case results. Use protected metrics, `max_case_loss`, frequent-request
checks and prespecified verification panels to veto unacceptable losses.
A panel containing only fallback calls cannot generally show a strict
advantage after routing overhead. Keep the hold when a required panel
fails. Never reuse inspected holdouts to choose another rule.
