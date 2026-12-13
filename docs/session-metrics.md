# Measurement and decisions in improvement sessions

A session binds each goal to a registered evaluator, an independent reference
and an executable aggregation rule. The evaluator emits one observation per
eligible case. The session computes the requested statistics, checks protected
outcomes and compares each proposal with the original and current versions.

## Define success in measured units

This finite example checks a ticket router. The held-out routing destination
is known for each ticket. An abstention counts as an error. Latency spans
receipt through the last response byte under fixed operating conditions.

```python
from librsi.sessions.metrics import Criterion, Goal, Metric, assess, measure, thresholds

accuracy = Metric(
    "accuracy", "fraction", "maximize", "correct destination / eligible tickets",
    "eligible tickets in census A", "route-check-v2", "destinations-v4",
    aggregation="rate", missing="zero",
)
latency = Metric(
    "latency", "ms", "minimize", "last byte minus receipt",
    "census A, host H, one worker, 2 requests per second",
    "timing-v2", "monotonic-clock-v1", aggregation="p95",
)
goal = Goal((
    Criterion(accuracy, kind="relative", target=.10),
    Criterion(latency, role="constraint"),
))

def observed(correct, delay):
    return [
        {"_id": i, "accuracy": int(i < correct), "latency": delay + i % 5}
        for i in range(100)
    ]

original = observed(80, 200)
current = observed(85, 195)
proposal = observed(88, 190)
assert thresholds(goal, measure(goal, original)) == {"accuracy": .88, "latency": 204}
report = assess(
    goal, original, proposal, incumbent=current, alpha=.05, census=True
)
assert report["target_met"] and report["gain"] == .08 and report["increment"] == .03
assert report["metrics"]["accuracy"]["numerator"] == 88
assert report["metrics"]["latency"]["candidate"] == 194
```

The nine fields through `missing`, plus `bounds` and `version`, form each
metric's identity. `formula` documents the host observation and computation.
The host must bind and version the actual callable and ensure correct physical
units. The library never evaluates a formula as user code. A different scorer,
reference, population, unit, aggregation or missing-value convention produces
a new identity. Preserve `goal.to_dict()` and restore it with
`Goal.from_dict(...)`. The schema version, rules, selection policy and error
budget all contribute to `goal.root`. Historical native records retain their
own decision versions and serialized identities.

- `rate` counts binary successes divided by all eligible cases. `Metric.measure`
  exposes the numerator and denominator. A zero-imputed abstention must be an
  explicit null under `missing="zero"`. A missing metric key fails the batch.
- `mean` computes an arithmetic mean of finite event values. Sample inference
  requires predeclared support bounds. Binary rates have bounds of 0 and 1.
- `p95` uses the nearest rank, event number `ceil(.95 * count)` in sorted order.
  A mean reduction cannot establish a p95 improvement.
- Use distinct keys for repeated measurements of one signal, such as a mean
  and p95. `_units` and `_bindings` may carry mappings of metric keys to units
  and metric roots. `_contract` may carry the goal root. Supplied tags must
  match. Without tags the host is asserting the registered definitions.

## Set targets, protections and preferences

An absolute improvement uses native units. On a fraction scale, an absolute
`target=.10` means ten percentage points. A relative `target=.10` means a
tenth of the baseline value. A level target compares directly with the stated
value. A reduction of 10% from 200 ms therefore requires at most 180 ms.
`thresholds` checks the reference against physical bounds and rejects an
impossible gain or a nonpositive relative denominator. A sampled baseline
interval reaching zero leaves the relative claim unresolved.

For a finite census, the comparison keeps the event counts or decimal
measurements exact through the target contrast. For example, improving from
10 successes in 11 events to 11 in 11 meets a 10% relative target exactly.
A sample with the same counts must still clear the uncertainty bound.

A constraint with no specified target requires non-regression against both
versions. `tolerance` is the maximum allowed deterioration in native units.
An explicit constraint target applies to the original comparison. Adding
`tolerance` protects both versions as well. Any objective can also have a
hard tolerance. `scope="case"` checks every observed event individually for a
constraint. This alone cannot establish a universal guarantee for new cases.
`scope="subgroup", subgroup="priority"` limits the calculation to cases whose
`_group` is `"priority"`. Absence of a required subgroup blocks the assessment.

For multiple objectives, choose at most one of these preference rules.

| Goal argument | Decision |
|---|---|
| Omitted | Require Pareto improvement, with no worsening and at least one strict gain. |
| `priorities=("quality", "cost")` | Compare every objective in the given lexicographic order. |
| `optimize="quality"` | Maximize or minimize the chosen metric subject to the declared hard protections. |
| `weights={"quality": 3, "cost": 1}` | Take a weighted mean of direction-adjusted outcomes normalized to their declared physical ranges. |

