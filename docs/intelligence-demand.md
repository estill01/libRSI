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

Read `need.requirements` for the open questions in priority order. Repair
known failures first, seek evidence for each missing observation, and look
for a method when there is a supported shortfall. An explicit request can
also open an investigation. Each local requirement binds one subject to the
exact demand. Only a separately authorized projection may leave the client.

## Use a local sum and count

Some meters keep a running total and discard individual records. An
authorized application can issue a `MeanWindow` for one development
window. For example, a queue recorded 240 reads across 20 requests.
The operator also checked coverage and the absence of failed requests.

```python
from librsi.intelligence.demand import MeanWindow

meter = MeanWindow(
    target=target.root, source=digest("admitted-window-18"),
    metric="work", unit="reads", total=240, samples=20,
    complete=True, failures=0,
)
measured = derive(target, mean=meter)
assert (measured.observed, measured.gap, measured.support) == (12, 4, 1)
assert derive(target, mean=meter, minimum_support=2).status == "unresolved"
```

`source` commits to the actual private measurement, its revision and
authority. `target` includes the criterion, owner, unit and incumbent.
The host verifies both before use, stops on withdrawal and supplies fresh
identities for subsequent windows. Never disclose these identifiers as
public topics. Keep authored goals, prior revisions, delegation, conflicting
priorities and deadlines with the owner. Where those facts matter, bind
them through `Target.criterion`. An inferred need can follow a declared
goal. A meter with no target requires an owner decision before comparison.

The primary mean is `total / (scale * samples)`. Supply an integer sum of
the scaled readings. A sum and count give one measured window, regardless
of the number of samples. `minimum_support` cannot certify independent
examples from that count. The meter must apply any required minimum
sample size itself. A zero count has no mean. Omit the window in that case.
With the defaults, coverage and failures remain unknown. Preserve secondary
metrics and per-case guarantees as open questions. Use only one source
at a time and keep the resulting gap separate from the benefit of a
proposed action.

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
Choose acquisition, commissioning, contribution, sponsorship or evaluation
explicitly. The first two are scanned by default. Use
`intents=("evaluate",)` for an evaluation-only hint. A reader may check it
under separate authority. A purchase or commission requires another lead,
its own terms and any applicable new evidence.
Matching a topic or covering a named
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

## Receive an interpretation without installing a knowledge service

The host chooses a service, verifies its operation and build, and creates
opaque handles for the authorized inputs and exact recipient context. Its
private registry binds these handles to the demand, task, target revision,
owner, authority revision, purpose and approved selection. A public hint can
be considered before an interpretation is available. The service may return
a limitation. The receiver decides whether to seek more evidence.

```python
from librsi.intelligence.demand import Evidence, Request, assess

request = Request(
    request_id=digest("one-off-example"), destination="reviewer",
    operation="check", build=digest("reviewed-build"), sources=(lead.root,),
    context=digest("example-scope"), inputs=digest("example-inputs"),
    issued_at=101, expires_at=180,
)
answer = Evidence(
    request=request.root, operation=request.operation, build=request.build,
    receipt=digest("verified-record"), assumptions=digest("premises"),
    uncertainty=digest("range"), status="supported", verification="conditional",
    gaps=(), issued_at=102, expires_at=170,
)
grants.update(Check(need.root, action, request.root, request.destination)
              for action in ("disclose", "assess"))
reading = assess(
    need, [lead], request, permit=grants.__contains__, clock=lambda: 110,
    exchange=lambda payload: answer.encode(),
    verify=lambda sent, reply: sent == request and reply == answer,
)
```

This fixture exchanges one canned answer in memory. Replace both callbacks.
Use fresh high-entropy handles in practice. Hashing a guessable fact does
not hide it. The client owns transport, authenticated peer identity, replay
protection, data residency, live grants, metering and any credentials.
No default service is selected. The only outgoing bytes here are the
explicit `Request`. Only include source identities that may be disclosed.

For asynchronous delivery, persist the original private binding and use
`prepare` immediately before sending and `receive` with that same binding
on delivery. A host must authorize a specific request and exact destination,
including use of the inputs behind opaque handles. Recheck the original
scope, source heads, bindings, signatures and actual receipt. Set the
request expiry no later than any source expiry. Use a trusted seconds clock.
A nonmatching request, build, operation, lifetime or unauthenticated result
cannot be admitted. Review a delayed answer against today's permissions.
A failure produces no retry. The transport must deduplicate the request ID
and handle an unknown charge through the [existing call owner](intelligence.md).
Neither function places an order or reserves funds.

