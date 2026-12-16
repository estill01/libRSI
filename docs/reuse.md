# Decide when to spend on recursive improvement

Use ordinary search by default. Consider revising its selector when many
comparable searches recur, a different method could materially improve
their results and there is enough independent data to qualify it. Estimate
the value of one successful use, the costs of development and verification,
and the cost of trying and declining a revision.

A simple stationary calculation can screen out a poor investment. If
the conservative incremental value of one future job after running costs
is `g` and the additional setup cost `c` is nonnegative, the smallest profitable integer count
is `floor(c / g) + 1` when `g > 0`. If `g ≤ 0` there is no break-even.
Use `librsi.contextual.ReuseEconomics` for a discounted multi-period
forecast. A prior or a forecast alone cannot establish a gain.

## Check a strong direct rule first

The [512-use experiment](contextual-study.md) found that a learned selector
beat default adaptive search on a stably ranked synthetic catalog. In a
[secondary comparison](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/direct-results.md),
simply testing the first two options beat the learned procedure in every
stable stream. When ordering reversed, checking both ends and following
the stronger one did better. Domain knowledge can change the comparison
substantially. Include a cheap policy that uses the same information as
the proposed optimizer whenever feasible. Use [direct controls](contextual-recursion.md#require-a-stronger-direct-comparison)
to require those comparisons before accepting a selector in a local run.

For a short expert list or a [ranking from development data](search-history.md),
include [fixed probes](contextual-recursion.md#test-a-fixed-list-of-probes).
Check whether the proposed selector can even improve on those actions.
In the [two-generation example](selector-generations.md#could-two-fixed-probes-do-as-well)
one fixed pair covers both useful second probes. On the
[scheduling workload](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/scheduling/README.md)
the rejected proposal gained 1.367 points per use over reinvestment at
50 uses but lost 0.842 to the two highest individual historical scores.
The original screening decision retained ordinary search. Include each
arm's own acquisition bill if its history is unavailable.

## Direct controls with zero-call jobs

Use [per-job invoices](reuse-direct.md) for a method that pays a setup
cost or can skip work on some jobs. Register these alternatives before
measurement. Both the original tariff and an adverse price scenario must
clear the required margin against every alternative in this mode.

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
* The pilot uses integer receipts and the submitted decimal representation
  of each float to settle bills, paired gains and means.
  For example, an extra 0.1 of benefit exactly offset by a 0.1 cost
  cannot justify recursion. It centers paired differences before rounding
  so a large shared gain cannot hide variation between streams. Student
  bounds are approximate. Both the exact means and the reported limits
  must clear the decision thresholds. If a displayed value loses precision,
  `ratios` can preserve the numerator and denominator of the computed mean
  or limit. Rescale the utility unit if results fall outside the finite
  reporting range.
* The evidence root identifies the supplied values and plan. Keep raw
  receipts for an independent auditor. A digest does not certify authorship.
  The original study report retains its historical rounding for its
  exact archived observations. Repricing changed no decision in that study.

The [three-domain experiment](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/recursion-results.md)
shows why to account for failed attempts even when every proposed revision
is declined.

## Separate the cost of learning from the quality of the choices

Request an optional bill with the same rows and the same terms.

```python
detailed = assess_reuse(rows, scope=scope, assignments=roster, price=0.25,
                        include_accounting=True)
assert detailed.evidence_root == decision.evidence_root
bill = detailed.accounting
assert bill["arms"]["recursive"]["setup"] == 12
assert bill["arms"]["recursive"]["net"] == 4.5
print(bill["zero_cost"]["upper"]["reinvest"])  # 6 - (7 - 1.5) = 0.5
```

`total_jobs`, `evaluations` and `setup` are counts across all streams.
Setup is included in evaluations. Other amounts are in the host's
utility units per job. `cost` includes `other_cost`. `stress_cost` is the
entire bill under stress, including the surcharge. For a value that cannot
be represented exactly in the reported decimal, read the corresponding
numerator and denominator in `ratios` on its bill or `zero_cost`. Pilots
using a stress mean without a second interval can include
`stress_mean_ratios` keyed by the control. Each `zero_cost` upper
limit subtracts a control's stressed net from the learned gross. A control
in `blockers` means even free learning would fail the strict margin on
these fixed observations. An empty list leaves the question open.
This diagnostic has no uncertainty interval and grants no authority.
The [cache study](https://github.com/estill01/libRSI/tree/main/docs/implementation/operations/recursion#can-cheaper-computation-close-the-gap)
shows how to check it against raw observations.

## Inspect a pilot in Observatory

Use `librsi.observatory.record_reuse` inside a host investigation to
assess the same rows and publish approved names and aggregate bills.
`verify_reuse` recomputes the public event from your private records.
[Walk through a measured packet example](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/recursion/application.md)
or supply your own file to [the consumer](../examples/reuse_observer.py).
The consumer separately reports its assessment count and the original
pilot costs. It opens no network connection.

## Let a direct rule return unused calls

Use `capped_controls` for a direct rule that can finish early. Freeze its
name and stopping rule before collecting results. On **each stream** the
rule must cover the same jobs, with at least one evaluation per job, zero
setup evaluations and at most the recursive arm's total calls. Include
failures, checks and any extra costs. Charge only actual calls. Unused
calls return to the host and cannot offset an overrun on another stream.
The pilot calculates costs and makes no changes to a live budget.

In this fabricated two-job pilot the recursive arm gains 10 points per job
and pays for eight calls, including four for setup. It nets 9 points per
job. A direct rule gains only 9.5 points per job, but two calls suffice
for the stream. Its net of 9.25 beats recursion.

```python
from librsi.reuse import ReuseOutcome, assess_reuse

scope = "routing/v2"
roster = {"north": ("a", "b"), "south": ("c", "d"), "west": ("e", "f")}
rows = [
    ReuseOutcome(scope, stream, arm, dict.fromkeys(jobs, gain), calls, setup)
    for stream, jobs in roster.items()
    for arm, gain, calls, setup in (
        ("original", 6, 4, 0),
        ("reinvest", 8, 8, 0),
        ("recursive", 10, 8, 4),
        ("first", 9.5, 2, 0),
    )
]
decision = assess_reuse(
    rows, scope=scope, assignments=roster, price=0.25, capped_controls=("first",)
)
assert decision.effects["first"]["mean"] == -0.25
assert decision.reasons == ("insufficient-net-gain/first",)
assert decision.to_dict()["capped_controls"] == ["first"]
```

The original arm still matches recursive calls excluding setup. Reinvestment
and extra `controls` must spend the full recursive total. Keep the two lists
disjoint and supply one receipt per arm per stream. Every capped arm counts
in the comparison family and needs its own bounds when using a ceiling.

Version 3 evidence binds the ordered `capped_controls` declaration even if
the direct rules use every available call. Omitting it or supplying an empty
sequence keeps version 2 evidence roots. `decision.to_dict()` exports an
aggregate summary. Keep the plan and all receipts to reproduce the decision.

## Check the most a new selector could save

Before starting research, compare an optimistic upper bound on attainable
gain with a lower bound on its full setup cost. Define the best available
direct options, their own setup bills, use horizon and what the selector
can know at decision time. Ignoring a free alternative or letting a
forecast see the realized future can reverse the answer.

Call `screen_reuse` before invoking any evaluator. It needs only the
host's stated bounds and never starts a search. Use one unit of value
throughout. Each option's `setup_cost` is its entire one-time bill.
`net_per_job` is recurring gain over doing nothing after operating costs,
excluding setup. Include the strongest feasible alternatives, even when
they have no training cost. Doing nothing is included automatically.

For example, suppose a billing contract gives the following limits in
points for the two-job pilot above. This fabricated calculation can be
done before collecting the pilot data.

```python
from librsi.reuse import ReuseBounds, screen_reuse

limit = screen_reuse(
    scope="batch-layout/2026-v1",
    jobs=2,
    recursive=ReuseBounds(source="proposal-v1", setup_cost=(1, None), net_per_job=(None, 6)),
    alternatives={
        "original": ReuseBounds(source="current-v1", setup_cost=0, net_per_job=3),
        "reinvest": ReuseBounds(source="direct-v1", setup_cost=0, net_per_job=(5.5, 6)),
    },
)
assert limit.ruled_out and limit.blockers == ("reinvest",)
assert limit.upper_per_job["reinvest"] == 0
assert limit.first_possible == 3
```

At best, the extra half point per job exactly pays the one-point setup
bill. Stop here for two jobs. Three jobs leave the question open if the
same bounds still apply. A changed allocation of direct trials, cost
schedule or workload mix requires a new calculation.

* Supply exact amounts or inclusive `(low, high)` pairs. Use `None` for
  an unbounded end, with zero as the lowest possible setup bill. The
  calculation uses the cheapest setup and highest recurring gain for
  recursion, and the most expensive setup and lowest gain for each
  alternative. These four endpoints must be known. Identify the receipt
  or assumption behind each option in `source`. A sample average or a
  forecast alone supplies no hard bound.
* Each `upper_per_job` entry is the maximum incremental net value per
  job after spreading **both** setup bills across the requested jobs.
  The limit must strictly exceed `minimum_net` per job against every
  alternative. Values use exact fractions, reading floats as their
  submitted decimal representations. Integers, `Decimal` and `Fraction`
  are also accepted.
* `first_possible` and `last_possible` describe the common integer range
  across all alternatives. A cheaper setup with higher operating costs
  can leave only a short window. If `first_possible` is `None`, the window
  is empty. Otherwise a `None` end means no upper limit. An open window
  makes no recommendation.

To keep the check attached to a separately authorized matched pilot, pass
`ceiling=limit` to `assess_reuse`. Use the same scope, horizon,
`minimum_net` and direct arm names, including `original` and `reinvest`.
The bounds must apply to each stream's nominal receipts. The pilot prices
setup evaluations at the supplied tariff and allows any split of
`other_cost` between setup and operation. It vetoes a receipt if no split
fits. Stress prices and protected losses retain their own checks. The
pilot evidence root includes the ceiling's `evidence_root`. Keep the
underlying receipts and assumptions with it.

In the [checkpoint study](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/checkpoint-results.md),
even a perfect choice before future interruptions could save at most
26.51 logical bytes per ordinary log over a free fixed interval of 32.
At least 12,400 uses were needed just to leave room for a gain on the
specified comparison. Under frequent interruptions the first possible
gain against the four original alternatives came at 247 uses. A
[post hoc sensitivity check](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/restore-rule.md)
found that a free fixed interval of 15 still rules out a gain at 2,048
frequent-fault uses. A rule based on the previous recovery count rules
out a gain across up to 30 switches at that volume if monitoring is free.
The host must already have the rule and timely observations for these
assumptions to hold. Neither calculation measures an actual return.
