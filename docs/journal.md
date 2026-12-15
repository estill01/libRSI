# Persistent native comparisons

`RSI.open(directory).improve(...)` uses a SQLite journal in that directory.
Use a local filesystem that supports SQLite transactions and file locking.
One writer owns each target while the comparison runs. A separate reader
can see completed results through `history()`. To resume, supply the same
request, versions and run ID. A completed request replays its result.

## Optional local write-ahead log

For profiles with many short measurements, SQLite write-ahead logging
(WAL) can reduce the time spent synchronizing each commit. Use a current
SQLite build with WAL support on a local filesystem with reliable locks,
shared memory and disk synchronization. Keep all processes on one host.
Avoid network mounts. Long-lived readers can delay checkpoints and grow
the log, so monitor available disk space.

**Stop every profile user and back up the entire profile before changing
modes.** Close readers, writers, services and workers, including older
installations. Copy the whole directory offline, including any
`investigations.sqlite-wal`, `investigations.sqlite-shm` and `-journal`
files alongside their databases. A committed transaction may exist only
in the log after a crash. Never discard sidecars manually. Restore the
complete offline copy together at its original location. SQLite's backup
API captures a single database snapshot, which cannot by itself restore
the other profile databases and files. Reconcile external effects before
resuming work from an older snapshot.

With the profile idle, select a mode once.

```python
from librsi.autonomous import RSI

client = RSI.open("local-profile")
mode = client.configure_journal("wal")
```

The method initializes an empty investigation database if needed and
returns the verified mode. SQLite persists the setting for
`investigations.sqlite` across clients and restarts. Ordinary profiles
keep SQLite's default rollback journal. To switch back, repeat the
offline preparation and call `client.configure_journal("delete")`.
Here `delete` selects SQLite's rollback journal and preserves the records.
Configuration can fail while a target owner is between transactions or
a reader holds a snapshot. Close all users and retry.

In WAL mode the library checks for at least `synchronous=FULL` on every
investigation database connection, including recovery and reconciliation.
Target leases, callback authorization and result commits stay separate.
The mode leaves other databases unchanged and can be combined with
compact checkpoints. A storage device that ignores sync requests can
still lose acknowledged writes.

## Checkpoints and recovery

Before a new case executes, the writer charges one native compute unit
and commits the outstanding attempt. A successful case commits the
measurement and current resource ledger together, clearing that attempt.
The run body includes split fingerprints, comparison seals and exposures.
For 64 or more cases across the request, the writer keeps one
canonical encoding of that evidence in memory. A new reservation, seal
or exposure invalidates the encoding. Each save still serializes the other
fields and hashes the complete UTF-8 body.
Reopening verifies the run digest and rebuilds the evidence ledger. Each
reused measurement is checked against the run, observation key and value.

If the callback raises and the final checkpoint succeeds, a retry retains
the recorded charges and may need to repeat that case. If the process
disappears between authorization and commit, reopening the request raises
`librsi.autonomous.UnresolvedMeasurement` before another callback runs.
This includes an exit just before the host starts work. Earlier versions
reject the pending ledger. Keep using the upgraded writer for recovery.

## Optional compact checkpoints

For a large roster, opt in when opening the profile.

```python
from librsi.autonomous import RSI

client = RSI.open("local-profile", compact_checkpoints=True)
```

The default remains a full evidence ledger in every run body. With this
option, an unfinished investigation can store a version 2 evidence record
containing seals, exposures and the digest of the **full** version 1
ledger. The split reservations stay in SQLite. On restart, supply exactly
the original request, including the cases and grouping rules. The reader
reconstructs the descriptors and validates the full evidence digest
before performing work. Additional split descriptors that cannot be
reconstructed from the request keep their full representation.

The option controls writes by this client. It leaves the request identity,
number of transactions, issuance checks and final result unchanged.
Current readers can resume either format and switch on their next write.
Older readers reject unfinished version 2 runs. Completion writes full
version 1 evidence in the same transaction as the result. Avoid mixing
old and new installations while work remains outstanding.

This option affects investigation checkpoints, including nested replacement
runs. Separate monitoring tick records keep their own format. The writer
still hashes the full run body it stores. Large search histories or
resource ledgers can still dominate cost. The in-memory split descriptors
and complete final evidence still grow with the roster.