A service that cannot disclose assumptions or resolve a binding returns
an appropriate limitation. Keep applicability, conditional verification,
uncertainty and empirical premises separate. To use an ordinary
[local screen](intelligence-understanding.md), call `review` with
`dependencies={"request": request.root, "demand": need.root}`. Then call
`Assessment.local(need, request, result, uncertainty=pin)`. Use a trusted
local build and retain the native result alongside the assessment.

## Compare whole alternatives

```python
from librsi.intelligence.demand import Alternative, compare
from librsi.intelligence.selection import Offer

trial = Alternative(
    demand=need.root, expires_at=180,
    offer=Offer("pilot", "experiment", ("local-v2",), benefit=6, cost=2),
)
buy = Alternative(
    demand=need.root, expires_at=180, leads=(lead,), assessment=reading,
    downside=2,
    offer=Offer("index", "license", (lead.root,), benefit=16, cost=3,
                implementation=2, verification=1, uncertainty=2, delay=2),
)
grants.update({Check(need.root, "appraise", buy.root),
               Check(need.root, "use-evidence", reading.root)})
plan = compare(need, [trial, buy], now=111, available=6, delay_price=0.5,
               permit=grants.__contains__)
assert plan.ranking == ("index", "pilot", "stop")
assert plan.estimates["index"]["net"] == 7
grants.remove(Check(need.root, "inspect", lead.root))
assert compare(need, [trial, buy], now=112, available=6,
               permit=grants.__contains__).choice == "pilot"
```

Use one commitment per demand. The revision, currency, amount of use and
baseline must match. The host prices the whole route in one currency.
[Native selection](intelligence-selection.md) charges acquisition, setup,
verification, risk, the uncertainty allowance and priced time. The
`downside` valuation is a floor on that allowance, counted once. Supply
the supervised cost and evidence commitments to the host before granting
`appraise` or `use-evidence`. The latter confirms that every premise holds
in this context and the verified scope is adequate. Unknown valuation
holds acquisition. A joint route needs all lead roots in execution order,
one joint applicability record and one forecast covering interactions.
Adding headline gains can double count overlapping benefits.

Supply direct methods as local, experiment, computation or model offers.
These kinds describe methods the owner can already invoke under separate
controls. For acquisition use knowledge, license, advice or combined with
acquire leads. To price commissioning missing evidence, use a research
offer with a commission lead. Inquiry does not presume the answer. Unknown
benefit cannot win. The selection retains a zero-value stop option and
the reasons for every ineligible route. Feed only permitted development
work to the existing [acquisition policy](intelligence-selection.md).

## Check the price against a rival

Use `price_limit` privately to vary one quoted cost. It recomputes the
direct forecast at current terms and holds the rest of the route fixed.

```python
from fractions import Fraction
from librsi.intelligence.demand import price_limit

grants.add(Check(need.root, "inspect", lead.root))
limit = price_limit(need, [trial, buy], "index", now=113, available=20,
                    quantum=0.01, delay_price=0.5, permit=grants.__contains__)
assert limit.competitor == "pilot" and limit.break_even == 6
assert limit.maximum == Fraction(599, 100)
```

Here the method is worth 10 before paying the seller. The experiment
is worth 4. A price of 6 would only tie. The highest cent increment that
strictly improves on the experiment is 5.99. A cash cap of 6 would leave
just 3 after fixed setup and verification charges. Use one quantum of the
declared currency. `maximum=None` means no defensible price under the
stated assumptions. Zero means the route still wins at zero cost to
acquire. The owner's minimum margin is also strict. The result is
sensitive to alternatives, volume, deadlines and risk. Reprice a bundle
as a whole. The calculation omits any learned override. Never treat the
result as a bid, negotiating instruction or permission to accept a
different quote. Recheck the actual new commitments in a fresh comparison.

## What could a new observation change?

Before commissioning a test, compare acting now with the best response
to each **observable answer**. Supply the private model of plausible
cases and their relative weights. The same test can pass on both a
good method and a poor one. The recipient cannot distinguish them from
that answer alone.

