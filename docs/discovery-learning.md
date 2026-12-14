# Reusing discoveries and qualifying a research policy

Run the controlled example from the repository with
`python examples/discovery_learning.py`. It uses registered offline sources,
the session controller, fresh direct checks and disposable SQLite profiles.
It never sends a request to a provider or updates a production system.

In the first matched comparison, both runs can spend 40 fixture credits. Direct
search gains 25 percentage points for 32 credits. The approved policy gains
50 points for the same 32 credits. When the classification rule reverses, the
transferred procedure loses to direct optimization. An independent observation
retires the policy. The next investigation falls back to direct search and
retains the baseline. New calibration labels and a new independent comparison
qualify the opposite rule.

| Measured local work | Credits |
| --- | ---: |
| Six development investigations, including two credits for each label batch | 60 |
| Two fits, two research comparisons, three transfer comparisons and a separate drift check | 1,657 |
| Four matched application runs and one fallback investigation | 112 |
| **Total** | **1,829** |

The fixture uses the session dollar meter at a modeled rate of one credit per
computation unit. External charges are zero. The designed reversal tests the
software. It establishes no estimate of performance or payback on other tasks.

## Bind the profile

Keep a separate trusted profile for each authority, accounting unit and data
owner. Bind the same database and profile to both stores so development and
protected-panel exclusions apply across both. Existing `DiscoveryLibrary` rows
keep their original roots. Use `catalog.retain(Finding(entry, "observed"))` for
an existing eligible measured development entry. Preserve its evidence and
applicable ancestry. No legacy row gains automatic serving eligibility.

```python
from librsi.discovery.knowledge import Catalog
from librsi.discovery.learning import Episode, ResearchMemory, ResearchPolicy

path = "work/research.sqlite"
pins = {"objective": "quality-v1", "evaluator": "direct-1", "workload": "v1"}
with ResearchMemory(path, profile="owner") as memory, Catalog(path, profile="owner") as catalog:
    for run, family in (("r1", "a"), ("r2", "b")):
        event = Episode(
            run, 0, family, "generation", {"shape": "smooth"},
            {"direct": 1, "reorder": 1}, "reorder", 0.15, 1,
            probability=0.5, reason="randomized development comparison",
        )
        memory.record(event, catalog=catalog, dependencies=pins)
    proposal = ResearchPolicy.fit(memory.episodes(), scope="ranking", dependencies=pins)
    advice = proposal.choose(
        stage="generation", features={"shape": "smooth"},
        alternatives={"direct": 1, "reorder": 1}, fallback="direct", budget=1,
    )
```

These two illustrative observations exercise the estimator. The returned
`advice` can be evaluated in isolation. To use an approved revision in a session,
register its exact root, scope as `family`, dependencies and profile in
`DiscoverySpec` alongside the corresponding `memory`. The host owns all action
implementations, grants, fallback, evidence and review requirements. Keep
`policy_root` unset to collect episodes without applying a learned policy.
An optional `catalog` supplies proposals from local or authorized shared history.

## Keep learning and evaluation separate

An `Episode` identifies a decision by run and step. Exact replays are idempotent.
Record available alternatives and their quotes before selection, the chosen
method, any known choice probability, actual inclusive cost and metered usage.
The signed reward is measured development benefit before research expense.
Use a distinct method ID for a compound action and record its `components`.
Credit stays with the combination. Keep a complete log of failed, censored,
invalid, rejected and stopped work. A timeout has no performance observation.
Keep delayed rewards with their original decision and set `delay` to the number
of future uses before benefit begins.

Use `Episode.from_trace` with timestamped `Feature` values when processing a
mixed host log. Only development features available by the decision step are
projected. Directly supplied feature maps are host attestations. Pass short,
public scalar descriptors and stable opaque lineage identifiers. Never supply
case content, private labels, protected scores, residuals or assessment details.
Supply *all* entity, ancestor and source identities for overlap checks. No local
system can detect an omitted relationship or an undisclosed sensitive meaning.
A run ID, episode key and content root all identify the same training source.
For example, a replay using an episode root as its parent counts in the
original support cluster. A task derived from any of those identifiers or
the evaluated policy cannot serve as an independent qualification problem.
A session keeps private assessment observations in its own account.
`memory.history()` and `catalog.assessments()` are restricted operator views.

The estimator matches the exact feature schema and categorical values. Numeric
similarity uses the smallest coordinate agreement, scaling absolute distance by
the larger of one and the two magnitudes. The default minimum is 0.8. A method
needs at least two independent development tasks. Related tasks are pooled
transitively. A proxy sign reversal in a direct development spot check
excludes that proxy from selection and nearest-positive transfer in the
matching context. Register a separate direct fallback. A retired proxy
cannot be used as a fallback, and any known proxy used as the fallback at
a final gate raises an error. A failed decision can record a measured loss.
Timeouts have costs but no reward.

| Stage | Examples of decisions and credit |
| --- | --- |
| `diagnosis` | Localize a cause or try a falsifier, ranked by observed downstream benefit per cost. |
| `experiment` | Choose a fidelity or discriminating probe. Preserve paired proxy and direct spot checks. |
| `generation` | Select a template, composition, search or transfer method. Optional seeded exploration retains a known selection probability. |
| `persistence` | Price switching, acquisition, continuation, reuse and stopping over the requested demand horizon. |

