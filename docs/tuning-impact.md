# Verify that a recommendation is worth using

A better setting can cost more to find than it ever saves. A change that
wins on ordinary inputs can also regress under load. Add an `ImpactPolicy`
to reserve a **final, fresh comparison** before making a recommendation.
It uses the same native ledger and protected evidence as the original
search. No result grants deployment authority. Once a recommendation passes,
a [follow-up](tuning-followup.md) can compare the actual cost of using it
against fixed settings or an independent function on fresh requests.

## A complete example

This deterministic local example counts pages. Each independent input
represents one job. The incumbent reads one item at a time and a strong
fixed alternative reads two. Register two separate future workloads, an
assumed use horizon and prices in one common unit.

```python
from typing import Literal
from librsi.autonomous import ImpactPolicy
from librsi.tuning import Case, prepare


def batches(n, *, page: Literal[1, 2, 4] = 1):
    return (n + page - 1) // page


trial = prepare(
    batches,
    [Case(n) for n in range(10, 20)],
    objective="minimize reads",
    measure=lambda pages, case: {"reads": pages},
    verification={
        "ordinary": [Case(n) for n in range(60, 68)],
        "large": [Case(n) for n in range(100, 108)],
    },
    impact=ImpactPolicy(
        uses=100, value_per_unit=0.10, compute_unit_cost=0.01,
        setup_cost=2, per_use_cost=0.01, max_case_loss=0,
        controls={"pair": {"page": 2}},
    ),
)
assert trial.plan["maximum_calls"] == 75
report = trial.run()
assert trial.choice() == {"page": 4}
review = report.impact
assert review and review["accepted"] and review["total_cost"] == 2.75
result = review["panels"]["ordinary"]["pair"]
assert result["comparison"]["metrics"]["reads"]["wins"] == 8
assert result["projection"]["net"] == 153.75
print(result["projection"], review["root"])
```

The host declares this cost measure. In a real reader, independently
check the records returned, memory consumption and any protected
behavior. The [project example](tuning-project.md) shows such a check.

## Follow the 75 calls

1. The search compares three settings on seven development cases.
2. The current and best settings meet on three qualification cases.
3. If the challenger qualifies, it faces the baseline and the named
   alternative on sixteen more cases. All three settings run on each
   case. The starting position rotates to spread order effects.
   A repeated setting runs only once. A selected configuration identical
   to a control cannot demonstrate a gain over that control.

All eight cohort evaluations and up to 75 calls are in the plan. Timing
repeats and any [project regression checks](tuning-project.md) also
consume compute units. One native budget covers the whole investigation.
With a smaller budget the planner reduces the search or refuses to start.
A failed qualification leaves the final panels unopened. In this case
`report.impact` is `None` and the native resource bill is still in
`report.result.resource_usage`. An incomplete final comparison cannot
support a recommendation.

An adverse result on either panel or against either comparator holds
the change. There is no second chance on the same final cases. Inspect
`report.impact["reasons"]` and `report.result.improvements["qualification"]`
separately. A hold returns `None` for `report.config` and the incumbent for
`trial.choice()`. The native disposition is `impact-hold`. Even a successful
comparison leaves the active setting unchanged.

## Read the projections

For each panel and control, form paired differences in the beneficial
direction. Average related cases within a group, then give each group equal
weight. Each panel needs at least two distinct groups, disjoint from every
other panel and earlier split. Provide many more groups to assess noisy
effects. A single named panel or a single sequence of fresh cases also works.

* Use the registered objective and its hard case constraints. Both the
  candidate and control must satisfy those constraints. Every secondary
  lower bound must be nonnegative. Set `max_case_loss` in primary metric
  units to cap the worst individual decline against any control.
* The paired Student intervals divide the error allowance across panels,
  controls including the baseline, and objective metrics. This fixed
  analysis assumes independent group means and a suitable sampling
  distribution. Repeatedly looking at new subsets needs a separate plan.
* The invoice adds work reported as `cost_usd`, compute units times
  `compute_unit_cost`, elapsed seconds through measurement times
  `cost_per_second` and `setup_cost`. Use the same currency throughout.
  Count each cost once. Include independent checks, implementation,
  monitoring setup and other omitted overhead in the host's estimate.
  The per-call rate is an assumption, not an observation of energy use.
