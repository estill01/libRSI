# Observe an existing libRSI workspace

Choose the smallest local directory containing the work you want to show.
Use `librsi observe --read-only --watch /path/to/profile` to inspect that directory from
the Observatory. The producer can keep using its existing libRSI APIs.
Observation grants no permission to run an evaluator, change a budget,
resume a worker or activate a configuration.

For a learning application, select the directory containing the original
profile and runtime. The [start-to-finish learning guide](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/learning.md)
explains pass lineage, scoring, governance, private defaults and optional
operator-approved labels. [Session decisions](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/sessions.md)
cover proposals, acquisition, costs and the direct audit.

## Poll from Python

```python
from pathlib import Path
from librsi.observatory.native import Native

observer = Native(Path("/path/to/profile"))
inventory = observer.view()
for warning in inventory["issues"]:
    print(warning)
for item in inventory["journals"]:
    try:
        record = observer.read(item["id"])
    except ValueError:
        # The file may be changing. Refresh the inventory at the next poll.
        continue
    print(record["title"], record["state"], record["usage"])
    for event in record["events"]:
        print(event["seq"], event["title"], event["detail"])
```

Poll `view()` for the current inventory. An opaque ID is stable across restarts
at the same location. Only the operator supplies a path. A caller can select
an ID from this inventory. Compare `revision` with the last successful read to
avoid repeating replay. Any committed change in that file can change the
revision, including a change to another run. Discard stale results when a
journal disappears or fails validation. A revision is a change detector,
separate from the integrity checks on the records.

An inventory entry marked `available` is a candidate for inspection. Its
`steps` counts indexed entries, including a single saved checkpoint for an
investigation. Learning passes report a null count until projection. A successful `read(id)` validates the underlying record and
expands it for display. The resulting `steps` is the number of timeline
entries. Use `read(id, through=3)` to inspect the first three entries of a
timeline with at least three steps. Its `seq` gives the playback position.
Later charges, decisions and outcome labels stay out of the prefix. Compare
revisions before stepping through a live source. The observer keeps no
independent archive.

## What a record establishes

| Source | Evidence visible to the observer | Interpretation |
| --- | --- | --- |
| `profile.json` and `runtime.sqlite` | AdaptiveLoop inputs, prior feedback, candidate scores, gates, application and restoration | One logical pass. Nested runtime bills overlap. A saved change is historical. |
| `runtime.sqlite` or `runtime.sqlite3` | Validated transition replay, pending action counts, failure types and recorded charges | Each transition shows one committed prefix. A completed run alone says nothing about measured improvement. |
| `sessions.sqlite` | Account checkpoint, receipt statuses, allocations, outstanding holds and invoices | Receipts show the latest state of each action in reservation order. A cancelled session may still owe charges for dispatched work. The saved clock can differ from today's authority. |
| `investigations.sqlite` | Request and ledger checks, retained measurement digests, proposal rewards, primary metric comparisons and host disposition | The timeline summarizes the retained checkpoint. A pending invoice can mean a running callback or an interrupted worker. Only the producer can reconcile it. |

An investigation's trial rewards and its qualification measurements describe
different questions. The latter show baseline and candidate means on the
recorded cases. An eligible recommendation can leave the baseline active.
Automatic approval, host verification and the configuration active at
completion have separate fields. Later deployments may have changed.
Missing labels mean that the source provides no corresponding claim.
The source clocks do not establish UTC event times, so `at` is null.

Session receipts and investigation summaries cannot reconstruct overwritten
states or the exact timing of callbacks. The observer checks the retained
evidence ledger when the split roster is available. Compact unfinished
checkpoints omit that roster. Counts can expose missing measurements,
but the observer cannot reconstruct every expected measurement key without
the original cases. These checks detect corruption within the available
evidence. They cannot authenticate a writer or repeat a scientific result.

## Scope and limits

Use a trusted local directory under your control. Select it only if viewers
may see aggregate measurements, usage and decisions. The adapter withholds
paths, raw IDs, host labels, prompts, payloads, session state, configuration
values, case data, error text and custom meter names. If you opt into
`--labels`, reviewed captions for visible records appear in the UI and
exports. Retain those captions to [match an export](observatory.md#check-a-download). An opaque local handle does
not replace access control. The adapter loads no application modules and
refuses runtime records requiring registered host record constructors.

The search covers the chosen directory, its `.librsi` child, and conventional
profiles named by 64 lowercase hexadecimal characters directly under either
directory or under `sessions`, `discovery` and `autonomous`. It also recognizes
`runs/<digest>/native` there. Select a more deeply nested profile directly.
Directory links and multiply linked or nonregular files are skipped.
Discovery stops at 512 entries per directory, 64 profile locations or 100
journals. The inventory reports `limited` when a search bound is reached.
Within a learning profile, pending precedes the newest readable passes by
native sequence. The [learning guide](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/learning.md#boundaries-and-failure-cases)
explains the bounded input scan, ordering warnings and older bookmarked passes.

The adapter opens an existing SQLite file in immutable, query-only mode.
It never creates or migrates the source, recovers an interrupted transaction
or writes SQLite sidecars. It checks the file generation before and after a
read and discards changed snapshots. An active rollback journal, WAL or
shared-memory sidecar makes that file unavailable. Retry after the writer
commits. For a persistent WAL, ask the owner for a consistent standalone
SQLite backup. Copying only the main file can omit committed work.

Runtime SQLite files can be up to 1 GiB. Each selected history or learning
pass still has a 64 MiB allowance, counting the larger of the stored and
expanded lengths of each record. Other databases retain a 64 MiB file
limit. See the [five-pass check](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/performance/retained.md).
The reader limits SQLite values and rows to 8 MiB, a timeline to 500
entries and an investigation to 4,096 measurements. Unsupported, busy, oversized or inconsistent sources
can raise `ValueError` without exposing private exception details. For larger
or custom workflows, publish authorized aggregates through the Observatory's
event interface from the producer.
