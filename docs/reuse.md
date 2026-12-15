# Decide when to spend on recursive improvement

Use ordinary search by default. Consider revising its selector when many
comparable searches recur, a different method could materially improve
their results and there is enough independent data to qualify it. Estimate
the value of one successful use, the costs of development and verification,
and the cost of trying and declining a revision.

A simple stationary calculation can screen out a poor investment. If
the conservative incremental value of one future job after running costs
is `g` and fixed setup costs `c`, the smallest profitable integer count
is `floor(c / g) + 1` when `g > 0`. If `g ≤ 0` there is no break-even.
Use `librsi.contextual.ReuseEconomics` for a discounted multi-period
forecast. A prior or a forecast alone cannot establish a gain.

## Decide from a matched pilot

Freeze the scope, stream roster, controls, independent job sets, prices,
endpoints and planned comparisons before observing outcomes. Each stream
must be independent. A job name cannot prove input independence. The host
is responsible for data custody, measurement, accounting and permission.
Include the whole cost of every attempted revision and retained fallback.
Use losses as observed even when rollback succeeds.

Here is a small **fabricated** pilot with a repeated pattern for clarity.
The values are gains over no change in one common utility unit. Real
pilots should use independent measured gains and an adequate sample
size. Each outcome charges four evaluation units per job. The recursive
arm also pays four for setup. The reinvestment control spends those
four extra evaluations improving the actual application.

```python
from librsi.reuse import ReuseOutcome, assess_reuse

scope = "batch-layout/2026-v1"
roster = {s: (s+"-1", s+"-2") for s in ("red", "blue", "green")}
rows = []
for stream, jobs in roster.items():
    for arm, gain, units, setup in (
        ("original", 4, 8, 0),
        ("reinvest", 7, 12, 0),
        ("recursive", 6, 12, 4),
    ):
        rows.append(ReuseOutcome(scope, stream, arm, dict.fromkeys(jobs, gain),
                                 evaluations=units, setup=setup))

decision = assess_reuse(rows, scope=scope, assignments=roster, price=0.25)
assert not decision.supports(scope, jobs=2)
assert decision.effects["original"]["mean"] == 1.5
assert decision.effects["reinvest"]["mean"] == -1
print(decision.reasons, decision.evidence_root)
```

Here a plausible improvement over the original loses to a better use
of the same budget. A host can pass `recursive=decision.supports(scope,
jobs=2)` to `RSI.plan` or `RSI.improve` only within its existing authority.
An eligible result does not authorize expenditure, ingestion or application.
A negative result leaves the choice between ordinary optimization and
doing nothing to the host.

* Use `other_cost` for incremental charges beyond the evaluation tariff,
  for example per-call fees, implementation time and monitoring. Avoid
  counting an expense twice. Use `stress_cost` for an additional adverse
  pricing scenario. List affected job names in `violations`. The host
  must define protected outcomes before the trial.
* Pass additional equal-effort comparators such as `controls=("memory",)`
  and one record per stream for each. Set `settings` to the total number
  of planned settings, including snapshots, horizons, regimes and looks.
  The decision compares against each control and a zero-value no-change
  option using paired Student intervals with Bonferroni adjustment.
  It requires all lower limits and stress-price means to exceed
  `minimum_net` and vetoes any protected failure in the recursive arm.
* Repeated jobs in a stream form one observation. Student bounds assume
  independent stream means and can be unreliable on small or skewed
  samples. Use separate comparisons for changed traffic, objectives,
  implementation versions or reuse horizon. For a robustness claim,
  require the same revision to pass every relevant regime.
* Evidence version 2 uses integer receipts and the submitted decimal
  representation of each float to settle bills, paired gains and means.
  For example, an extra 0.1 of benefit exactly offset by a 0.1 cost
  cannot justify recursion. Student bounds are approximate. Both the exact
  means and the reported limits must clear the decision thresholds.
* The evidence root identifies the supplied values and plan. Keep raw
  receipts for an independent auditor. A digest does not certify authorship.
  The original study report retains its historical rounding for its
  exact archived observations. Repricing changed no decision in that study.

The [three-domain experiment](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/recursion-results.md)
shows why to account for failed attempts even when every proposed revision
is declined.

## Check the most a new selector could save

Before starting research, compare an optimistic upper bound on attainable
gain with a lower bound on its full setup cost. Define the best available
direct options, their own setup bills, use horizon and what the selector
can know at decision time. Ignoring a free alternative or letting a
forecast see the realized future can reverse the answer.

In the [checkpoint study](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/checkpoint-results.md),
even a perfect choice before future interruptions could save at most
26.51 logical bytes per ordinary log over a free fixed interval of 32.
At least 12,400 uses were needed just to leave room for a gain on the
specified comparison. Under frequent interruptions, the bound left a
gain possible after 246 uses. Neither count estimates an actual return.