* Multiply each estimated improvement by `value_per_unit` and subtract
  `per_use_cost`. Multiply by `uses`, then deduct the entire invoice.
  The lower limit must strictly exceed `minimum_net`, which defaults to
  zero. `first_passing_use` is the first integer horizon clearing this
  financial condition under unchanged per-use effects and prices. It
  is absent numerically (`None`) for a nonpositive lower contribution.
  It cannot waive a failed correctness or safety condition.
* A use is one group at its mean workload. Each panel represents a
  possible future. Charge the whole investigation against each scenario
  independently. Never add the projections. No future volume is guaranteed.

### Read a precise comparison

A decision uses the submitted integer counts and decimal representations
of measured floats. Grouped comparisons form paired differences before
rounding. This matters when, for example, two large byte counts differ by
one byte. A nonintegral constraint with more precision than a supported
float can retain is refused. Rescale such a metric into integer units.

Student interval widths still involve numerical estimates. When a
displayed metric bound would lose precision, its `ratios` map retains
the corresponding `[numerator, denominator]` pair. Likewise `cost_ratios`
preserves invoice amounts that the displayed numbers cannot reproduce.
For decisions use the recorded checks and `first_passing_use`. Recomputing
from rounded display values can turn a tie into a spurious gain. No
arithmetic convention can correct biased data or guarantee future use.

## Reprice a verified result

`report.net_lower(...)` answers a question about qualification. The primary
effect can change on later data. For example, saving 99 reads during
qualification and only one on fresh requests changes a one-use projection
from +49 to −49 at a price of one per read and a setup cost of 50. The
second estimate needs 51 uses for strictly positive net value.

For a trial with paid verification, use its fresh observations for any new
volume or cost assumptions. The same method works on the native `Result`.

```python
scenario = report.reprice_impact(
    uses=12_000,
    extra_cost=40,
    extra_per_use_cost=0.003,
)
if scenario is not None:
    print(scenario["worst"], scenario["first_passing_use"])
    print(scenario["accepted"], scenario["reasons"])
```

* An omitted `uses` or `value_per_unit` retains the original assumption.
  `extra_cost` adds a single charge. `extra_per_use_cost` adds ongoing
  overhead, for example advisory lookup at the registered use size.
  Express each in the original currency.
* Optional `host_seconds` is the full clock for the investigation including
  the time already charged. Only excess time adds cost at the original
  `cost_per_second`. Enter this separately from other expenses to avoid
  counting it twice.
* The method returns `None` if no paid verification occurred. Otherwise it
  verifies the original receipt and returns a separate read-only scenario.
  Inspect `source_root`, `observed_root`, `original` and the original and
  revised projections for every panel and control. The lowest conservative
  net value determines the reported break-even horizon.
* `clears_net` answers the financial question. `accepted` also requires
  every original gate to have passed. Changing the price cannot clear a
  previous hold. Individual worst losses are displayed at finite precision.
  The original recorded case-loss decision is authoritative. Comparing
  the rounded value to its limit again can give the wrong result.
  No new calls run, the reviewed evidence stays fixed and the active
  configuration and deployment authority stay unchanged.

## Native profiles

The [autonomous API](autonomous.md) accepts `impact=ImpactPolicy(...)`
in `RSI.plan` and `RSI.improve` with `adoption="recommend"`. Pass a flat
`verification_cases` sequence. To distinguish scenarios in order, set
`panels=(("ordinary", 8), ("large", 8))` in the policy. Counts are case
counts. The native result exposes the review in `result.verification`.

Persistent runs include prices, controls, panels and case identities in
the request. A successful replay cannot reprice past evidence silently.
Interrupted pure calls can be repeated and are charged again. Keep a
separate trusted receipt of the result digest when exporting evidence.
The journal protects local consistency. It cannot attest to the original
quality of the input measurements.

See [three application studies](application-evaluations.md) for the
workload-specific comparisons that motivated this interface. Their original
registered analysis rules and measurements are preserved separately.