```python
from dataclasses import replace
from librsi.intelligence.demand import Scenario, information

possible = [
    Scenario(case="fit", answer="pass", weight=3, net={"apply": 20, "pilot": 4}),
    Scenario(case="false-positive", answer="pass", weight=1, net={"apply": -8, "pilot": 4}),
    Scenario(case="misfit", answer="hold", weight=2, net={"apply": -18, "pilot": 4}),
]
value = information(need, possible, basis=digest("check-v1 and price assumptions"))
assert (value.fixed_action, value.fixed) == ("pilot", 4)
assert (value.informed, value.perfect, value.gain) == (10, 12, 6)

lab = replace(lead, intent="commission", item="check", terms=digest("lab quote"))
ask = Alternative(
    demand=need.root, expires_at=180, leads=(lab,), forecast=value.root,
    offer=Offer("ask", "research", (lab.root,), benefit=10, cost=4, delay=1),
)
grants.update({Check(need.root, "inspect", lab.root),
               Check(need.root, "appraise", ask.root)})
study = compare(need, [trial, ask], now=113, available=6, delay_price=1,
                permit=grants.__contains__)
assert study.choice == "ask" and study.estimates["ask"]["net"] == 5
```

Use signed integer ticks in the owner's currency for the same horizon
and feasible actions throughout. Include downstream costs in each net
amount. Stopping has value zero. Specify missing estimates as `None`.
An inconclusive answer with known consequences can instead be a shared
answer group. The returned expectations are exact fractions. A missing
payoff withholds the estimate. The private basis binds the operation,
prices, population and assumptions. Retain the input model alongside
`value.root` and the quote. Pin the underlying model with `forecast` on
the alternative. Even a change that leaves prices and averages unchanged
then invalidates a previous appraisal. The owner checks the model and
the conversion from ticks before approving that appraisal.

Here the offer's whole expected benefit is 10. Deducting 4 for the test
and 1 for delay leaves 5, one unit above the direct pilot. Using the
increment of 6 as the whole benefit would subtract the alternative twice.
The perfect-information bound of 12 assumes access to the hidden case.
The actual test cannot provide it. Recheck feasibility, evidence, cash
and authority for each later action. This analysis neither predicts the
weights nor reserves money for future work.

## Price each participant's decision

Use an explicit scan intent and a matching offer kind for these
appraisal-only alternatives. Each uses one exact lead, current inspection
rights and a separate approval to appraise its private terms.

| Lead intent and offer kind | Whose decision | What to count |
| --- | --- | --- |
| `evaluate` | Prospective recipient | Value of deciding with a restricted answer, fee, delay, uncertainty and follow-up costs |
| `sponsor` | Prospective funder | Own expected benefit from the result, contribution to the work, obligations and delay |
| `contribute` | Prospective worker | Expected collectible compensation and permitted reuse, cost of conducting and verifying work, uncertainty and delay |

Each participant supplies its own demand, feasible alternatives, forecast,
budget and grants. Compare the local alternative in the same menu. Do
not also deduct its value as a cost. If aggregating across parties,
reconcile payments as transfers before estimating joint benefit. Never
infer another participant's decision, available funds or consent.

For example, a sponsor values a result at 14 and a contributor expects
to receive 7. Both allow one unit for uncertainty and one for delay.
The sponsor pays 7, leaving 5. The contributor would spend 3 to do the
work, leaving 2. With a direct alternative worth 4 each, the sponsor
would fund the work and the contributor would decline. The [role
tests](../tests/test_intelligence_demand_participation.py) vary price,
authority, time and access while holding the shared evidence fixed.

These estimates cannot be registered as dispatch routes, used as a
commission or converted into purchase permission. The owner handles
contact, commitments, funds and delivery separately. An actual acquisition
needs an acquire lead, terms, applicability evidence and a fresh comparison.

## Request a commission

Use `commission(need, menu, plan, signal, now=..., available=..., permit=...)`
with a separately reviewed [research signal](intelligence-opportunities.md).
The signal names an approved public alias, ticket, topic, lifetime and
commitment to an approved public brief. Never insert private demand hashes.
This operation recomputes the comparison and requires separate grants for
the signal's disclosure and the precise choice and brief. The latter
subject is `digest([plan.root, signal.root])` for the selected issuer.
Changed context, price, availability or choice requires a fresh decision.
The function returns a reviewed signal. The host still controls sending,
signing a quote, funding and ledger settlement. A worker separately
decides whether to accept it with `opportunities.consider`. Verify live
rights and exact terms again at each effect. No receipt grants deployment.

## Reconcile absolute measurements

Keep an owner's metric definition, aggregation, unit, time horizon, priority
and guard rules under a versioned `Target.criterion` digest when adapting
another interface. A target's `horizon` is the count of uses over which to
price a route. A wall-clock duration needs a separate volume estimate.
An inferred objective is a hypothesis. Supply `origin="inferred"` and a
separate `Check(need.root, "confirm-objective", target.root)` before
selection. No inferred goal, ranking or forecast constitutes consent.

