# Independent check of the discovery comparisons

The seven registered studies reconcile with their retained measurements.
All 18 primary contrasts have a reported outcome. Four show a practical
gain against their designated comparator, six fall inside the registered
equivalence margins and eight remain inconclusive. No overall advantage
over direct adaptive search or return on recursive learning was established.

## What was independently checked

A separate reviewer reconstructed the scores and paired inference directly
from the retained observations. The [verification script](verify_discovery_outcomes.py)
uses Python's standard library and SciPy distributions. It does not import
the optimizer, benchmark implementations or their scoring code. It reads
the frozen inputs, checks every recorded source digest and recomputes
contrasts, power, intervals, resource use and schedule feasibility. It
never executes candidates or updates panel exposure. This is a second
implementation of the outcome analysis, using the same observations. It
cannot independently confirm a host clock or unrecorded activity.

Run both commands from the repository root with the locked dependencies.
Optimization flags that disable assertions are rejected.

```bash
python -B docs/implementation/verify_discovery_outcomes.py
python -B docs/implementation/verify_discovery_outcomes.py --public-regression
```

For the [retained output](discovery-outcomes.txt), both commands also used
`--check-environment --prior-wheel "$wheel"`. They exited 0. The first
option compares the installed version and RECORD inventory of each of
the four pinned package distributions. It requires the original build
environment. The second also checks the historical comparator wheel.
See the [prior-wheel recipe and test design](../discovery-studies.md).
Any printed interval is a paired difference with its lower and upper bounds.
The first hit count is for discovery or learning. A missing crossover
indicates insufficient evidence at the declared horizon and tariff.

| Evidence | SHA-256 |
| --- | --- |
| Registered protocol root | `3f2ca9992514aa9f3b76b42bef794beabb09b90fdf83ea3a0d1052d4ecd582a6` |
| Original [source inventory](../benchmarks/discovery/frozen.json) | `bdfe598f793be9ebf72ca7b3732024ed5ffb6136c9eb7adb64d5537927a4f1a8` |
| Original [manifest](../benchmarks/discovery/manifest.json) | `3090b8853a4042e9250e6371e56eee3de9aed065df00e1a19a5465ba1483d45d` |
| Candidate [source inventory](discovery-regression/frozen.json) | `c1505bdaba39747363090cf2fa12810312edaceea57b24d394ae4537dfad1000` |
| Candidate [manifest](discovery-regression/manifest.json) | `56d7e627f33a2d87e0f882e69b9dde466c2c2f319c9f1e0ffea271ea5a975ad7` |
| Independent script | `46c2e3d8634a3cebdc40877fdcfaed07e3f1daaff315ddfacf5e25d9aa970146` |
| Independent stdout | `098eb4894aa1bc3e2d60c12fd4d5ab27f1a0e1d629b7feea33159570a528affc` |

## Candidate regression on previously exposed inputs

The original study and the release checks address different versions.
The [post-study review](discovery-study-source/comparison.json) records
all 30 changed files in the 318-file study inventory, reasons and targeted
checks. The original bytes of the changed files are retained alongside the
review. Changes include tighter checks on research ancestry, offered scopes,
source permissions, deadlines, eligibility, route qualification and uncertainty.

The candidate was frozen separately and ran once in `public-regression`
mode. [All observations](discovery-regression/manifest.json),
[the scorecard](discovery-regression/summary.json), [the command log](discovery-regression-run.txt)
and [the version comparison](discovery-regression-comparison.json) are retained.
It used the public records exposed by the earlier study. It supplies no
additional independent sample. To recheck these observations, run

```bash
python -m benchmarks.discovery --check --output docs/implementation/discovery-regression --compare docs/benchmarks/discovery
```

Both versions executed 49 arms and 9,987 outer receipts. The comparison
flagged no increase in technical failures or decline larger than a domain's
practical margin. Four timing-dependent scores declined. The other 14
quality differences were zero.

| Discovery quality change from the registered execution | Qualification | Replication |
| --- | ---: | ---: |
| Numerical kernels | −0.00364 | −0.00453 |
| Software | −0.00223 | −0.00383 |

Aggregate billed arm time rose from 30.282 to 34.458 seconds. The self
study contributed 1.938 seconds of that increase. Its adaptive arm also
slowed from 1.738 to 2.020 seconds. A single run per version on shared
hardware cannot distinguish added implementation cost from host variability.
The quality regression threshold does not test cost equivalence. A latency or
cost claim would require repeated paired runs on controlled hardware.

The conclusions below concern the original registered execution. See
[the controlled scenarios](discovery-scenarios/README.md) for functional
observations. No customer or hosted-provider trial took place.

## Acceptance review

