# A fresh field check for one learned condition

`librsi.exchange.field` is an optional private study of a
[fixed condition](exchange-conditions.md). It makes no publication, deployment
or generalization decision. T-13 needs consenting hosts and fresh field observations.
T-14 needs independent review. T-15 remains a separate governance decision.

## Before opening outcomes

Create one protected `Ledger.create(path)` and reopen it with `Ledger(path)`.
Keep the database private. It contains recipient facts, costs and receipts.
Preserve the original study, approved graph and report digests independently.

1. Declare a `Design` with named target populations, disjoint protected strata
   within each population, every local alternative, one valuation horizon,
   a measurement cutoff, cost ceilings, anticipated **net** improvement over
   both comparators, desired power and maximum censored count per group.
   Use the original plan's unit, effect bound, minimum and error rate.
   Before reserving data, try `project(plan, design, {("pilot", "small"): (200, 100)})`
   for 200 families and 100 expected selections in that population and stratum.
2. Enroll one `Family` per independent unit with frozen facts, lineage, panel,
   host, population, stratum, consent and fresh holdout receipt digests.
   Explain each infeasible method before measuring. The incumbent always
   remains available. Keep personal identifiers out of the ledger.
3. Call `ledger.register(design, families, release=release, plan=plan,
   training=training, validation=validation, expected_report=report_pin,
   expected_graph=graph_pin)`. Supply the original base and version when
   applicable. Registration replays the old studies, compiles the exact gate,
   screens for validity through cutoff, and durably reserves all identities.
   Only an observed clear screen selects transfer. Save `study.root` externally.
4. Inspect `capacity(study)`. Insufficient support, cost, power or an impossible
   allocation blocks observation. Reservations persist even on an infeasible
   design. Plan adequate sample sizes before enrolling anyone.

## Host obligations

`ledger.run(study.root, authorize=check, observe=measure)` asks the trusted host
to check the entire registration and return a `Clearance` bound to its digest.
Verify rights, consent, current source and recipient approvals, common definitions,
panel custody, ancestry, sampling, independence and comparator completeness against
external records. Verify that the separate compatibility review covers this graph,
scope, revisions and conflicting results before supplying its receipt and reviewer.
Omit the review for unresolved disagreements or unsupported mappings. A digest or
an actor label cannot establish authority or independence. Different databases,
renamed data or compromised host hooks can defeat local reuse checks.

The ledger commits access before calling `measure(study)`. The host enforces live
permissions and actual spending limits throughout collection. Supply an
`Observation` with a paired `conditions.Outcome` for **every** family, including
holds, failures, withdrawals and unmeasured controls. Record actual charges
and the reason for censoring. Interruption or malformed evidence consumes the
reservation. Reconcile costs privately and keep the holdout closed.
Keep the returned `report.root` externally. Recompute a completed study with
`ledger.replay(study.root, expected_report=report_pin)` without new access.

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
