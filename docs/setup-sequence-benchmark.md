# From a broad goal to measured experiments

**Historical candidate study from PR #47.** A revised proposal policy produced
programs that saved **5.71%** of setup cost on synthetic schedules, compared
with **5.02%** for the original policy. Native governance retained both the
original planner and the original improver. The experiment measured the rejected
challenger separately.

Treat the [study archive](benchmarks/setup-sequence/) as **read-only**. The
[later native study](native-sequence-benchmark.md) measured retained systems
after a [change to the investigation gate](meta-diagnosis.md#follow-up-versioned-facade-correction).
Its different starting planner precludes a direct comparison of percentages.

The caller supplied a broad goal.

> Reduce downtime from changeovers in our repeating production schedules, while keeping planning inexpensive and covering every job exactly once.

OpenAI `gpt-6-astra` with high reasoning interpreted the goal, proposed
experiments, designed search programs and revised the program-design instructions.
Schedule planning, measurement, exact reference solving, review and libRSI
decisions used no model. The experiment measured synthetic setup costs only.

## Measured results

Both optimization arms started from the same planner. The revised arm changed
the instructions used to propose programs, then optimized a fresh copy of the
planner.

![Candidate performance for the base, original and revised policies](assets/setup-sequence-overview.png)

![Candidate cost reduction, uncertainty and model-call effort](assets/setup-sequence-improvement.png)

| Frozen proposal policy | Model | Mean setup cost saved | SD across 32 model draws | Model calls |
| --- | --- | ---: | ---: | ---: |
| Original | `gpt-6-astra`, high | 5.02% | 0.73 points | 32 |
| Proposed revision | `gpt-6-astra`, high | 5.71% | 0.21 points | 97 development + 32 reuse |
| Original, same total calls | `gpt-6-astra`, high | 4.27% | 0.28 points | 129 |
| Fixed unbounded local-search reference | None | 7.70% | Not a model sample | 0 |

The standard deviations describe variation across model draws on fixed workloads.
The unbounded reference used additional evaluations. The three model arms
selected 8, 5 and 13 distinct program strings respectively, which may include
equivalent behaviors. All candidate programs were valid.

| Registered contrast | Model for both policies | Mean extra gain | Descriptive 95% interval | Adjusted 97.5% interval |
| --- | --- | ---: | --- | --- |
| Revision − ordinary | `gpt-6-astra`, high | +0.69 points | [0.06, 1.40] | [−0.02, 1.54] |
| Revision − same-call original | `gpt-6-astra`, high | +1.44 points | [0.28, 2.59] | [0.13, 2.76] |

Neither adjusted lower bound cleared the registered two-percentage-point
threshold for a worthwhile effect. Against ordinary sampling, the adjusted
interval included zero and excluded a gain of two points. Against the same-call
control, it supported a positive difference of uncertain practical size.
The same-call original control did better on tuning workloads and worse on
final workloads than ordinary sampling, consistent with overfitting to the
16-workload selection set.

| Workload family | Model for all proposal policies | Original | Revision | Same-call original |
| --- | --- | ---: | ---: | ---: |
| Independent costs | `gpt-6-astra`, high | 4.31% | 5.63% | 3.80% |
| Clustered costs | `gpt-6-astra`, high | 2.13% | 2.47% | 1.65% |
| Noisy spatial costs | `gpt-6-astra`, high | 3.48% | 3.46% | 3.20% |
| Sparse cheap transitions | `gpt-6-astra`, high | 10.17% | 11.27% | 8.44% |

The family results were descriptive. The comparisons were conditional on one
frozen revision and workload generator.

### What the native passes retained

The native meta pass returned `no-supported-revision`. Development cost
reductions averaged 4.90% for the original instruction, 3.90% for revision 1
and 4.81% for revision 2. The team froze revision 2 for independent evaluation.
The ordinary native pass stopped at investigation. A later pass reopened the
retained original policy and reached comparison, then returned
`governance-rejected` at forward shadow. The [diagnosis](meta-diagnosis.md)
examines how ties affected the historical version-2 investigation gate.

## Effort and evidence

The study recorded **261 model calls** and **3,560,773 input/output tokens**,
including 1,447,936 cached input tokens. It took 35.0 minutes elapsed and 157.5
seconds of Python CPU time, excluding child-process CPU. On the shared VM,
the interpreter ran 3,776 program/workload pairs and 950,272 candidate-cost
evaluations. These counts exclude cached repeats and standalone baseline and
reference work.

| Effort allocation | Model | Calls | Reported input/output tokens |
| --- | --- | ---: | ---: |
| Ordinary final draws (subset of the original control) | `gpt-6-astra`, high | 32 | 430,055 |
| Meta development plus revised final draws | `gpt-6-astra`, high | 129 | 1,788,312 |
| Original control, same calls | `gpt-6-astra`, high | 129 | 1,733,981 |
| Shared goal interpretation and two native program passes | `gpt-6-astra`, high | 3 | 38,480 |

The first row is a subset of the third. Separate [task-selection pilots](benchmarks/meta-diagnosis/pilot-ledger.json)
attempted 32 calls, with 335,601 known tokens and one timeout of unknown usage.
The two Astra join-order pilots saturated at the optimum. Seven of eight
direct-schedule Astra calls completed. The eight-call Luna calibration failed
to improve the base planner. All pilots were excluded from confirmation.
**Dollar charges were unavailable. New model calls can incur paid usage.**

The [summary](benchmarks/setup-sequence/summary.json),
[measurements](benchmarks/setup-sequence/report.json.gz),
[prompts and structured outputs](benchmarks/setup-sequence/model-transcripts.json.gz),
[executed sources](benchmarks/setup-sequence/executed-sources.json.gz),
[validation receipt](benchmarks/setup-sequence/validation.json) and
[SHA-256 manifest](benchmarks/setup-sequence/evidence-manifest.json) document
the run. The historical offline replay reconciled every receipt, all 257 sampled
selections, program executions, final scores and both bootstrap intervals.
Private provider event streams and local stores were outside the publication.

## How the host operationalized the goal

The host supplied 14 jobs with positive directed setup costs, two metrics,
a nearest-neighbor planner and a constrained execution language. Every cycle
had to cover each job once and return to the starting job. The planner chose
the cheapest nearest-neighbor cycle across all starting jobs. A Held–Karp
solver computed an exact reference outside the model's inputs.

Astra selected **fractional setup-cost reduction** and a minimum worthwhile
absolute effect of **0.02**. This meant 2% lower setup cost versus the base,
or two additional percentage points of reduction between improvers. The
comparison for no worthwhile improvement was `mean_gain <= 0.02`. The host
validated and recorded a native `OperationalizationRequest`,
`OperationalizationProposal` and accepted contract. It mapped the agreed
values to the `AdaptiveLoop` policy, which constructed its own internal contract.

The model suggested comparing greedy moves at expensive transitions with
temporary uphill moves and perturbations. The host fixed sampling, partitions,
selection and analysis before the first model call. Instructions could change
program structure, so the comparisons estimated proposal-policy differences
without isolating the effects of any single search operator.

Each proposal call assembled two new JSON programs with one to six stages.
The interpreter offered swaps, relocations and reversals, sampling strategies,
acceptance rules, cooling, restarts, perturbations and budget allocation.
It executed only audited primitives, seeded randomness by workload identity,
and kept the best valid cycle. The **256 candidate-cost evaluations** per
program and workload included evaluated perturbations. Baseline construction,
the oracle and the unbounded local-search diagnostic used separate resources.

## Study design and uncertainty

| Phase | Model | Work or sampling unit |
| --- | --- | --- |
| Goal interpretation | `gpt-6-astra`, high | One broad-goal interpretation |
| Ordinary native improvement | `gpt-6-astra`, high | Two programs; 16 scoring, 16 shadow, 16 verification workloads |
| Meta development | `gpt-6-astra`, high | 32 original-policy draws, one instruction-revision call, 32 draws for each of two proposed policies |
| Subsequent native use | `gpt-6-astra`, high | A fresh program proposal using the actual reopened active instructions |
| Final confirmation | `gpt-6-astra`, high | 32 revised-policy draws and 129 original-policy draws; 128 held-out workloads |
| Execution, scoring, review | None | Deterministic Python and C++ |

Selection included the unchanged planner and used 16 generation workloads.
Development scoring, shadow and verification each had a distinct 16-workload
partition. Final generation had a fresh 16-workload selection set. None of
these overlapped the 128 final workloads, which were withheld from prompts.
The four workload families in the results table were equally represented.

The native meta adapter used a smaller selection proxy and averaged each
draw's results across a partition. After development, the protocol froze
the adopted revision or, upon rejection, the better proposed revision by
development score. No further changes depended on final scores.

- **Ordinary** took the first call from each of the 32 original-control pools.
- **Revised** used 97 development calls and 32 fresh calls under the frozen revision.
- **Same-call original** selected one program per pool from 129 original-policy
  calls grouped into one pool of five calls and 31 pools of four.

The latter two arms matched call counts only. Three additional shared calls
covered goal interpretation and both native program passes. The protocol capped
requests at 300, charged failed validations to their slots with a fallback to
the base, and stopped on transport failures without automatic retries.

Each score matrix crossed **32 model draws with 128 workloads**. The crossed
bootstrap independently resampled draws by arm and shared workload indices
within each family. It produced descriptive 95% percentile intervals and
Bonferroni-adjusted 97.5% intervals for the two registered contrasts, targeting
approximate 95% family coverage. The historical native gate used a separate
one-standard-error bound.

## Historical sources

The pinned [runner](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/benchmark_setup_sequence.py),
[goal interpretation](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/sequence_intent.py),
[program interpreter](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/sequence_program.py),
[auditor](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/audit_setup_sequence.py),
[overview plotter](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/plot_setup_sequence_overview.py)
and [comparison plotter](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/plot_setup_sequence.py)
document the historical workflow. The executed source snapshot records the
implementation used for the reported measurements.

A fresh study would require a separate checkout of historical revision
`398abfb4b79ac85446b50f497359d1fc09621f88`, new output directories, a C++17
compiler and separately authorized paid model access. The original Codex CLI
used the Astra alias with high reasoning, disabled tools and network access
inside model sessions, and up to six concurrent requests. The alias did not
identify immutable weights, so fresh calls could yield different results.
