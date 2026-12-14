# Requesting and checking information

A development error might come from a stale fact, an ambiguous label, an
absent population or the application itself. First separate these causes.
Only consider buying a new observation if it could change the next decision.
The examples below use local fixtures and simulated dollar charges.

## Choose a useful question

Use `librsi.discovery.information.gaps` on a `Cohorts` object. Supply
development annotations and predictions by case ID, required fields, a
reference mixture in `expected`, the cutoff `as_of` and a freshness window
`max_age` in the same time units. The report counts independent entities,
lists missing groups and separates contradictory labels from prediction
errors. Its simultaneous coverage intervals assume independent sampling.
They cannot correct a biased recruitment process.

```python
from dataclasses import replace
from librsi.discovery.information import Opportunity, sample

search = Opportunity("search", "optimize", value=3, probability=1, price=1)
label = Opportunity("label", "adjudicate", value=10, probability=.8,
                    price=3, entity="e1", stratum="rare")
quote = sample([search, label], budget=7)
assert quote["choice"] == "label"
assert sample([search, replace(label, price=7)], budget=7)["choice"] == "search"
assert sample([search, label], budget=7, prior_entities=["e1"])["choice"] == "search"
```

`value` measures incremental downstream utility conditional on changing the
decision. Use a common horizon and monetary unit. Pass `coverage` from the
gap report to discount oversampled strata. Set `wait` on each opportunity
and `wait_price` on `sample` to price delays. Save the returned `log`,
including rejected alternatives, assumed probabilities and the deterministic
selection indicators. Recompute after each answer. This selection does not
produce an unbiased audit sample or authorize a purchase.

## Bind a source to a public investigation

This example measures whether a development lookup could help a classifier.
The application receives an opaque handle. Its host holds the content.
The lifetime starts when the grant is created. Save the actual expiry and
source identities with the registration so they survive a restart.

```python
from tempfile import TemporaryDirectory
from time import time

from librsi.discovery import Action, Answer, DiscoveryClient, DiscoverySpec, Inquiry, Snapshot
from librsi.sessions import Case, Cohort, Cohorts, Criterion, Goal, Host, Metric, Request, Route, Scope

source = Snapshot("curator", {"orientation": "record-7"}, actual={"dollars": 2})
deadline = time() + 3600
grant = Inquiry(
    "calibration", source.version, "document", respondent=source.respondent,
    maximum={"dollars": 3}, expires_at=deadline, retention=300, permitted=True,
    fields={"document": "orientation"}, allow=("document",), handler=source,
)
spec = DiscoverySpec(
    "offline", "operator",
    sources={grant.source: grant.version},
    actions={"lookup": Action("acquisition", stage="experiment",
                              source=grant.source, diagnostic=True)},
    inquiries={"lookup": grant},
)

def batch(name):
    return Cohort(name, tuple(Case(f"{name}-{i}", {"id": name, "x": i})
                              for i in range(10)))

def measure(point, cohort, information=None):
    if point["lookup"]:
        assert information["reference"] == "record-7"
    # Correctness is independently scored on the fixed local population.
    correct = 8 if point["lookup"] else 6
    return [{"accuracy": int(c.payload["x"] < correct)} for c in cohort.cases]

metric = Metric("accuracy", "fraction", "maximize", "mean correct", "local cases",
                "classifier-1", "independent labels", bounds=(0, 1))
host = Host(
    "classifier", {"lookup": False}, Scope({"lookup": [False, True]}),
    Cohorts(batch("dev"), (batch("confirm"),), (batch("verify"),), (batch("audit"),)),
    measure, {"accuracy": metric}, {"dollars": 20},
    {k: {"dollars": 1} for k in ("search", "confirmation", "verification", "audit")},
    candidates=[{"lookup": True}], routes=[Route("lookup", expected_gain=.2)],
    goal=Goal((Criterion(metric, kind="relative", target=.1),)),
    census=True, discovery=spec, max_rounds=1,
)
request = Request()
with TemporaryDirectory() as state:
    client = DiscoveryClient(state, {"app": host})
    plan = client.preview("app", request)
    assert plan["ready"]
    report = client.run("app", request, request_id="one", plan_root=plan["root"])
    assert report["spent"]["dollars"] == 3
    assert report["recommended"] is None
    assert client.replay("app", "one")["invoice"]["complete"]
```

The lookup costs two simulated dollars and the comparison costs one.
`diagnostic=True` confines the result to development. A serving dependency
requires explicit `operational=True`, a non-diagnostic action, fresh direct
checks and a functioning source at use time. For a fuller example see
[the research workflow](../examples/discovery_learning.py).

## Settle a deferred reply

