# Why the first meta passes did not help

**Historical diagnosis from PR #47.** Six revised lexical-search policies
performed worse on both held-out partitions. A separate scheduling experiment
exposed a version-2 gate that could reject useful average improvements because
it counted ties as counterexamples. Correcting that gate could not reverse the
measured lexical losses.

Treat the [replay data, controls and receipts](benchmarks/meta-diagnosis/)
and their [SHA-256 manifest](benchmarks/meta-diagnosis/evidence-manifest.json)
as **read-only**. The [version identifiers](#follow-up-versioned-facade-correction)
had different meanings across implementations.

## Completed lexical-search experiments

The [formula replay](benchmarks/meta-diagnosis/search-replay.json) scored
saved formulas on the original development, shadow and previously reserved
verification queries without new model calls. Effects below are MRR@5 × 100
points relative to the default proposer at each depth.

| Candidate policy | Source model | Development effect | Shadow effect | Verification effect |
| --- | --- | ---: | ---: | ---: |
| Meta, candidate 1 | `gpt-6-astra`, high | −0.72 | −1.56 | −1.23 |
| Meta, candidate 2 | `gpt-6-astra`, high | −1.08 | −0.91 | −0.88 |
| Meta-meta, candidate 1 | `gpt-6-astra`, high | +1.07 | −1.30 | −0.99 |
| Meta-meta, candidate 2 | `gpt-6-astra`, high | +1.29 | −2.05 | −2.14 |
| Meta-meta-meta, candidate 1 | `gpt-6-astra`, high | +0.71 | −1.58 | −1.24 |
| Meta-meta-meta, candidate 2 | `gpt-6-astra`, high | +1.21 | −1.27 | −2.63 |

All six revisions lost on both held-out partitions. The selected meta-meta
candidate reached shadow and lost 2.05 points there. The best meta-meta-meta
training candidate gained 1.21 points with a conservative bound of 0.86,
below the required 1.00. Its subsequent replay showed poor transfer too.

The original Astra high-reasoning prompts produced familiar ranking formulas.
The revised instructions often fixed one development recipe. Across five
samples, the default policies selected 4, 5 and 5 distinct formula strings at
the three depths. Five revised policies each selected a single string. The
sixth selected two strings with identical mean scores. Different strings could
still produce equivalent rankings.

The experiment involved one corpus, four lexical variables, two formula slots,
one instruction revision per level and repeated feedback from fixed development
partitions. Extra instruction layers supplied little new evidence. The historical
`student-standard-error` comparison used mean ± one standard error across five
model draws on fixed queries. Its bound did not estimate uncertainty from new
queries. The replay's post-hoc bootstrap resampled queries conditional on those
five draws and provided no independent confirmation.

## Native controls

Four [model-free controls](benchmarks/meta-diagnosis/native-controls.json)
exercised the historical `AdaptiveLoop`, persisted strategies, reopening and
subsequent task use. They measured join-plan costs against an exact dynamic
programming reference.

| Controlled case | Model | Native result | Saved state and next task |
| --- | --- | --- | --- |
| Known improvement on all partitions | None | `verified` | Uses the improved strategy |
| Known worse strategy | None | `no-supported-revision` | Keeps the prior strategy |
| Gain appears only on training | None | `governance-rejected` | Keeps the prior strategy |
| Gain disappears at verification | None | `rolled-back` | Restores the prior strategy |

The first [setup attempt](benchmarks/meta-diagnosis/control-setup-attempt.json)
failed before experimentation because the harness supplied only one hypothesis.
Adding a second distinct reference configuration met the facade requirement.

## Ties and the investigation gate

The [candidate scheduling study](setup-sequence-benchmark.md) exposed a case
these controls missed. Its first ordinary proposal improved seven of 16
scoring workloads and tied nine, with zero losses. Mean cost reduction was
**5.06%**, with a one-standard-error lower bound of **3.38%**, above the 2%
minimum. The other proposal also had seven wins and nine ties, averaging 3.93%
with a 2.60% lower bound. Both stopped before comparison.

In the version-2 path of [PR #47's LearningHost](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/src/librsi/facade/learning_host.py),
strict improvements counted as `support`. All other cases, including exact
ties, counted as `counterexample`. A bounded linear update used the signs
in evidence-root order and clipped confidence after each item. Magnitudes
entered only later, once a branch had enough support to reach comparison.

The post-hoc [ordering diagnostic](benchmarks/meta-diagnosis/ordinary-gate-diagnosis.json)
tested every ordering of seven supports and nine counterexamples. Only 544 of
11,440 orderings yielded `supported`. Final confidence ranged from zero to
one for the same mean improvement. The counts describe possible orderings.
They do not estimate the probability of each outcome under actual evidence
hashes.

Two native scheduling passes proposed identical configurations with identical
scores but different hypothesis text and record identities. In the later pass
the 3.93% candidate reached selection and failed forward governance. The 5.06%
candidate again stopped earlier. Both passes kept the original planner.

### Isolating tie treatment

The [sparse controls](benchmarks/meta-diagnosis/sparse-tie-controls.json)
measured a join-cost reduction of 25% from four wins and 12 ties, with a
13.82% lower bound against a 1% minimum. Treating exact ties as neutral with
zero weight allowed that improvement through to verification.

| Control | Model | Training outcomes | Native result |
| --- | --- | --- | --- |
| Version-2 tie handling | None | 4 wins, 12 ties, 0 losses | `no-supported-revision` |
| Neutral ties, zero weight | None | 4 wins, 12 ties, 0 losses | `verified` |
| Neutral ties, worse candidate | None | 0 wins, 0 ties, 16 losses | `no-supported-revision` |
| Neutral ties, unchanged candidate | None | 0 wins, 16 ties, 0 losses | `no-supported-revision` |

The [first treatment attempt](benchmarks/meta-diagnosis/sparse-control-setup-attempt.json)
assigned neutral evidence weight one and failed validation. The corrected
treatment was an isolated control. It left the registered Astra experiment
unchanged and still had the limitations of sign-only evidence for mixed effects.

## Follow-up versioned facade correction

In **PR #47**, `learning_version: 3` gave exact ties zero weight. For
favorable scalar change `delta`, the weight of a nonzero effect was
`min(1, 2.5 * abs(delta) / sum(abs(delta)))` across the batch. With all
ties the weights were zero. The total possible confidence movement was at
most 0.5 from an initial 0.5, preventing mid-batch clipping from discarding
earlier evidence. Frozen version-2 and unversioned passes kept their original
mapping in that implementation.

This was a heuristic screen. A single nonzero observation could not establish
support, and mixed effects could still fail. Comparison, minimum effect,
forward shadow, review, adoption, verification and rollback remained separate.

The **multi-objective facade** also used the identifier `learning_version: 3`
for a different contract with stage-aware measurement. There, ties across all
objectives had zero weight, and non-ties had unit weight. The number alone
cannot identify compatible evidence semantics. Do not load or resume the
historical stores under another implementation.

## Completed scheduling studies and planned cascade

The [first scheduling study](setup-sequence-benchmark.md) let Astra interpret
a broad goal and assemble bounded search programs. It tested a frozen rejected
revision across 32 independent draws and 128 workloads, including a same-call
control. Neither adjusted comparison established a worthwhile gain.

The [native follow-up](native-sequence-benchmark.md) used the historical scalar
correction and Astra high reasoning at both levels. All 168 inner scheduler
changes were adopted and verified. On 512 unseen workloads, the ordinary
improver saved **15.94%**. Both instruction revisions were rejected. Reusing
the retained original improver saved **15.99%**, a difference of **+0.05
percentage points [−0.32, +0.42]** at 95%.

Forcing the training-selected revision in 32 fresh runs saved **15.52%**, an
exploratory **−0.41 points [−0.82, −0.02]** versus ordinary. Both revisions
also underperformed on transfer across 24 development systems per instruction.
The unrestricted exact solver saved 33.26%. The attainable gain within 256
evaluations and the effects of individual instruction clauses remained unknown.

The separate [meta-meta scheduling protocol](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/docs/meta-meta-sequence-protocol.md)
planned a deeper cascade. PR #47 supplied a [publication helper](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/scripts/install_meta_meta_results.py)
but no completed scheduling cascade results. The multi-level lexical results
above concerned a different task.

## Historical replay and cost

The pinned [lexical replay](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/diagnose_meta_search.py),
[native controls](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/check_meta_adoption.py),
[sparse controls](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/check_sparse_adoption.py)
and [scheduling audit](https://github.com/estill01/libRSI/blob/398abfb4b79ac85446b50f497359d1fc09621f88/examples/audit_setup_sequence.py)
describe the offline checks. Any replay should use a separate checkout of
historical revision `398abfb4b79ac85446b50f497359d1fc09621f88` and fresh
output directories. The lexical replay also required the SciFact archive.

The [task-selection pilot ledger](benchmarks/meta-diagnosis/pilot-ledger.json)
recorded 24 Astra/high and eight Luna/low attempts, 31 completed calls and
335,601 known input/output tokens. One Astra timeout had unknown usage.
These are the same pilots listed in the candidate study, separate from the
main search and scheduling costs. Luna appeared only in discarded calibration.
Dollar billing was unavailable. Fresh model calls can incur charges and require
separate authorization. Inspecting archived results requires no model calls.