Use `select(goal, reports)` with a mapping from candidate IDs to assessment
reports. It first drops candidates whose hard constraints lack support, then
returns the nondominated `frontier`. If the remaining alternatives involve an
unresolved trade-off, `winner` is null and the status is `review`. A development
ranking can guide proposals. Publication still requires independent evidence,
authorization and verification.

Pass the complete report from `assess`, including each protected metric.
Selection checks the metric and rule bindings and rejects inconsistent
feasibility flags. Preserve the authenticated source of the observations.
A binding check alone cannot verify a measurement's origin.

Weighted comparisons normalize decimal inputs before rounding the final
utility. Binary rates use the success count and denominator directly. For
example, an equal-weight choice between two success rates of 1/3 and 2/3
and another choice with rates of 1 and 0 gives exactly 0.5 for either option.
The trade-off requires review. Neither option improves on the other.
For multi-event means, the report contains the rounded mean alone.
Comparisons allow one unit in the last place per such value, scaled by its
normalized weight. This prevents rounding in a saved report from deciding a
trade-off. Statistical uncertainty is assessed separately.

Automatic application rechecks the complete measurement contract on sealed
confirmation and verification observations. The native learning workflow
also requires competing hypotheses, a paired improvement on its event-level
score and independent review. This extra check can withhold application even
when an aggregate comparison qualifies. For example, a lower p95 with worse
typical latency can meet a tail target and still fail the native comparison.
Check the publication status and active version separately from the recommendation.

`qualified` requires feasibility and a supported improvement under the chosen
preferences over both original and incumbent. `target_met` additionally requires
every declared objective threshold against the original baseline. This allows
an improvement below the milestone to be recorded honestly. `gain` and
`increment` are signed improvements of the primary metric in native units.
The full vector appears under `metrics`. Operating cost per event is an ordinary
measurement. The spending account separately records the cost of learning.

Use `progress(goal, report)` to measure progress under the spending policy.
For a weighted goal this returns the signed change in normalized utility.
For other goals it returns the signed change in the primary metric's units.
To compare with the active version, pass `field="increment"`. The fields
`lower`, `upper`, `increment_lower` and `increment_upper` project the
corresponding simultaneous endpoints. A missing required bound yields
`None`. A favorable projection still requires every hard protection and
the full decision rule to pass.

## Interpret evidence and repeated looks

Use `census=True` only to describe every member of a deterministic finite
population or to rank development cases descriptively. No generalization or
uncertainty claim follows from that flag. For inference, retain the sampled
default and supply one aligned event row per arm. Sessions attach `_id`,
`_cluster` and `_group` from registered cases. For standalone use, omit
`_cluster` only if each row is an independent sampling unit. Preserve the
same assignment in every arm. Identity matching uses the canonical JSON
representation used to reserve evidence and count clusters. Integer `1`,
decimal `1.0` and boolean `true` are distinct identities.

At one-based look (j), `look_alpha(alpha, j)` allocates
`alpha / (j * (j + 1))`. These allocations sum to the lifetime budget even if
additional rounds are approved. Each candidate, verification, final audit
and monitoring decision consumes a separate allocation. The session stores
the look index and seals the challenger before independent observations.
Development estimates cannot consume a holdout. A new request ID cannot
reopen an exposed cohort. Standalone callers must persist the index, enforce
fresh evidence and keep the final audit out of the proposal process.

Each look divides its allocation by six times the number of metrics. This
covers the three arm levels, two paired improvements and the relative target
contrast. The simultaneous bounds remain valid under dependence between
objectives. For a relative increase the tested contrast is
`candidate - (1 + target) * baseline`. For a reduction it is
`(1 - target) * baseline - candidate`. The adjusted lower bound must reach
zero. An observed change from 80% to 88% on a small sample alone cannot
establish a 10% relative gain.

The sampling design assumes independent clusters with fixed event counts
before outcomes are observed. Events within a cluster may be dependent.
For cluster shares `w_i`, effective sample size is `1 / sum(w_i ** 2)`.
Mean contrasts use the bounded paired observations. The two-sided Hoeffding
radius is the declared contrast range times
`sqrt(log(2 / adjusted_alpha) / (2 * effective_n))`.
For p95 the same bound on cluster fractions at the true quantile and its
left limit yields lower and upper order statistics at `0.95 ± radius`, using
a range of one. Compare the two quantiles by subtracting their simultaneous
endpoints. When the rank falls outside the observations, a declared physical
bound may supply that endpoint. Otherwise it remains unknown. Insufficient
evidence cannot certify non-regression. These bounds can be conservative,
especially for sparse tails, many metrics or a few large clusters.
