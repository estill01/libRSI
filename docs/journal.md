# Persistent native comparisons

`RSI.open(directory).improve(...)` uses a SQLite journal in that directory.
Use a local filesystem that supports SQLite transactions and file locking.
One writer owns each target while the comparison runs. A separate reader
can see completed results through `history()`. To resume, supply the same
request, versions and run ID. A completed request replays its result.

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

These rules apply to journaled case observations inside `improve`.
Search strategy callbacks, selector trials and monitoring ticks have
separate accounting paths. An earlier writer cannot retroactively
identify a lost attempt that it never recorded.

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

The eight-case pair exercises the same encoder twice. The spread there
illustrates run-to-run noise. The larger trials save CPU on a cheap local
callback. Cumulative logical bytes remain approximately equal between
writers and grow quadratically for this workload. They count neither
physical device writes nor the final database size. Storage speed, workload,
callback cost and system load can change these timings substantially.
