# libRSI implementation audit

[estill01/libRSI at 993129b2a8d4](https://github.com/estill01/libRSI/tree/993129b2a8d4509939cfa59d1d2c75cb25275ce8) · libRSI 0.3.0 · Python 3.12.14 · Linux

**Recommendation — keep the governed experiment loop and fix the decisions it makes before expanding recursion.** The most useful promise is that the next task will use a revision only after it earns adoption. I found three ways that promise can break down. Time spent scoring can change which candidate advances, a single timeout can strand a profile after application, and the lower-level verifier accepts evidence collected before application.

For current users, keep activation off for unattended serialized profiles until the timeout problem is resolved. For supervised use, retain the previous revision, provide separate verification cases, and ensure the verifier actually remeasures after application. The concurrent store keeps a separate serving snapshot during a pending pass. It shares the learning logic, so switching stores alone does not repair a stuck pass.

## Fix first

### 1. Measurement time changes a decision

**Reproduced in two end-to-end dry runs.** I held the task inputs, IDs, proposals, scores, policy and reviewer fixed. Only the adapter timing reported by the clock changed. The candidate reduced error on four tasks and tied on two. The other candidate lost on all six. Both runs had activation off.

| Recorded duration | Order of the six evidence updates | Final belief | Outcome |
|---|---|---|---|
| 1 ms | Two ties, four wins | 0.90, supported | Passed review, `activation-disabled` |
| 5 ms | Four wins, two ties | 0.60, weakened | `no-supported-revision` |

[LearningHost](https://github.com/estill01/libRSI/blob/993129b2a8d4509939cfa59d1d2c75cb25275ce8/src/librsi/facade/learning_host.py#L122-L133) includes timing in the measurement's identity-bearing value. The evidence cites those measurements and treats every tie as a full counterexample (lines 193–207). [InvestigationPolicy](https://github.com/estill01/libRSI/blob/993129b2a8d4509939cfa59d1d2c75cb25275ce8/src/librsi/investigation/policy.py#L141-L165) sorts by evidence hash. [LinearEvidenceAggregator](https://github.com/estill01/libRSI/blob/993129b2a8d4509939cfa59d1d2c75cb25275ce8/src/librsi/epistemics.py#L315-L363) uses an initial confidence of 0.5 for this batch and caps each ±0.2 update at 0 or 1. Four wins first hit the cap and lose part of their contribution. The support threshold is 0.75. Replaying already saved bytes is deterministic. Repeating an equivalent measurement can give a different answer.

**Change.** Move incidental timing to metadata and give unordered evidence batches an order-independent calculation, such as summing signed weights accurately and clipping once. Preserve chronological updates where order has meaning. Decide explicitly whether ties are neutral, counterevidence to a strict gain, or within a noise tolerance. Use one implementation for execution and reconstruction in `investigation/records.py:114–129`. Version the policy so historical records still replay under the original semantics.

**Acceptance test.** Vary the reported time, rename cases, and permute the six observations. Require identical eligibility and score for equivalent evidence. Separately check that changing actual scores still changes decisions and previously saved records still load.

### 2. One verification timeout leaves an applied revision pending across restart

**Reproduced with the serialized local store.** The adapter raised `TimeoutError` only on its first verification call. Offsets had changed from `[1]` to `[3, 4]`. Both the initial call and an exact retry after reopening raised “verifier infrastructure failures require a typed unavailable report”. The count stayed at one call. The pass remained pending and new ordinary work was blocked. No verified adoption was reported.

[LearningHost.verify](https://github.com/estill01/libRSI/blob/993129b2a8d4509939cfa59d1d2c75cb25275ce8/src/librsi/facade/learning_host.py#L343-L352) lets the exception escape. [recorded_action](https://github.com/estill01/libRSI/blob/993129b2a8d4509939cfa59d1d2c75cb25275ce8/src/librsi/facade/learning_workflows.py#L46-L84) saves a generic failure before submission. The application validator rejects that shape at `application/actions.py:395–402`. Retries retrieve the same immutable result.

**Change.** For a known adapter execution failure with an intact applied snapshot, use the existing `make_verification_result(..., operational_failure=...)` path so native rollback runs. Keep storage corruption, unknown effect state and process interruptions distinct. Validate the result shape before committing it to the reusable action cache. Provide a versioned reconciliation path for affected profiles that preserves the original evidence and verifies current state before rollback.

**Acceptance test.** Interrupt before and after saving the unavailable report and before and after rollback. Require one effective rollback, the prior snapshot, a recorded operational failure, and resumed task admission. If rollback itself fails, keep authority unresolved and report the recovery step. Run for both local stores.

### 3. An external verifier can reuse the winning pre-application trials

**Reproduced through the public application workflow.** I applied the selected snapshot unchanged, then supplied its original selection batch to `make_verification_result`. The workflow ended `verified` with the identical batch root and no new measurements. [ApplicationVerification](https://github.com/estill01/libRSI/blob/993129b2a8d4509939cfa59d1d2c75cb25275ce8/src/librsi/application/records.py#L377-L427) checks the receipt, snapshot, candidate request, risk policy and contract. The experiment itself need not cite the verification action. This finding concerns an external integration. The bundled adaptive host already measures again under a separate stage.

**Change.** Require fresh verification experiments to cite the application receipt and verification action in their immutable inputs. Recompute the binding on submission and replay. Treat simple reuse as a separate, explicitly named check if a host needs it. A reference proves linkage only. The host still owns the truth of the measurements.

**Acceptance test.** Reject the selection batch, a renamed pre-application batch without the receipt, and a batch for a previous application of the same snapshot. Accept a fresh correctly linked measurement and retain rollback on actual regression.

## Next reliability fixes

| Finding | Evidence and effect | Recommended change |
|---|---|---|
| Intake can start with an outdated quality floor | `intake/agent.py:208,352–361` checks the first floor and later compares only the target snapshot. A repeat collector returned 0.20 after 0.05 with the same snapshot. The service started a run at 0.05. Startup alone grants no application authority. | Fingerprint the selected metric, floor, baseline, constraints and guardrails separately from volatile facts. Revalidate at admission, including resumed prepared receipts. On drift, return an actionable replan result before creating a new run. |
| Interrupted artifact writes can block retries | Interrupting immediately before the rename in `local/artifacts.py:69–73` left a temporary file. Retrying the same task after reopening failed with “artifact temporary path is already occupied”. The serialized store syncs the profile file but lacks the concurrent store's artifact and directory syncs. I inferred the power-loss risk from code. I simulated an interrupted rename only. | Factor out the durable write sequence in `local/concurrent_learning.py:156–201`. Keep ownership rules explicit, verify existing canonical bytes, and handle only temporary files the writer owns. Reuse durability fault tests for both stores. |
| Valid feedback can be stranded | `facade/learning_inputs.py:140–159` takes the newest rows before checking distinctness. Four unused tasks with three unique payloads and a two-task budget raised a duplicate-payload exception because the last two inputs matched. No pass was created. | Select eligible distinct examples deterministically before applying the limit. Count skipped duplicates, protected held-out examples and invalid scoring identities separately. Preserve the holdout prohibition. Make insufficient eligible data observable without consuming the batch. |
| The default CI build is sensitive to packaging-tool drift | The CI utility build on this machine resolved Hatchling 1.33.0 and stopped at the first wheel checksum. Constraining the utility builder to 1.32.0 reproduced all three expected SHA-256 digests. | Pin the utility build backend in `.github/workflows/ci.yml:40–64` and share one verification command with local development. Keep exact checksum validation and the public wheel free of internal utilities. The environment draft already contains the working constraint. |

## Make comparisons more informative

The next two proposals change **policy choices**. The current implementation follows the specified conservative arithmetic. These improvements should be opt-in, recorded in the contract, and evaluated against the existing behavior.

**Support matched cases and comparable candidate groups.** The adaptive host runs both strategies on the same inputs. `comparison/policy.py:93–112` and `comparison/statistics.py:11–52` compute separate intervals and subtract opposite ends. For errors [4, 14, 24, 34] versus [1, 11, 21, 31], every task improved by 3. At the adaptive multiplier of 1, the current lower bound is −9.91. A paired calculation on these four differences yields 3. This small sample illustrates the effect of case difficulty. It cannot establish population performance. The recursive search example already does some pairing inside its adapter at `examples/recursive_search.py:213–221`.

Add an explicit paired mode for cases with verified matching IDs, workload and scorer revisions, seeds where applicable, and a defined missing-pair rule. Retain independent-sample evaluation where appropriate. Show sample size, individual deltas, win/tie/loss counts, effect bound, and threshold. A multiplier of one standard error is a policy parameter and carries no automatic 95% guarantee.

For cross-candidate ranking, the same contract currently permits different measured baselines. In a synthetic lower-is-better example with contract baseline 4, the policy ranked 10 → 6 ahead of 4 → 1 because the first improvement was larger. That can make sense for relative effects, but it can also select a worse final score. Let the host require a common evaluation cohort, share baseline measurements where valid, and flag baseline drift before ranking. Keep the chosen estimand visible.

**Make repeated checks and independent holdouts explicit.** `facade/learning.py:131–134` defaults verification to fresh executions of the shadow cases. This is useful for checking that application works. It adds no independent test cases. `facade/learning_inputs.py:155–179` checks both sets against training and past rounds, but an explicitly supplied verification set sharing one of two shadow cases still reached the proposer. The portable skill at `skills/librsi/SKILL.md:66–69` implies stronger separation. Offer explicit repeat and disjoint modes, handle partial overlap before any provider call, and support a host-provided grouping key for related examples. Preserve existing saved-pass replay.

## Cost and simplification

**Storage.** A clean wheel ran `examples/adaptive_strategy.py` with two training cases, two candidates and two shadow cases. It resumed, adopted offsets [3, 4], scored zero error on the next task and returned the same result on rerun. Five native runs and 32 transitions produced a 20,193,280-byte SQLite file and 8,546,102 bytes of artifact contents in this run. The largest artifact was the native result at about 6.9 MB.

| Independent, in-memory size experiment | Original bytes | zlib level 1 | Reduction |
|---|---:|---:|---:|
| 101 serialized SQLite payloads | 20,001,570 | 1,568,263 | 92.2% |
| 37 JSON artifacts | 8,546,102 | 829,273 | 90.3% |

Every payload decompressed to the original bytes. These are payload sizes from one toy run. They exclude database overhead and do not predict production latency. Start with optional versioned compression of large immutable records, with size bounds, exact decoded-byte checks and migration tests. Profile before a deeper storage redesign.

**CPU.** In that instrumented example, cProfile recorded 56.3 seconds in total, including 32.3 seconds cumulatively in record decoding and 29.3 seconds cumulatively in SQLite append. Those calls overlap. Fingerprinting alone occupied about 11 seconds of direct profiled time under instrumentation. Focus on `records.py:1268–1318` and `runtime/sqlite.py:228–355`. Measure cold resume, append and replay as separate workloads. Reuse validated bytes within an operation and retain checks for altered data between operations.

**Ordinary tasks.** In two 400-task disposable profiles the index grew from 12,756 bytes at task 20 to 232,317 bytes at task 400. The median process CPU cost of the last 20 writes rose from 4.8–6.8 ms to 15.0–23.4 ms. These are local observations under concurrent test load. `local/learning.py:117–199` repeatedly parses the profile, scans feedback and rewrites the complete index for one insertion. First reuse a single validated snapshot within the transaction. If longer-lived profiles are a target, move the mutable index and unused-feedback query to indexed storage, with restart and parity tests.

**API and documentation.** I counted 428 root exports. All 16 names in `librsi.expert` are also at the root. Preserve imports covered by the 0.2 compatibility fixtures. Stop expanding the root namespace, use subsystem imports for advanced features, and retire deprecated wrappers only through a documented migration. Consolidate duplicate evidence calculations and durable write logic first. Keep HTTP, MCP and providers optional. The current evidence gives no reason to delete them.

## What to build next

1. **Make the offline loop the first runnable example.** Show a baseline, explicit evaluation, independent review, restart and a new task in the README. Lead with `python examples/adaptive_strategy.py --data-dir <fresh-directory>` after installation. Put the quota-consuming recursive benchmark in a separate advanced section.
2. **Expose one compact decision report.** Project existing records into a read-only explanation with baseline and candidate scores, held-out overlap, uncertainty method, threshold, why the candidate stopped, whether the active pointer moved, and whether rollback completed. Separate operator evidence from proposer-safe feedback. Add a preflight estimate of case and provider calls and surface unknown costs explicitly.
3. **Measure the value of recursion before adding depth.** I verified all 18 manifest entries in `docs/benchmarks/recursive-search`, decoded the three native result records, and recomputed the means from the stored per-query reciprocal ranks and five observations per arm. This checks internal consistency of the retained data. It does not rerun model inference or independently label relevance.

| Reported pipeline | Recomputed mean MRR@5 × 100 | Interpretation |
|---|---:|---|
| Ordinary and meta | 62.311 | Same frozen samples, no meta adoption |
| Meta-meta | 61.509 | Same samples as its default, governance rejected the change |
| Meta-meta-meta | 61.874 | Same samples as its default, insufficient improvement |

The 123-turn study shows a useful rejection mechanism. It gives no evidence of a learned meta-policy gain in that run. I found no basis for attributing these results to the timing issue above. A stronger next study would compare a fixed baseline, ordinary proposals with matched total inference cost, the unchanged policy at each depth, and the proposed policy on new tasks. Predeclare a stopping rule. Report held-out quality per unit of effort, regressions, adoption and rollback rates across independent workloads. Defer more recursive levels, a built-in scheduler and additional transports until that experiment identifies a concrete need.

## Validation and reproduction

- **1,008 tests passed.** The repository's fast command ran 692 tests. Two disjoint slow selections using two workers per selection ran 48 and 268. No failures or skips. The fast run emitted 24 compatibility deprecation warnings and one MCP SDK warning. Review the token resource setting in `mcp/__main__.py:85` with the configured verifier before any future SDK major upgrade.
- **Static and package checks passed.** Ruff lint and formatting, mypy on 179 files, dependency checks, wheel and source build, MIT artifact audit, clean wheel install, both local examples and three CLI help paths. The installed adaptive demo also exercised adoption and replay.
- **Scope.** I reviewed the adaptive, comparison, investigation, application, intake and storage paths, integration boundaries, CI, and benchmark records. This was a targeted implementation review. I did not run the instrumented 90% coverage gate, other Python versions or live provider benchmarks. I made no source, test or dependency declaration changes.
- **Environment.** I used the existing checkout, an ignored `.venv`, editable dev dependencies and three CI utilities from `estill01/utils` at `a5659745a7cbcbb002b5f06051f6ed9826f721a7`. The saved draft pins the reviewed libRSI commit and contains installation and startup instructions. Publication and validation of a newly restored task remain separate.

### Repeat the audit probes

The companion [Python script](librsi_probes.py) reuses deterministic fixtures in this checkout. It creates disposable profiles and makes no provider calls. It prints the current behavior of the edge cases so it can be used again after fixes. A successful script exit alone does not certify that those defects are fixed.

```bash
cd /workspace/libRSI
source .venv/bin/activate
python /workspace/shared/librsi_probes.py --workflows --scaling --storage
```

Omit the flags for just the shorter checks. The timing probe replaces only the elapsed-time reading. The artifact interruption probe simulates a stop at the file rename. The timeout probe attempts an actual application in a temporary profile. All scoring is local. The storage and CPU figures will vary with the machine and the recorded timings.

