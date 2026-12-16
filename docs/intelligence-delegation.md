# Commission a bounded experiment

Use `Commission` as the transport for a [research route](intelligence.md).
The advisor chooses whether to send a question. A [native worker](distributed.md)
tests alternatives on the approved inputs. The caller independently measures
the proposal under its own criteria.

## Try a local worker

Here a worker fits a constant forecast by minimizing absolute error. The
application compares that recommendation with its current forecast on a
different set of observations. This example uses illustrative costs and
values each avoided unit of error at one dollar.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from librsi.distributed import ExperimentQueue
from librsi.identity import digest
from librsi.intelligence.delegation import Commission
from librsi.intelligence.dispatch import Advisor, CallBook, Consent, Route
from librsi.intelligence.selection import Offer
from librsi.resources import Budget, Ledger


def fit(job, ledger):
    samples = job.inputs["fields"]["samples"]
    ledger.charge(compute_units=len(samples) ** 2, cost_usd=0.20)
    best = min(samples, key=lambda x: sum(abs(x - y) for y in samples))
    return {"forecast": best}


with TemporaryDirectory() as directory:
    path = Path(directory)
    worker = Commission(
        ExperimentQueue(path / "jobs.sqlite"),
        contract="forecast/v1", environment="fit/v1", evaluate=fit,
    )
    route = Route(
        offer=Offer("fit", "research", ("fit/v1",), benefit=3, cost=0.50, verification=0.10),
        send=worker, contract=worker.contract, stages=("research",),
        fields=("samples",), limits={"evaluations": 1, "compute_units": 9},
        external=False, expires_at=2_000_000_000, terms=digest(["fit/v1", 0.50]),
    )
    grant = Consent(
        route.root, "owner-1", route.expires_at,
        ("observe", "consult", "commission", "experiment", "spend"),
    )
    ledger = Ledger(Budget(evaluations=2, compute_units=9, max_cost_usd=1))
    book = CallBook(path / "calls.sqlite", profile="week-1", limit_usd=0.50)
    owner = Advisor([route], ledger=ledger, book=book, authorize=lambda r, stage: grant)
    inputs = {"samples": [3, 4, 5], "protected": [1, 2, 3]}
    answer = owner.consult(
        "research", inputs, context={"task": "forecast"}, operation_id="forecast-17",
        check=lambda row: set(row) == {"forecast"} and type(row["forecast"]) is int,
    )
    forecast = answer.read()["forecast"]
    assert forecast == 4
    assert answer.receipt.actual == {"evaluations": 1, "cost_usd": 0.20, "compute_units": 9}

    # The owner separately authorized and funded this comparison.
    ledger.charge(evaluations=1, cost_usd=0.10)
    scores = [sum(abs(x - y) for y in inputs["protected"]) for x in (2, forecast)]
    result = answer.assess(
        disposition="rejected", benefit=scores[0] - scores[1], uncertainty=0,
        cost=ledger.usage["cost_usd"], measured=True,
        comparison_root=digest([inputs["protected"], scores]),
    )
    assert scores == [2, 6] and result.net == -4.30
    assert book.remaining_usd == 0.30 and ledger.remaining_cost_usd == 0.70
    record = book.history()[answer.receipt.operation]
    evidence = worker.inspect(
        answer.receipt, fields={"samples": inputs["samples"]}, expires_at=record["expires_at"],
    )
    assert evidence["answer_checked"] and evidence["status"] == "succeeded"
```

The worker completed its assignment. The suggested forecast increased local
error from 2 to 6. Rejection preserves both the observed loss and the fee.
For a real decision, retain the exact comparisons, authority and evidence
privately. The digests identify those records but cannot establish their truth.

## Choose the execution boundary

* `evaluate` runs a host-bound evaluator in the current process. It still
  uses `RemoteCoordinator`, `handle_worker` and `run_one`. Each worker has one
  capability, one permitted investigation and one attempt. `job.inputs`
  contains only the request digest and projected fields. Pin the worker
  environment and contract in the source revision and approved terms.
* For another process, set `external=True` on the route and require
  `disclose`. Supply `launch(worker, request)` in place of `evaluate`. Bind
  `request` to an authenticated, bounded JSON transport for that worker
  and wait for settlement before returning. The worker runs
  `run_one(RemoteCoordinator(rpc), worker, {worker.capabilities[0]: fit})`
  using its installed evaluator. Only worker protocol messages cross that
  channel. Choose a heartbeat inside the lease. The host owns transport
  deadlines, authentication and resource isolation. Neither a worker ID
  nor a question digest proves authorization. Keep the commission callable
  private to the trusted host.
* Protect the coordinator database. It contains private fields, worker
  outputs, errors and lease material. Reserve its commission investigations
  for the scoped workers. Use the same database, revision, consultation and
  exact projected fields to reopen `inspect`. Supply the effective expiry
  from the call book to also check the reply digest. Inspection returns
  worker, experiment and attempt identities and usage without the proposal.
  Retain trusted receipts separately to detect replacement of local records.

## Account and recover

1. Declare at least one evaluation. `run_one` charges it on entry. Set
   explicit caps for compute units, model calls and tokens if used.
   Omitted additive meters have zero allowance. Charge the worker ledger
   for nested work. Use `account_usage` for charges already incurred.
   The advisor posts the same invoice to the owner once. Do not also
   charge that invoice manually.
2. A confirmed failure, abstention or unusable proposal still incurs its
   measured bill. A reported overrun stops the owner ledger. A lost
   acknowledgement may resend the identical final settlement once. The
   coordinator's receipt establishes whether that settlement committed.
   Neither a duplicate operation nor a timeout starts another attempt.
3. A worker with an unknown final invoice should signal `TimeoutError`
   or `ConnectionError`. An ambiguous attempt, an unquoted charge or an
   exact decimal total outside the [v1 invoice](intelligence-contracts.md)
   leaves the advisor's full reservation held. Check the worker's usage
   and `exact_usage` before [reconciling](intelligence.md#survive-interruption).
   Keep an unrepresentable invoice unresolved until an independent settlement
   establishes a representable final bill. Never round away a discrepancy.
   The reservation cannot bound an actual overrun by an external provider.
4. Revoke the owner grant to prevent use of an answer. To fence an active
   job, also call `worker.withdraw(operation)` with the operation digest
   from `book.history()`. Cancellation prevents settlement of stale output.
   A callback may still run until it cooperates or an executor stops it.
   Confirm termination independently before releasing any hold.

The [focused checks](https://github.com/estill01/libRSI/blob/main/tests/test_intelligence_delegation.py) include a
separate local worker process communicating over a JSON pipe. They exercise
the worker protocol and accounting. They leave network authentication,
provider reliability and real-world improvement for independent qualification.
