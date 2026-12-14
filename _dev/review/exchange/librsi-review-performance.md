# Independent runtime and shared learning review

## Measurement scope

Two local 0.3.0 wheels contain different revisions. The pre-discovery wheel SHA-256 begins 7f6b8738, the discovery release begins 86ff423a. All 298 Python modules from the latter matched the starting workspace. Full hashes and source snapshots are in `/tmp/rev-performance-sources.txt` and `/tmp/rev-performance-{prior,current,workspace}/`. Source line references below use the discovery wheel unless labeled patched.

Each entry below is median milliseconds of process CPU across three measured samples, after an uncounted warm-up, on CPU 4 with one thread, CPython 3.12, fresh SQLite files in /tmp, warm interpreter, and no external services. cProfile counts are separate runs. Raw wall and CPU pairs include sample -1 as warm-up. Filesystem and CPU contention varied. Small synthetic workloads isolate controller and storage costs. They cannot predict end-to-end speedup for remote model workloads. All examples use generated development data.

## High impact, batched catalog checks now implemented

An importing `Catalog.suggest` reloaded the entire issuer once per current import, even for consecutive identical queries. In `discovery/knowledge.py:143,191,309,333`, sharing and export called the same path. At 24 imports from one 24-row issuer, the original profile shows 24 issuer reads and 576 reconstructions in `discovery/_principles.py:66`. Isolating the patched `knowledge.py` on the same wheel yields one issuer read and 24 reconstructions. Each request continues checking current authority.

| Operation | 8 before / after | 16 before / after | 32 before / after |
|---|---:|---:|---:|
| Export | 26.87 / 3.69 | 113.23 / 6.96 | 425.68 / 12.89 |
| Import | 35.24 / 8.53 | 112.21 / 14.39 | 396.43 / 25.69 |
| Owner suggest | 3.39 / 3.09 | 6.45 / 5.91 | 11.58 / 10.64 |
| Recipient suggest | 26.36 / 4.02 | 104.65 / 7.88 | 380.33 / 13.55 |
| Repeat recipient suggest | 26.02 / 3.84 | 103.04 / 6.66 | 400.03 / 13.27 |

Patched `knowledge.py:37,189,388,406` checks one current snapshot per issuer and destination, propagates the shortest permitted lifetime through ancestry, and keeps live revocations, withdrawals, curation, protected cohorts and recipient order. No authorizations persist between operations. Work still depends on issuer size and includes ordering the finite grants. Separate issuers retain separate snapshots.

Six exchange tests and ten existing catalog tests passed with 99% branch-inclusive module coverage. The differential harness generated eight cyclic and mixed-lifetime graphs, then revoked, withdrew, advanced time and reread. Manifest commitments, eligible imports and suggestions matched the discovery wheel exactly in both snapshots. Output SHA-256 starts f76c555b. The code hash is in `/tmp/rev-performance-patch.sha256`.

## High impact for cheap evaluations, repeated whole-account serialization

A pure one-case census workflow evaluated a new candidate, independent confirmation and verification each round plus one audit. The identical 4, 8 and 16 round setups made 26, 50 and 98 local evaluator calls across modes. All subsequent operations, including retries and reopening, made zero additional evaluator calls. Each start includes publication of a report.

| API and mode | 4 rounds | 8 rounds | 16 rounds |
|---|---:|---:|---:|
| Prior Sessions.start | 294.94 | 739.97 | 2268.93 |
| Discovery wheel, base start | 268.22 | 704.46 | 2276.20 |
| DiscoverySpec enabled, start | 327.02 | 1089.16 | 3692.39 |
| Base / enabled status | 2.88 / 5.03 | 4.24 / 6.60 | 7.97 / 16.73 |
| Base / enabled report | 5.49 / 7.59 | 7.78 / 14.44 | 15.37 / 25.45 |
| Base / enabled start retry | 8.41 / 11.90 | 12.58 / 19.42 | 24.01 / 46.04 |
| Enabled replay | 5.61 | 10.24 | 20.38 |

At 16 rounds, base wall time was 2596 ms, enabled 4061 ms. Account JSON grew from 26 to 96 KB base and 32 to 147 KB enabled. The 12-round enabled profile shows 212 writes and 278 reads at `sessions/_session_db.py:130,194`, including 63 controller CAS calls at `sessions/store.py:261`. `identity.py:81` took about 55% of profiled cumulative time. Each write encodes the full body twice, once as a body, once in a keyed digest. These costs overlap. The base path looks similar across revisions. Discovery adds policy and evidence work, and the more expensive account is repeatedly checked.

A low-risk first change is reusing canonical body bytes to compute the same envelope digest. A longer-term improvement would split immutable, authenticated receipt and decision prefixes from mutable account state. Preserve atomic compare-and-swap, exact totals, approval and expiry checks, integrity verification and replay. `sessions/controller.py:192,437` uses `store.py:238,682` to materialize and freeze full snapshots even for status. A verified minimal view could improve frequent polling. Retain explicit full evidence reconciliation for replay.

