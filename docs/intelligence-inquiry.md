# Acquire a reference inside a Discovery session

Use `librsi.intelligence.inquiry.bind` when an investigation can ask a
registered [intelligence route](intelligence.md) for a **reference** to
material the host can already resolve safely. It returns a
[Discovery inquiry](discovery-information.md). The ordinary session
selects a route, reserves the quote alongside the cost of local checks,
dispatches one question and records the bill. The host measures whether
using the answer helps. No second budget, scheduler or service is needed.

## A measured lookup

This offline example looks up a calibration rule. The provider gets the
sensor family. The host owns the cases, labels, implementation, acceptance
criterion and grant. All charges are simulated. Try changing the
threshold in `rules` to 9. The reply is still valid, but the local trial
will reject the change.

```python
from tempfile import TemporaryDirectory
from time import time

from librsi.discovery import Action, DiscoverySpec
from librsi.identity import digest
from librsi.intelligence.contracts import Reply, adapter
from librsi.intelligence.dispatch import Consent, Route
from librsi.intelligence.inquiry import bind, question, verify_reply
from librsi.intelligence.selection import Offer
from librsi.sessions import (
    Case, Cohort, Cohorts, Criterion, Goal, Host, Metric, Request, Sessions, Scope,
)
from librsi.sessions import Route as Trial

rules = {"range-v1": 5}
wire = []

def lookup(q):
    assert q.fields == {"family": "A"}
    reply = Reply(
        request_root=q.root, status="answered", content={"reference": "range-v1"},
        actual={"cost_usd": 1.5}, expires_at=q.expires_at,
    )
    wire.append((q, reply.encode()))
    return reply

deadline = int(time()) + 3600
route = Route(
    offer=Offer("registry", "knowledge", ("calibration/v1",), benefit=10, cost=2),
    contract="calibration-handle/v1", stages=("retrieval",), fields=("family",),
    terms=digest("terms/v1"), expires_at=deadline, send=adapter(lookup),
)
grant = Consent(
    route.root, "scope-v1", deadline, ("observe", "disclose", "consult", "spend"),
)
active = {"retrieval": grant}
source = bind(
    route, namespace="sensors-store-1", consent=grant,
    authorize=lambda route, stage: active.get(stage),
    fields={"family": "A", "private": "omitted"},
    check=rules.__contains__, retention=300, permitted=True, operational=True,
)
spec = DiscoverySpec(
    "sensors", "local-owner", sources={source.source: source.version},
    actions={"lookup": Action("acquisition", stage="experiment", source=source.source)},
    inquiries={"lookup": source},
)

def batch(name, offset):
    return Cohort(name, tuple(
        Case(f"{name}-{i}", {"raw": i + offset, "high": i >= 5}) for i in range(10)
    ))

def measure(point, cohort, information=None):
    threshold = rules[information["reference"]] if point["lookup"] else 7
    return [
        {"accuracy": int((case.payload["raw"] >= threshold) == case.payload["high"])}
        for case in cohort.cases
    ]

metric = Metric("accuracy", "fraction", "maximize", "mean correct", "sensor readings",
                "calibration-v1", "local labels", bounds=(0, 1))
host = Host(
    "sensors", {"lookup": False}, Scope({"lookup": [False, True]}),
    Cohorts(batch("dev", 0), (batch("confirm", .1),),
            (batch("verify", .2),), (batch("audit", .3),)),
    measure, {"accuracy": metric}, {"dollars": 10},
    {k: {"dollars": 1} for k in ("search", "confirmation", "verification", "audit")},
    candidates=[{"lookup": True}], routes=[Trial("lookup", expected_gain=.2)],
    goal=Goal((Criterion(metric, kind="relative", target=.1),)),
    census=True, discovery=spec, max_rounds=1,
)
with TemporaryDirectory() as state, Sessions(state, host) as session:
    plan = session.plan(Request())
    result = session.start("one", Request(expected_plan=plan["root"]))
    if rules["range-v1"] == 5:
        assert result["target_met"] and result["spent"]["dollars"] == 5.5
    else:
        assert result["recommended"] is None and result["spent"]["dollars"] == 2.5
    receipt = session.store.receipts("one")[0]
    [(sent, reply)] = wire
    assert sent == question(source, receipt)
    verify_reply(source, receipt, reply)
    invoice = session.replay("one")["invoice"]["by_stage"]
    assert invoice["acquisition"] == {"dollars": 1.5}
    assert source.usable(receipt, time(), operational=True)
    active.clear()
    assert not source.usable(receipt, time(), operational=True)
```

