# Comparing discovery on held-out application workloads

Each comparison asks what quality the host would retain if it could spend
up to the same investigation budget on each approach. The system can decline
a proposed change. In that case the underlying method continues to serve.
No trial changed a live system, sent a remote request, purchased a label or
measured customer outcomes.

Use the [registered designs](benchmarks/discovery/protocol.json),
[execution snapshot](benchmarks/discovery/frozen.json),
[scorecard](benchmarks/discovery/summary.json) and
[per-file hashes](benchmarks/discovery/manifest.json) together. All seven
domains have separate compressed JSON records containing attempts, charges,
selected artifacts, direct checks and observed errors. The
[inputs and licenses](benchmarks/discovery/inputs/README.md) describe the
public data and the exact upstream artifacts.

The measurements apply to the frozen source inventory in the execution
snapshot. Subsequent corrections to the candidate have separate regression
tests. In the repository, see the source comparison and independent review
under `docs/implementation/`. A new effect claim requires fresh panels.

## What the registered run found

**The recursive learner did not pay for itself on these streams.** Its
development score was .8333 against .9167 for direct adaptive search. The
host rejected the revision, retained direct search and incurred .1457
additional setup seconds. The two arms then retained identical choices and
correctness in each regime on both held-out panels. The archive omits
the raw predicted digit labels. This measures the cost and result of
the decision to try learning. The effect of deploying the rejected policy
remains unknown.

Software normalization and job scheduling exceeded their practical
thresholds against the designated domain comparators on both panels.
Simpler methods also achieved those results. Direct adaptive search selected
the same cache for software. For scheduling, discovery kept the incumbent,
which already outperformed both the beam solver and the second heuristic.
There is no supported general advantage over direct adaptive search.

These are simultaneous paired intervals for the primary effects. Each pair
of quality scores lists discovery or learning first and its comparator
second. A constant zero records exact equality on the measured tasks.

| Workload | Qualification scores | Difference and interval | Replication scores | Difference and interval |
| --- | ---: | ---: | ---: | ---: |
| Retrieval | .623 / .568 | +.0554 [−.0060, +.1168] | .733 / .705 | +.0274 [−.0245, +.0792] |
| Completion | .217 / .242 | −.0250 [−.0839, +.0339] | .158 / .217 | −.0583 [−.1654, +.0487] |
| Kernels | .881 / .885 | −.0031 [−.0072, +.0010] | .882 / .886 | −.0043 [−.0068, −.0019] |
| Software | .898 / .674 | +.2246 [+.2126, +.2366] | .898 / .677 | +.2218 [+.2174, +.2262] |
| Job shops | .784 / .527 | +.2571 [+.2101, +.3042] | .812 / .541 | +.2702 [+.2223, +.3181] |
| Prediction | .946 / .941 | +.0049 [−.1063, +.1161] | .916 / .976 | −.0604 [−.1822, +.0614] |
| Stable streams | .948 / .948 | 0 constant | .958 / .958 | 0 constant |
| Novel streams | .901 / .901 | 0 constant | .870 / .870 | 0 constant |
| Reversal streams | .802 / .802 | 0 constant | .818 / .818 | 0 constant |

Retrieval, completion and the numerical kernels met the registered
equivalence criterion. The margins, particularly .33 for completion,
permit meaningful differences for some applications. Predictive quality
was inconclusive. The intervals allow a substantial loss on replication.

### Costs and verified outcomes

The replication panel shows the effect of amortizing setup over one or
512 uses. Hits count all entity-seed trials, including failures in the
denominator. Repeated seeds stay grouped for inference. Net differences
use the registered elapsed-time price. The scorecard also gives the
32-use scenario, interval endpoints and costs per verified hit.

| Workload | Setup seconds | Hits | Gained / lost hits | Net at 1 use | Net at 512 uses |
| --- | ---: | ---: | ---: | ---: | ---: |
| Retrieval | .626 / .041 | 28 / 28 | 0 / 0 | +.0215 | +.0274 |
| Completion | .538 / .103 | 19 / 26 | 1 / 8 | −.0627 | −.0583 |
| Kernels | .653 / .003 | 40 / 40 | 0 / 0 | −.0108 | −.0043 |
| Software | .707 / .022 | 40 / 40 | 0 / 0 | +.2150 | +.2218 |
| Job shops | .513 / .174 | 22 / 0 | 22 / 0 | +.2668 | +.2702 |
| Prediction | .431 / .100 | 108 / 117 | 0 / 9 | −.0637 | −.0604 |
| Stable streams | .500 / .354 | 38 / 38 | 0 / 0 | −.00146 | −.0000078 |
| Novel streams | .500 / .354 | 23 / 23 | 0 / 0 | −.00146 | −.0000016 |
| Reversal streams | .500 / .354 | 27 / 27 | 0 / 0 | −.00146 | −.0000032 |

