# Matched comparisons

Use pairing when both alternatives were measured on the same assignments.
Declare one entry per repetition in the experiment's `validity_requirements`.
Both roles receive the same immutable assignment and seed at each index.
`ExperimentEvaluator` checks trial identity before interpreting the measurements.

```python
from librsi.comparison import PairedDesign, RiskPolicy

pairs = [
    {"pair_id": "a", "cluster_id": "first", "sample_id": "draw-1"},
    {"pair_id": "a", "cluster_id": "first", "sample_id": "draw-2"},
    {"pair_id": "b", "cluster_id": "first"},
    {"pair_id": "c", "cluster_id": "second"},
]
requirements = {"pairs": pairs}  # design(..., repetitions=4, validity_requirements=requirements)
risk = RiskPolicy(
    policy_id="matched",
    minimum_valid_trials=2,
    paired=PairedDesign(method="standard-error", comparisons=2, looks=3, look=1),
)
```

Supply the resulting batches and risk policy to `ComparativeSelectionPolicy`.
Pair IDs, cluster IDs and sample IDs are nonempty strings. Cluster defaults
to pair ID and sample defaults to `"0"`. Every pair belongs to one cluster,
and each draw within a pair needs a unique sample ID. Candidates compared in
one decision must share assignments and seeds. Omitting both the pair list
and the paired policy retains independent intervals.

## Estimand

The policy computes favorable differences within matched draws before
averaging. A decrease objective uses baseline minus candidate. Target
objectives measure the reduction in absolute distance to the target per
draw and still require the candidate interval to fit inside the tolerance.
The policy gives equal weight to draws within a pair, pairs within a cluster
and independent clusters. For gains of 6 and 2 on A, 2 on B, and 1 on C
in the example, the two cluster means are 3 and 1. The estimated gain is 2.
Repeated sampling does not increase the count of independent units.

The policy drops both sides of an incomplete draw for the affected metric.
The missing-pair fraction must fit the invalid fraction allowance. Existing
experiment validity, independent review and guardrail checks still apply.
A completed experiment and a favorable paired comparison are separate
requirements. The host remains responsible for source identity, valid
sampling and authorization of any application.

## Choosing the interval

- **Standard error** uses the Student t critical value with one fewer degree
  of freedom than the number of clusters. The model assumes independent
  normally distributed cluster means, or enough clusters for approximation.
- **Bootstrap** resamples complete clusters with replacement, using the
  declared seed and a two-sided percentile interval. Increase `resamples`
  if either adjusted tail contains fewer than one resampled mean. Small
  samples and constant differences can yield narrow or degenerate intervals.
- **Binary metrics** named in `binary_metrics` require numeric zeros and ones.
  For either sampled method they use conservative Hoeffding bounds on cluster
  means and matched differences, including unanimous samples. The respective
  bounds on the underlying observations are [0, 1] and [−1, 1].
- **Finite** reports exact point comparisons of a complete, fixed population.
  With `minimum_valid_trials=1` this permits a single deterministic comparison.
  The result makes no claim about unseen assignments or stochastic replications.

Sampled methods need at least two independent clusters. In paired mode,
`alpha` governs uncertainty in place of the independent confidence multiplier.
Predeclare the total number of candidate comparisons and the maximum number
of interim looks. The policy uses a Bonferroni allocation across those counts
and all objective and guardrail tests. With two candidates, three looks and
two criteria, each two-sided test uses alpha divided by twelve. The counting
rule assumes the scheduled tests have valid marginal intervals. A bootstrap
remains approximate. The host must persist the planned schedule, advance
`look` once per analysis, and prevent extra looks or adaptive reuse of the
evaluation sample. The stateless policy validates the supplied plan, count
and look index. It cannot observe unreported analyses.

## Comparable baselines and independent review

Set `RiskPolicy(require_common_cohort=True, ...)` to enforce the same measured
baseline before ranking competitors. Supply versioned `workload_id` and
`scorer_id` strings in the experiment inputs. Matched experiments use their
declared assignments. For independent intervals supply one distinct string
per repetition in `inputs["case_ids"]`. Paired or independent, the policy
compares baseline measurements, assignment seeds, validity and available
metric masks across lanes. The effect ranking remains a ranking of conservative
improvements over that baseline.

A required review now blocks on any unresolved objection. Use a host-owned
registry for additional role checks.

```python
from librsi.comparison import ReviewPolicy, RiskPolicy

review = ReviewPolicy(
    reviewer_roles={"reviewer-a": "operations", "reviewer-b": "quality"},
    required_roles=("operations", "quality"),
    veto_roles=("operations",),
)
risk = RiskPolicy(policy_id="regulated-v1", review_policy=review)
```

The registry binds roles to reviewer identities. The host authenticates them.
The same reviewer cannot count twice. Unlisted reviewers cannot fill a role.
Their objections still require investigation. Any veto rejects the assessment.
Other objections keep an otherwise passing candidate inconclusive until a new
investigation. Inspect `risk.review(batch.independent_reviews)` for outstanding
references and missing roles. Longitudinal renewal uses the same rule.

Historical risk policies keep their previous review projection on decode.
Construct a new policy for new decisions. To regrade past evidence, pass a
copy of the original policy with `review_version=2`. Reusing a version 1
policy on a disputed approval issues one compatibility notice. A new
application cannot start from a disputed legacy selection, and fresh
verification with a disputed legacy approval triggers rollback. Historical
application states retain their original replay behavior.

New Student intervals
use SciPy's inverse t distribution. The previous implementation remains available
to reproduce the precise floating point values in version 1 records.

See [experimental design](experimental-design.md) for split isolation, planned
interim analyses and external qualification of learned metrics.