With threshold 5, one lookup cost 1.50 and the four local comparisons
cost 1 each. With threshold 9, the failed development comparison stopped
the investigation after 2.50. Inspect the acquisition and its linked
trial in Observatory's native session
record. It shows the maximum, actual debit, status and scope. The handle,
question fields and raw reply stay out of that view. The recorded result
is historical. Check live rights again before any reuse or export.

## Host responsibilities

* Choose a stable, unique namespace per session store. Persist the exact
  registration across restarts. The inquiry version binds the namespace,
  route, source order, terms, consent, selected fields and access policy.
  Update the source version when the referenced material, validation rules
  or service identity changes. Use a fresh consent revision when permissions
  change. A stale, missing or unreachable grant blocks use.
* Supply the same clock to `bind` and `Sessions`. Deadlines are exclusive
  UTC seconds. The wire deadline rounds the earlier grant or session
  deadline down to an integer. A shorter or longer reply cannot represent
  the same right and is declined. Local retention also limits reuse.
* Only public scalar fields listed by the route leave the host. Keep
  credentials, private inputs and holdout answers out of those fields.
  `permitted` defaults to false. Check every required permission, including
  every component of a combined route. Keep `operational=False` and set
  `diagnostic=True` on the action for development-only use.
* Authenticate the provider in the host transport and require it to
  deduplicate by `Question.operation` and reject conflicting requests.
  Only the projected bytes are meant for the provider. Local Python
  callbacks are trusted code. A digest detects mismatches and provides
  no proof of provider identity, invoice truth or local effectiveness.
* The answer must contain exactly one `reference`, a public identifier
  up to 128 characters. The cheap local `check` callback must return
  `True` whenever it is used. Resolve it against immutable host-approved
  material. Never treat it as a credential, executable code or an
  instruction to fetch a URL. Price any further work in the local
  trial. Structured reasoning stages use their own content contracts.
* Register the session's forecast and local trial prices separately.
  The inquiry uses the offer's acquisition ceiling, with `cost_usd`
  translated to `dollars`. It never runs a second selection or adds
  estimated implementation and verification charges to the invoice.
  Set session caps on all constrained meters. A matched overrun loses
  the reference. Overruns on dollars or capped meters also cancel the
  session. Optional `wait_seconds` bounds local waiting and adds measured
  wait time to the native bill. Stopping the wait cannot cancel a
  remote effect.

## Recovery and evidence

A matched, complete invoice is charged even when the answer is declined,
invalid, late or revoked. A timeout, malformed envelope, wrong request
digest or incomplete meter set leaves the full reservation pending.
Restarting does not dispatch it again. Locate the outstanding ID in
`report["discovery"]["questions"]` and recover the original reply through
the authenticated transport. Use
`settle_reply(session, session_id, question_id, raw_bytes)` to validate
and settle it. A matching retry returns the saved outcome. After a
rejection only the bill can be compared because the journal discards
the rejected content. If only an independently established bill is available,
use the session's privileged `reconcile` operation to close without a
result. Keep direct session settlement methods under owner control.

Keep the original reply privately if independent comparison is required.
`question(source, receipt)` reconstructs the approved projection from a
trusted journal. `verify_reply(source, receipt, raw_bytes)` checks the
accepted reference, expiry and meters against that record without
contacting the provider. It cannot restore withdrawn authority.