Only software and scheduling supported a crossover against the primary
comparator, from one use under the assumed price. Neither demonstrated
a crossover against direct adaptive search. The scheduling comparator
produced a feasible schedule on every replication problem despite missing
the quality target on all of them.

### Limits and adverse findings

* With caching, median warm software latency was 33.3 ns versus 142.9 ns
  for the released method. First-touch p95 worsened from 691 ns to
  1,642 ns, and peak traced allocation rose from 114 to 170 bytes. The
  secondary quality difference against adaptive search was −.0005
  [−.0053, +.0042]. Traffic with few repeated names calls for a new test.
* All three scheduling proposals failed local qualification. The incumbent
  had a 24.3% mean relative gap to the bound against 89.8% for beam search.
  Its p95 solution time was 6.16 ms against 27.53 ms. The advantage is
  specific to these solver implementations and instance sizes.
* Retrieval retained ordinary BM25. All single removals, the joint
  diagnosis and fusion removal, and the shuffled control had a paired
  difference of zero. Their costs varied. There was only one replication
  query under an unseen subject heading, with nDCG .631 and recall 1.
  The qualification panel had no such query. Broad new-topic performance
  remains unresolved.
* The local model made 1,657 calls consuming 9,305 model tokens across
  all stages and arms. Replication accuracy fell by 5.83 percentage points
  against the tuned prompt while using 240 versus 1,202 tokens. The
  alternative reranker scored .233. No tool invocation failed.
* Numerical dispatch stayed within one ULP but was slightly slower than
  the NumPy reference. Predictive calibration error on replication rose to
  .086 versus .021, with 10% classification error on each source against
  0% on diagnostic data and 5% on Wine for the tuned model.
* The masked-transfer control also declined its change. Against simple
  transfer the learner's retained strategy scored −.0990 [−.2086, +.0107]
  on novel streams and +.1510 [+.1081, +.1940] during reversal. These are
  secondary comparisons. The latter gain remained below the .20 practical
  margin. On reversal the retained method's generation accuracy went from
  .969 to .484 to 1.000. Across those 64 stream-seed trials, 42 inner
  checks declined a proposal. Thirty-three downstream failures recovered
  when ordinary demand returned.
* No workload invocation timed out or failed technically. Rejected changes,
  incorrect predictions and target misses remain in the evidence. The
  constructed null study recorded 183 false positive panels out of 10,000
  with multiplicity control and 1,784 without it.

## Replaying the evidence

From a checkout with the locked dependencies, these checks reconstruct the
scorecard and exercise inexpensive application cases on the development
partition. Replay runs no candidate, needs no earlier wheel and makes no
provider requests.

```bash
python -m benchmarks.discovery --check
python -m pytest -q tests/test_dsc_design.py tests/test_dsc_workloads.py tests/test_dsc_outcomes.py
```

The checker verifies the inventory, protocol, approved resource prices,
training membership, sealed invoice prefixes, gate measurements, identities
and crossed pairs of replicates. It recalculates held-out scores, paired
effects, costs, missed targets and the summary, including independently
checking schedules against the original instances. It checks measured timing
samples and predictions. Only a new execution can remeasure them. The
archive contains derived evidence including opaque IDs, hashes of masked
tokens, probability vectors and schedules. No raw source programs, medical
measurements, digit images, field identities or credentials are required to
audit the summary. External provenance depends on the distributed hashes and
trusted host, since anyone who controls every copy of a local archive can
rewrite its contents.

The registered execution includes **9,987 receipts across 49 arms** and
30.282 aggregate billed seconds. The freeze took 3.99 seconds and the
measurement and archive job took 38.10 seconds. Both exited successfully.
The following digests identify this particular release and run.

