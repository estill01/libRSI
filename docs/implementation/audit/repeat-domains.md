# Repeat the seven public Discovery comparisons

Use [repeat_domains.py](repeat_domains.py) when a source revision needs fresh execution on the [registered workloads](../../discovery-studies.md). This is a **public regression experiment**. The qualification and replication panels were already exposed. Repeating them measures another implementation on those cases. It provides no new population sample, field evidence or permission to deploy.

## Inputs

Use a trusted, complete Git archive of the candidate and the separately pinned comparator wheel. The runner checks the archive's commit ID, records its SHA-256, stages only the harness, library, project lock and public study files, and checks the historical manifest against its existing pin. Git archive metadata alone cannot authenticate an untrusted file. Preserve the commit and archive digest independently.

Use Linux and the frozen Python dependencies. The rehearsal used CPython 3.12.14 and uv 0.13.9. The commands assume the pinned wheels are already available in the local uv cache. Supply the cache location through `UV_CACHE_DIR` if needed. Start from the repository root.

~~~bash
set -eu
umask 077
work=$(mktemp -d)
revision=$(git rev-parse HEAD)
git archive --format=tar "$revision" > "$work/source.tar"
sha256sum "$work/source.tar"
mkdir "$work/lock" "$work/prior"
tar -xf "$work/source.tar" -C "$work/lock" pyproject.toml uv.lock
(
  cd "$work/lock"
  UV_PROJECT_ENVIRONMENT="$work/env" uv sync --frozen --offline --no-build \
    --no-dev --no-install-project --no-python-downloads --python 3.12.14 --link-mode copy
)
~~~

The earlier 0.3.0 wheel used for the digits comparator is distinct from other builds bearing the same version. To recreate it from the pinned commit with cached build dependencies, keep the owner-only umask during extraction and build.

~~~bash
git archive 8d0c0ab87867e1f2ef6771af6d8874c66f26814d -- \
  src/librsi pyproject.toml README.md LICENSE MANIFEST.in > "$work/prior.tar"
tar -xf "$work/prior.tar" -C "$work/prior"
(
  cd "$work/prior"
  SOURCE_DATE_EPOCH=1794458522 uv build --offline --no-python-downloads \
    --wheel --python 3.12.14
)
wheel="$work/prior/dist/librsi-0.3.0-py3-none-any.whl"
expected=7f6b8738886fdd7fdd4640c3708d2e82456b5c9d4b7370766f723ef0f1da7bd9
printf '%s  %s\n' "$expected" "$wheel" | sha256sum -c -
~~~

The local data consist of SciPy API links, masked calls from scikit-learn test files, NumPy validation vectors, dependency names and the pinned packaging implementation, MIT-licensed job-shop instances, Wine and Wisconsin observations, and handwritten digits. The masked-call model is fitted locally. The run allows zero remote model calls and zero paid spend. Each arm has the original cap of 1,024 charged operations and 180 elapsed seconds. Local timing results can change with hardware and contention. Record other machine activity and avoid competing CPU workloads.

## Run and retain

~~~bash
runner=docs/implementation/audit/repeat_domains.py
"$work/env/bin/python" -IB "$runner" --run \
  --source "$work/source.tar" --revision "$revision" \
  --prior-wheel "$wheel" --output "$work/result" > "$work/independent.json"
~~~

Use a new destination each time. The example assumes a successful exit and a separate copy of the source archive. Before measuring, the runner checks the complete registered design, source inventory, phase assignments, coverage of all inputs and historical wheel. The runner saves the raw observations, selected-arm locks, setup and execution invoices, controls, summary and manifest in `result/study/`. It keeps the command streams and `run.json` alongside that directory. Preserve the entire result directory, the independent report, and the separately printed SHA-256 of `run.json`. That digest binds the archive identity, observation manifest, execution, logs and resource measurements. It does not attest to the truth of the clock or any unobserved execution.

The 900-second launcher timeout applies to each subprocess. A nonzero exit can indicate a measured regression. Inspect the comparison and independent report. A decline beyond a registered practical margin or an increase in failures flags the corresponding target arm. An interrupted, blocked or inconsistent job has no verified complete report. Keep its directory and logs. There is no mid-experiment resume. Resolve the issue before initiating a separate, explicitly labeled repeat. Keep both results and disclose all attempts.

## Independently replay a result