A trusted handler takes one immutable question. Return an `Answer` for
immediate settlement, or `None` to defer. The following continuation of
the example simulates a separate owner answering after a restart. No
message leaves the process.

```python
queued = []
deferred = replace(grant, handler=queued.append)
registered = replace(
    host, discovery=replace(spec, inquiries={"lookup": deferred}, revision="deferred-1")
)
with TemporaryDirectory() as state:
    client = DiscoveryClient(state, {"app": registered})
    plan = client.preview("app", request)
    pending = client.run("app", request, request_id="two", plan_root=plan["root"])
    assert pending["reason"] == "pending_receipt"
    question, = queued
    assert question["fields"] == {"document": "orientation"}
    client = DiscoveryClient(state, {"app": registered})
    reply = Answer("curator", "record-7", {"dollars": 2})
    settlement = dict(question_id=question["id"], source=grant.source,
                      version=grant.version, respondent=reply.respondent,
                      reference=reply.reference, actual=dict(reply.actual))
    first = client.answer("app", "two", **settlement)
    assert first == client.answer("app", "two", **settlement)
    assert len(queued) == 1 and first["spent"]["dollars"] == 3
```

Use `expert`, `adjudication`, `dataset`, `document`, `external` or
`preference` to describe the channel. Pin source, version, respondent and
the exact host callback revision. A `Snapshot` pins the reference mapping.
The operator must also pin and protect the underlying content. Only allow
short public scalar fields in `allow`. Never put credentials, answer keys,
contact details, confidential content or bearer links in the question or
the returned handle. The operator controls authentication, actual deletion,
retention of records and any external delivery. A local timeout bounds
waiting. It cannot guarantee cancellation of a running callback or provider.

- Reserve the maximum before dispatch. Deduplicate at the provider using
  the original question ID. An uncertain delivery leaves the hold open.
- To dispute an estimate, pass `disposition="disputed"` and `reference=None`.
  The journal keeps the provisional amount without counting it as a final
  charge. Settle the authoritative bill inclusive of adjudication once.
  Use `reconcile` for a known bill that produced no usable result.
- An answer after expiry, cancellation or loss of rights still settles the
  charge. The rejected handle cannot enter an evaluation. Overruns retain
  the bill and cancel further spending. An exception from the host revocation
  callback denies access. A successful check must return the boolean `False`.
- Retention starts at settlement and also ends at the earlier grant or
  session deadline. Access checks run again before reuse. Preserve the same
  actor, registration, source identities and state directory when reopening.
  Recheck current authority independently at the serving boundary.

## Verify the value of a source

Use `librsi.discovery.source_value.evaluate_source` with a trusted final
receipt from `Sessions.store.receipt`. A receipt digest detects accidental
mixing or editing. It cannot authenticate an untrusted issuer. Supply the
same fresh, independent cases to `control` without the source, `assisted`
with the source and `direct` with a cost-matched search alternative. Include
acquisition in the price. Use the same clock for the development cutoff,
outcome availability and `now`. Keep the assessment look counter and
one-use panel assignments in the controlling host. Use `census=True` only
for a complete finite population.

Exclude answer-bearing sources and declare aliases in `answer_identities`.
`calibrated` is a host attestation. If a proxy is used, screen fresh independent
references with `DevelopmentScorer.check_drift(observations, ledger=ledger)`
and requalify any failing calibration. Keep the matching record with the
comparison. Evaluate a separately measured `fallback` for absent serving
rights. Check the returned `route` and `accepted` together. Verify recurring
retrieval cost, response time and all other deployment constraints directly.

Use `stress` with named development failures, bounded mutations and a
`Ledger` to construct difficult synthetic cases. Preserve their ancestry.
Pass the resulting cohorts to `refresh(previous, source, generated=..., ...)`
to exclude them and the prior observations from a new independent `CaseSource`
split. Preserve the returned provenance with the measurements.

## Ask for a preference only when it changes a choice

Call `librsi.discovery.preferences.review(goal, reports, scope=..., price=...)`
with development comparisons only. Inspect `comparison` and present the two
feasible alternatives, cost and scope. Supply each response as
`Preference(question_id, response, cost)` to the next review. Responses can
be `left`, `right`, `tie`, `uncertain` or `decline`. Replaying one answer
does not add a charge. Conflicting answers remain in the history. The host
is responsible for obtaining and metering responses.

A determinate review can propose a different ordering or a choice among
host-supplied weights. Only `approve(scope=..., expected=review.root,
accept=True)` adopts the proposed goal. A refusal preserves the existing
goal. Hard constraints and confidence requirements remain fixed. Start a
new plan and qualify the revised objective with fresh evidence.