| Item | SHA-256 |
| --- | --- |
| 318-file measured source snapshot | `bdfe598f793be9ebf72ca7b3732024ed5ffb6136c9eb7adb64d5537927a4f1a8` |
| Frozen execution identity | `ebce5a30b3906e9a8bb6765d9b9cb6c23483ea4d22745e24e61929606e2a6f1d` |
| Manifest file | `3090b8853a4042e9250e6371e56eee3de9aed065df00e1a19a5465ba1483d45d` |
| Summary file | `88fbf9d8b2797dfd434db8d6f223b077f07d74ace44903a1b9e731ad0422969b` |

## Independent comparisons

The design digest is
`3f2ca9992514aa9f3b76b42bef794beabb09b90fdf83ea3a0d1052d4ecd582a6`.
Registration preceded outcomes. Before exposure the measured release bound
the source hashes, operational rules, model, input versions, machine,
single-threaded math library settings and derived random streams. The
replicate identifiers 7, 43 and 101 spawn panel-specific child seeds from
the first 32 bits of the SHA-256 digest of the canonical list
`["offline-v1", phase, replicate]`. Each domain uses the subset in its
registration. The first replicate drives development. All methods get the
same held-out items and child seeds. No match uses a qualification response
to change the replication procedure.

Whole source entities are ranked by a seeded digest within source strata.
A host may use the training remainder, eight development entities, three
distinct confirmation and verification batches of three entities apiece
and one four-entity audit. These local gates evaluate finite panels. The
subsequent qualification and replication panels are separate, one-look
comparisons. Neither supplies evidence to the optimizer. Every method's
choice and all pre-panel invoices are locked on disk before the first
held-out evaluation for that domain. Qualification and replication
use disjoint entities and the analysis waits for both panels.

| Workload | Independent unit | Units per panel | Target | Practical margin | Assumed paired SD | Planned power |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Retrieval | Query API | 40 | .50 | .13 | .20 | .811 |
| Language modeling | Python file | 40 | .65 | .33 | .50 | .827 |
| Numerical kernels | Distinct input | 40 | .70 | .10 | .15 | .837 |
| Software | Distribution name | 40 | .65 | .10 | .15 | .837 |
| Job shops | Instance | 40 | .80 | .05 | .075 | .837 |
| Prediction | Unique feature vector | 40 | .95 | .10 | .15 | .837 |
| Research policy | Six-image stream | 32 per regime | .80 | .20 | .25 | .886 |

The estimand is the signed difference in retained quality. Discovery is
compared with the designated expert solution. The research learner is
compared with direct adaptive search within each demand regime. Repeated
seeds are averaged inside an entity. Two-sided paired Student intervals
use a Bonferroni family of 18 primary comparisons, covering both panels and
all regimes at total alpha .05. Benefit requires the lower endpoint to
exceed the margin. Harm requires the upper endpoint below the negative
margin. An interval strictly inside both boundaries supports practical
equivalence. Otherwise the result is inconclusive. When observed variance
is zero we withhold any population conclusion. Secondary intervals use a
separate conservative allowance of .05 divided by 1,872.

Planning power uses the noncentral t distribution for a shift of one margin
beyond the tested boundary at the assumed deviation. A smaller shift or
larger variability may be hard to resolve. Independence and approximate
normality of the matched means are modeling assumptions, especially for
discrete outcomes. Estimates condition on the frozen training sample,
implementation, calibration and public source population. Distinct records
do not guarantee independence between function families, codebases, patients
or writers. A replication tests another sample from the same sources.

## Access and cost

The incumbent, a tuned or fixed domain solution, a second comparator,
adaptive search, grid search and discovery share the same versioned inputs,
baseline, tools and ceilings. The direct search paths run through
`librsi.sessions.Sessions`. Discovery runs through the public registered
client with host-side arithmetic and no adoption authority. It may measure
one diagnostic and try up to three proposals. A beneficial alternative
rescuing failures without breaking existing successes favors a structural
change. Otherwise it first tries a conditional method. The optional
development ceiling stops proposals after a measured score of .95.
Confirmation, verification and audit can reject apparent development wins.
A fixed comparator may use less of its allowance. The recorded spend is
therefore essential for interpreting equal-cap quality.

Every arm has at most 1,024 charged workload operations and 180 elapsed
seconds, zero remote calls and zero paid spend. An operation scores one
workload entity, including intrinsic repeated timing or a bounded inner
search. Historical research classification attempts are counted as well.
A local language-model request allows one additional inference, giving
an absolute ceiling of 2,048 local model invocations per arm. Receipts
include fitting, training, candidate measurement, verification, failures,
controller overhead, final inference and worker startup and teardown. Shared
data loading, common imports, archive export and analysis are outside the
arm clock. The arithmetic bills each nested charge once. A missing or
unconfirmed invoice prevents a completed comparison.

