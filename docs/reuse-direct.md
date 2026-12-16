# Compare recursion with a direct method that can skip searches

A fixed rule may need no new probes. A lookup table may take work to
build and need a search only on a miss. Use `direct_controls` in
[`assess_reuse`](reuse.md) to compare these alternatives over the same
jobs and lifetime evaluation allowance as the recursive method.

## A paid lookup with one miss

This example uses fabricated receipts to illustrate the decision rule.
Each independent stream has two jobs. The lookup spends two evaluations
on setup, uses its cached choice on the first job, and makes one probe
on the second. All changes are relative to keeping the existing system.

```python
from librsi.reuse import ReuseOutcome, assess_reuse

scope = "layout-selection/v1"
roster = {"north": ("a", "b"), "south": ("c", "d"), "west": ("e", "f")}
rows = []
for stream, jobs in roster.items():
    hit, miss = jobs
    rows.extend([
        ReuseOutcome(scope, stream, "original", dict.fromkeys(jobs, 6), 4),
        ReuseOutcome(scope, stream, "reinvest", dict.fromkeys(jobs, 8), 8),
        ReuseOutcome(scope, stream, "recursive", dict.fromkeys(jobs, 10), 8,
                     setup=4, stress_cost=0.25),
        ReuseOutcome(scope, stream, "lookup", dict.fromkeys(jobs, 9.25), 3,
                     setup=2, job_evaluations={hit: 0, miss: 1}),
    ])

decision = assess_reuse(rows, scope=scope, assignments=roster, price=0.25,
                        direct_controls=("lookup",))
assert decision.effects["lookup"]["lower"] == 0.125
assert decision.effects["lookup"]["stress_effect"]["lower"] == 0
assert decision.reasons == ("cost-risk/lookup",)
```

At 0.25 points per evaluation, recursion nets 9 points per job and
the lookup nets 8.875. The adverse scenario adds 0.25 points to the
recursive bill per stream. The policies then tie. The decision withholds
support because both lower bounds must strictly exceed the margin.

## Register the comparison before observing outcomes

- Name each additional direct method once. Supply one `ReuseOutcome` per
  method per stream with exactly the roster's jobs in both `changes` and
  `job_evaluations`. Count every attempt, including failures. A fixed
  method can report zero for every job. Keep measured outcomes for those
  jobs, including any losses before rollback.
- Counts must be nonnegative integers. Each direct receipt must satisfy
  `evaluations == setup + sum(job_evaluations.values())`. Its total cannot
  exceed recursion's actual total on that stream. Unused calls cannot
  fund another stream. Count acquisition in setup when it costs evaluations.
  Charge each additional expense once in `other_cost`, including operating,
  verification and monitoring costs outside the evaluation price.
  `stress_cost` adds a per-stream surcharge under the adverse scenario.
- Keep the original optimizer and equal-effort reinvestment. The original
  matches recursion's calls after subtracting setup. Reinvestment matches
  the whole bill in evaluations. Neither has setup. Extra `controls` match
  the whole evaluation count. Existing `capped_controls` have zero setup.
  Those arms omit `job_evaluations`. Their aggregate check requires at
  least as many calls after setup as jobs. It cannot verify allocation
  across jobs. Doing nothing remains a separate zero-cost comparator.
- Include every alternative in an optional [preflight ceiling](reuse.md#check-the-most-a-new-selector-could-save).
  It checks nominal receipts. A passing ceiling grants no permission or
  evidence of a benefit.

With any `direct_controls`, evidence version 4 binds the ordered control
names, job counts and complete receipts. The paired unit is the independent
stream. Each contrast, including doing nothing, uses two-sided Student
intervals at `alpha / (2 × settings × number of alternatives)` for both
nominal and adverse costs. The factor of two applies even when all
surcharges are zero. Include every planned generation, regime, horizon
and look in `settings`. A protected failure in the recursive arm vetoes
support. The aggregate report includes each stressed mean in `stress`
and its full interval in `stress_effect`. Store raw observations privately
for replay. The report omits stream identities, job counts by name and
individual deltas. Omitting `direct_controls` retains the earlier v2/v3
hashes and stress-mean rule.

## What a measured bill can establish

The [two-generation study](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/recursion-results.md)
spent 5,904 setup evaluations across 36 independent streams. No revision
qualified. At its assumed price of 0.05 points per evaluation on a
100-point scale, setup averaged 8.2 points per stream. This measures
the cost of trying. The gain conditional on adopting a revision remains
unknown.

As an exploratory sensitivity, suppose the unchanged fallback ties the
original, the same average setup bill recurs and there are no additional
costs. With probability `p` of at least one adoption across the two
attempts, mean incremental gain `g` per job conditional on adoption and
`H` future jobs, beating the original requires `p × g × H > 8.2`.
Under independent redraws of the same equally weighted generators,
zero adoptions in 36 streams give a one-sided 95% upper endpoint of
`1 − 0.05^(1/36) ≈ 0.07985` for the average probability. For independent
unequal probabilities, the probability of zero events is at most
`(1 − mean probability)^36`. Even at that endpoint, 16 uses would
require about 6.42 points per job after adoption. This unadjusted
planning calculation cannot predict outcomes on other workloads.

The [replay and planning sensitivity](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/revision-cost.md)
show the eight stricter comparisons and the additional costs at four uses.

For a new study, separate independent learning histories and downstream
jobs by owner or related project family. A revised optimizer must change
how future searches choose, price or stop trials. Compare any cheaper
direct rule using the same information and include the full cost of
unsuccessful revisions. Verify the host's actual spending, traffic and
independent measurements separately. The cap compares evaluation counts
only. It cannot establish equal CPU, time, money or authorization.
