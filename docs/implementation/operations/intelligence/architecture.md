# Distributed intelligence and knowledge architecture

[Open the work graph](../graph.html#L1) · [Read the register](../register.json) · [Trace the original owners](README.md) · [Check current capabilities](../current.md)

An application can run unmodified with no outside service. To add a
supplier or make the application a producer, start from the investigation
that owns the measurements. One host can fill both roles. Every transition
between owners needs its own data scope, grant, cost record and independent
test of what the returned record means.

This page describes the target and the interfaces that compose it. **Use the
register for delivery status**. A named interface on an open task is a
design commitment. A checked task links to assertions about the behavior
under the tested conditions. Approval of another installation, field utility
and production readiness require their own records.

## Target flow

```mermaid
flowchart TD
  Host[Host objective, activity, authority and incumbent] --> Decision[Existing investigation]
  In[Optional outside opportunity] --> Rank[Local prioritization and stop rules]
  Rank --> Decision
  Decision --> Choice[Estimate net value and verify live authority]
  Choice --> Stop[Defer or stop]
  Choice --> Local[Local reasoning or search]
  Choice --> Consult[Scoped question or worker experiment]
  Choice --> Import[Acquire a pinned discovery or knowledge pack]
  Local --> Judge[Independent local test against alternatives]
  Consult --> Judge
  Import --> Check[Check lineage, terms, premises and overlaps]
  Check --> Judge
  Judge --> Record[Retain the comparison and limitations]
  Record --> Review[Owner decision and monitoring]
  Record --> Product[Reusable observation, optional computational interpretation]
  Product --> Share[Explicit sharing or restricted derivative]
  Share --> Import
  Update[Correction or withdrawal] --> Check
  Update --> Review
  Record --> Policy[Eligible development outcomes]
  Policy --> Qualify[Compare policy with direct methods and incumbent]
  Qualify -->|Owner approves| Choice
  Decision -.-> View[Read-only Observatory evidence]
  Record -.-> View
  Check -.-> View
  Review -.-> View
```

The owner can accept advice for testing and decline it for use. An adopted
change has an additional host review, target check, separate deployment
grant and rollback path. A withdrawal fences future use. Terminating a
worker or reversing a deployed change requires its own operation.

## Which code to extend

| Responsibility | Native owner and optional connection | Handoff invariant |
| --- | --- | --- |
| Objective, discovery and prioritization | [Application paths](../applications/README.md), [opportunities](../../../intelligence-opportunities.md), L9 and L21 | Treat a suggested hypothesis, method, question or experiment as input. The host supplies the trial, criterion, opportunity cost and permission. |
| Proposals, revision, interpretation | [AdaptiveLoop](../learning.md), [reasoning adapters](../../../intelligence-adapters.md), L3–L5 | Disclose only the approved projection. Bind the answer to the original request. Keep full private prompts and feedback with the owner. |
| Selection and further learning | [Source ranking](../../../intelligence-selection.md), Discovery ResearchMemory, L7–L8 | Include stopping, unresolved costs, model calls, implementation, delay, verification and failure. Learn from permitted cases and evaluate on disjoint panels. |
| Dispatch and settlement | [Advisor and CallBook](../../../intelligence.md), [Discovery inquiries](../../../intelligence-inquiry.md), [workers](../../../intelligence-delegation.md) | One activity has one charge. The session owns its inquiry. A worker's record substantiates the caller's charge. An uncertain charge remains held. |
| Representation | [Conditional review](../../../intelligence-understanding.md), [scoped claims](../../../exchange-scoped.md), L6 and L16 | Keep the source, calculation, inputs, mapping, omissions, evidence and prediction separate. A missing premise or opaque representation cannot establish applicability. |
| Production | Discovery Catalog and [replayable findings](../../../intelligence-production.md), L10 and L16 | Record methods, failed attempts, controls, evidence identities, conditions, uncertainty and open questions. An ordinary observation works offline without an application-specific knowledge processor. |
| Multi-source reuse | [Pack and Library](../../../intelligence-composition.md), L17–L20, Catalog and its [live issuer](../../../discovery-issuer.md) | A pack references its members. Recheck the complete dependency chain, holders, grants and recipient facts. Count dependent evidence once. Imported content retains its original restrictions. |
| Independent transfer | [Exchange](../../../exchange.md), [recipient](../../../exchange-recipient.md), L12, L22–L23 | A standalone graph has no package. An attached publication must match an actual release. A pack identity never fills the package field. Test against the recipient's own incumbent. |
| Explanation and verification | [Application and native receipts](../../../observatory-intelligence.md) and [composition reviews](../../../observatory-composition.md), L11 and L19 | An operator sees decisions, alternatives, ineligible choices, ceilings, actual costs, evidence and reversals. Opening a view or replaying an export must never reissue work. |

## Wire and storage boundaries

Use explicit imports from `librsi.intelligence` submodules. No configuration
automatically selects an outside provider. An application may choose to
pin one verifier and hold if unavailable.

| Record | Consumer needs | Retain locally |
| --- | --- | --- |
| Question and reply v1 | Typed stage, approved fields, operation and request identity, contract, terms, expiry and complete bill | Source authentication, owner grant, preview and ledger |
| Selection and consultation | Eligible alternatives, snapshot commitment and dispatch disposition | Local forecasts, checks, projections, history and the actual invoice |
| Product v1 | Exact body digest, observations, comparison procedure, hypotheses, outcome, uncertainty, limitations and evidence ancestry | Raw inputs outside the approved data scope and live source authority |
| Pack v1 | Canonical manifest, member roots, parent links, representation bindings and explicit cross-member mappings | Individually approved bodies, live grants, revocation journal, fresh recipient observations and independent test |
| Derivative | Bind parent roots in `Comparison.capture` and `produce`, then register the extended pack. Use `Library.respond_derivative` for a new reader. | Original and derivative grants, additional holders and latest source status. Ordinary catalog export remains fenced. |
| Issuer refresh | Authenticated response to a fresh, scoped request for the exact findings | Trusted verifier, current grant and origin routing |
| Exchange | Curated contribution, exact current release, attached knowledge where present and independently bound local mapping | Recipient assessment and authorization to act |

Never infer a right from a digest. Bind observation, disclosure,
experimentation, expenditure, licensing, contribution, training and deployment
separately. Adaptation and composition can require additional grants.
A service cannot approve its own use, alter a protected test, count two
views of one case as independent or turn a forecast into measured benefit.
Keep original, richer knowledge available through its separately authorized
owner. A reduced graph can verify only the portion whose meaning survived.

## Compatibility checklist

Use the [installed build identity](../../../build-identity.md) on each side.
Keep the source revision, full Python tree, portable evaluator subset,
wheel bytes and installed assets separate. Two distributions advertising
the same version may differ in any of these fields. Retain the approved
installation for comparison. An interoperable candidate still needs review
by the host enforcing that approval.

| Direction | Versioned identity | First independent check |
| --- | --- | --- |
| Host to provider and back | `librsi.intelligence.question/v1`, `librsi.intelligence.reply/v1` | [Stage and original request](../../../intelligence-contracts.md), permitted projection and invoice |
| Agent to host | `librsi.research-signal/v1`, `librsi.research-suggestion/v1` | [Purpose and independent trial](../../../intelligence-opportunities.md), live authority, target and expiry |
| Optional discovery | `librsi.interest/v1`, `librsi.lead/v1` | [Approved projection and current inventory](../../../intelligence-demand.md), fresh visibility and independent local use checks |
| Host-supplied computation | `librsi.applicability-request/v1`, `librsi.applicability-evidence/v1` | [Bound service answers](../../../intelligence-demand.md#receive-an-interpretation-without-installing-a-knowledge-service), separate disclosure, authentication, premise and uncertainty checks |
| Producer to recipient | `librsi.intelligence.product/v1` | [Trusted body and historical replay](../../../intelligence-production.md), measurement basis, method and scope |
| Multi-source reuse | `librsi.intelligence.pack/v1`, `librsi.intelligence.pack-review/v1` | [Manifest, current grants, evidence groups and target](../../../intelligence-composition.md). A retained review has no present authority. |
| Issuer to recipient | `librsi.discovery.grant/v1`, `librsi.discovery.challenge/v1`, `librsi.discovery.snapshot/v1` | [Authenticated live issuer](../../../discovery-issuer.md), exact audience, roots, purpose and grant revision |
| Recipient calculation | `librsi.understanding.v1` | [Native interpretation](../../../intelligence-understanding.md), fact versions and provenance, explicit projection losses |
| Operator evidence | `librsi.composition-review/v1` | [Match the redacted projection](../../../observatory-composition.md) to the owner review and measured comparison. No credentials or calls to authorities. |
| Control study | [Metered inference v1](metered/README.md) | Match both fixture hashes, rerun arithmetic, screening, contribution and local trial decisions |

Use the decoder for that exact operation. Refuse unknown envelope versions,
unexpected fields, missing pins and unapproved conversions. An explicit
[scoped namespace](../../../exchange-scoped.md) defaults to `librsi`.
Keep an unfamiliar representation opaque until the owner approves an
interpreter and loss accounting. Do not release or execute a richer artifact
based on a successful subset check.

## Parallel work and merge order

Use the [ready queue](../graph.html#L1) and the task's `needs` array.
The following areas have separate file owners and can be prepared in
parallel. A dependent check waits for its inputs.

| Work | Primary change area | Evidence to deliver |
| --- | --- | --- |
| L16, L17, L18 | `intelligence.production` then `intelligence.composition` | Cold replay, negative and failed cases, missing premises, independent evidence groups, changed grants and transitive withdrawal |
| L20 | `discovery.issuer` and `discovery.knowledge.Catalog` | Independent process, authenticated fresh challenge, subset revocation, changed destination, offline failure and no onward share |
| L21 | `intelligence.opportunities` and proposed research inputs | Measured native trial, independently rejected suggestion and explicit owner policy |
| L23 | Metered inference reference controls | Versioned claim and local mappings, release, adverse net return and reproducible decisions |
| L19, L12 | Observatory projections then producer and recipient example | Compare a saved timeline with trusted owner records, including a blocked derivative and a later correction |
| L22, L13 | Installed-process evidence and matched six-arm evaluation | Record exact wheels and instructions. Freeze comparison inputs and accounting before scoring. Preserve losses, disagreements, missed gains, uncertainty and subsequent reuse. |
| L14, L15 | Independently maintained adapters and operating sites | Exact version acceptance, independent replication and comparative value after all charges. An isolated local check cannot decide these gates. |

The [controlled example](metered/README.md) uses synthetic metered inference. At 1,000 requests,
a first pass and 600 forwarded calls can reduce the gross bill. Check the
recipient's quality constraint, minimum pricing, setup, acquisition,
verification and ongoing overhead before spending or claiming a benefit.
Compare local search, an ordinary model, computational advice, retrieved
knowledge, delegated work and the owner's automatic choice on matched inputs.

[Run the installed transfer](transfer/README.md) for a complete local
L12 and L22 investigation. The same measurement supports three different
pricing decisions. Keep the historical review when upstream evidence
changes. Only a fresh check can justify continuing use. This local
two-installation check leaves independent operation and field value open.

[Recompute the six strategies](strategies/README.md) for L13. A single
training history governs both later windows. The host pays each cost
exactly once, including the cost of learning and choices it later rejects.
The predeclared model stand-in and local worker leave live provider value
open. Preserve the losing comparison against fixed delegation.

[Rehearse a publication correction](qualification/README.md) through the
Exchange API. A local registry owns publication review. Producers must
propagate a revoked contribution explicitly. Recipients retain negative
evidence through a new version and refuse stale advice. A separate
[derivative rehearsal](qualification/README.md#follow-two-generations-of-dependent-findings)
checks two generations after a narrower grant, a corrected original
and an upstream withdrawal. Use the
[independent qualification worksheet](qualification/operators.md)
with actual owners for L14 and L15. The worksheet and synthetic replay
confer no operating permission.

## Finding an opportunity before choosing a source

The [M workstream](../graph.html#M1) closes the gap between measured
activity and an owner-priced menu. Keep each choice with its existing owner.

1. A local application names the objective, target revision, baseline,
   desired change and horizon. A bottleneck's share of activity alone
   cannot estimate savings. Preserve observations that contradict the goal.
   A [local meter](../../../intelligence-demand.md#use-a-local-sum-and-count)
   can provide a sum and count. One observed window supports a mean.
   A per-case guarantee or a claim of independent replication needs
   additional evidence.
2. The application can search locally, receive authorized metadata or
   explicitly approve a narrow public interest. Keep personal evidence,
   budgets, questions and bindings private. A lead can arrive before a
   license or the contents needed to test it.
3. A local verifier records conditional meaning for an exact source and
   target. The recipient supplies forecasts for complete alternatives.
   Use the existing source selector and separate authorization for each
   disclosure, inquiry, commission, trial, adoption and later use.
4. Observe the result including misses, failed experiments and expense.
   A host can target its own ranking, resource use or research method.
   Evaluate proposed changes against strong simple alternatives on new
   families before any change in operation. Keep monitoring and rollback
   with the owner.

The same flow must work on a standalone installation with no account,
catalog, model or central scheduler. A shared service may operate its own
investigations from separately admitted observations. It must not learn
from a private lookup by default.

An owner can also estimate whether asking a question will improve its
decision. Group the possible situations by **what the answer reveals**
before choosing a response. A party funding a measurement and one
providing it have different costs, outside options and authority. Keep
each comparison private. A beneficial result for one party establishes
neither consent nor value for another. Compare realized benefit with the
best feasible course of action without that measurement.

## Resume a change

1. Check `git status --short` and `git log -5 --oneline`. Open the graph at
   the task ID. Read the existing implementation and the named assertions.
2. Locate the accountable host, trusted pins, unsupported inputs and effects.
   Extend that workflow. A new transport usually needs no new scheduler.
3. Add an adverse test and a successful use through a public entry point.
   Use a fresh recipient directory and a second process when testing transfer.
   Retain the exact approved build for historical replay.
4. Change `register.json` and [current.md](../current.md) together when
   exposing a route. Add precise evidence and explain what remains unknown.
   Rebuild and verify the graph. Keep old evidence tied to its original source.

```sh
python -IB docs/implementation/operations/plan.py --ready
python -IB docs/implementation/operations/plan.py --impact L16
python -IB docs/implementation/operations/plan.py --capability K43
python -IB docs/implementation/operations/plan.py
python -IB docs/implementation/operations/plan.py --check
```

For calibration and field work, see the [qualification ledger](../qualification.md).
Only publish source, generic interfaces and intentionally public synthetic
records. Keep consumer credentials, installation approvals, private evidence,
hosted operations and terms with their respective operators.
