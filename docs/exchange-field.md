# A fresh field check for one learned condition

`librsi.exchange.field` is an optional private study of a
[fixed condition](exchange-conditions.md). It makes no publication, deployment
or generalization decision. T-13 needs consenting hosts and fresh field observations.
T-14 needs independent review. T-15 remains a separate governance decision.

## Before opening outcomes

Create one protected `Ledger.create(path)` and reopen it with `Ledger(path)`.
Keep the database private. It contains recipient facts, costs and receipts.
Preserve the original study, approved graph and report digests independently.
Use a trusted clock and protect the database against edits, rollback and
replacement. A ledger created before the reservation and authorization checks
cannot establish them retrospectively. Keep such records for historical review
and never reopen their panels.

1. Declare a `Design` with named target populations, disjoint protected strata
   within each population, every local alternative, one valuation horizon,
   a measurement cutoff, cost ceilings, anticipated **net** improvement over
   both comparators, desired power and maximum censored count per group.
   Use the original plan's unit, effect bound, minimum and error rate.
   Before reserving data, try `project(plan, design, {("pilot", "small"): (200, 100)})`
   for 200 families and 100 expected selections in that population and stratum.
2. Enroll one `Family` per independent unit with frozen facts, lineage, panel,
   host, population, stratum, consent and fresh holdout receipt digests.
   Supply `Family.facts` for the entire compiled graph, including the original
   requirements, exceptions and calculations. It accepts up to 32 declared
   inputs. The learned condition still uses at most three features.
   Explain each infeasible method before measuring. The incumbent always
   remains available. Keep personal identifiers out of the ledger.
3. Call `ledger.register(design, families, release=release, plan=plan,
   training=training, validation=validation, expected_report=report_pin,
   expected_graph=graph_pin)`. Supply the original base and version when
   applicable. Registration replays the old studies, compiles the exact gate,
   screens for validity through cutoff, and durably reserves all identities.
   Only an observed clear screen selects transfer. Save `study.root` externally.
   Multiple registrations can use the same source. Source digests, including
   training and validation ancestry, cannot double as fresh panel, clearance,
   review or measurement receipts in the ledger.
4. Inspect `capacity(study)`. Insufficient support, cost, power or an impossible
   allocation blocks observation. Reservations persist even on an infeasible
   design. Plan adequate sample sizes before enrolling anyone.

## Price the proposed mix before enrollment

The installed package can check whether assumed gains, losses, selection
rates and unavoidable charges even permit both required comparisons.
Use the same integer units as the plan. For each population and stratum,
supply the total families and the number the rule would select.

```python
from librsi.exchange.field import Limits, assess, check_registration, first_size

limits = Limits(gain=95, loss=95, study_floor=1, transfer_floor=3)
cells = {("pilot", "small"): (200, 100)}
report = assess(plan, design, limits, cells)
print(report["possible"], report["groups"])
print(first_size(plan, design, limits, cells))
```

`gain` caps net advantage on selected families and `loss` caps avoided harm
on held families. Supply the minimum additional study and transfer charges
separately. Use realistic bounds anchored in the application. A study can
have nominal power and still be unable to beat blanket transfer.
`first_size` searches affordable multiples of the **exact** proportions.
It returns `None` if no such mix clears every overall and subgroup gate
under the design's own budget and the 4,096-family limit.

Keep the projection digest of the chosen design. In the host's registration
and permission checks, call `check_registration(study, limits, projection)`
alongside the release, roster and consent checks. This verifies the mix
and assumptions only. It grants no authorization. See the [worked example
and local JSON tool](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/field-readiness.md).

## Bind the screen and the measurement

Suppose an original graph requires an audit and checks operating costs. A
new condition adds a threshold on batch size. A large batch still needs
the original checks. Freeze the audit, cost and size facts together at
enrollment. A failed or missing requirement holds the family. A forecast
cannot establish eligibility. Include held families in the comparisons.

For both a measured and a censored `conditions.Outcome`, set its `facts`
to `screen.family.outcome_facts(study.plan)`. This copies only the registered
study features. A missing feature stays missing. The registration retains
the full graph inputs and the screen receipt binds their revisions. Use the
frozen facts in every callback. Changed values or revisions, dropped study
features and partially copied sets of additional inputs invalidate the
measurement and consume the reservation.

Existing hosts that copied the complete registered mapping into an outcome
can keep doing so when it fits the three-fact limit. Their original
registration and report digests remain replayable.

## Compare the same groups under each method

An optional reducer converts paired host measurements into one observation
per independent family. Before registration, define one panel for each family.
These examples assume a reviewed design, integer valuation and host-owned
opaque group IDs.