* **DSC-006 to 010**. The independent reviewer rebuilt the deterministic stratified partition, digests, final replicate substreams, arm order, paired entity IDs and grouped sample sizes. All phases were disjoint per study and no final evaluation changed the selected method. The reviewer checked pre-final invoice and choice commitments, comparator eligibility, development choices, matched gate results, full cap and time accounting, technical failures, and all protected final-panel thresholds. There were 49 arms, 9,987 outer receipts, 9,840 scored invocations, 384 additional nested historical trials, 163 paired assessment gates and 7,664 final-panel measurements. The reviewer observed no technical failure or timeout. Incorrect outputs, gate rejections and target misses remain present. Frozen adversarial checks include a null experiment recorded at 183/10,000 adjusted and 1,784/10,000 unadjusted. This review verifies the retained values and associated hashes. Separate tests exercise malformed releases, repeated exposure, leaked scores, planted regressions, revocation and failure handling.
* **DSC-070 to 076**. The reviewer recalculated ranking scores from judgments, prediction accuracy from token comparisons and executable-check status, numerical and software latency scores from timing samples, squared probability losses and calibration, target rates and grouped recovery counts. The independent reviewer checked every scheduled job, duration, machine conflict, precedence edge, makespan and lower-bound ratio against the input. All 676 schedules were feasible. The reviewer examined 7,152 generation records, including equal retained decisions and correctness in all 1,152 paired learner/direct test generations. Time and numerical-error observations remain host measurements. The records do not contain full images, raw clinical features or all numeric outputs. Correctness, proposals and checks are retained for research streams, while raw predicted digit labels are omitted.
* **DSC-082 to 084**. All seven archives reconcile. The independent reviewer reproduced 104 comparisons and 374 intervals including interactions, repeated-seed grouping, early and late generations, comparator target changes, net value at 1, 32 and 512 uses, service and setup charges, cost per verified hit and crossover. Qualification and replication use disjoint recorded entities and panel-specific seed streams. Both panels draw from the same populations and software environment and share the frozen training sample. These are prospective within-source comparisons.
* **DSC-085 and 086**. Recurrence and field support sit outside the measured outcome claim. The repository provides separate test nodes and adapters. The evidence explicitly records field work as unrun. Offline reconciliation was conducted without a provider, deployment, trial enrollment or paid calls. A later run on the same exposed inputs can support regression testing. A new generalization claim requires new panels.

## Comparability, costs and inference

The six application studies each compare incumbent, domain comparator, alternative, adaptive, grid and discovery. Retrieval adds seven ablations and negative controls. The separate research study compares the prior library, direct adaptive, transfer, frozen policy, learner and masked learner. Data splits, development access, final assignments and caps match within each study. One arm may spend less than another under equal limits. The available checkpoints show entry and cap with actual spend. This is limited evidence for an intermediate cost frontier.

Each arm observed its ceilings of 1,024 operations and 180 seconds. Local model inference was bounded by 2,048 calls per arm. The study recorded 1,657 total local inferences and 9,305 tokens. Total billed arm time was 30.281520789 seconds, aggregating all arms and including setup, history, selection, service and teardown. Nested history contributes once. No arm acquired paid or remote work. Wall time for the complete job is a distinct quantity. The net value assumes .01 quality units per elapsed second and conditions on the single observed setup cost. A supported break-even horizon is scenario-dependent and does not establish commercial return.

The reviewer recomputed planned power using noncentral F, equivalent to the squared noncentral t for the two-sided Student rule. Power ranged from .8112 to .8856 for the declared assumptions. The independent unit is an entity, averaging repeated seeds within it. There were 40 groups per application panel and 32 streams per research regime per panel. The primary family uses .05/18 and the secondary family .05/1,872. Student intervals are model-based. Discrete outcomes, related files, families of functions and unknown person or writer identities limit the independence approximation. Planning power is conditional on the declared variance and one-margin distance beyond the boundary. It cannot guarantee precise realized estimates. Constant paired differences were left inconclusive.

## What the estimates support

Four primary estimates exceeded the practical threshold. Six were inside equivalence margins. Eight were inconclusive, including six zero-variance comparisons. None supported practical harm under the registered decision boundaries. Several operational tradeoffs remain large.

* **Scheduling**. Both wins belong to the retained incumbent. It outperformed a particular bounded beam implementation. The beam solver was feasible on every replication item but hit the .80 quality threshold on none. No scheduling proposal passed the local gate.
* **Software**. The same cache was selected by direct adaptive search and available to the alternative. The warm-workload improvement over the released method coexists with worse first-touch p95, from 781 to 1,493 ns in qualification and 691 to 1,642 ns in replication. Peak traced allocation rose on replication. Neither software nor scheduling supported a crossover against direct adaptive search. Both showed one-use crossover against the designated primary comparator under the stated tariff.
* **Research learner**. Development scored .8333 against .9167 for the direct approach. The gate declined the change and retained adaptive. Additional setup cost was about .1457 seconds per arm. There was no target difference on either panel in any regime. The matched full and masked gates do not reveal the deployment effect of an unaccepted policy. Recovery after demand returns to its earlier regime does not by itself demonstrate adaptation.
* **Retrieval**. All ablations retained the same base method. No isolated benefit is identified. There were zero unseen-subject queries in qualification and one in replication. Authored cross-references are incomplete relevance labels.
* **Local completion**. Replication lost eight target hits and gained one against the tuned comparator. The .33 equivalence margin admits substantial loss. The fitted local token model and compilation check do not establish performance of larger hosted models.
* **Numerical kernels**. Replication showed a small negative effect with interval entirely below zero, inside the .10 registered margin. The comparison uses timed batches of repeated values within a restricted numerical domain. It does not establish broad kernel equivalence.
* **Prediction**. Replication lost nine target hits across three repeated seeds for each of three entities. The uncertainty interval allows substantial loss. Calibration and subgroup performance worsened. This evidence does not justify clinical use.

## Attribution and redistribution

Job-shop-lib 1.7.2 data include the MIT license and instance metadata, and decompressed data agree with the recorded digest. The dependency names match the pinned lockfile. The documentation attributes SciPy, scikit-learn and NumPy, cites the packaging license and identifies the CC BY 4.0 UCI sources, authors and transformations. Derived evidence uses opaque identifiers, token digests, probability vectors and schedules. It does not redistribute original source modules, medical measurements or digit images. This review concerns the evidence bundle and is not legal certification for another deployment.