## Reconcile an interrupted case

The error carries the run ID, stage, measurement key and operation ID.
Match them to trusted host and provider records. The measurement key
is the canonical digest of `[stage, configuration, case]`. The operation
ID identifies a single authorized attempt, including its ledger checkpoint.
Keep external operations idempotent and enforce spending limits at the
provider. A local transaction alone cannot establish whether a remote
request executed.

If a trusted receipt confirms one additional model call, seven tokens
and a cost of $0.125 with no other charges, the host can settle it as follows.
Here `pending` is the caught exception and `target` is the original target.

```python
client.reconcile_measurement(
    target,
    pending.run_id,
    operation_id=pending.operation_id,
    additional_usage={"model_calls": 1, "tokens": 7, "cost_usd": 0.125},
)
```

Report all usage missing from the checkpoint. The initial compute unit
and native evaluation authorization are already included. Other accepted
meters are `compute_units`, `evaluations` and peak `memory_mb`. Supply
`{}` only when no extra usage occurred. If the invoice is unknown, leave
the attempt unresolved. The library trusts the host's attestation.

An identical receipt is idempotent. A conflicting one fails. An actual
overrun is recorded and revokes further spending before `BudgetExceeded`
is raised. Reconciliation supplies no observation and grants no publishing
authority. Retry the same request after settlement. Repeating the case
requires fresh compute allowance and the original lifecycle head must
still be eligible. A result committed before the process died is reused.

## Monitoring and selector callbacks

The exception identifies the receipt to submit. All three methods take
the original target as their first argument and require the keyword
arguments `operation_id` and `additional_usage`. Use the caught error's
operation ID. A host that calls `maintain` can also receive an exception
from a nested replacement investigation.

| Exception from `librsi.autonomous` | Second argument | Method | What happens on resubmission |
| --- | --- | --- | --- |
| `UnresolvedMonitoring` | `pending.tick_id` | `client.reconcile_monitoring` | Repeat the missing observation only within the remaining tick budget and against the original lifecycle head. |
| `UnresolvedMeasurement` | `pending.run_id` | `client.reconcile_measurement` | Retry the case or abandon the interrupted selector comparison when `stage` is `recursion`. |
| `UnresolvedEvaluation` | `pending.run_id` | `client.reconcile_selector` | Retain the incumbent and abandon the interrupted contextual selector comparison. |

Catch `UnresolvedMonitoring` before its parent `UnresolvedMeasurement`.
A monitoring key binds the tracked or reference role, configuration and
case. The tick ID binds the target revision, objective, calibration and
complete monitoring policy. Contextual selector receipts accept the same
meters except `evaluations`, which the comparison protocol owns.

The library can account for the native compute authorization and what
the host reports. Keep separate records for external calls made by
proposal strategies, for side effects and for work outside these callbacks.

### Upgrading with pending work

Check provider records before restarting an investigation interrupted
under an earlier writer. Older native cases, ordinary selector trials
and monitoring callbacks may lack an outstanding operation ID. The new
reader cannot reconstruct an unrecorded external charge. If a prior
invoice remains uncertain, leave the work stopped.

Previously issued contextual selector IDs remain valid. An
`UnresolvedEvaluation` with `precharged=True` guarantees that the native
compute unit was saved. With `precharged=False`, an old checkpoint may
already include that unit after a Python exception or omit it after a
process exit. Verify the saved totals against host records and include
only missing usage. Keep the upgraded writer in place through settlement
and resubmission.

## Reproduce the cache comparison

From a checkout with the project installed, run the [paired
benchmark](../benchmarks/journal.py) in a dedicated process.

```sh
python -m benchmarks.journal --cases 8 32 128 300 --pairs 2
```

For each size, two configurations run on separate development and
qualification groups, with one callback per case and configuration.
Each pair uses two fresh temporary profiles and alternates writer order.
The control switches only the body encoder to the earlier implementation.
Both paths count the UTF-8 bytes of every run body. Each sample checks
qualification, sample count, compute charges, stored body and root and a
second open with no repeated callback. The timer covers `improve` including
instrumentation, after one warm-up and before replay checks.