```python
from librsi.exchange.field import Arm, Family, PairedComparison, PairedPanel

panel = PairedPanel(
    groups=opaque_ids, workload=release.package.workload,
    valuation=plan.valuation, horizon=design.horizon,
    value_per_unit=100, basis="recorded",
)
family = Family(panel=panel.cohort, lineage=(*ancestors, panel.root), **enrollment)
```

Here one unit of metric improvement in one group is worth 100 units of the
valuation. Use zero for a comparison of operating costs alone. Register the
full roster before accessing outcomes. Construct `comparison =
PairedComparison(study, panels)` once. Within an authorized measurement
callback reduce the observations already made.

```python
arms = [
    Arm(method=method, pairs=readings[method],
        cost=costs[method], breaches=breaches[method])
    for method in measured_methods
]
observation = comparison.reduce(
    screen, arms, started_at=start, measured_at=end, study_cost=additional_cost,
)
```

Supply the incumbent, transfer and **every** feasible local alternative,
even on a hold. Each arm needs the exact same opaque IDs. Record each
`(group, value)` once and use `None` for a failed measurement. Keep the costs.
The reducer signs the difference according to the metric direction, sums
over the observed horizon, credits avoided incumbent expense once and
deducts the method's expense. A fractional total requires a finer unit.
A family with 200 pairs still contributes one independent observation.

Keep counterfactual operating costs separate from the amount spent on the
study. The ledger charges the transfer arm, additional study cost and
prespecified screening cost. Include actual extra research expenses such
as running the local controls in `study_cost`, without duplicating the
other two charges. Retain arm records privately for audit. A group
commitment cannot identify hidden partial overlap with earlier studies
or verify host measurements. This reducer grants no permission to sample.

## Host obligations

`ledger.run(study.root, authorize=check, observe=measure)` asks the trusted host
to check the entire registration and return a `Clearance` bound to its digest.
Make `check` side-effect-free and idempotent. A completed run calls it twice,
before opening and after measurement, outside ledger transactions. It may call
`ledger.read(study.root)`. Supply a fresh authorization digest for each study.
Reuse a compatibility receipt only when the reviewer and graph match and the
review covers the new study.

Verify rights, consent, current source and recipient approvals, common definitions,
panel custody, ancestry, sampling, independence and comparator completeness against
external records. Verify that the separate compatibility review covers this graph,
scope, revisions and conflicting results before supplying its receipt and reviewer.
Omit the review for unresolved disagreements or unsupported mappings. A digest or
an actor label cannot establish authority or independence. Different databases,
renamed data or compromised host hooks can defeat local reuse checks.
The host must authenticate receipts and verify the provenance of measurements.
The ledger cannot detect a simulator falsely claiming a `recorded` basis.

The ledger commits access before calling `measure(study)`. The host enforces live
permissions and actual spending limits throughout collection. Supply an
`Observation` with a paired `conditions.Outcome` for **every** family, including
holds, failures, withdrawals and unmeasured controls. Record actual charges
and the reason for censoring. Interruption or malformed evidence consumes the
reservation. Reconcile costs privately and keep the holdout closed.

Denial at the first check prevents access. If the second check fails or returns
a different clearance, `authorization_lost` holds the recommendation with empty
scope. A valid panel still records the full costs, discrepancies and adverse
group decisions. A successful second check cannot reinstate expired clearance.
Keep the returned `report.root` externally. Recompute a completed study with
`ledger.replay(study.root, expected_report=report_pin)` without new access.
Replay verifies the historical comparison and recorded clearance outcome.
It grants no current authority and never calls either host hook.

## Checking permission for each family

Use `run_each` when the host can measure one registered family at a time.
Choose either collection method for a study. Both spend the same one-time
reservation and produce the same report and replay format.

```python
report = ledger.run_each(
    study.root,
    authorize=check,
    observe=measure_family,
    settle=account_for_missing_result,
    cancelled=stop_event.is_set,
)
report_pin = report.root
```

The host supplies three required hooks and an optional cancellation check.

1. `check(study)` checks live authority for the whole registration and
   returns the original `Clearance`. Before opening, secure the budget for
   `len(study.screens) * study.design.per_family`, including the screen charge
   for every family. The ledger checks that ceiling and commits the whole
   roster and authorization before the first dispatch. The host enforces the
   actual spending limits and handles payments. Initial denial or cancellation
   prevents opening and calls neither measurement nor settlement.
2. `measure_family(study, screen)` returns one `Observation` for the given
   family, including when the rule holds. Use the registered panel, facts,
   ancestry, feasible slate and a separate measurement receipt. Start at or
   after dispatch and finish by the cutoff. Return every real observation,
   including losses, breaches, bills above the ceiling and partially observed
   cases with a censoring reason. The ledger keeps returned records intact.
