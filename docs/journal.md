# Persistent native comparisons

`RSI.open(directory).improve(...)` uses a SQLite journal in that directory.
Use a local filesystem that supports SQLite transactions and file locking.
One writer owns each target while the comparison runs. A separate reader
can see completed results through `history()`. To resume, supply the same
request, versions and run ID. A completed request replays its result.

## Checkpoints and recovery

Each successful case commits its measurement and current resource ledger
together. The run body includes split fingerprints, comparison seals and
exposures. For 64 or more cases across the request, the writer keeps one
canonical encoding of that evidence in memory. A new reservation, seal
or exposure invalidates the encoding. Each save still serializes the other
fields and hashes the complete UTF-8 body. The persisted format is unchanged.
Reopening verifies the run digest and rebuilds the evidence ledger. Each
reused measurement is checked against the run, observation key and value.

If the callback raises and the final checkpoint succeeds, a retry retains
the recorded charges and may need to repeat that case. A hard process exit
before the transaction commits can lose both the observation and its
in-memory charges. Keep host operations idempotent and enforce external
spending limits independently. Never treat a local transaction as proof
that a remote request did or did not execute.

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

A local Linux run with Python 3.12.14 and SQLite 3.53.1 gave these means
across two samples per writer. Times are milliseconds per comparison.

| Cases per split | Saves | Control CPU | Current CPU | Control wall | Current wall | Current run bodies, MB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 40 | 40.4 | 37.3 | 86.3 | 83.0 | 0.28 |
| 32 | 136 | 120.9 | 97.6 | 258.9 | 231.8 | 2.26 |
| 128 | 520 | 643.3 | 355.1 | 1183.2 | 868.6 | 28.73 |
| 300 | 1208 | 2488.4 | 991.5 | 3852.9 | 2239.4 | 150.28 |

The eight-case pair exercises the same encoder twice. The spread there
illustrates run-to-run noise. The larger trials save CPU on a cheap local
callback. Cumulative logical bytes remain approximately equal between
writers and grow quadratically for this workload. They count neither
physical device writes nor the final database size. Storage speed, workload,
callback cost and system load can change these timings substantially.
