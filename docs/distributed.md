# Persistent experiment workers

One coordinator host owns a local SQLite file. Several threads or processes
on that host may open the same file. Remote workers use the restricted JSON
protocol below. Keep the database on the coordinator, with normal local
filesystem locking and durability.

```python
from tempfile import TemporaryDirectory
from pathlib import Path
from librsi.distributed import ExperimentQueue, Experiment, Worker, run_workers
from librsi.resources import Budget

def evaluate(job, ledger):
    ledger.charge(compute_units=1)
    return {"error": abs(job.inputs["value"] - 4)}

with TemporaryDirectory() as directory:
    queue = ExperimentQueue(Path(directory) / "experiments.db")
    queue.start("development", Budget(evaluations=10, compute_units=10, seconds=60))
    worker = Worker("cpu-1", "scorer-v1", ("measure",), slots=2,
                    capacity={"cores": 2}, investigations=("development",))
    keys = [queue.submit(Experiment(
        "development", f"setting-{i}", "measure", "scorer-v1", {"value": i},
        budget=Budget(evaluations=1, compute_units=1), requirements={"cores": 1},
    )) for i in range(5)]
    assert run_workers(queue, [worker], {"measure": evaluate}) == 5
    assert queue.inspect(keys[4])["attempts"][0]["outcome"]["output"] == {"error": 0}
    assert queue.usage("development")["charged"]["evaluations"] == 5
```

Use the experiment inputs to pin the procedure and workload, seed, task
assignment and scorer revision. Name an immutable execution environment
including dependencies. The owner binds capabilities to trusted local
functions. `native_experimenter(provider, action_kind=...)` adapts an existing
pure Experimenter whose input is an action document under `inputs["action"]`.
The native result still requires its usual validation before submission.
An externally metered provider must enforce its own limits before executing.

The scheduler matches environment, capability, scope and available resources
across active attempts. Higher priorities precede earlier submissions at
equal capacity. A new worker identity is required for changed capabilities.
`workers(max_age=...)` lists recently polling or renewing workers. Submit
and inspect can continue during computation. Separate investigations may run
concurrently. `run_workers` drains ready work and returns the number of attempts.
A persistent worker can poll `run_one` and back off when it returns false.

## Remote transport

On the coordinator wrap `handle_worker(queue, authorized_worker, message)` in a
mutually authenticated service. Derive the worker and its permitted
`investigations` from the authenticated peer. An empty tuple grants no access.
Omitting the scope means all matching investigations, appropriate only for
trusted local workers. Never trust a caller to choose its permissions. On the
worker pass `RemoteCoordinator(request)` into `run_one`. The host supplies a
bounded request function that sends and receives JSON objects and translates
lease conflicts to `LostLease`. Only `claim`, `begin`, `renew` and `finish` cross
this boundary. Upgrade the handler and allowlist `begin` before upgrading workers.
Protect trial material and lease tokens in storage and transit. The library
does not open a listening socket or distribute executable code.

After a claim, `run_one` calls `begin_attempt(lease)` before invoking the
evaluator. The SQLite coordinator atomically admits a single start for the
current, unexpired attempt. A second delivery, including in a different
process, raises `LostLease` before evaluator entry. Each remote start must
return the fresh nonce supplied by the worker. This guards against cached
replies. It cannot authenticate a peer. A lost start reply leaves the
reservation in place until cancellation or expiry.

Use the same start check when implementing a custom worker atop the queue.
For a custom coordinator that implements only the original three methods,
`run_one` confirms liveness with `renew` and the host must guarantee unique
delivery. Upgrade existing workers together and drain old leases first.
Older workers that skip the start check cannot enforce it.

### Exact worker invoices

An attempt can add several charges whose sum loses precision in a single
JSON number. For example, a reported 0.85 and 0.15000000000000002 total
1.00000000000000002. The display value of 1.0 would hide an overrun of
a one-unit limit. `run_one` carries the exact total through settlement,
including when a lost reply causes the same receipt to be sent again.