3. `account_for_missing_result(study, screen, reason)` reads accounting
   records only. It must remain authorized to reconcile charges after access
   ends. Never open a panel or run an evaluator here. Supply a censored
   `Observation` with its own host receipt, actual charges, accounting
   timestamps within the open study (at or after dispatch for an
   attempted measurement), a truthful basis and a nonempty
   `censor`. Preserve the exact slate and set `benefit` and every local
   `net` to `None`. Record zero cost only when no cost was incurred.
   The fixed screen charge is added separately, including for uncalled families.
4. `stop_event.is_set()` can be any local cancellation check returning
   exactly `False` to continue. Errors and other values stop collection.

| Settlement reason | Host accounting needed |
| --- | --- |
| `not_dispatched` | The assignment never ran. Include actual committed costs and leave failures and breaches at zero. |
| `missing_observation` | Measurement returned `None`. Reconcile that attempt. |
| `permission_refused` | Measurement raised `PermissionError`. Reconcile any work already performed. |
| `measurement_failed` | Measurement raised another ordinary exception. Record actual costs and failure counts. |

A normal collection checks authority once to open, then before and after each
measurement in frozen family order. Cancellation and the trusted clock are
checked around authorization lookups. The trusted clock must be a quick,
side-effect-free read. It also runs inside the opening transaction after the
write lock is acquired. The ledger releases its locks before calling the
permission, cancellation, measurement and settlement functions.
The first refusal, changed clearance, cancellation, missed deadline, missing
result, failed callback, overrun, bound violation or breach stops further
measurement. No later approval can undo that stop. An in-flight host function
can still finish and needs cooperative cancellation for immediate interruption.
An ordinary measured loss or a valid censored observation alone does not stop
later authorized measurements.

After a stop, settle every missing assignment once. A fully accounted stopped
study replays as `hold` with empty scope. The shared `authorization_lost`
reason means the collection lacked final clearance to recommend, including a
local stop. An invalid spend also records `cost_overrun` and the full cost.
Expired clearance adds `expired`. Inspect each case for late results and
other adverse evidence. Keep the specific stop event and dispatch log privately
if you need to distinguish a cancellation from a changed grant.

A malformed returned record cannot be replaced with a cheaper settlement.
Invalid evidence, an unavailable settlement, a clock rollback or process
interruption can leave a spent registration without a report. Retain host
receipts as work proceeds, reconcile privately and never reopen the panel.

## Reading the result

For each family let `d` be transfer benefit less transfer costs and the largest
of zero and all feasible local net benefits. This ex-post comparator is
deliberately demanding. Include each method's setup, operation, fallback and
monitoring in its own valuation. Charge screening plus additional study costs
`c` on every family, including work on research-only comparisons and failed
trials. Count each expense once. The spend check uses `c + outcome.cost`.
The selective rule earns `d - c` versus local and `-c` versus blanket when
selected. On a hold it earns `-c` and `-d - c` respectively.

Each population and protected cell gets both simultaneous intervals. Missing
feasible results, late observations, failures and explicit censoring retain
their charges and use both endpoints of the original bound for unknown effects.
Late measured losses and missed wins remain visible in the case review.
If one feasible local value is missing, the best known choice including zero
still gives an upper bound on `d`. A negative upper bound counts as a loss.
An upper bound below `-B` invalidates inference even when the exact comparison
is unavailable. Count net losses after charging overhead on holds and selections.
The group results separate negative transfer increments, selected losses, net
policy losses, holds and missed opportunities. A group marked `clears_thresholds`
passed the arithmetic check only. Overruns and bound violations
invalidate inference. A breach calls for retirement in the affected group.

For independent bounded observations at the frozen mix, let `K` count all
contrasts, `B` be the absolute increment bound, `W = 2B + per_family`, and
`n` the group size. Round each of these radii up.

- Simultaneous Hoeffding radius `r = W sqrt(log(2K / alpha) / (2n))`
- Prospective margin `m = W sqrt(log(K / (1 - power)) / (2n))`

The design effect must exceed the minimum plus `r + m` and the rounded-up
worst-case censoring penalty `2B × max_censored / n`. A union bound gives the
requested power for crossing the statistical thresholds if every true group
contrast reaches that effect and censoring stays within plan. The calculation
cannot predict the effect, guarantee independence or clear a safety veto.

`narrow` lists only prespecified populations whose aggregate and every stratum
clear both lower bounds. `retire` requires adverse evidence in every population.
Unresolved evidence yields `hold`. Generated or simulated evidence and missing
review block all positive scope. Every recommendation is advisory.

The [worked lookup check](https://github.com/estill01/libRSI/blob/main/tests/test_exchange_field.py) replays the original
example and opens 320 new generated panels. Both lower bounds are positive.
The result still holds with empty scope. Run it offline with
`python -m pytest -q tests/test_exchange_field.py::test_worked_generated_lookup_study_cannot_grant_scope`.