Local Linux runs with Python 3.12.14 and SQLite 3.53.1 gave these means
across two samples per writer. Times are milliseconds per comparison.
Both writers in the [post-authorization measurements](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/evidence/journal-issuance.json)
commit authorization before each case.

| Cases per split | Saves | Control CPU | Current CPU | Control wall | Current wall | Current run bodies, MB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 72 | 62.0 | 60.6 | 134.0 | 140.2 | 0.50 |
| 32 | 264 | 219.6 | 183.6 | 459.7 | 421.4 | 4.40 |
| 128 | 1032 | 1376.8 | 736.5 | 2478.3 | 1762.8 | 57.05 |
| 300 | 2408 | 4717.9 | 1812.5 | 7427.8 | 4269.9 | 299.62 |

The earlier [cache comparison](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/evidence/journal-cache.json)
at [49b2f47](https://github.com/estill01/libRSI/tree/49b2f47)
predates durable case authorization. It used one fewer commit per case.
The two experiments were run separately, so their difference also includes
variation in machine load and I/O latency.

| Cases per split | Saves | Control CPU | Cached CPU | Control wall | Cached wall | Cached run bodies, MB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 40 | 40.4 | 37.3 | 86.3 | 83.0 | 0.28 |
| 32 | 136 | 120.9 | 97.6 | 258.9 | 231.8 | 2.26 |
| 128 | 520 | 643.3 | 355.1 | 1183.2 | 868.6 | 28.73 |
| 300 | 1208 | 2488.4 | 991.5 | 3852.9 | 2239.4 | 150.28 |

The eight-case cache comparison exercises the same encoder twice. The spread there
illustrates run-to-run noise. The larger trials save CPU on a cheap local
callback. Cumulative logical bytes remain approximately equal between
writers and grow quadratically for this workload. They count neither
physical device writes nor the final database size. Storage speed, workload,
callback cost and system load can change these timings substantially.

## Compare default and compact checkpoints

Use the same workload with the current default writer as the control.

```sh
python -m benchmarks.journal --cases 8 32 128 300 --pairs 2 --compact
```

The [paired compact records](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/evidence/journal-compact.json)
use the same environment, two samples per writer and reversed pair order.
Each pair checks equal evidence roots and equal checkpoint counts. The
benchmark verifies the requested format on every write and replays the
completed result through the default reader. Times are means in
milliseconds. MB counts cumulative logical run-body bytes in millions.

| Cases per split | Saves | Default CPU | Compact CPU | Default wall | Compact wall | Default MB | Compact MB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 72 | 79.9 | 55.9 | 156.6 | 136.6 | 0.50 | 0.26 |
| 32 | 264 | 186.9 | 162.8 | 407.0 | 369.6 | 4.40 | 0.98 |
| 128 | 1032 | 723.8 | 733.2 | 1583.3 | 1539.7 | 57.05 | 3.84 |
| 300 | 2408 | 1940.6 | 1478.4 | 4315.3 | 3598.6 | 299.62 | 8.98 |

Compact checkpoints reduced cumulative bytes at all four sizes. At 128
cases per split they used slightly more CPU. These short local comparisons
do not establish a reliable speedup for other workloads or storage systems.

## Process memory

The [separate Linux measurement](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/evidence/journal-memory.json)
used fresh Python 3.12.14 processes on `5bb2ff2`. Each process ran a
two-case warm-up and one full write and replay comparison. Two runs per
size and writer used reversed order. At 300 cases per split, peak resident
memory averaged 63,968 KiB for the default and 63,948 KiB for compact
checkpoints. All four processes rose 1,792 KiB above their warm-up high
water mark. This small sample suggests no meaningful memory advantage.
Shrinking stored bytes still requires the full input roster in memory.
The peak includes Python, dependencies, SQLite and receipt verification.
A previous high water mark can mask changes in smaller allocations.

To repeat on a trusted checkout, use the project environment with base
dependencies and the [measurement script](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/journal_memory.py).

```bash
work=$(mktemp -d)
git archive 5bb2ff2 -- src/librsi benchmarks/journal.py benchmarks/__init__.py pyproject.toml | tar -xf - -C "$work"
OPENBLAS_NUM_THREADS=1 LITELLM_LOCAL_MODEL_COST_MAP=True HF_HUB_OFFLINE=1 \
  python -IB docs/implementation/audit/journal_memory.py "$work"
```