Set `pin` from the independently retained digest. The check only reads the output files and the [pinned arithmetic checker](recheck_discovery.py). It requires SciPy. Its command does not fit models or run any candidate.

~~~bash
"$work/env/bin/python" -IB "$runner" --check "$pin" --output "$work/result" \
  > "$work/replayed.json"
cmp "$work/independent.json" "$work/replayed.json"
~~~

Review all 18 primary comparisons as signed effects under their prespecified practical margins. Inspect the 104 paired contrasts, including simpler alternatives, censoring, failures and setup costs. Treat equal realized effects with no observed variance as inconclusive under the registered rule. Examine stable, novel and reversal streams separately, with early and late measurements and the full history cost. A missing supported crossover means the data do not support a finite break-even horizon at the registered price. A declined learner describes the retained fallback. It does not identify what would have happened if the rejected policy had been deployed.

The repeated run uses measurement version 2. Recovery time now starts after loss of a previously verified target. It includes the final attempt even if recovery fails. The original records counted all final-generation time. Cross-version comparisons should use the retained scores and failure counts, keeping the two recovery definitions separate.


## Cost of the rehearsal

The first run on `7765e142ad96c84963b189b7b1c2576b760c251f` used a new archive and a fresh environment. The earlier benchmark remains unchanged. These figures are for capacity planning on a comparable Linux host.

| Step | Elapsed seconds | Child CPU seconds | Sampled peak RSS |
| --- | ---: | ---: | ---: |
| Freeze | 4.51 | 4.49 | 136 MiB |
| Measure seven domains | 37.31 | 35.25 | 443 MiB |
| Native replay and comparison | 3.96 | 3.94 | 155 MiB |

The measurements exclude environment setup, archive staging and the independent replay. The launcher samples Linux process group RSS at about 100 ms intervals. Short peaks can be missed and shared pages can be counted more than once. The output consumed about 2.6 MiB, the frozen environment about 695 MiB, and the Git archive about 69 MiB. Allow additional space for temporary files and the dependency cache.

The rehearsal reconciled 9,987 receipts across 49 arms, including 7,664 held-out observations. Total billed arm time was 28.626 seconds. Four primary comparisons showed practical benefit, six practical equivalence and eight insufficient evidence. The registered regression rule flagged none. In all six stream strata the learner was declined, the retained quality matched adaptive search and no finite crossover was supported. These numbers describe this rehearsal only. A later candidate needs its own receipt.

## First integrated build, 22ee979

The [first source archive](evidence/build-22ee979.json) at `22ee97920a222a16f22cd59336da5c565dc84d2d`
was measured after the rehearsal. The rehearsal record has SHA-256
`9892cd8c131571d122c956e3518748c5efc78416f8ea317d8fda3852cb009e04`.
The [candidate archive](evidence/domains-22ee979.zip) contains all 30 files from the new run,
including all seven arm logs, source and protocol snapshots, local inputs, checks, usage
and empty error streams. The prior wheel is an arm in the recursive workload.
The six application protocols have domain-specific comparators. The same public questions
were used throughout. Repeating them can expose a regression. It adds no new population sample.

For the exact first-build checker, use the complete checkout at
`d3fb39a`. In the latest checkout the same command verifies the follow-up below.
Use the locked Linux study environment.

~~~sh
"$work/env/bin/python" -IB docs/implementation/audit/replay_study.py
~~~

The [replay](replay_study.py) checks the outer archive, `run.json`
(`09a3340d5cb2274c2dcd9e340ea812a70942165969455a5479abf58570a6374f`), the source files,
checksums, statement of resources, assignments, locks, timing charges, failures and exclusions.
It repeats the [independent arithmetic](recheck_discovery.py), including the paired effects
and censored recovery costs. The [scorecard](evidence/domains-22ee979.json) matched exactly.
Across 49 arms there were 9,987 records with 7,664 held-out observations, no held-out
technical failures and no exclusions. All 122 arm summaries and 104 comparisons reconcile.
Arm time totaled 28.328 s. The run took 36.99 s elapsed and 34.93 child CPU seconds.
The sampled process group peaked at about 433 MiB. Freeze and native check took a
further 4.68 and 3.95 s respectively. These machine costs do not include deployment.

### What the comparator changes

The table gives target minus comparator in each workload's own score units. Intervals
account for the 18 registered primary comparisons, with correlated seeds grouped by entity.
The final column shows a separate **secondary** contrast on the same two panels against
direct adaptive search. Scores are not comparable across workloads.

