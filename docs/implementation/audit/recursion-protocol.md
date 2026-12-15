# When does improving the optimizer pay?

Protocol 1, frozen before running the new comparison. Preserve the earlier
[qualification reanalysis](recheck_qualification.py) separately. These are
bounded computational experiments. Any implementation deviation, failed
run or additional analysis must be identified in the outcome report.

## Question and units

Would an application do better spending resources on revising the adaptive
selector or spending the same resources on its own search? The unit is one
independently seeded stream, never a search trial, repeated workload, clock
sample or generation. Use 12 streams in each of three equally weighted
domains, identified by the domain and integer 0 through 11. Use the first
eight hex digits of SHA-256 of slash-separated labels as deterministic seeds.
Use separate labels for development, qualification and downstream tasks.
Share tasks, evaluation samples and search seeds across arms. No new
streams, cherry-picked seeds, retries to improve results or early success stop.

All problems tune two continuous controls on [0,1]. Score on [0,1], larger
is better, with a separate critical score. Run these actual computations
on generated inputs.

* **Dispatch** schedules a queue on two workers. Blend duration, urgency
  and priority. Measure on-time completion and protect priority jobs.
  Shift to a long tail of unusually costly priority jobs.
* **Ranking** blends two signals with a nonlinear interaction to order
  candidates. Measure retrieval near the top and protect difficult queries.
  Shift by degrading one signal and reversing its correlation on hard queries.
* **Calibration** estimates binary event probabilities using a slope and
  intercept. Measure one minus Brier loss and protect a smaller group.
  Shift the event rate and change the subgroup slope.

Source streams use ordinary inputs. Downstream tasks are either fresh
ordinary inputs or fresh shifted inputs. Different tasks have different
instances and independent development, verification and monitoring samples.
All source work and both selector revisions finish before downstream scoring.
No downstream outcome enters generation two.

## Interventions and denominators

Run two successive `optimize_selector` calls per stream. Start at
`selector_defaults()` and pass the exact retained selector into generation two.
For each generation allocate two fresh development problems, three fresh
qualification problems, ten evaluations per problem, two proposed selectors,
one level and no artificial gain threshold. Use mean quality as the source
score with zero baseline. The native held-out lower bound must exceed zero
to replace the prior. Record both rejected and accepted levels and all
ledger charges. The maximum per generation is 2 + 3 × 2 × 10 + 2 × 3 × 10
= 122 units. A failed development gate saves the last 60 units. Do not
pay for unused capacity or discard an unproductive generation.

For each selector snapshot, test 4 and 16 downstream jobs using nested
prefixes per stream and regime. These are four counterfactual reuse
decisions per snapshot. Charge the entire cumulative setup once within
each independent decision. Never sum the effects of successive revisions.
Compare the following arms to doing nothing, which keeps the incumbent at
(0.5, 0.5) and has zero incremental value and cost.

| Arm | Development on each downstream job | Setup |
| --- | --- | --- |
| Recursive | Frozen retained selector, 10 trials | Actual cumulative |
| Original | Unchanged adaptive selector, 10 trials | None |
| Reinvest | Unchanged adaptive selector with extra trials | None |
| Memory | Reinvest with the previous job's development selector history and programs | None |

For each reinvesting arm distribute actual cumulative setup across that
prefix as extra direct trials by quotient and remainder, earliest jobs
first. Reset memory between decisions. Never transfer verification or
monitoring outcomes. All arms search for highest development quality. On
each job charge four more evaluations for independent verification of
incumbent and challenger and separate monitoring of both, including
shadow measurement after a decline. Only switch if verification quality
strictly improves and critical score does not fall. Otherwise keep the
incumbent. Report the observed monitoring difference on accepted jobs,
including losses, and zero on declined jobs. Count every accepted critical
decline as a rollback, retaining its entire loss. Fallback reuses the
already evaluated incumbent. No arm can change future jobs in response to
monitoring. An execution failure or unbalanced reinvestment invoice
invalidates a complete matched comparison. Report it and diagnose before
a new run. No filtering unsuccessful jobs.

## Prices and decision rule

The primary resource is a metered evaluation including selector proposals,
failed setup, qualification, downstream search, verification and monitoring.
Price each at 0.0005 units of quality. Subtract the total bill from the
sum of realized gains and divide by job count. Include a zero-price and
double-price sensitivity. Report elapsed wall time and process CPU time
separately, including optimization overhead. Also subtract 0.002 per CPU
second as a sensitivity to computation outside the evaluation tariff.
Exclude offline analysis and evidence serialization from application costs.
Rotate downstream arm order across streams. These are declared exchange
rates for a simulation, not estimates of anyone's costs.

For each generation, horizon and regime compare recursive net value with
original, reinvest, memory and no change. Use the 36 paired stream
differences for each contrast. Report means and two-sided simultaneous
95% Student intervals with Bonferroni correction for all 32 tests. Also
report dispersion by domain, protected losses, rejected revisions and
the change between snapshots against the same original. Domain and
sensitivity results are descriptive only. Student intervals approximate
sampling uncertainty for these generators. Repeated tasks do not turn
three domains into representative evidence of general transfer.

Prefer direct optimization or abstain unless **all four** adjusted lower
bounds are positive for a setting, CPU-priced mean advantages stay positive
and there is no critical rollback in the recursive arm. Require both
ordinary and shifted settings to pass at the same horizon and generation
for even a limited robustness claim. No deployment decision follows from
this study. For any new application require fresh local validation and
sufficient projected jobs to cover all setup and ongoing costs. If the
credible per-job advantage is nonpositive, increasing reuse alone cannot
justify recursion.
