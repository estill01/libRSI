# Autonomous investigation checkpoint review

## Decision

Implemented one change in src/librsi/autonomous/journal.py:144–155. Journal.save already computed the canonical run text for SQLite. Calling digest(self.state) then encoded that same object a second time. In src/librsi/identity.py:190–191, digest(value) is SHA-256 of canonical_json(value).encode("utf-8"). The writer now calculates that same SHA-256 on the UTF-8 encoding of the canonical string being committed. It never hashes the quoted JSON representation of a string.

The journal still re-creates its ledger checkpoint and evidence, writes the same columns and commits exactly where it previously did. All checkpoint exceptions, per-observation atomic transactions and recovery integrity checks remain in place. No change to schema, serialized state, per-key measurement commitments, evidence fences or permissions. No cross-call or cross-run cache. The separate digest([run_id, key, measurement]) covers a different value, so that path stayed intact. The reader retains its canonical decode-and-verify behavior, including historical entries.

## Timing

Ran the same capacity grid as rev-fnd-connections.py. A fresh local profile ran RSI.open(path).improve with x in {0,1,2}, initial x=0, evaluator returning quality=x and memory=1, maximizing quality with memory <= 1, transfer=False, five evaluations, disjoint integer development and qualification splits. Both implementations were measured in one process. The previous Journal.save came from a local pre-edit source copy, and the candidate from the working library. Warmed both with four cases per split. Ran eight pairs at each size in alternating old/new and new/old order. CPU time used process_time_ns and wall time used perf_counter_ns around the complete public request. No instrumentation, fixed clocks, UUID overrides, database inspections or result hashing were included inside the timed calls. GC collection and fresh temporary directories preceded each timer. No paid callbacks were used.

| Cases per split | Case visits | Median process CPU ms, old → new | Median paired reduction | Median wall ms, old → new | Median paired reduction | Pairs faster (CPU, wall) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 40 | 53.04 → 48.29 | 8.46% | 112.33 → 106.97 | 6.73% | 7/8, 6/8 |
| 32 | 160 | 173.33 → 146.40 | 15.95% | 348.76 → 322.79 | 8.50% | 7/8, 7/8 |
| 128 | 640 | 912.21 → 758.54 | 17.04% | 1558.36 → 1438.86 | 10.17% | 8/8, 8/8 |

Reductions are the median of each pair's fractional change. Each timed result matched all others of its size after removing only measured elapsed seconds. All 48 requests qualified, incurred 5 evaluations and recorded exactly 5 × split size measurements. The pre-edit prototype pilot guided the decision to proceed. Its numbers are excluded from this table.

## Compatibility

A separate verification run fixed ledger elapsed time and issued deterministic, distinct search operation UUIDs in the scratch process only. Controlling elapsed time alone was insufficient because independent requests intentionally draw distinct operation IDs. With both inputs held constant, every intermediate SQLite runs.body and runs.root, the complete investigation SQLite logical dump and the returned result were identical for both writers at each size. Instrumenting both canonical_json entry points counts the previously hidden second pass inside digest. The earlier foundations probe counted only the direct journal call. Elapsed times fixed to zero also make the strings slightly shorter here.

| Cases per split | Checkpoint commits, both | Full run encodes, old → new | Aggregate canonical UTF-8 bytes generated, old → new |
| ---: | ---: | ---: | ---: |
| 8 | 48 | 96 → 48 | 575,852 → 287,926 |
| 32 | 168 | 336 → 168 | 4,193,126 → 2,096,563 |
| 128 | 648 | 1,296 → 648 | 49,537,650 → 24,768,825 |

These are generated strings measured as UTF-8 bytes. The same state continues to be written at each checkpoint. Disk write volume, DB size, journal commit counts and asymptotic cost were not reduced by this change. Only redundant serialization was removed. The local results are descriptive for a cheap deterministic evaluator on a shared host. Expensive evaluators, storage contention or other environments can change the fraction of runtime spent in this code.

## Checks and reproduction

The new encoding-count test failed on the original writer, observing two encodes. The new tests assert one full encoding, equality with the old digest for every durable state, non-ASCII and escaped values, and visibility of every committed measurement count from an independent connection. Both the previous and current writers are interrupted during qualification. On recovery, the one uncertain sample is retried. All 12 distinct results, 6 logical evaluations, 13 physical calls, 13 compute units and 13 × $0.125 are accounted for. A completed replay performs no further work. Corrupt sample, exact replay, older secondary-rule journal and restart-order checks also passed.

From /workspace/libRSI, 8 selected tests passed. Ruff format, Ruff check and mypy passed for both changed files.

    .venv/bin/python -B -m pytest -q -p no:cacheprovider tests/test_exchange_journal.py tests/test_autonomous.py::test_recommendation_budget_freeze_and_exact_replay tests/test_autonomous.py::test_interruption_during_qualification_resumes_only_uncertain_work tests/test_autonomous.py::test_damaged_samples_are_not_reinterpreted_as_new_observations tests/test_exchange_lifecycle.py::test_secondary_filter_preserves_earlier_journal_rules tests/test_exchange_lifecycle.py::test_secondary_loss_preserves_raw_scores_and_restart_order
    F='src/librsi/autonomous/journal.py tests/test_exchange_journal.py'
    .venv/bin/python -B -m ruff format --check --no-cache $F
    .venv/bin/python -B -m ruff check --no-cache $F
    .venv/bin/python -B -m mypy --cache-dir=/tmp/rev-fnd-agDFln/fnd-mypy-2 $F

Scratch source and logs are in /tmp/rev-fnd-agDFln, including autojournal-old.py, autojournal-post.log, autojournal-compat-final.log, autojournal-red.log and autojournal-tests.log. Reproduce from that directory with these commands.

    export ROOT=/workspace/libRSI PYTHONHASHSEED=0
    export PYTHONPATH=$ROOT/src:$ROOT TMPDIR=$PWD HOME=$PWD XDG_CACHE_HOME=$PWD/cache
    $ROOT/.venv/bin/python -B autojournal.py post 8
    $ROOT/.venv/bin/python -B autojournal-compat.py

No benchmark archive, historical profile, tracked evidence or other implementation file was modified. No files were staged or committed.
