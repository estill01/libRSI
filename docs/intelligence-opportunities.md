# Consider an outside research request

Another team asks you to repeat a measurement. Your own workload already
has a useful experiment queued. Which comparison is worth running?

`librsi.intelligence.opportunities.consider` lets a request add one of
your prepared trials to the [ordinary activity ranking](activity.md#choose-one-trial-by-expected-value).
You choose the data, scorer, price, protected criteria and permitted
operations. You can ignore every request and keep the local options.

## Run a local comparison

This example uses simulated traffic, a fixed clock and one previously
approved request digest. A page read costs one unit. Each invocation must
return all 32 records in order. Both trials test the same page sizes on
separate operations. Run with the [base installation](dependencies.md).

```python
from typing import Literal

from librsi.autonomous import Objective
from librsi.identity import digest
from librsi.intelligence.opportunities import Grant, Signal, consider
from librsi.tuning import Activity, Case, TrialEstimate, prepare


def read(first, *, width: Literal[1, 4] = 1):
    pages = [range(i, i + width) for i in range(first, first + 32, width)]
    return [row for page in pages for row in page], len(pages)


def score(answer, case):
    rows, work = answer
    expected = list(range(case.value, case.value + 32))
    return {"work": work, "complete": int(rows == expected)}


def estimate(name):
    trial = prepare(
        read, [Case(i * 32) for i in range(8)], name=name, measure=score,
        objective=Objective(minimize="work", constraints=["complete == 1"]),
    )
    return TrialEstimate(trial, next_cost=512)


traffic = Activity()
for name, count in [("invoices", 200), ("shipments", 400)]:
    traffic.record_total(name, calls=count, elapsed_ns=0, work=count * 32)

pin = "c8d3946c1cb437437eb6cc3455fb6edc4ca86b89c7e1aa51aeb2170b174e4fd6"
request = Signal(
    "lab-a", "repeat-7", "replication", "record-pages",
    digest({"records": 32, "width": 4}), 100, 200,
)
grant = Grant(pin, estimate("shipments"), "v1", 180, unit="work")
review = consider(
    traffic, [estimate("invoices")],
    signals=[request], grants=[grant],
    verify=lambda item: item.issuer == "lab-a" and item.root == pin,
    clock=lambda: 120, current_revision=lambda: "v1",
    permitted=["invoices", "shipments"], available=512,
    unit="work", focus="work", maximum_calls=16,
)
print(review.receipt["requests"])
if review.decision.investigation:
    print(review.decision.run().config)
print(review.summary()["decision"]["result"])
```

The default forecast assumes a 10% gain and deducts the full 512-read
estimate. The shipments trial leads with **768 projected reads saved**
against 128 for invoices. The local experiment calls the reader 16 times.
On two qualification examples, width 4 cuts reads from 32 to 8. The
result remains a recommendation. These counts say nothing about production
latency, realized savings or independent replication.

## Admit a request

1. Decode a bounded message with `Signal.from_json(text)`. Use
   `Signal.from_dict(row)` on an already checked mapping. Keep private
   component names, cases and evaluations on the host.
2. Authenticate the issuer and complete content independently. The example
   uses a fixture pin. In a real host, check the detached proof and keep a
   current local record. `verify` must be a cheap local check of that record.
   A digest by itself establishes no identity.
3. Create a grant only after reviewing the question, evidence and local
   costs. The grant binds the request digest to a host estimate, unit,
   revision and expiry. For replication, supply disjoint cases and an
   independent evaluator. Keep the original study as provenance.
4. Use integer Unix seconds for issue and expiry. At the earlier expiry,
   the request becomes ineligible. Change `current_revision()` to a fresh
   value whenever permissions, terms or host assumptions change. An empty
   permit list holds all work. Set trial resource limits separately.
   The forecast reserves no funds.

The wire format accepts exactly these fields. Use `request.to_dict()`
for the canonical field names and `request.root` to bind the full content.

| Field | Accepted value |
| --- | --- |
| `schema` | `librsi.research-signal/v1` |
| `issuer`, `request_id`, `topic` | Public identifiers of 1 to 128 ASCII letters, digits, periods, colons, underscores or hyphens. Start with a letter or digit. |
| `kind` | `advice`, `commission`, `demand` or `replication` |
| `basis` | Lowercase SHA-256 digest of the separately reviewed brief, evidence or prior finding |
| `issued_at`, `expires_at` | Nonnegative integers below 2⁵³. The interval includes the start and excludes the end. |

An untrusted or expired request leaves the local choices in place.
Copies count once. Conflicting approved tickets or competing grants for
one component are held for review. An outside request cannot reprice a
local option. Use `reference=` to require support in a second window.

## Inspect the decision and withdraw approval

Save `review.to_dict()` and its `review.root` privately. The receipt links
each signal and grant to its admission decision and the native
`decision_root`. The selected and best local alternatives use the
one-based candidate numbers in `review.decision.summary()`. Check
`review.summary()` after the trial for the actual result and usage.
Read these historical records without making another provider call.

For an [Observatory](observatory.md) run, replace the direct execution
above with the following block. Use a fresh workspace and a stable
submission ID. The workspace receives aggregate trial evidence. Keep the
request and issuer proof separate.

```python
from pathlib import Path

from librsi.observatory import Observatory
from librsi.observatory.opportunities import submit_opportunity

with Observatory(Path("./workspace")) as owner:
    run = submit_opportunity(owner, review.decision, submission="study-7")
    event = owner.wait(run)
    result = event["outcome"]["evidence"]["decision"]
    assert result["decision_root"] == review.receipt["decision_root"]
```

The guarded decision rechecks current authority before dispatch, around
callbacks and when reading a recommendation through `trial.choice()`.
Withdrawal prevents further dispatch once observed. Work already underway
may finish and cost resources. Reconcile interrupted costs and request a
new decision before retrying. Retain the consumed ticket and submission ID
across restarts to avoid duplicate work. The owner controls replay.
No result is sent back, licensed, used for training or deployed by this
adapter. Each further use requires its own authority.