## Medium impact, context-scoped lookup still scans history

`discovery/library.py:104,61` resolves one known root by enumerating all valid observations, including other contexts. `sqlite_knowledge.py:340` fetches all occurrences before Python filtering. A 64-row, two-context profile hit `_stored` 64 times and `records.py:1447` 128 times. Median current CPU for 16/64/128 stored observations was 14.68/57.67/76.33 ms for the first root and 14.60/56.32/66.76 ms repeated. The prior wheel had the same code and broad growth with 10.09/36.95/119.50 ms first lookup. Treat differences as timing variability. The underlying keyed lookup alone took 0.50/0.43/0.54 ms and does less work. Optimize with context and record-type indexes or a verified invalidation-aware projection. Calling raw get alone would bypass import visibility and transitive invalidation.

## Reproduction

Run from /workspace/libRSI. Source snapshots and profiles live outside the repository. The scripts create only local generated inputs. The last two scripts isolate the patched module and compare old and new observations.

```bash
taskset -c 4 .venv/bin/python -B /tmp/rev-performance-prepare.py
bash /tmp/rev-performance-run.sh current catalog time 8 16 32
bash /tmp/rev-performance-run.sh current catalog profile 24
bash /tmp/rev-performance-compute.sh
bash /tmp/rev-performance-run.sh prior library time 16 64 128
bash /tmp/rev-performance-run.sh current library time 16 64 128
bash /tmp/rev-performance-run.sh current library profile 64
bash /tmp/rev-performance-recheck.sh
bash /tmp/rev-performance-diff.sh
.venv/bin/python -B /tmp/rev-performance-stats.py
```

Raw samples are in `/tmp/rev-performance-{catalog,patched-catalog,current-base,prior-base,current-optin,current-library,prior-library}.jsonl`. Clean profiles include `/tmp/rev-performance-current-optin-12-start.txt` and `/tmp/rev-performance-{current,patched}-catalog-24-foreign.txt` with sibling .prof files. The summary `/tmp/rev-performance-stats.txt` lists CPU and wall medians. The generated snapshots and scratch measurements are local working artifacts.

## Session encoding follow-up

A targeted implementation in `sessions/_session_db.py:35,45,117,152` now encodes account and receipt bodies once per write and hashes their original keyed envelope. Reads still parse, canonically re-encode and verify every keyed value. The decoder produces native containers with string keys so these reads can use the native encoder directly. Encoder recursion or invalid-number errors fall back to the validated canonical implementation. The existing JSON parser depth limit still applies. The database schema and hash format are unchanged.

Comparing the same discovery wheel with only this module replaced gave the following medians in ms CPU. Microbenchmarks used 10 saves in the same SQLite transaction or 10 independent decoding and integrity checks of one 94,258-byte synthetic account. The public API uses normal durable transactions.

| Metric | Discovery wheel | Patched |
|---|---:|---:|
| 10 saves | 149.00 | 89.51 |
| 10 checked reads | 106.84 | 43.50 |
| 4 / 8 / 16 rounds, base start | 268 / 704 / 2276 | 225 / 548 / 1686 |
| 4 / 8 / 16 rounds, enabled start | 327 / 1089 / 3692 | 245 / 736 / 2752 |
| 16 rounds, enabled replay | 20.38 | 14.21 |
| 16 rounds, enabled status / report / retry | 16.73 / 25.45 / 46.04 | 12.73 / 22.05 / 41.64 |

At 16 rounds the public session CPU reduction was about 25% in both modes. The 12-round enabled profile retained 212 account writes and 63 controller CAS actions, with 12.1 million total function calls versus 20.1 million originally. The remaining cost of repeated snapshot freezing (`sessions/_account.py:123`) and growing accounts still merits follow-up. These isolated effects must not be added to improvements made concurrently in unrelated modules.

Bidirectional smoke checks wrote a four-round discovery session with each isolated version and opened, retried and replayed with the other version. Each reader performed zero evaluator calls. Both directions and both writers matched all 13 receipts, account, report and replay digests. This used fresh synthetic data only. Five new codec tests, existing session store tests and the discovery events test passed, 38 total. Statement and branch coverage for `_session_db.py` was 100%. Ruff and Mypy passed on the scoped modules.

```bash
bash /tmp/rev-performance-codec.sh
bash /tmp/rev-performance-roundtrip.sh
.venv/bin/python -B /tmp/rev-performance-stats.py
```

The isolated module hash is in `/tmp/rev-performance-codec.sha256`. Raw samples are in `/tmp/rev-performance-{coded-base,coded-optin,coded-codec,current-codec}.jsonl`. Writer and reader commitments are in `/tmp/rev-performance-{current-coded,coded-current}-{writer,reader}.txt`.
