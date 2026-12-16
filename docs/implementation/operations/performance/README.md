# Runtime persistence qualification

[Operations plan](../README.md) · [E1](../graph.html#E1) · [E2](../graph.html#E2) · [E4](../graph.html#E4)

For the full AdaptiveLoop application including recovery, the next task
and operator inspection, see [application measurements](application.md).
For several passes in one uncompressed SQLite store, see the
[retained history check](retained.md).

## What changed

Every v1 state contains its issued actions and results. Every transition also contains its next state. A status check replayed every event and held the complete text of every growing state and transition until the operation returned. State validation also rebuilt the same typed references for multiple membership checks.

[The SQLite codec](../../../../src/librsi/runtime/sqlite.py) now reads event rows from a cursor and reuses the canonical documents of the immutable action and result objects within one operation. It keeps one serialized state so the adjacent transition can embed it. The shared record builder still chooses all fields, historical defaults and metadata. Only internally encoded JSON values can enter the joined object. No cache crosses an operation. [State validation](../../../../src/librsi/runtime/records.py) builds each reference set once, [submission](../../../../src/librsi/runtime/engine.py) reuses the incoming references and [record references](../../../../src/librsi/records.py) check all 64 lowercased ASCII hex digits in one full match.

The transaction still replays the authoritative events and checks every projection byte and root. An append rechecks every touched history after its last write. Exact retries preserve the current continuation. An old rounding refusal can replay as a stop and cannot authorize a new append. The schema, storage format and default compression setting are unchanged.

## Paired measurement

Run from a checkout with the pinned commit and a development install. The [measurement program](measure.py) uses temporary directories and writes a new report to standard output.

```sh
python -IB docs/implementation/operations/performance/measure.py > /tmp/runtime-comparison.json
```

The [recorded samples](runtime-pair.json) compare full commit `7239c3597fcf3160ccda9140d069887c50f53dbe` with that same archived source plus only the four files described above. The report includes SHA-256 digests of each replacement and the script. To reproduce the candidate after later changes, use the checkout that introduced this report. Both versions run with the same Python interpreter and SQLite build. The script checks the imported package location.

Each run reserves five tokens for each of 4 or 64 local measurements. Each result carries an offset, 16 integers and a five-token invoice. The larger workload also runs with optional storage compression. The four operations are measured separately.

| Operation | Work in the measured interval |
| --- | --- |
| Batch | Commit the prefix through the last request in a new store, leaving one reservation pending. |
| Append | Settle the last request on the existing handle, including the post-write check and commit. |
| Status | Call `RuntimeEngine.step(store.load("meter"))` on that handle. This includes verified replay of the full prefix. |
| Reopen | In a fresh interpreter, open the existing database with the default settings, resume the run and close. Imports and process startup are excluded. The OS page cache may be warm. |

Each phase alternates baseline-first and candidate-first pairs. Six pairs record elapsed and process CPU microseconds. Two separate pairs capture Python allocation peaks with `tracemalloc`. A separate replay profile counts `RecordRef.from_record` calls and sums the UTF-8 lengths of state and transition strings still held by the codec after encoding all projection rows. The profile runs outside timing. The script checks exact charges, status, event counts, final roots and whole-database SHA-256 across both versions and every reopen. A mismatch aborts the report.

### Observed on December 15, 2026

Medians on Linux x86-64 with Python 3.12.14, SQLite 3.53.1 and zlib 1.3.2. Each cell shows baseline → candidate. MB uses 1,000,000 bytes. The JSON reports median changes within pairs, which can differ from the ratio of the two column medians.

| Final events | Operation | Wall ms | CPU ms | Peak Python MB |
| --- | --- | ---: | ---: | ---: |
| 9 plain | Batch | 10.01 → 9.14 | 8.79 → 7.94 | 0.42 → 0.27 |
| 9 plain | Append | 8.49 → 8.26 | 7.50 → 7.24 | 0.34 → 0.26 |
| 9 plain | Status | 6.15 → 5.15 | 6.15 → 5.15 | 0.29 → 0.22 |
| 9 plain | Reopen | 8.00 → 7.02 | 7.92 → 6.99 | 0.32 → 0.25 |
| 129 plain | Batch | 585.69 → 223.64 | 580.78 → 217.98 | 28.18 → 3.54 |
| 129 plain | Append | 367.15 → 149.18 | 365.51 → 146.87 | 15.60 → 3.26 |
| 129 plain | Status | 345.95 → 123.24 | 345.84 → 123.09 | 15.07 → 2.85 |
| 129 plain | Reopen | 415.00 → 134.26 | 414.91 → 133.84 | 15.08 → 2.86 |
| 129 compressed | Batch | 575.54 → 257.67 | 572.42 → 254.61 | 28.19 → 3.47 |
| 129 compressed | Append | 424.59 → 209.96 | 423.13 → 208.54 | 15.62 → 3.20 |
| 129 compressed | Status | 375.23 → 154.58 | 375.21 → 154.54 | 15.08 → 2.79 |
| 129 compressed | Reopen | 390.58 → 151.19 | 390.40 → 151.19 | 15.08 → 2.80 |

The 129-event plain history retained 12,404,585 bytes of encoded projections at baseline and 92,845 bytes after the change. The independent replay probe counted 55,560 reference constructions before and 26,697 after. At nine events these figures were 91,261 → 6,927 bytes and 360 → 237 references. The short append showed little CPU change across pairs (median −0.4%). The long plain append showed a median −60.1% and the cold reopen −66.3%.

The 9-event and 129-event plain files occupied 208,896 and 13,049,856 bytes respectively. The compressed long file occupied 2,621,440 bytes with the same final state root. All versions matched the corresponding database digest. Compression saved space and cost extra CPU on the long candidate append. Increasing the action count 16-fold still increased plain file size about 62-fold and candidate status CPU about 24-fold.

## A settled AdaptiveLoop investigation

The [application probe](adaptive.py) uses the existing [integer strategy adapter, proposer and reviewer](../../../../tests/test_adaptive_loop.py) from the archived baseline. Run it with the same development install.

```sh
python -IB docs/implementation/operations/performance/adaptive.py > /tmp/adaptive-comparison.json
```

The [December 15 samples](adaptive-pair.json) use exactly the same four replacement files as the synthetic trial, from `5a2a161279c4fa90520f4f2fd464b54515ace700`. For each storage mode the baseline generates one disposable profile with two training cases, two shadow cases and activation enabled. This exercises the existing default verification policy. It reached a verified local strategy after 20 adapter calls, one proposal response and one independent review. The recorded calls array follows that order. These are deterministic host implementations. The example makes no claim of field effectiveness or external model use.

Both versions read the same settled profile. Each fresh process first opens and resumes all five SQLite histories, then separately opens the learning store and calls `AdaptiveLoop.history(limit=1)`. The second operation includes its own runtime reads and reconstruction of bound evidence. It follows a previous read in the same process, so this is a warm file access. Every reader returned identical terminal roots and strategy without another callback. The combined digest over profile contents stayed fixed within each arm. Freshly generated paths and timing metadata can change it on reruns.

Four alternating pairs measured elapsed and process CPU time. Two additional pairs measured Python allocations separately. These medians use the same units and baseline → candidate convention as above.

| Storage | Reader | Wall ms | CPU ms | Peak Python MB |
| --- | --- | ---: | ---: | ---: |
| Plain | Five runtime histories | 452.17 → 341.49 | 451.58 → 341.41 | 17.73 → 13.76 |
| Plain | Complete learning history | 1,520.75 → 1,328.59 | 1,506.04 → 1,317.82 | 56.84 → 56.84 |
| Compressed | Five runtime histories | 561.74 → 370.23 | 558.38 → 370.19 | 17.28 → 13.25 |
| Compressed | Complete learning history | 1,568.85 → 1,428.86 | 1,564.07 → 1,423.06 | 56.84 → 56.84 |

There were 32 events. The plain database occupied 20,123,648 bytes plus 8,500,343 bytes of artifacts. The existing [optional compression](../../../storage.md) reduced these to 2,293,760 and 846,239 bytes with matching state and result roots. These sizes exclude the profile index. Compression helps disk use here. Loading a complete learning record still expands those bytes, and its 56.84 MB allocation peak did not improve with the SQLite changes.

For an operational view, list bounded identifiers first and request full verified history for the selected pass. Avoid repeated full history loads on every status update. Keep the integrity checks on every evidence read, including expanded size limits. A [separate decoder comparison](decoder.md) measures the cost of the outer learning artifact and the effect of avoiding one redundant serialization. These timings exclude rendering, the additional Observatory integrity checks and application execution.

## Scope and limits

This comparison measures bounded local persistence with synthetic results. It excludes provider time, application callbacks and rendering. Allocation peaks exclude SQLite's native allocations and OS caches. Wall time on a shared machine can vary. Byte equality is specific to identical inputs and the same SQLite build. No timing threshold controls admission or release.

The v1 database still contains cumulative copies. Replaying long histories still reads the full prefix and holds the event and state objects. The retained projection text is bounded by one state, which itself grows. Maximum throughput under sustained contention, distributed recovery and production resource ceilings remain open. Measure real workload costs before selecting compression or changing retention.

## Focused integrity checks

[The new regressions](../../../../tests/test_runtime_projection_stream.py) compare every stored state and transition with the public serializer in both storage modes, including Unicode, JSON-shaped strings, distinct metadata on equal semantic actions, retry and cancellation. They verify earlier projections can be collected, reject malformed digests and incomplete or overlapping action sets, and inject same-root byte drift into an earlier row during a terminal write. The write rolls back, a second handle sees the outstanding retry with the exact five units already paid and a reopened handle can close it without spending more. New damage after the successful close invalidates both a fresh read and a reopened exact retry.

The following focused selectors additionally cover writer interruption in both WAL and rollback-journal modes, competing writes, historical billing, native reads, failed self-change restoration and ambiguous dispatch. Failed restoration leaves no authoritative snapshot. A restarted pilot retains a confirmed baseline and an unresolved issued call without dispatching it again. This evidence covers the persistence and recovery portions of E4. A stored cancellation alone cannot prove that a host callback stopped.

```sh
python -IB -m pytest -q -p no:cacheprovider \
  tests/test_runtime_projection_stream.py \
  tests/test_runtime_batch.py tests/test_runtime_concurrency.py tests/test_runtime_recovery.py \
  tests/test_block7_runtime_engine.py::test_retry_is_emitted_not_executed_and_duplicate_submission_is_a_noop \
  tests/test_block7_runtime_engine.py::test_exact_result_submission_remains_idempotent_after_terminal_state \
  tests/test_block7_runtime_engine.py::test_wrong_stale_terminal_and_prose_transitions_fail_closed \
  tests/test_block7_runtime_store.py::test_multi_pending_budget_trace_replays_and_resumes_without_overcommit \
  tests/test_block7_runtime_records.py::test_run_state_and_transition_reject_incomplete_materializations \
  tests/test_observe_native.py::test_live_runtime_replays_current_prefix_only_and_rejects_tampering \
  tests/test_observe_native.py::test_never_publishes_when_the_writer_advances_during_projection \
  tests/test_observe_native.py::test_wal_sidecars_never_read_a_stale_commit_or_create_new_files \
  tests/test_block17_self_change_governance.py::test_failed_rollback_never_claims_an_authoritative_state \
  tests/test_tuning_pilot_journal.py::test_uncertain_dispatch_survives_process_exit_without_another_callback
```

All 48 cases passed in three focused invocations. Additional authority and provider checks belong with their respective owner workflows.
