# Conditional execution under a shared budget

[`librsi.discovery.routing`](../src/librsi/discovery/routing.py) fits a
bounded policy on development observations, executes it through
host-registered bindings, evaluates complete eligible cohorts and monitors
the qualified policy. The resulting decisions are private host data. Export
only the aggregates and identifiers that the registration permits.

## Start with paired observations

`Trace` records one development request, the features available before
dispatch and the measured outcome of **each** eligible alternative. The
host must ensure the origin and timing of each feature. For an instrumented
workflow, use `Trace.from_execution` with a complete development
[`tracing.Trace`](../src/librsi/discovery/tracing.py) and the dispatch span.
The projection uses the span's public allowlist and recorded availability
times. Missing or post-decision values cannot silently become training
features. Keep related cases together under one cluster identity. Reserve
fresh clusters for every independent claim.

```python
from librsi.discovery.routing import Expert, Observation, Trace, learn_router

routes = (Expert("direct"), Expert("dual"))
traces = [
    Trace("a", {"size": 2},
          {"direct": Observation(1, 3), "dual": Observation(1, 8)}),
    Trace("b", {"size": 10},
          {"direct": Observation(1, 11), "dual": Observation(1, 4)}),
]
policy = learn_router(
    traces, features={"size": 0}, routes=routes, fallback="direct",
    cost_weight=1, split_cost=1,
)
assert policy.choose({"size": 9}) == "dual"
assert policy.choose({}) == "direct"
```

The learner compares one numeric threshold or categorical equality test
per candidate split to the best fixed expert. Utility is observed value
less cost times `cost_weight`. Supply `split_cost` in utility units per
request for added dispatch overhead. A tie favors the fixed solution.
`min_support` is a minimum count of observations in each nonmissing branch.
Missing values are scored through the fallback. Unknown categories and
wrong feature types also fall back. Numeric thresholds extend to values
outside the observed range. Compare fresh performance before relying on
that extrapolation. Training counts include minority and unknown groups.
A branch's optional confidence is its empirical development success rate
when every record has observed correctness.

## Execute a frozen policy

A `Router` evaluates ordered `Rule` objects and has explicit default and
fallback names. Its serialization pins every expert, invoice, decision
feature, check and effort setting. Bind host code by the exact expert root.
Bump `revision` whenever a provider or its execution semantics change.
A model binding receives the selected `effort` and enforces it. Use different
experts for different effort levels.

```python
from librsi.discovery.routing import Reply, Request, Router, Runtime
from librsi.resources import Budget, Ledger

frozen = Router.from_dict(policy.to_dict())
ledger = Ledger(Budget(compute_units=40))
runtime = Runtime(
    ledger,
    {e.root: (lambda expert, payload, account: Reply(payload["x"] * 2))
     for e in frozen.routes},
    checks={"double-v1": lambda payload, answer, account: answer == 2 * payload["x"]},
    required=("double-v1",), budget=Budget(compute_units=4, seconds=1),
)
decision = runtime.run(frozen, Request("fresh", {"size": 9}, {"x": 7}))
assert decision.served and decision.output == 14
```

The runtime charges dispatch and each attempted expert. Invoices are fixed
charges for the declared effort. Reserve or charge any additional variable
work on the supplied ledger before execution. Verification reserves one
compute unit per required check. Conditional checks add to the host and policy
requirements. A stale cache reply must supply its age and is bypassed when
it exceeds `ttl`. Unavailable providers use the declared fallback. Bound
retries to operations safe to repeat under a known invoice. Never retry an
ambiguous external effect as a routine failed call.

Use `Runtime.run_many(..., workers=...)` for independent requests. Each request
gets a child budget. Concurrent workers share ancestor limits and peak-memory
reservations. A provider cannot recursively dispatch on the same execution
path. Deadline checks are cooperative. Use an enforceable external executor
for untrusted work, external cancellation and hard isolation.

Supply `human_seconds` only on expert invoices. Automated dispatch uses the
ledger's compute and resource meters. Human experts require a per-attempt
`human_seconds` invoice, a shared
`HumanBudget` and a per-request `human_seconds` limit. An escalation counts as
a response only when the trusted binding attests completion with
`Reply(..., confirmed=True)`. Clarification, unresolved escalation,
abstention, timeout and error leave the request unserved. Include the recorded
human effort in any enclosing host's arm invoice.

## Require independent evidence