A failed or timed-out output receives zero and remains in its assigned
denominator. For every retained method the independent final observation
must be valid and meet the same target. For a research stream the fraction
of generations passing both the inner qualification and the downstream
check must also reach .80. Local proposal acceptance and this independent
target criterion are separate. The scorecard includes the number of new
and lost target hits, failures, censored misses, elapsed time for a fresh
successful trial including its entire setup, and pooled seconds per hit
including all misses. No hit yields an undefined cost per success.

Each arm reports incumbent quality at entry and retained quality at the
cap with actual costs. At reuse horizons 1, 32 and 512, the per-use value is
`quality - .01 * (service_seconds + setup_seconds / horizon)`. The price of
one elapsed second is an explicit scenario assumption in quality units.
The estimated crossover is the earliest positive integer horizon where the
lower bound on the paired marginal value covers the measured setup-cost
difference, including learning and failed attempts. A zero-width or
nonpositive marginal lower bound gives no supported long-run crossover.
This analysis conditions on setup cost measured once, with no claim about
other machines, pricing schedules or future levels of demand.

## What the workloads measure

* **Retrieval** uses SciPy 1.18.1 function descriptions and separately
  authored *See Also* links as binary judgments. Candidate documents omit
  that section, each query excludes itself, and unjudged items count as
  nonrelevant. The expert tunes BM25. Alternatives include character
  TF–IDF, normalized score fusion, query routing and term associations
  from a versioned public snapshot. Rankings reproduce nDCG@10, recall@10,
  no-hit counts and query timings. Each index has its own construction
  receipt. All final query identities are unseen. The additional topic
  breakdown uses published SciPy subject headings and calls a heading
  unseen only when it occurs in no pre-panel partition. These are new
  programmatic queries over a known corpus with incomplete relevance
  judgments. The earlier SciFact results are excluded.
* **Language modeling** runs fresh local conditional n-gram inference on
  masked API calls in scikit-learn 1.10.0 tests. Training fits Laplace-smoothed
  multinomial token likelihoods on other files. Exact duplicate masked
  contexts are removed globally. A replicate samples a context inside a file.
  Receiver-only, syntax, shorter and longer prompts, constrained reranking
  and confidence-triggered escalation are available. Credit requires the
  independently withheld method token and successful Python compilation.
  No input code executes. Tokens count actual model features and each
  predicted output. The report includes calls, escalation, tool failures,
  latency, fit cost and between-seed variability. The model is a small
  local statistical language model. Performance on a hosted generative
  model, a large transformer or interactive customers remains unmeasured.
* **Numerical kernels** use NumPy 2.5.5 validation vectors for `log1p`,
  `expm1`, `sin` and `tanh` with finite `0 < abs(x) < .5`. Each measured
  vector contains 128 repetitions of one input. The checker rejects
  nonfinite outputs, wrong shape and violations of the published ULP
  allowance. The expert uses the NumPy ufunc. Candidates include buffer
  reuse, a fixed-size dispatch condition and a compiled Python expression.
  Quality is `5000 / (5000 + median_ns)` per vector. Compilation, vector
  calls and scalar element counts are reported separately. The cancellation
  control deliberately replaces `log1p(x)` by `log(1+x)` near zero.
* **Software** builds a clean copy of packaging 26.4 for every transformation
  of `canonicalize_name`. It compares the released implementation with a
  fast path, cache sizes and dispatch on validation or input length.
  Independent invalid-name and exception checks catch a faster but
  semantically incorrect change. Inputs are distinct dependencies from
  the pinned libRSI lockfile. Quality is `300 / (300 + median_ns)` per hot
  normalization. First-touch latency, throughput and traced incremental
  Python allocation peaks are reported separately. Hot keys favor caching.
  The allocation probe does not measure total process memory.
* **Timing** uses digest-randomized arm order within each item. Numerical
  and software calls receive eight warmups followed by seven batches of
  16 vector or 256 normalization invocations. The primary score uses
  the within-item median. Hardware and contention can affect both the
  selected artifact and measured timing.