The original numeric fields remain required. For affected meters only,
the `finish` message adds a map under `usage.exact`, for example
`{"cost_usd":"1.00000000000000002"}`. Values are nonnegative plain
decimal strings without exponents, redundant zeros or more than 324
fractional digits. Only `compute_units` and `cost_usd` can use this
extension. The coordinator checks that each amount rounds to the supplied
number and changes its decimal value. It applies the exact amounts to
attempt limits, shared charges and the next reservation. Inspect
`outcome["exact_usage"]` on an attempt or `usage()["exact_charged"]`
for the investigation. These fields are omitted when the numeric totals
already preserve every charge.

Upgrade the coordinator before the workers. A custom coordinator should
declare an optional keyword `exact_usage: Mapping[str, str] | None = None`
on `finish` and honor it in the same transaction. The original signature
still works for ordinary invoices. If required precision is unsupported,
settlement fails and the lease remains reserved until expiry or cancellation.
Reconcile the actual bill with the owner. Older receipts cannot recover
precision already lost.

## Recovery and authority

- Atomically reserve a worst-case budget on claim. Supply explicit per-attempt
  caps for each constrained meter, including zero if unused. The worker charges
  one evaluation on entry and passes a shared ledger to the evaluator for
  nested calls. A settled receipt bills actual usage. Loss of a worker bills
  its full declared allowance. Uncapped usage for a missing worker remains
  unknown. Group deadlines count offline time.
- A worker that discovers an actual overrun must return a failed receipt
  with every measured resource while the lease is valid. The coordinator
  rejects over-budget success reports. It bills the complete failed invoice
  once and stops further dispatch. Outstanding leases are fenced and charged
  at their upper bounds. Report any later discrepancy to the owner for
  reconciliation. A stale lease cannot alter a closed investigation.
- Pick a heartbeat well inside the lease duration. Cancellation fences results
  immediately and workers cancel cooperatively on renewal failure. Use executor
  limits for blocking operations. A later claim, inspection or usage read
  recovers expired leases. Timeouts and connection failures retry within the
  declared allowance. A stale generation cannot publish. On `TimeoutError`
  or `ConnectionError` during settlement, `RemoteCoordinator` resends the exact
  same receipt once, including elapsed time. A reply lost after commit cannot
  bill twice. A second transport failure propagates to the caller. Inspect the
  queue before taking further action.
- Each experiment has one published outcome. An expired or interrupted
  attempt can still be running when a new attempt starts. Require pure
  evaluations or an external idempotency barrier keyed by `experiment.root`.
  For a database effect, commit the change and a unique row containing that
  key and its result in the same host transaction. On retry, return the
  stored result. An attempt token changes on retry and cannot serve as this
  key. Set `max_attempts=1` to prohibit automatic re-execution. The host must
  still reconcile unknown effects. Keep application outside worker execution.
- For native applications the authorized controller first calls
  `queue.register_target(snapshot)`. Only the first successful
  `queue.begin_application(request)` grants ownership at that exact snapshot.
  False means reconcile the original request instead of repeating an effect.
  `queue.finish_application(result)` advances or restores the fence using a
  settled native receipt-bound verification or rollback. After an application
  failure, also pass a fresh unchanged `observed_snapshot`. Unknown effects
  and failed rollback leave the target fenced for operator reconciliation. The
  actual effect adapter must independently check current state and persist
  idempotent receipts. The database fence cannot transact a third-party effect.

## Execution comparison

Run `python -m benchmarks.worker_comparison` from a checkout with libRSI
installed. In a separate environment including `distributed==2026.11.0`, add
`--dask` for an optional two-process Dask LocalCluster comparison. The
[retained run](benchmarks/qualification/workers.json) evaluated 48 CPU-bound
jobs with 100,000 integer residuals each. All three arms produced the same
score digest and charged 4.8 million compute units. Warm Dask processes
drained the batch faster than the serial owner in this run. Adding cluster
startup made the total slower. These are single-host observations under
concurrent load. The comparison motivates keeping the bounded native worker
available and measuring actual workload size before introducing a cluster.

With that optional dependency installed, run
`python -m pytest -q tests/test_audit_distributed.py` to check both native
threads and two separate local Dask worker processes. The tests deliver one
lease twice concurrently, cancel an active child and a delayed assignment,
and lose a reply after a host-side commit. They also compare outputs and
charges for four small jobs across all three execution modes. Dask tests
skip when the optional dependency is absent. The processes share the
coordinator host and its local filesystem. These checks do not qualify a
remote cluster, network transport or third-party effect provider.