Freeze all controls and an eligible request list before outcomes. Collect an
`Outcome(decision, correct)` for every request in each `Arm`. Call
`qualify(goal, eligible, candidate=..., incumbent=..., static=..., simple=...,
alpha=...)` with the current allocation of error probability. Reserve equal
shares for comparisons against the incumbent, best fixed development expert
and a simple policy with at most one rule. The [session
metrics](session-metrics.md) engine reconstructs paired evidence under the
same `Goal`. Use `census=True` only for a complete, registered finite panel.

| Measurement | Interpretation |
| --- | --- |
| `accuracy`, `coverage` | Correct answers and served requests divided by all eligible requests |
| `latency` | End-to-end seconds, use aggregation `p95` for a tail gate |
| `failures`, `abstentions`, `clarifications`, `escalations` | One binary event per request |
| `fallbacks`, `unsupported` | Fallback use and unavailable decision inputs |
| `compute_units`, `cost_usd`, `model_calls`, `tokens`, `human_seconds` | Inclusive request meters |

Specify coverage floors, cost caps, latency limits and subgroup protections
explicitly in the goal. A suffix such as `.minority` creates another name for
the same measurement. The criterion selects the group. Without
`scope="subgroup"`, an aggregate criterion still uses every eligible request.
This example requires at least 90% accuracy among requests whose `group`
is `"minority"`.

```python
from librsi.sessions import Criterion, Goal, Metric

def accuracy(key):
    return Metric(key, "fraction", "maximize", "correct answers per request",
                  "eligible requests", "checked-v1", "direct", aggregation="rate")

goal = Goal((
    Criterion(accuracy("accuracy")),
    Criterion(accuracy("accuracy.minority"), role="constraint", kind="level",
              target=0.9, scope="subgroup", subgroup="minority"),
))
```

The candidate must retain every mandatory check on the incumbent policy.
Qualification reconciles ordered attempts, retries, fallback, verification
charges and all usage meters. A missing outcome for a served request prevents
qualification. Nonresponses receive no success credit.
The host is responsible for authenticating the observations and preventing
reuse of exposed panels across experiments.

## Monitor and recover

Pass the complete, unchanged result of `qualify` to `RouteMonitor.register`
with an independently qualified incumbent, its evidence digest and explicit
suspension thresholds. The monitor checks that the measured policy, controls,
cohort and results still match the qualification digest. The host authenticates
the evidence and controls access to the journal.
Use one profile per authority and a stable target ID. The monitor shares
the discovery journal's protected identities and cumulative look accounting
for this policy. Supply prior spend in `spent_alpha` during registration.
The latest checkpoint retains route frequencies, costs, attempts, reliability
by confidence, Brier score, unsupported inputs, route-specific outcomes,
drift and suspension reasons. Drift is total variation in final route shares
relative to qualification. These thresholds are operational triggers.

Read `current` before dispatch. Feed fresh windows to `observe`. Missing
feedback suspends with a distinct reason. On suspension, reopening the
journal selects the pinned fallback. To restore the challenger use
`requalify` with fresh independent evidence under the same goal, controls,
policy, census or sampling assumption and remaining error budget. Each look
must match its original per-control error allocation. No call publishes a
serving revision.

## Inspect a measured integer example

Run from the source checkout.

```bash
python -m examples.discovery_math --directory math-profile
python -m pytest -q tests/test_dsc_routing.py tests/test_dsc_scenarios.py::test_dsc_079_math
```

[The example](../examples/discovery_math.py) profiles a product over
`k` terms for the integer binomial coefficient. It generates a reduction
over `n-k` terms plus a decoder. A capped variant does less work and fails
the mandatory original-domain `math.comb` check. Development measurements
select direct execution through `2*k-n <= 3`. Confirmation, verification
and audit use different values of `n`. The 20 audit requests include one
missing dispatch feature, handled by the direct fallback.

On this finite panel the direct and reduced solvers each win 10 cases.
Mean work is 97.8 direct, 100.2 reduced and 73.05 routed. Work counts
executed recurrence updates, expert and procedure calls, verification
and dispatch. The measured hindsight minimum across these two fixed experts
is 71.9 units. The 1.15-unit gap includes one extra dispatch unit and the
fallback penalty averaged across all 20 requests. Both diagnostic controls
are billed separately. Wall-clock medians and p95 are measured on each
run. The comparison establishes a reduction in this work metric only.
