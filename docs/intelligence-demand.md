# From an observed problem to a local decision

A reader sees rising database work. Should it experiment locally, buy
knowledge or commission an investigation? Start with the reader's own
[objective](../src/librsi/objectives.py) and observed activity. Everything
below runs with the [base installation](dependencies.md) on one machine.

## Identify a need privately

```python
from librsi.autonomous import Objective
from librsi.identity import digest
from librsi.intelligence.demand import Target, derive
from librsi.tuning import Activity

activity = Activity()
activity.record_total("queue", calls=20, elapsed_ns=0, work=240)
queue, = activity.rank(focus="work")
target = Target(
    owner="reader", purpose="reduce-work", revision=digest("queue-v2"),
    baseline=digest("reader-v1"), objective=Objective(minimize="work"),
    desired=8, unit="reads", horizon=400, currency="USD",
    topic="paging", requires=("seek",),
)
need = derive(target, opportunity=queue)
assert (need.status, need.observed, need.gap) == ("shortfall", 12, 4)
```

The four extra reads per outer call describe the distance to a goal.
Neither that gap nor the share of observed work predicts what a proposed
method will save. Use a revision that commits to the actual application,
environment and relevant version. Pin the incumbent independently.

For richer data pass development observations from
`librsi.discovery.diagnosis` to `derive(target, observations)`. Each family
receives one vote. Any known hard constraint failure or explicit failure
requires repair. Missing metrics, unknown failures, dropped activity or
insufficient support keep an assessment unresolved. A mean cannot satisfy
a per-case constraint. Keep independent evaluation panels out of diagnosis.
Use `explore=True` to ask a question without evidence of a gap. A satisfied
goal otherwise favors stopping. A target, demand, scan and their digests
belong to the recipient.

## Notice a new lead

```python
from librsi.intelligence.demand import Check, Interest, Lead, disclose, scan

lead = Lead(
    issuer="lab", item="index", revision=digest("index-v1"),
    terms=digest("trial-terms"), intent="acquire", topics=("paging",),
    capabilities=("seek",), expires_at=200,
)
grants = {Check(need.root, "inspect", lead.root)}
empty = scan(need, [], now=100, permit=grants.__contains__)
current = scan(need, [lead], now=101, permit=grants.__contains__, previous=empty)
assert current.added == (lead.root,) and current.matches[0].exact

interest = Interest(intent="acquire", topic="paging")
grants.add(Check(need.root, "disclose", interest.root, "catalog"))
public = disclose(need, interest, destination="catalog", permit=grants.__contains__)
assert Interest.from_json(public) == interest
```

The set stands in for the application's authoritative local check. A real
host authenticates the issuer and exact content, confirms current permissions,
target, purpose, terms and expiry at each use and returns a literal boolean.
An unavailable authority denies access. Do not send these private checks to a
publisher. The example serializes an interest without transmitting it.
Host policy must cover even the topic, destination and timing. Private
observations never become shared evidence through this API.

A lead is a versioned hint. Decode bounded, exact-schema bytes with
`Lead.from_json`. Use an opaque item per offer and a SHA-256 commitment
to the exact revision. Terms, issuer and expiry are part of the lead.
Choose acquisition, commissioning, contribution or sponsorship explicitly.
The first two are scanned by default. Matching a topic or covering a named
capability establishes neither applicability nor value.

Pass a **complete current inventory**. A provider adapter owns its cursor,
visibility and any paging. On an update, authorization change or restart,
refresh the inventory, including topics with no previous results. Use an
unchanged demand to compare with the previous scan. An identical notice
counts once. A changed revision removes one identity and adds another.
Conflicting live versions for the same issuer, item and intent need
reconciliation. Preserve chronological input order and use `broad=True`
to examine untagged or missed leads under the same permissions. Retain
previous results only as allowed by the owner. They never confer fresh access.