* **Job shops** use the published benchmark instances with at most 480
  operations. A bounded beam of width three and most-work-remaining
  dispatch compete with alternative priorities, narrower search and
  conditional routing. The independent checker verifies every duration,
  machine constraint and job precedence. A solution has 250 ms including
  checks. Quality is the published lower bound divided by valid makespan.
  Relative gaps concern that bound. Timeouts and invalid schedules remain
  in feasibility rates. Historic sequence studies contribute no observations.
* **Prediction** uses equal numbers of UCI Wine and Wisconsin Diagnostic
  entities per final panel. Each fit, including its scaler, uses only the
  registered training subset of the relevant dataset. The incumbent is
  Gaussian naive Bayes. The expert tunes logistic regularization. Other
  choices include forests, probability averaging and confidence routing.
  Quality is one minus half the sum of squared class-probability errors.
  Three seeds are clustered by entity. The report includes equal-width
  ten-bin top-label calibration error, errors by data source, fit and
  inference time, and seed variation. Distinct feature vectors approximate
  separate entities. This is an offline model comparison. The runner
  freezes the partition membership and prepares every required model before
  sealing selection. An early, repeated or out-of-order final request, a
  method change or an attempt to resume tuning invalidates the investigation.
* **Research policy** uses UCI handwritten digits, holding out disjoint
  six-image streams. The first 45 training groups supply the shared gallery
  and eight others supply fixed public probes. A further 24 groups supply
  four billed historical interventions each, with ordinary or dim contrast.
  The prior library runs bounded grid search. Current controls include
  direct adaptive search, nearest positive transfer and a fixed global
  choice. The full `ResearchPolicy` uses training-only episodes. A matched
  control masks transfer features and falls back to an identity transform.
  Both go through the same outer qualification process. Every arm uses
  the same isolated worker protocol, two search trials per generation,
  one independent check and a second image for downstream use. A failed
  inner check retains identity. The first and last generations use ordinary
  contrast. The middle generation uses ordinary, novel attenuated, or
  reversed contrast. Each regime has its own early, late, recovery,
  declined-change and forgetting measures. The policy is frozen throughout
  each comparison. Recovery can reflect a return to familiar demand.
  Writer identities are unavailable.

### Reading recovery costs

The original archives used `recovery_seconds` for all final-generation
work and `recovered` for any downstream improvement from the middle to the
last generation. Replay preserves those definitions. New freezes specify
`measurement_version` 2. A target now requires both the independent check
and the downstream result. A recovery attempt starts only when a stream
met the target initially and lost it in the middle generation.

`recovery_seconds` totals final-generation work on those streams.
Successful and censored attempts are reported separately.
`seconds_per_recovery` includes both costs and is undefined if none
recovered. `recovery_delta_seconds` subtracts the same streams' initial
generation times. This paired timing difference can be negative and
does not establish the causal cost of a distribution shift. The full
generation and arm invoices still include every billed observation.

### Interpreting ablations

The retrieval experiment separately removes diagnosis, fusion, information
acquisition, routing and early stopping. It includes a joint removal of
diagnosis and fusion and a negative control which rotates development
diagnostic responses among cases. The paired interaction is full quality
minus each single removal plus the joint removal. The research analysis
compares the full learner against the masked-history policy, fixed method,
simple transfer, direct search and the prior wheel. Each contrast reports
the measured difference in cost.

Ablations test these specific operators and decision rules within the
registered budgets. A method that was never reached or was vetoed at
qualification leaves its standalone deployment effect unidentified. The
[negative controls](benchmarks/discovery/controls.json) cover plateaus,
late gains, proxy errors, confounding, interactions, rare groups, reversal,
stale transfer and infeasibility. The null experiment checks multiplicity
on 10,000 simulated panels with three candidates and four cumulative looks.
Constructed examples are excluded from all application comparisons.
For supplemental examples, pass their receipts in the domain record's
`demonstrations` list with both phase and origin set to `demonstration`.
The scorecard lists each excluded receipt and its elapsed time. A registered
entity cannot be excluded this way. A demonstration inside a comparison
invoice invalidates the comparison. New invoices require explicit origins.
The host remains responsible for truthful source declarations.

## Running another version

Use the Linux command line job and the frozen dependencies. To recreate
the comparator wheel in a separate directory, supply the repository with
the earlier commit and the pinned build tools. The measured release of
the prior wheel can be recovered byte for byte using this recipe.