```python
from librsi.intelligence.demand import Window, Outcome, followup

registered = Window(demand=need.root, selection=plan.root,
                    intervention=digest("installed-index-v1"),
                    start=140, end=160, scale=10, estimate=72)
# Persist the window root before collecting any new observations.
pinned = registered.root
report = Outcome(window=pinned, status="adverse", samples=10,
                 actual=130, evidence=digest("observed-counters"))
observation = followup(need, [trial, buy], plan, registered, report,
                       expected_window=pinned, expected_outcome=report.root, now=165)
assert observation["signed_error"] == -58
assert observation["investigate"] and not observation["primary_met"]
```

Supply the expected outcome root from independently accepted, current
evidence. The host owns assignment, version verification, the observation
panel and the admissibility of its mean. One integer divided by the scale
is one absolute reading of the primary metric. Signed error is favorable
when positive, in the same scaled units. Here the mean is 13 reads against
7.2 forecast. Neither number is a financial result. A separate adverse
finding still matters if the primary target was met. `withdrawn` and
`unknown` have zero available samples and no reading. Reconcile actual
charges and causal controls separately. Use fresh development evidence
and separate permission for any subsequent learning.

## Learn which leads merit attention

Keep a broad, chronological inventory as the fallback. Review a sample of
unshown leads independently. Record `Feedback` with the original demand,
released lead, family, evidence commitment, `role="development"`, actual
exposure (`shown`) and explicit assessment (`wanted`). A click or the
absence of a purchase does not establish value. If an outcome informs a
label, retain the control, horizon, costs and reasons under its evidence
commitment. Until reviewed, set `wanted=None`. Reconcile corrections and
withdrawals with the evidence owner before using any history.

Use `fit_attention(target, history, value=..., cost=..., permit=...)`
with the value of one useful alert and cost per alert in common units.
Each independent development family has one vote. Each row requires a
current `learn` grant on its exact feedback root in its original demand.
The [router](../src/librsi/discovery/routing.py) learns one split or a
constant from topic agreement, declared capability coverage and intent.
Outcome fields, exposure and item identities are unavailable as predictors.
Unknown labels affect coverage counts only.

Run `preview(need, leads, proposal, families=..., permit=..., now=...)`
on the full fresh catalog, mapping each lead root to its independent
family. Use the same target and a `use-policy` grant on the rule root in
the new demand. Keep the host-supplied family map stable across aliases,
translations and revisions. Unseen combinations abstain. `inventory` is
the entire permitted scan. `ranked` keeps arrival order within proposed
alerts, abstentions and deferred items. No lead disappears. Revoke any
training grant to stop the proposal and continue with `scan` under the
separate inspection rules. The host checks authority in one consistent
snapshot, invalidates dependent caches and removes private records on
withdrawal as required. No learning, notification, disclosure or adoption
runs in the background.

See [focused examples](../tests/test_intelligence_demand_attention.py).
For learning the value of **acting** on an opportunity, retain separate
[decision episodes](intelligence-selection.md) and eligible outcomes.
An alert preference cannot justify an acquisition or a deployment.

## Learn from a measured action

Keep two records. `Outcome` reports an absolute measurement. A
`Realization` is the owner's separate, attributable comparison of the
chosen action with its control. Pin the registered window and the actual
outcome. Supply the independent development family, evidence for both
assignment and measurement, higher-is-better utility before and after in
the common currency, actual inclusive cost, any priced elapsed time and
remaining uncertainty. Keep the raw measurements with the owner.

`episode(need, menu, plan, window, outcome, value, now=..., permit=...)`
requires an exact `learn-outcome` grant on the realization in this demand.
The host must check the paired evidence, role, costs, current learning
rights and dependencies. The function checks the decision, original
terms, registration and observation before projecting one development
episode. It refuses unavailable observations and positive credit on an
adverse outcome. Late or over-budget work retains its charges without
reward. Reusing a window cannot manufacture independent support.

Use the [existing policy comparison](intelligence-selection.md#test-a-change-to-the-selector)
under an owner-specific memory profile. Include the owner, objective,
measurement and grant revisions in the policy dependencies. Rebuild with
current permissions after withdrawal. Reconcile unknown charges separately.
Do not publish private episodes or train on protected comparison panels.
The [synthetic policy exercise](../tests/test_intelligence_demand_learning.py)
changes the recommended action after separate approval, then returns to
the direct forecast on lost eligibility or an adverse monitoring result.
The owner still controls every actual change.
