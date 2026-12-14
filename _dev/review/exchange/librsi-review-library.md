# Native DiscoveryLibrary read review

## Finding and fix

The original `DiscoveryLibrary.get` rebuilt history for every lookup. `SQLiteKnowledgeStore.query` enumerated all occurrence IDs, ran one joined query per ID, decoded each record, checked its projections and constructed a `StoredKnowledge`. The latter reserialized and reconstructed the same record to prove its round-trip identity. A 64-row profile showed 128 full decoder calls. A bare keyed lookup would miss foreign grant receipts, invalidations, duplicate and invalid occurrences, and corruption elsewhere in the store.

The implementation in `src/librsi/discovery/library.py:61–116` uses a narrower read only for the exact native SQLite class. Other stores, including subclasses that implement filtering, retain their normal query. Each read checks all rows in one ordered join at `src/librsi/sqlite_knowledge.py:259–304`. Every row still passes root, type, schema, evidence, auxiliary projection and validity checks. For a native observation where serializing the validated result is byte-for-byte identical to the source, the first decode has already proved the round trip. The reader also checks the source run and timestamp. Legacy representations and other record types retain the full ordinary reconstruction. Import grants, typed evidence dependencies, provenance, order and inclusion of invalid rows for diagnostics use the existing history logic.

One bounded decoder is scoped to the operation. No decoded rows, IDs, decisions, knowledge grants, context snapshots, paths or connection identities are reused across reads. Public methods, persisted bytes and SQLite schema are unchanged. The patch affects the established library only. It does not affect Catalog, session controllers or exchange.

## Measurements

Median process CPU milliseconds over six samples per cell on one CPU with CPython 3.12 and new temporary databases. The same baseline package was used in both cases. Only the two files above were replaced. Each timing run registered N observations across two alternating contexts, checked the raw store, read the earliest owner entry twice, inspected the owner history, invalidated that entry, and confirmed it could no longer be read. Two passes reversed implementation order, each with one discarded warm-up and three measured samples. The first request uses a warmed OS page cache. Profiles were taken separately.

| Total rows | First get before | After | Repeat before | After | History before | After |
|---:|---:|---:|---:|---:|---:|---:|
| 16 | 9.644 | 4.072 | 10.357 | 3.518 | 9.424 | 3.397 |
| 64 | 35.480 | 14.523 | 36.509 | 13.382 | 38.164 | 13.134 |
| 128 | 67.349 | 33.448 | 65.674 | 28.176 | 68.656 | 28.052 |

At 128 rows, first and repeat reads used about 50% and 57% less CPU. At 64 rows cProfile showed 64 validated rows in each version, 128 versus 64 calls to `records.py:1304`, and 306,191 versus 156,528 total Python calls. The raw store lookup alone took about 0.3 ms and carries different semantics. Capture costs and the unmodified raw lookup fluctuated, so interpret speed ratios as workload-specific. All accesses still scale with total occurrences. A longer read cursor can delay concurrent commits on rollback-journal databases. Heavy write contention, other storage engines and memory peaks were not benchmarked.

## Compatibility and checks

The focused run passed all 50 cases, including ten new regression cases, with 98% branch-inclusive aggregate coverage for the two edited runtime modules. Scoped Ruff and Mypy checks passed. Tests cover typed evidence invalidation and independent replication, foreign receipts and local scope, repeated reads after mutation of a returned object, hidden malformed metadata and projections, rollback of a same-connection uncommitted change, equivalent prior encodings, closed handles and custom backend query behavior.

A separate two-process check ran both reader/writer directions on the before and after packages. A previously open reader observed the other process's committed invalidation, removed a dependent, retained an independent replication and reproduced the same digest `85604e9052c8129d18ea57acf666df96d52f3dd155405065bf4a17fbaca99272`. An open SQLite handle continued to refer to the original file after a replacement, exactly as it did before. Reopening read the replacement. For deletion or replacement, close the old handle before changing a live database file. There is no extra application-level cache to outlive SQLite's view. No registered study, external service or sealed sample was used.

## Reproduction

From `/workspace/libRSI` in this cloud workspace, the launcher prints a fresh directory on its first line. It copies the earlier extracted baseline at `/tmp/rev-performance-current`, overlays only the two runtime files from the working tree in the after variant and uses the existing isolated CPU runner. These artifacts are local scratch data.

```bash
bash /tmp/rev-performance-library-run.sh | tee /tmp/rev-performance-library-run.txt
run_dir=$(head -n 1 /tmp/rev-performance-library-run.txt)
taskset -c 4 .venv/bin/python -B /tmp/rev-performance-library-compat.py "$run_dir"
export PYTHONDONTWRITEBYTECODE=1 COVERAGE_FILE=/tmp/rev-performance-library.coverage RUFF_CACHE_DIR=/tmp/rev-performance-library-ruff
.venv/bin/ruff check src/librsi/sqlite_knowledge.py src/librsi/discovery/library.py tests/test_discovery_library_reads.py
taskset -c 4 .venv/bin/python -B -m mypy --cache-dir /tmp/rev-performance-mypy src/librsi/sqlite_knowledge.py src/librsi/discovery/library.py tests/test_discovery_library_reads.py
taskset -c 4 .venv/bin/python -B -m coverage run --branch -m pytest -q --tb=short -p no:cacheprovider tests/test_discovery_library_reads.py tests/test_discovery.py tests/test_block6_knowledge_store.py tests/test_block6_sqlite_integrity.py tests/test_block6_sqlite_adversarial.py
.venv/bin/python -B -m coverage report -m src/librsi/sqlite_knowledge.py src/librsi/discovery/library.py
```

The measured directory `/tmp/rev-performance-libdiag-WXGKf2Lj/` contains `modules.sha256`, `old.jsonl`, `new.jsonl`, `stats.txt`, `compat.txt` and profile manifests. Human-readable profiles use the sibling filenames `/tmp/rev-performance-libdiag-WXGKf2Lj-{old,new}-library-64-get.txt`. Binary profiles use the same prefixes with a `.prof` suffix.

## Remaining scale limit

For larger histories, a genuinely sublinear first read requires a separately verified projection covering context membership, typed dependency edges, invalidation records, receipts and validity. It would need transactional maintenance, corruption checks, backward-compatible rebuilds, migration tests and a deliberate decision about whether a lookup still rejects unrelated corrupt rows. That is a storage design change. The bounded optimization here preserves the existing integrity semantics.