```bash
prior=$(mktemp -d)
git archive 8d0c0ab87867e1f2ef6771af6d8874c66f26814d -- src/librsi pyproject.toml README.md LICENSE MANIFEST.in | tar -xf - -C "$prior"
(cd "$prior" && SOURCE_DATE_EPOCH=1794458522 uv build --wheel)
wheel="$prior/dist/librsi-0.3.0-py3-none-any.whl"
sha256sum "$wheel"
```

The accepted wheel SHA-256 is
`7f6b8738886fdd7fdd4640c3708d2e82456b5c9d4b7370766f723ef0f1da7bd9`.
A missing or different comparator leaves the self study outstanding.
Run a full local measurement in a new output directory. The explicit
remote model cap must remain zero.

```bash
python -m benchmarks.discovery --freeze --output candidate-study --model-calls 0 --wheel "$wheel"
python -m benchmarks.discovery --run --output candidate-study --model-calls 0 --wheel "$wheel"
python -m benchmarks.discovery --check --output candidate-study --compare docs/benchmarks/discovery
```

The optional freeze step permits inspection of the hashes before running.
A changed frozen source or a repeated execution on the same directory
is rejected. The comparison command flags increased technical failures
or a candidate quality drop larger than the registered practical margin.
It requires matching protocol identities and complete evidence.

Using a different `--seed` on both commands changes the assignment and
creates a distinct exploratory study. Any reuse of public records is
labeled regression. For a new generalization claim, freeze an independent
source partition, check it against previously exposed entities in the
shared reservation store, and register a new design before measurement.
Keep all earlier evidence intact. A new machine without the earlier
reservation store needs its own verified exposure inventory.

### Referencing restricted inputs

The exporter copies only the four public files pinned in
`benchmarks.discovery.archive.PUBLIC_INPUTS`. Keep private material in host
storage. To record an additional source, create a
`benchmarks.discovery.evidence.RestrictedInput(key, permitted, read)` with
a separate random key of at least 32 bytes for that source. The host binds
`permitted()` to the authenticated reader and `read()` to the exact source
bytes. Keep the key and both callbacks private.

Pass the binding to `archive.prepare(output, restricted=(binding,))` and
retain the returned `root` independently. The bundle contains only a keyed
identifier and commitment for that source. After `archive.run(output)`,
`archive.resolve_input(output, binding, expected_root=root)` checks the
archive, current permission and original bytes before returning them in
memory. Ordinary replay needs no private access. Registering a reference
does not run a benchmark on the private data.

## Field handoff

The installed module `librsi.discovery.field` exposes `Comparison` and
`Permission`. This example runs locally with synthetic IDs.

```python
from librsi.discovery.field import Comparison

study = Comparison(
    ("a", "b", "c", "d"), population="demo", baseline="v1", candidate="v2",
    reference="independent", seed=7, due=30, simulation=True,
)
for entity in study.assignment:
    keys = study.expose(entity, when=1, measure=lambda op, method: 0.0)
    for op in keys:
        study.respond(op, when=15, source="independent", outcome=0.5)
assert not study.report(now=30)["customer_benefit"]
```

Shadow mode measures both versions on each entity through the host's
read-only callback. It never calls a serving operation. Controlled mode
requires a distinct current grant tied to the population and reference.
Order entities in independent matched pairs before assigning the seed.
One member per pair receives the candidate. The host must check permission
for each entity and method, durably deduplicate the operation key, record
actual cost and expose delayed outcomes through an independent store.
The `change` callback receives operation ID, entity ID and assigned method.
The `observe` callback returns a matching triple of observation time,
outcome and charge, or no record.

The assignment and study settings are immutable. Each adapter allows one
operation at a time. A busy adapter asks for a retry with the same key.
A process-local lock cannot coordinate other servers or survive a restart.
The host must persist operation IDs before an effect and reconcile unresolved
ones across restarts. An unavailable authorization or outcome service
withholds a positive claim. Controlled responses require current permission
and an exact independently recorded time, outcome and charge.

An ambiguous controlled effect triggers rollback and marks cost unsettled.
Calling `restore(reason)` uses a stable rollback key. The report tracks
missingness by arm and drift against the predeclared baseline floor.
There is one final two-sided Hoeffding analysis of differences bounded
by ±1. Every incomplete pair receives the worst possible difference.
No shadow result, simulated run, withdrawn grant, unresolved charge,
expired permission or drifted study can support a positive customer claim.
The host remains responsible for authorization, trustworthy clocks,
representative assignment, privacy and independent outcome provenance.
Only local adapter checks were performed.
