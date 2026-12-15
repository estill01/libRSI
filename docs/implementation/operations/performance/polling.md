# Verified live history polling

[Operational roadmap](../README.md) · [Implementation](../../../../src/librsi/observatory/journal.py) · [Tests](../../../../tests/test_observe_polling.py) · [Paired samples](polling-pair.json)

## What an overview row means

A validated row from `Observatory.history(mode="live")` carries the same cumulative `usage` snapshot as `read(id)` at that revision. Each reported meter replaces its previous value. Omitted meters retain their last confirmed amounts. An empty map means that no amount has been reported. The latest Connections routing checkpoint controls `unconfirmed_model_use`. A pending model request sets the flag even if the last confirmed cost was zero. Other events, including interruption or cancellation, cannot settle that request. A subsequent Connections receipt clears the flag. An unavailable history supplies neither charges nor a conclusion.

The row retains the total finding count and the last 16 finding or decision references. Earlier findings may have been superseded. Inspect the selected run at its event position for supporting evidence. Prefix reads compute their own totals and cannot inherit later charges from the overview.

## Verification and memory bounds

Each request opens its usual SQLite snapshot and checks the header, root and head seal. An unchanged head is only a candidate for reuse. Every sequence and every raw event body must still match the complete previously validated history in order, including observations absent from the displayed summary. Extra, missing or changed rows fail closed. A new head takes the ordinary full chain check. Submissions and detailed reads continue through the original validation path. No journal schema, identifier, stored bytes or ownership rules changed.

The cache belongs to one Journal instance and mode. A lock protects replacement and eviction. The SQLite reads and byte comparisons take place outside the lock. The only retained summaries are immutable bytes, and each caller receives a new document. There is no new file or background worker. A journal retains at most 200 summaries and 8 MiB of event and summary bytes. Large or evicted histories use full validation. The bound excludes Python object overhead, current requests and SQLite buffers. Checking the exact bytes still requires a linear scan.

## Local comparison on December 15, 2026

Run the [driver](polling.py) with the installed development environment and the pinned Git history.

```sh
python -IB docs/implementation/operations/performance/polling.py > /tmp/observatory-polling.json
```

The driver archives commit `10e201b9e7e79245100bfc8bd3743e4b7d5dc62b` and overlays only `observatory/journal.py` for the candidate. The recorded environment was Linux x86-64, Python 3.12.14 and SQLite 3.53.1. The baseline writer produces local synthetic meter observations and a pending model checkpoint. There is no model invocation. The read-only client measures the initial listing, the same request again, then a listing with one additional settlement. Both arms receive identical files. The update image is substituted between closed SQLite connections in an isolated copy.

Six alternating pairs measure process CPU and wall time. Two separate pairs measure peak Python allocations for each request. The repeated and changed request peaks exclude objects retained from the first poll. The program checks unchanged file contents, equality of the original response fields across versions, agreement of the new usage fields with the full journal and lossless cursor pagination. Generated run IDs and timestamps change across new experiments.

Each cell shows baseline → candidate medians. kB uses 1,000 bytes.

| Selected runs × events | Request | CPU ms | Wall ms | Peak Python kB |
| --- | --- | ---: | ---: | ---: |
| 1 × 8 | First | 0.81 → 0.87 | 0.82 → 0.88 | 16 → 21 |
| 1 × 8 | Unchanged | 0.45 → 0.33 | 0.45 → 0.33 | 16 → 12 |
| 1 × 8 | One changed | 0.41 → 0.44 | 0.41 → 0.45 | 16 → 21 |
| 24 × 48 | First | 15.97 → 16.68 | 15.97 → 16.69 | 146 → 742 |
| 24 × 48 | Unchanged | 15.05 → 2.12 | 15.05 → 2.13 | 146 → 158 |
| 24 × 48 | One changed | 15.45 → 2.76 | 15.46 → 2.76 | 146 → 183 |
| 100 × 6 | First | 8.60 → 9.82 | 8.62 → 9.83 | 246 → 556 |
| 100 × 6 | Unchanged | 8.56 → 3.50 | 8.56 → 3.50 | 246 → 294 |
| 100 × 6 | One changed | 8.52 → 3.58 | 8.52 → 3.59 | 246 → 297 |

The 24-run case retained 532,009 bytes and reduced median paired CPU for unchanged polls by 86%. With a single changed run the paired reduction was 82%. The 100-row first page retained 213,121 bytes and reduced unchanged CPU by 60%. Its eight older entries were retrieved separately using the last displayed cursor. The single-run case retained 3,142 bytes.

The first request pays for the new accounting and retained summaries. For 24 runs its peak Python allocation rose from 146 to 742 kB. A single changed eight-event run was about 0.04 ms slower in median CPU time. Large pages can evict entries before the next poll. This is evidence for repeated listing on a local host. It excludes network latency, rendering, native application readers and sustained production concurrency.

## Regression checks

Twelve focused cases passed. They cover identical-body reuse, altered and missing earlier evidence, extra positions, changed seals and headers, isolated return objects, bounded eviction, oversized histories, a concurrent WAL append, pending charges after restart, partial usage updates, controls and the read-only HTTP client.

```sh
python -IB -m pytest -q -p no:cacheprovider \
  tests/test_observe_polling.py \
  tests/test_observe_workspace.py::test_duplicate_concurrent_submission_restart_and_edit \
  tests/test_observe_workspace.py::test_interrupted_without_dispatch_or_mutating_read \
  tests/test_observe_workspace.py::test_pause_stop_and_retained_charges \
  tests/test_observe_workspace.py::test_cooperative_host_stop_and_missing_workspace \
  tests/test_observe_goals_models.py::test_overrun_preserves_account_and_actual_cost_after_pending_request \
  tests/test_observe_http.py::test_passive_views_and_control_scope
```