An action score subtracts one task-level standard error and reported uncertainty
from the estimated benefit, then deducts expense at the host's common `price`.
The effective cost includes missing and unsuccessful attempts. Zero-priced
actions remain eligible. Supply `stop` at zero if stopping belongs to the
decision set. Insufficient overlap returns the authorized fallback. These
estimates are descriptive. They cannot identify what an untried alternative
would have achieved. Use `policy.transfer` as a simple nearest-positive comparator.

## Derive, test and retract a discovery

1. Use `Catalog.capture` with an ordered operation sequence, parameter bindings,
   requirements, features, uncertainty, costs and versioned dependencies.
   `KINDS` covers implementations, algorithms, compositions, failures, empirical
   relationships, optimization methods, diagnostics, cost models and principles.
2. `catalog.principles(dependencies=pins)` aligns operation sequences, parameter
   types and bindings across at least two independent successful source families.
   It retains failed conditions, counterexamples and invalid observations.
   Shared run IDs, evidence, explicit ancestors and native parents connect
   observations transitively, even through a different procedure. Such a
   connected family contributes at most one independent observation.
   Check `support` for the independent count. Review the assumptions, observed
   parameter support and falsifiers before compiling a hypothesis.
3. A `Template` identifies a trusted host implementation, typed signature,
   required capabilities and minimum tests. Its `instantiate` method produces a
   native `Procedure` with an exact parent and explicit parameter bindings.
   Use optional `before` and `after` adapter procedures for differing interfaces.
   Authorization and signatures are checked before execution.
4. Use `catalog.replicate` to assess the frozen artifact on a new family. Supply
   fresh matched case IDs, complete ancestry, inclusive quotes for `direct`,
   `reuse` and `candidate`, the adaptation bill, and an independent evaluator
   returning a direct utility and required checks. Check `catalog.disposition`
   against the current profile before every reuse. Only `supported` gives
   evidence in the exact recipient, artifact, feature and dependency scope.
   Application always needs separate authority.
5. `withdraw`, `change_dependency` and expiry remove eligibility for affected
   sources and derived templates. `history(historical=True)` preserves local
   provenance. A current counterexample vetoes a matching suggestion, even
   when a later import is positive. Cite a current, independent successor
   using `superseded_by` to record a replacement. A circular, expired or
   withdrawn successor is ineligible. A fresh independent test is required
   for an expanded claim.

Sharing requires a curated public observation, a named `share_with` recipient
and a future `expires_at`. Export a canonical manifest with `owner.export`.
Use `reader.import_bundle(text, owner=owner, expected_digest=digest(text))` with
the digest obtained from an independently authenticated issuer channel.
Imports persist references and fingerprints. Reattach the trusted source through
`owners=(owner,)` when reopening. Missing authority, changed content, revoked
shares and expiry also hide dependent observations, including those that
refer to an imported run by alias. A recipient cannot share imported work
onward by wrapping it in a local observation. Call `owner.revoke(root, destination=...)` to
withdraw access. A recipient must separately protect and expire any copies of
the original manifest it kept. Private recipient assessments never travel in
the manifest.

## Qualification, economics and recovery

Freeze each `ResearchTask` with a fresh ID and ancestry, pre-decision features,
funded menu and independent fixed, adaptive and transfer-only controls. The
task's `horizon` is demand within that decision. Pass the separate expected
number of future investigations to `memory.qualify(..., horizon=...)` to
amortize research cost. Every learned stage must be presented for evaluation.
Each must choose an action different from its fixed default on at least one
independent task. The report lists any `unexercised_stages`. A pooled gain
cannot qualify a revision that always falls back at one of those stages.
The independent evaluator receives the task, a selected method ID and its
bounded ledger. Test the exact candidate and any incumbent. Only local offline
work is authorized by these comparison interfaces. Supply a parent `Ledger`
with explicit evaluation and compute limits. Inclusive quotes cover nested
computation. The profile counts failed comparisons and prior training costs
once. Review `history()["accounting"]`, including unresolved reservations.

Matched tests rotate arm order and require positive mean net effect above
the declared margin against every control. The one-sided exact sign test counts
ties as nonwins. The question is whether the probability of a gain above the
margin exceeds one half on independent tasks. Bonferroni correction covers
controls. Each comparison stream allocates `alpha / (k * (k + 1))` at look
`k`. Set a common error budget in advance and divide it across streams when
making joint claims. Any invalid arm prevents qualification. A harmed stage
vetoes pooled approval. The report separates gross effect, per-use value,
marginal net effect, lifetime net effect and a conditional break-even horizon.
With the default price of zero it reports no financial break-even estimate.
`comparison_metrics` measures missed targets, costs, censoring, realized reuse
and lost opportunities relative to observed arms only.

Only a trusted owner may call `memory.approve(evaluation_id, approval_id=...,
expires_at=...)`. It checks the tested root, lineage and current approval head.
Use `memory.active` before serving. An earlier assessment remains available
for audit even if its recorded panel fails today's independence or stage
coverage checks.
A changed workload, evaluator or dependency requires requalification. A fresh
independent `monitor` contrast can retire a harmful revision and restore a
previous eligible one. If none is eligible the host falls back to direct work.
Missing feedback cannot renew eligibility. Authenticate all decisions and use
a consistent trusted clock.

A lost worker leaves the exact protected panel consumed. Recover an existing
result by evaluation ID. For interrupted tests, reconcile the independently
known offline bill with `memory.reconcile` or `catalog.reconcile_transfer`.
No result or performance credit is inferred. Test again on a new panel. Keep
profiles on storage with reliable SQLite locking and protect the database and
its backups. Hash chains detect accidental edits and truncation within a
profile. They cannot authenticate a compromised host or detect wholesale
database rollback.