Workload | Qualification vs designated comparator | Replication vs designated comparator | Finding on both | vs direct, qualification / replication
--- | ---: | ---: | --- | ---:
Local completion | −.025 [−.084, .034] | −.058 [−.165, .049] | Practical equivalence | 0 / 0
Numerical kernels | −.00416 [−.00499, −.00332] | −.00413 [−.00492, −.00334] | Practical equivalence | −.00017 / −.00013
Predictive models | .005 [−.106, .116] | −.060 [−.182, .061] | Insufficient | 0 / 0
Job scheduling | .257 [.210, .304] | .270 [.222, .318] | Benefit | 0 / 0
Retrieval | .055 [−.006, .117] | .027 [−.024, .079] | Practical equivalence | 0 / 0
Software | .214 [.206, .221] | .210 [.205, .216] | Benefit | −.00482 / −.00515
Recursive learner, each of three regimes | 0 [0, 0] | 0 [0, 0] | Insufficient | 0 / 0

The four positive primary results reflect two workloads. The scheduler kept the incumbent.
The software workload selected the same cache as direct search. The measured timing scores
favored direct search on this run even though the choices matched. Direct search used less
total billed time in every domain. No evidence here supports routinely adding a discovery
or recursion pass when a competent, inexpensive method is available.

The recursive arm spent 2.145 s against 1.823 s for adaptive search. Its historical work
included 96 trials. It declined the revision and therefore matched adaptive correctness
in all six held-out comparisons. A constant effect offers no information on variation in a
different population. It does not estimate the value of a revision that passed the gates.

### Independent check of the recursive scores

[Reconstructed labels](evidence/digits-22ee979.json.gz) are a derived artifact. The recorded
attempts contain aggregate probe scores and correctness flags. The replay reads the
checksum-pinned UCI table in scikit-learn 1.10.0 as CSV. It recreates content groups,
training order, calibration images, regime shifts and seeds. It uses scalar distances
and first-neighbor tie breaking, with no imports from libRSI, the benchmark or the original
classifier. It checks each attempted method on all six probes, the proposed method on a
separate image, any fallback and the resulting method on the next image.

All 2,384 observed streams agreed over 7,152 generations, including development and audit.
Every reconstructed row carries the matching observation digest. `gate` and `downstream`
store the predicted and expected digit in that order. These calculations support the
recorded answers. They cannot establish how an unobserved process executed, reproduce
timings or certify every external input. No additional trial was counted as an independent
replication.

## Follow-up after the session and journal changes

The [267148e build](build.md) used the same assignments, seed, prior wheel and budgets.
The [complete run](evidence/domains-267148e.zip) has `run.json` SHA-256
`08b67f6e71f85fe1c309e6334e8abdeda3e28403c925c09ff3f6bdda7429cd48`. The [new scorecard](evidence/domains-267148e.json)
again reconciles 9,987 records, including 7,664 held-out measurements, 104 comparisons and
no missing arms or held-out technical failures. The [new label reconstruction](evidence/digits-267148e.json.gz)
agrees in all 2,384 streams with the first reconstruction after removing the differing timing-dependent
receipt digests. No additional units of independent evidence are claimed.

Only the time-based primary differences changed. The numerical kernel differences were
−.0065 [−.0196, .0066] and −.0031 [−.0060, −.0002]. For software they were
.2204 [.2118, .2290] and .2173 [.2127, .2219]. Against direct adaptive search
the software differences were only .00092 and −.00043, changing sign across panels.
All 18 primary classifications match the first build. All seven targets cost more than
direct search. The recursive arm again declined, billing 1.980 s versus 1.896 s for direct.
The difference between the two runs illustrates why single-machine timing differences
should not determine an adoption decision on another host.

The follow-up billed 28.444 s across arms and took 37.43 s elapsed, 35.48 child CPU seconds
and about 434 MiB sampled peak RSS for the measurement step. Native freeze and checking took
4.57 and 4.48 s respectively. Run `python -IB docs/implementation/audit/replay_study.py`
for the checksum, effect and prediction checks without executing the workloads.

For elapsed-time payback on cold and warm operations, and checking both
historical builds independently of later working files, see
[software timing](software-timing.md). The replay now reconstructs all 18
quality and failure changes against the original release.
