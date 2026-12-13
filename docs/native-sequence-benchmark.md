# Base, libRSI optimization, and meta optimization

**Historical study from PR #47.** The original improver reduced mean synthetic
setup cost by **15.94%**. The meta pass rejected both proposed instruction
revisions. Reusing the retained original improver produced **15.99%**, leaving
no demonstrated benefit from this meta round.

Treat the [archived evidence](benchmarks/native-sequence/) as **read-only**.
In the [PR #47 facade](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/src/librsi/facade/learning_host.py),
`learning_version: 3` denoted magnitude-weighted scalar evidence. The
[multi-objective facade used that number differently](meta-diagnosis.md#follow-up-versioned-facade-correction).
Do not load or resume these historical stores in another implementation.

## Measured results

The study completed **168 native scheduler optimizations and one native meta
pass**. All 168 inner changes were adopted, verified and reopened successfully.
The primary comparison measured the scheduler retained after each workflow.

1. The original scheduler established the reference cost.
2. The original improver optimized a fresh copy of that scheduler.
3. A meta pass attempted to revise the improver. After reopening the retained
   improver, the experiment optimized another fresh copy of the original scheduler.

The primary panel included **512 unseen workloads** and **32 independent
optimization runs per arm**. All proposal calls used OpenAI `gpt-6-astra` with
high reasoning. Scoring, review and execution were deterministic.

| Case | Model driving optimization | Mean cost reduction | 95% interval for mean | Model request attempts |
| --- | --- | ---: | ---: | ---: |
| Original base | None | 0% | Reference | 0 |
| libRSI optimizes base | `gpt-6-astra`, high | 15.94% | [14.94%, 16.93%] | 33 |
| After meta pass, original improver retained | `gpt-6-astra`, high at both levels | 15.99% | [15.01%, 16.97%] | 106 |

![Retained scheduler gains and model attempts](assets/native-sequence-results.png)

After-meta minus ordinary was **+0.048 percentage points**, with a 95% interval
of **[−0.322, +0.415]**. The two arms used the same retained instruction and
independent model draws. Pairing both arms on the same workloads narrowed the
interval for their difference.

The original 128-workload panel gave 15.10% ordinary and 14.99% after meta,
a difference of **−0.105 points [−0.579, +0.375]** at 95%. The team registered
the [384-workload expansion](benchmarks/native-sequence/confirmation-amendment.json)
before freezing the meta policy or any final systems. It required no additional
proposals. The original panel remained a sensitivity check.

### Testing the rejected instructions

A prespecified diagnostic forced revision 1, which had the better training mean
of the two rejected instructions. All 32 new inner changes passed their native
gates. They saved **15.52%** on the same 512 workloads, **−0.415 percentage
points [−0.822, −0.016]** versus the ordinary arm at an exploratory 95% level.
This diagnostic bypassed the outer adoption decision.

![Retained and forced instruction comparison](assets/native-sequence-meta-diagnostic.png)

The team registered an exploratory [transfer check](benchmarks/native-sequence/development-transfer-summary.json)
before freezing the final systems or test scores. It evaluated all 24 retained
development systems per instruction on the 512 unseen workloads without new
model calls or native optimizations.

| Development pool | Proposal and meta model | Mean cost reduction | Difference from original | Exploratory 97.5% interval |
| --- | --- | ---: | ---: | ---: |
| Original instruction | `gpt-6-astra`, high | 16.55% | Reference | — |
| Revision 1 | `gpt-6-astra`, high at both levels | 15.51% | −1.04 pp | [−1.67, −0.43] |
| Revision 2 | `gpt-6-astra`, high at both levels | 16.00% | −0.55 pp | [−1.05, −0.03] |

The two 97.5% intervals account for two exploratory comparisons. Development
pools used earlier training cases and sequential request batches. The primary
arms used fresh cases and interleaved requests. Keeping these analyses separate
preserves the registered primary comparison.

### Why the meta pass did not help

Each outer stage used eight independent model draws per instruction. Both
revisions lost on training. Revision 2's promising shadow result did not carry
over to the unseen transfer panel.

| Outer scoring stage | Proposal and meta model | Original instruction | Revision 1 | Revision 2 |
| --- | --- | ---: | ---: | ---: |
| Training | `gpt-6-astra`, high | 16.13% | 15.76% | 15.71% |
| Shadow | `gpt-6-astra`, high | 16.81% | 16.70% | 17.54% |
| Verification | `gpt-6-astra`, high | 16.99% | 15.81% | 17.06% |

All inner changes passed the historical investigation gate. The failed transfer
and forced-revision result support the outer rejection on candidate quality.
See the [diagnosis of the earlier gate defect](meta-diagnosis.md).

The unrestricted exact solver saved **33.26%** on average. How much of that
gap was reachable within 256 evaluations remains unknown. The forced revision
produced 24 distinct program descriptions across 32 runs, averaging 5.81 stages.
The original produced 32 distinct descriptions averaging 3.28 stages. Run-mean
standard deviation fell from 0.68 to 0.20 points while mean performance worsened.
The records do not isolate a causal effect of individual instruction clauses.

## Effort and retained evidence

| Phase | Model | Completed calls | Timeouts | Known input + output tokens |
| --- | --- | ---: | ---: | ---: |
| Ordinary final arm | `gpt-6-astra`, high | 32 | 1 | 413,659 |
| Meta development | `gpt-6-astra`, high at both levels | 73 | 0 | 983,617 |
| After-meta final arm | `gpt-6-astra`, high | 32 | 1 | 413,758 |
| Forced-revision diagnostic | `gpt-6-astra`, high | 32 | 0 | 434,913 |
| Full measured study | `gpt-6-astra`, high | 169 | 2 | 2,245,947 |
| Earlier setup attempts and transport probes, outside study | `gpt-6-astra`, high | 7 | 6 | 86,656 |

![Completed calls, timeouts and known token usage](assets/native-sequence-effort.png)

The measured study recorded **6.35 hours** of phase wall time, including reused
proposal-generation time, interruptions and recovery pauses. This timing excludes
offline audits, confirmation, plots and engineering work. Input included
**941,440 cached tokens**. Output already included reasoning tokens.
**Dollar charges and timeout usage were unavailable.** Model requests may incur
paid usage. The reported token totals cannot establish a dollar bill.

The study counted 24 recovered proposals once after a worker handoff failed.
The team checked 16 completed runs against their durable stores after another
interruption and later rechecked all 72 development outcomes. No completed
sample was replaced.

The [run-level CSV](benchmarks/native-sequence/run-scores.csv) includes one base
reference and 96 final outcomes. The [SHA-256 manifest](benchmarks/native-sequence/evidence-manifest.json)
covers the retained records, [model transcripts](benchmarks/native-sequence/model-transcripts.json.gz),
[receipts](benchmarks/native-sequence/receipts.json), [executed sources](benchmarks/native-sequence/executed-sources.json.gz)
and [confirmation report](benchmarks/native-sequence/confirmed-report.json.gz).
The [offline audit](benchmarks/native-sequence/validation.json) replayed the
development and original test scores. [Confirmation](benchmarks/native-sequence/confirmation-validation.json)
reproduced all 128 original workload scores before adding the new workloads.

## Task and registered comparison

The task used repeating 14-job cycles with directed setup costs, balanced across
independent, clustered, noisy spatial and sparse-cheap-transition families.
Every job appeared once and the return transition counted. The reported measure
was `1 - cost / original_cost` averaged over workloads and runs. Factory
throughput was outside the experiment.

The original scheduler started at job 0 and repeatedly chose the nearest
neighbor. The [earlier candidate study](setup-sequence-benchmark.md) used the
best of all starting jobs, so its percentages have a different reference.
Astra assembled JSON programs from swaps, relocations, reversals, sampling
strategies, acceptance rules and restarts. The host interpreted registered
primitives and kept the best valid cycle after exactly 256 evaluations per
program and workload. An exact dynamic-programming solver supplied the audit
reference outside the model's inputs.

Each inner run obtained two proposals in one model call. The historical
`AdaptiveLoop.learn(..., activate=True)` workflow investigated and compared
candidates, evaluated forward shadow, reviewed, adopted, verified and reopened
the active strategy. A rejected, invalid or rolled-back proposal would have
left the original scheduler in the measured outcome. Training, shadow and
verification each had 32 distinct workloads grouped into two balanced native
cases of 16. The inner minimum effect was 0.02.

The outer meta pass compared instruction strings by the performance of the
retained inner schedulers. It used eight draws per stage, grouped into two
native cases of four draws each, and a minimum effect of 0.005. The revision
prompt included only the first eight original-improver development runs.
Development cost **73 calls** across 24 original draws, one instruction-revision
call and 24 fresh draws for each of two revisions. The prompt requested a
2,400-character limit. Both responses exceeded it at 2,601 and 2,841 characters.
They satisfied the registered 3,000-character validator and were used unchanged.

Each primary arm then received 32 independent draws on fresh inner partitions.
All final systems were frozen before the unseen test workloads were scored.
The primary 95% interval used 10,000 crossed-bootstrap resamples, drawing model
indices independently by arm and sharing workload indices within each family.
It was conditional on one meta training run. The protocol had no control arm
matched on total compute and allowed no outcome-dependent stopping or sample
extension.

### Transport recovery deviation

Two requests timed out after 600 seconds with session-start events only.
Separate recorded amendments allowed one identical retry each before final
systems or scores existed. The [first retry](benchmarks/native-sequence/transport-recovery.json)
was for request 128 (`after_meta-21`) and completed in 49.2 seconds. The
[second](benchmarks/native-sequence/transport-recovery-2.json) was for request
169 (`ordinary-12`). Both failed receipts were retained.

The original ceiling was 169 attempts. The study used **171 attempts, 169
completed calls and two timeouts**. Each primary arm incurred one extra
attempt. Model usage for both failed requests remains unknown.

## Historical reproduction

Inspect the archived reports without making model calls. For implementation
details see the pinned [study runner](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/run_native_sequence_study.py),
[workflow](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/benchmark_native_sequence.py),
[recovery logic](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/resume_native_sequence.py),
[auditor](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/audit_native_sequence.py),
[confirmation evaluator](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/extend_native_confirmation.py),
[transfer check](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/check_native_development_transfer.py)
and [plotter](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/plot_native_sequence.py).

Any fresh experiment would require a separate checkout of historical revision
`398abfb4b79ac85446b50f497359d1fc09621f88`, fresh output directories, a C++17
compiler and separately authorized paid model access. The Codex CLI model alias
did not identify immutable weights. A rerun could produce different candidates
and charges. Use the archived source snapshots to identify the code actually
executed in each phase.

The later [meta-meta scheduling protocol](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/docs/meta-meta-sequence-protocol.md)
described a planned cascade. The historical revision supplied no completed
results for that cascade. The [recursive search study](recursive-search-benchmark.md)
measured a separate retrieval task.
