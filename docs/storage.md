# Local persistence and performance

For small profiles, either learning store continues to use JSON task bindings
and plain canonical artifact files. Large or long-lived profiles can opt into
the two features independently.

```python
from tempfile import TemporaryDirectory
from librsi import LocalLearningStore

with TemporaryDirectory() as directory:
    with LocalLearningStore(
        directory,
        profile_id="demo",
        initial_configuration={"width": 2},
        indexed=True,
        compress=True,
    ) as store:
        assert store.indexed
        first = store.active
    with LocalLearningStore(directory, profile_id="demo") as reopened:
        assert reopened.indexed and reopened.active == first
```

## Durability

Use a dedicated local directory with file and directory fsync support.
`LocalLearningStore` requires a single serialized owner.
`LocalConcurrentLearningStore` additionally fences ownership and pins serving
admissions while a learning pass runs. Their schema families remain distinct.

Each binding is published only after synchronizing the immutable file and the
directories containing it. A failed profile-directory sync must complete before
a later read or retry acknowledges the binding. For a retry after an interrupted
rename, the owner discards only the uncommitted temporary file of the specific
canonical artifact and recomputes its contents. A general `LocalArtifactStore`
does not claim ownership of other writers' temporary files.

An interruption can also leave a complete artifact before the profile binds it.
If a retry differs solely in the recorded wall and process CPU clocks of a
measurement or host action, the store preserves the original and writes a
separately identified envelope for the retry. Conflicting semantic data or
other metadata is rejected. Keep external side effects idempotent. No local
transaction can guarantee exactly-once remote execution.

## Atomic runtime updates

Pass one bounded workflow update to `persist_transitions(store, update.transitions)`.
With `SQLiteRuntimeStore`, a single transaction covers the entire update, even
when it spans several runs. Previous commitments survive a failed update.
Each new event must replay under the current rules. The store compares the
complete bytes of the touched histories with the expected trajectories before
commit. A duplicate at a prior position is safe only when its bytes match.
The return value is the current state of the last run in the update, or
`None` for an empty update.

An application that requires atomicity can check for it before issuing work.

~~~python
from librsi import AtomicRuntimeStore, RuntimeStore, Transition

def save_update(store: RuntimeStore, items: tuple[Transition, ...]):
    if not isinstance(store, AtomicRuntimeStore) or not store.supports_atomic_updates:
        raise RuntimeError("This operation needs an atomic runtime store")
    return store.append_batch(items)
~~~

The base `RuntimeStore` contract still works. On stores without the optional
extension, `persist_transitions` calls `append` in order and an error can leave
a committed prefix. A SQLite subclass overriding `append` must explicitly opt
into batches and apply its own checks to them. Use `append` directly for a
separate commit after every event.

Keep each update small. One SQLite writer holds the transaction for replay,
insertions and the final comparison. It reads each touched prefix once and
reads the resulting history once. Full state projections still grow with the
run. Commit before the next host call and use an idempotent host receipt for
recovery. A database rollback cannot undo a host operation.

## Optional compression

`compress=True` applies to new records in the learning stores and
`SQLiteRuntimeStore`. SQLite payloads retain the TEXT column with a versioned
prefix and base64 frame. Compressed artifacts use `.json.zlib` and a binary
frame. Records between 4 KiB and 64 MiB qualify when compression saves space
after allowing for encoding overhead. Other records stay plain. Decompression
is bounded by the recorded length and rejects missing or trailing data,
unknown versions, length mismatches and incorrect SHA-256 digests.

Reopen with either setting. Readers support mixed histories and compare
canonical record bytes after decoding. Earlier installations cannot read
the new compressed format. Store operations validate the full run and event
chain, then compare materialized state and transition bytes against canonical
replay. Byte reuse stays inside one operation. No trust in a claimed root
replaces validation on later reads.

## Optional task index

`indexed=True` enables a one-way migration for an existing profile or
initializes a new indexed profile. Back up the complete directory before
migrating a production profile. Existing passes, task admissions, feedback,
learning records and the current strategy remain available. The writer
validates the original records, commits and synchronizes the SQLite index,
then publishes the new profile reference. If interrupted beforehand, reopening
without the option uses the original bindings. A migration retry checks the
complete existing index against those bindings before reusing it.

Once published, the index reopens automatically even if `indexed` is omitted.
Older installations will reject the changed profile. Keep the SQLite files,
artifacts and profile together at their original location. Artifact URIs
contain absolute paths. Indexed tasks append a checked reference without
rewriting the profile. Task lookup uses an exact key. Learning preflight
excludes consumed roots before loading old artifacts. `feedback()` still
retrieves and validates the complete ordered feedback history on demand.
The index validates its schema, scope, checksums and total on open and
rejects unexpected writes by other SQLite owners.

## Reproducible local probe

Run `python benchmarks/storage.py --repeats 5 --tasks 400` in the environment
of the version under test. The script uses disposable profiles. It measures
process CPU time for appending nine transitions, opening a new connection
and resuming the full history, and pure in-memory replay separately. The
record payload is intentionally repetitive. A cold connection can still
benefit from the operating system's page cache.

In one shared Linux development run, both revisions and all encodings
returned the identical final state root.

| Runtime | Append median, ms | Cold resume median, ms | In-memory replay median, ms | SQLite bytes |
|---|---:|---:|---:|---:|
| 993129b | 858.4 | 201.8 | 2.8 | 2,084,864 |
| Updated plain | 456.2 | 96.9 | 3.3 | 2,084,864 |
| Updated compressed | 362.7 | 84.3 | 2.6 | 237,568 |

| Task store | First 20 median, ms | Last 20 median, ms | Profile bytes | Additional index bytes |
|---|---:|---:|---:|---:|
| 993129b | 5.1 | 16.8 | 233,933 | 0 |
| Updated embedded | 3.7 | 12.2 | 233,933 | 0 |
| Updated indexed | 3.6 | 3.2 | 1,322 | 393,216 |

Indexing trades additional disk space for stable task-write cost in this
probe. Results vary with hardware, workload and concurrent load. The
microbenchmark does not predict provider latency or throughput on production
data. See `tests/test_durable_storage.py` and `tests/test_task_index.py` for
fault injection, mixed formats and restart parity.
