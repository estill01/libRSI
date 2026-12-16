# libRSI implementation tracker

Start with the [operational program](implementation/operations/README.md),
[current capability guide](implementation/operations/current.md) and
[interactive graph](implementation/operations/graph.html). They connect
the original implementation, current public interfaces, experimental
checks and remaining external dependencies. Sections below are historical
programs with their own completion rules.

The [transfer register](implementation/transfer/README.md) covers portable claims,
recipient decisions and independent evidence about when knowledge transfers.
Its [dependency graph](implementation/transfer/register.json) keeps the earlier
implementation and Exchange checkpoints intact.

The [review and Exchange register](implementation/exchange/README.md)
tracks the follow-up audit and the [shared registry](exchange.md). It
retains the discovery release as a separate evidence baseline.

The [computational improvement program](implementation/program.md)
contains the dependency graph, integration waves and verification results.
Its [machine-readable register](implementation/program.json) retains each
specification item, audit recommendation and acceptance scenario. Blocks
B17–B24 extend the original 220 records with 32 items covering
[bounded improvement sessions](sessions.md). The
[extension qualification record](implementation/session-verification.md)
distinguishes functional checks from measured policy outcomes.
The [integrated recheck](implementation/session-recheck.md) preserves that
evidence and adds [per-task results](implementation/session-integrated.json)
for all 32 requirements against the recorded session revision.

B25–B33 add 20 items on [bounded exploration and strategy reuse](adaptive-search.md).
See [adaptive verification](implementation/adaptive-verification.md) for
the study protocols, affected regressions and distribution checks.
The register retains all 252 earlier records. Live validation is deferred.

B34–B50 add 90 [discovery requirements](implementation/libRSI-discovery-plan.md).
The [interactive tracker](implementation/program.html) includes all 362
work items, dependencies and execution evidence. See [discovery qualification](implementation/discovery-verification.md)
for the integrated checks and their limits. The first 272 records
retain their historical conclusions. A study can measure a loss or give
an inconclusive result even when its implementation passed all checks.

## Previous program · Failure-informed proposal learning

- Tracker status: `completed`
- Tracker sequence: Blocks 0–2
- Program identity: `proposal-learning`; qualify references as `proposal-learning/Block N`.
- Repository: `https://github.com/estill01/libRSI`
- Baseline: `4f06a6ced8898ca3d75182172d40070d963bc125` on main.
- Governing objective: the September 10 direct user request in task `01a088ad-fde7-7941-9f42-6427f5f0b269` to retain and learn from unsuccessful proposal operations, experiment with improving proposal generation itself, and provide that capability generally in libRSI rather than only in Graphy.
- Canonical owner: `docs/tracker.md`; historical queue `proposal-learning/Blocks 0–2`; authoring accepted at `5fd952a9`; Blocks 0–2 accepted; reviewed implementation merged to main in PR #44; no remaining Block.
- Direct range: all three Blocks through installed standalone use, scoped upstream publication and main integration. Internal Stops are not final-return authority.

## 1. Purpose and intended outcome

An ordinary libRSI consumer can inspect what a learning attempt proposed and measured,
why it ended without adoption, and what was actually spent. A bounded later attempt
uses that exact history, may request reflection, and tries an evidence-informed
revision. The change target can itself be a proposal generator: revised generator
settings must earn acceptance from measured usefulness of their downstream proposals.

Completion means a standalone installed example actually rejects an initial revision,
uses its retained observations to formulate a different approach, measures a better
proposal generator on fresh held-out cases, adopts it through existing native owners,
reopens storage and uses the adopted generator on a new ordinary input. This is a
framework demonstration with deterministic, input-driven reasoning, not a claim that
LLM quality or an external consumer workload has improved.

### Mission frame

- Primary outcome: reusable failure-informed proposal learning and measured improvement of proposal generation in libRSI.
- Observable completion: exact native rejected and accepted results, retained operation/feedback records, public source and tests, installed-wheel restart and a later generated proposal produced by the adopted generator revision.
- Ordinary effect classes needed: isolated library/docs/example/test edits, local Python environments and offline experiments, scoped commits/pushes, PR and authorized main integration; no consumer rollout is needed.
- Hard direct authority or safety boundaries: existing evidence/evaluation/application owners and user instruction to preserve ongoing Graphy/Patent work; preserve their exact installed libRSI pin and private environments. No paid provider calls, production activation, new service, model-weight training or release tag.
- Material goal alteration or reversal: moving learning semantics into Graphy, substituting a canned acceptance, ending at a history dashboard, or changing fixed acceptance rules instead of improving proposals would change the goal.

### Target-product capability frame

- Applicability: `consequential`.
- Applicability rationale: changes reusable adaptive proposal context, follow-up behavior and operation records while retaining native acceptance and effect boundaries.
- Direct product sources: direct user messages in this task; baseline `docs/adaptive-operation.md`, `docs/consumer-integration.md`, `src/librsi/facade/learning.py`, `src/librsi/improvement/policy.py`, `src/librsi/rsi/records.py`, and `AGENTS.md`.
- Product thesis and intended effect: any embedded consumer can turn unsuccessful attempts into useful future experiments and evaluate revisions of its own proposal generator.
- Protected capabilities: no mandatory dependencies, host-neutral records/storage ports, exact identities, bounded work, old-pass replay, held-out separation, explicit activation and native rollback/currentness.
- Architecture strategy: compose existing LearningStore/RuntimeStore, Observation, ReasoningRequest/Result, Investigation/Improvement/RSI workflows; expose derived history and freeze its safe projection into new pass inputs.
- Requested capability: retained attempt inspection, bounded failure-informed follow-up, optional reflection, and a usable proposal-generator self-change example.
- Proportionality: implement generic behavior in existing facade owners and supply one standalone consumer adapter; no graph dependency, separate telemetry database or automatic scheduler.
- Tradeoffs: additional bounded history validation and optional reasoning calls cost time; fail-closed replay and held-out isolation take precedence over convenience. Host execution costs have declared partial scopes.
- Uncertainty: no paid model budget or production scoring corpus is supplied; actual offline outcomes demonstrate the mechanism, not general provider/model superiority.

## 2. Target architecture and authority boundaries

`Completed native attempt → exact operation-history view → allowlisted historical
training feedback → optional reflection → new hypothesis proposal → existing trials,
selection and governance → explicitly authorized adoption → later ordinary use`.

The history view is derived from canonical records; it grants no acceptance or
activation. The proposer-safe projection excludes full terminal trees, held-out
inputs/outputs, free-form review/failure text and automatic causal-truth claims.
New pass inputs freeze selected history, ordering, policy and provider identities.
Legacy pass inputs reconstruct their original requests unchanged. The host still
owns scoring, actual effects, storage implementation and scheduling/fenced profile
ownership. A bounded explicit follow-up may reuse a failed pass's training batch;
it must name its predecessor, preserve baseline/scoring identity and use fresh
held-out cases. Defaults retain fresh-feedback scheduling and one proposal call.

## 3. Existing owners to reuse

| Concern | Existing owner | Treatment |
|---|---|---|
| Durable inputs/completed work | `LearningStore`, `RuntimeStore`, `local/learning.py` | Reuse public ports; add no parallel store or workflow authority. |
| Operation/feedback records | `Observation`, native Action/ActionResult/Outcome and learning measurements | Derive history; record scoped durations for new learning-pass host calls. |
| Proposal and reflection | `reasoning/` and `facade/learning.py` | Compose existing typed request/result semantics and durable actions. |
| Evidence and acceptance | InvestigationWorkflow, ComparativeSelectionPolicy, ImprovementWorkflow, RSIWorkflow | Reuse unchanged acceptance/rollback authority. |
| Proposal-generator target | LearningAdapter and versioned TargetSnapshot | Use the same strategy mechanism; host adapter measures actual downstream proposal usefulness. |

## 4. Prior-work and source-adaptation map

| Source or predecessor | Exact revision/hash | Disposition | Owning Block | Remaining work |
|---|---|---|---:|---|
| Accepted adaptive-operation Blocks 0–2 | `docs/implementation/adaptive-operation-20260906.md`, SHA-256 `7fa50f0f76b7bc9299098d0bb4b51fc844ae1803759bca7e45a9125ea2a5cd73` | Preserve byte-for-byte historical acceptance; no Block renumbering | 0 | Extend the maintained facade without changing prior receipts. |
| Native comparison/investigation/self-change contracts | baseline `4f06a6ced8898ca3d75182172d40070d963bc125` | Reuse | 0 | Provide the missing feedback composition. |
| Completed Graphy pilot | Graphy main `03e2233b270ecccf98521962a6acee1b113225d0` | Design motivation only | 2 | No source/evidence import or new consumer requirement. |

All older implementation documents remain historical/noncompeting as classified in
the preserved predecessor and `docs/implementation/README.md`. The completed old
three-Block program is replaced only as the current queue by this new three-Block
program; no accepted Block identity or result is altered. No required successor
queue is omitted.

## 5. Scope, non-goals, and proportionality

In scope: bounded history, safe previous-attempt context, explicitly bounded follow-up
on consumed training data, optional single reflection call, learning-pass operation
telemetry, and actual standalone improvement of a configured proposal generator.

Out of scope: ordinary task-exception persistence (its existing exception contract
remains), automatic background scheduling, unbounded retries, model-weight training,
full provider/child-process CPU billing, distributed storage, consumer deployment,
new transport, replacement evaluation/governance or a release/tag. Successful task
feedback and native learning-pass failure records remain available. Unknown costs
are unknown, not zero. No change to existing Graphy or Patent Studio pins.

## 6. Block execution contract

1. Execute the full range 0–2 in order. Authoring acceptance, reviews, commits and handoffs are internal checkpoints; continue to the actual terminal outcome.
2. Mark each table/header in progress before its implementation. Preserve old accepted tracker bytes, earlier evidence and other worktrees.
3. Use one existing reviewer for bounded authoring and exact-candidate source/outcome review; no supervisor or agent fleet. Finish likely-mutating review before expensive final validation.
4. Repository invocation envelope: owned checkout `/srv/graphy-worktrees/librsi-feedback-20260910`, private Python 3.13 environment `/srv/patent-studio/private/librsi-feedback-20260910/venv`, editable install from this checkout, native `python -m pytest`/ruff/mypy with checked-in pyproject and tests/conftest. No borrowed mutable imports or Git/Python path overrides. Evidence is under `/srv/patent-studio/private/librsi-feedback-20260910`.
5. Validate focused invariants first, then one fast suite and affected slow adaptive/store/reasoning/workflow tests following `AGENTS.md` and `docs/testing.md`. Reuse passing proof for unchanged source; widen only for a named affected invariant. Full global coverage is required for a broad core-runtime change or release, neither planned here. Preserve CI's existing checks.
6. Bound history selection and follow-up depth explicitly; one optional reflection and one proposal call per pass. Consumer adapters retain per-call time/resource limits. Measure native call counts and scoped wall/process CPU without adding nested durations or claiming provider totals.
7. Keep the public example offline, within three learning passes, at most two candidates and bounded disjoint cases per set. Preserve real negative results and raw outputs; diagnose failures before retrying. No provider calls or acceptance literals in demonstrations.
8. Commit coherent verified candidates, push the owned branch, review exact revisions and append corrections. At terminal, publish a PR and integrate reviewed changes into main under standing user authorization; do not repin consumers or publish a release.
9. No optional supervision binding is available/required for this task. Reconcile the complete user range and current deliverables locally at every boundary without inventing a supervision ledger or asking for Resume.

### Completion-evidence template

Authoring independently accepted at `5fd952a9c5ca38bc1bee60118fe040bdc4cc842c`; review SHA-256 `f6904df0ff552596acb3913886b2d0ffc0cb2d2c687f5b8565cb6271fca49e14`.

Record exact implementation commit and source hashes, inputs and observed native
results, focused/mapped tests, independent review and corrections, actual operation
cost scope, installed source/artifact, accepted status and push/main disposition.
Preserve historical results rather than relabeling failed or stale proof.

## 7. Status and required order

| Block | Scope | Depends on | Status |
|---:|---|---|---|
| 0 | Inspect bounded native learning history and operation telemetry | — | `completed` |
| 1 | Learn from failed attempts through bounded reflection and follow-up | 0 | `completed` |
| 2 | Demonstrate and deliver reusable proposal-generator improvement | 1 | `completed` |

Required order: `0 → 1 → 2`.

## Block 0 — Inspect bounded native learning history and operation telemetry

Status: `completed`

### Objective

Consumers can inspect bounded attempts and their exact native provenance, training observations and measured learning-pass execution scope through the public library.

### Target-product capability delta

- Posture: `consequential`.
- Intended capability gain: Consumers can inspect bounded attempts and their exact native provenance, training observations and measured learning-pass execution scope through the public library.
- Potential capability loss or regression: replay drift, accidental held-out feedback, or unsupported adoption claims.
- Protected-capability effect: preserve exact source identity, bounded work and existing native acceptance/effect owners.
- Architecture and operating-model effect: extend the reusable facade and consumer adapters without host-specific state authority.
- Tradeoff and source evidence: bounded context and optional reasoning add cost; the direct request and baseline adaptive/consumer contracts require reusable behavior and truthful outcomes.

### Inputs and dependencies

Existing canonical learning inputs, native results, runtime histories and public store ports; no earlier Block dependency.

### Required work

- Add a bounded public history projection tied to exact pass input, proposal, candidate and native result roots, distinguishing failure/rejection/disabled activation/rollback from adoption.
- Make proposer-safe historical training context a distinct allowlisted projection; exclude full nested terminal trees and held-out/free-form review or failure contents.
- Record explicit logical ordering in new pass inputs; do not treat sorted pass_ids as chronology. Legacy ordering remains explicitly unknown/deterministic.
- Retain scoped elapsed/process CPU and known usage for new learning-pass host calls through existing records; distinguish nested action timing, unknown costs, reused work and failed calls.

### Scope and non-goals

History projection and learning-pass operation records only. Ordinary task exception behavior, proposal request changes and follow-up execution belong outside this Block.

### Deliverables and recorded state

Owned source, public behavior, focused tests and exact native/evidence roots establishing the objective; immutable prior evidence remains historical.

### Resource and economy contract

Section 6 governs the shared invocation envelope, bounded normal path, proof reuse and widening triggers. Review before expensive final mapped validation; no repeated producer after unchanged acceptance.

### QA and independent review

Use the existing reviewer for exact-source and substantive outcome acceptance. Mechanical tests do not establish proposal quality or substitute for inspecting actual outputs.

### Acceptance

- Public history API and native-derived attempt records are reproducible after reopening and through the non-subclass LearningStore adapter.
- Historical attempts cannot assert current strategy authority; exact roots/stages and missing measurement scope are explicit.

### Negative tests

- Reject cross-pass/profile substitution and malformed historical records; preserve missing legacy telemetry as unknown.
- Do not leak nested held-out or free-form failure/review content into the safe projection; reject contradictory new ordering.

### Completion evidence

Accepted source `7ee704c` (initial candidate `b4551e5` corrected after independent review).
Public history retains real rejected attempts after reopening through both included
and non-subclass consumer stores. Saved-input/run substitution, malformed scores,
sequence conflicts and held-out/free-form context exclusion have focused coverage.
New action costs are inclusive, nonadditive host scopes; missing provider/child costs
remain unknown. No proposal-generation quality claim is made at this Block.

Focused history: 16 passed in 140.45 s. Existing store/port and reasoning contracts:
48 passed in 2.17 s. Ruff passed; mypy passed nine source modules. Original 10-pass /
2-fixture-access-failure receipt remains preserved; corrected tests inspect the
canonical value rather than the encoded record map. A later lint-only default
argument preserves the same synchronously consumed malformed test values.
Independent corrected-source receipt SHA-256
`6436735dd96ca19223ca29af5ac9826d76ab959a1976c943f4580588cf438835`.
Evidence: private `librsi-feedback-20260910/block0-{corrected,mapped}.log` and source
review receipts. Full-range reconciliation: Block 0 accepted, Blocks 1–2 still
required; no terminal-return authority at this checkpoint.

### Stop

Stop before new proposal/reflection or follow-up behavior owned by Block 1. This is an internal checkpoint within the full range.

---

## Block 1 — Learn from failed attempts through bounded reflection and follow-up

Status: `completed`

### Objective

A later bounded learning pass can use exact unsuccessful-attempt feedback to request reflection and propose a materially different approach without replay drift or held-out leakage.

### Target-product capability delta

- Posture: `consequential`.
- Intended capability gain: A later bounded learning pass can use exact unsuccessful-attempt feedback to request reflection and propose a materially different approach without replay drift or held-out leakage.
- Potential capability loss or regression: replay drift, accidental held-out feedback, or unsupported adoption claims.
- Protected-capability effect: preserve exact source identity, bounded work and existing native acceptance/effect owners.
- Architecture and operating-model effect: extend the reusable facade and consumer adapters without host-specific state authority.
- Tradeoff and source evidence: bounded context and optional reasoning add cost; the direct request and baseline adaptive/consumer contracts require reusable behavior and truthful outcomes.

### Inputs and dependencies

Block 0 accepted; existing reasoning schemas, native proposal runtime, LearningPolicy and learning workflows.

### Required work

- Freeze bounded compatible historical context and exact references into every new enabled pass; reconstruct legacy pending/completed passes using their original request/configuration shapes.
- Add opt-in single reflection using the existing reasoning kind and durable action/result workflow; failure ends the pass without an unreviewed fallback and reflection never becomes evidence or approval.
- Support an explicit failed-predecessor follow-up using its consumed training batch under a finite lineage-depth allowance; require the same current baseline/scoring and fresh held-out inputs. Default scheduling still requires new feedback.
- Feed safe context/reflection into the next proposal request. Prevent unbounded repeat attempts and respect the configured generation/evaluation budget; keep native acceptance and rollback unchanged.

### Scope and non-goals

Generic facade composition and its policy/configuration only; no host-specific semantic logic, automatic scheduler or evaluator rule changes.

### Deliverables and recorded state

Owned source, public behavior, focused tests and exact native/evidence roots establishing the objective; immutable prior evidence remains historical.

### Resource and economy contract

Section 6 governs the shared invocation envelope, bounded normal path, proof reuse and widening triggers. Review before expensive final mapped validation; no repeated producer after unchanged acceptance.

### QA and independent review

Use the existing reviewer for exact-source and substantive outcome acceptance. Mechanical tests do not establish proposal quality or substitute for inspecting actual outputs.

### Acceptance

- Failure-informed proposals and follow-up run through normal public adapters after restart; limits and unsafe predecessor/case changes fail closed.
- Old persisted passes recover/reuse exactly and do not rerun saved provider actions; reflection is optional and each enabled pass makes at most one reflection plus one proposal call.

### Negative tests

- Reject reused/renamed held-out cases, another profile/baseline/scorer, adopted predecessors, conflicting pass options and exhausted follow-up depth.
- Malformed/failed reflection cannot produce adoption; historical failure text cannot enter proposer input; an interrupted recorded action resumes without duplicate completed calls.

### Completion evidence

Accepted runtime source `0c629c6` (candidate `c6038fd` corrected for cross-round
held-out separation). Frozen safe history, optional durable reflection and bounded
follow-up are public facade behavior. New/current and selected historical training
cannot expose earlier evaluation sets; every new pass uses fresh evaluation inputs.
Same-pass replay still reconstructs exact old inputs. Actual canonical traces from
the installed `c775bb41` wheel cover legacy pending and completed recovery.

Focused checks: 18 passed in 50.32 s, including a valid reflection, two actual native
candidate trials and six training measurements ending honestly without improvement.
Fast regression: 615 passed, 312 deselected in 71.56 s. All adaptive/history slow
checks: 31 passed in 633.29 s, including included/non-subclass store adoption,
interrupted recovery and rollback. Global source/test/example Ruff passed; mypy
passed 159 source/example modules. No core workflow or acceptance semantics changed.
Corrected-source review SHA-256
`6956f2816ffc99f057b8ec403c46aea01ab4e6e37b36e534973091e19cca467c`.

Delivery-gate correction `3ec470f` repairs the previously failing main generic audit
fixture from 102 to 104 files after the prior stateless comparison addition. Exact
old roster reconstruction and zero leakage were independently reviewed (receipt
`7c03bf55fc31a5eb355a639fc826b5bc3fec87cace6cd8c9536da550664dafab`);
26 static audit/negative checks passed in 3.03 s. Audit rules and all generic runtime
bytes remain unchanged. Old main's 892-pass/one-stale-fixture failure is preserved.

Private `librsi-feedback-20260910/block1-{corrected,fast,affected}.log` and review
receipts retain full results. These establish reusable mechanics and protected
boundaries, not improved generator quality. Full range remains open on Block 2's
installed standalone outcome and upstream delivery.

### Stop

Stop before public generator demonstration and upstream delivery owned by Block 2. This is an internal checkpoint within the full range.

---

## Block 2 — Demonstrate and deliver reusable proposal-generator improvement

Status: `completed`

### Objective

An installed standalone consumer actually improves the configuration that generates proposals, then uses the accepted generator on a later ordinary input.

### Target-product capability delta

- Posture: `consequential`.
- Intended capability gain: An installed standalone consumer actually improves the configuration that generates proposals, then uses the accepted generator on a later ordinary input.
- Potential capability loss or regression: replay drift, accidental held-out feedback, or unsupported adoption claims.
- Protected-capability effect: preserve exact source identity, bounded work and existing native acceptance/effect owners.
- Architecture and operating-model effect: extend the reusable facade and consumer adapters without host-specific state authority.
- Tradeoff and source evidence: bounded context and optional reasoning add cost; the direct request and baseline adaptive/consumer contracts require reusable behavior and truthful outcomes.

### Inputs and dependencies

Block 1 accepted; current public LearningAdapter/ReasoningBackend/store/RSI contracts and existing package build/CI.

Experiment protocol (independently reviewed before implementation): the changed
configuration belongs to a repair-proposal generator, initially restricted to
constant-offset fixes. Each case freezes a baseline affine program, three observed
input/output examples, two separate scoring probes, a numeric tolerance and a
budget of two distinct program proposals. The inner generator receives the
observations/baseline/budget only; the adapter executes its proposals on the probes.
Duplicate/malformed/failed proposals cannot increase the useful-proposal fraction.
First alternate offset estimators must be measured and rejected. Reflection must
identify nonconstant residuals from those actual measurements across cases before
proposing affine fitting. Pair fitting and regression may tie; neither is claimed
superior without evidence. Fresh outer cases qualify the resulting generator;
restart and new ordinary work test its consumption. A valid-context ablation removes
failure history/reflection while retaining ordinary feedback and the same budget.
Count real generated repairs and measured program outputs; report measured cost
scopes without equating equal proposal counts with equal CPU cost.


### Required work

- Supply a maintained standalone example whose adaptive target is a versioned proposal-generator configuration and whose score is measured usefulness of the proposals it actually produces under equal finite budgets.
- Run an initial rejected attempt, retain its actual observations, derive reflection/revision from those observations, evaluate on fresh held-out problems and obtain existing native adoption/restart/ordinary-use evidence.
- Demonstrate that disabling/removing relevant failure feedback prevents the claimed learned path or changes its outcome; do not key acceptance or the successful strategy only on pass IDs or canned outcomes.
- Document normal use, history/telemetry scopes, follow-up and reflection settings, storage obligations and limits; build/install the wheel, run the public example outside the source checkout and verify actual reopened native state.
- Complete mapped tests and independent source/outcome review, preserve the predecessor and evidence, push reviewed changes and verify upstream main integration without changing consumer pins.

### Scope and non-goals

Library public example, documentation and qualified upstream delivery only. No claim of trained model weights, general provider quality or deployed consumer improvement.

### Deliverables and recorded state

Owned source, public behavior, focused tests and exact native/evidence roots establishing the objective; immutable prior evidence remains historical.

### Resource and economy contract

Section 6 governs the shared invocation envelope, bounded normal path, proof reuse and widening triggers. Review before expensive final mapped validation; no repeated producer after unchanged acceptance.

### QA and independent review

Use the existing reviewer for exact-source and substantive outcome acceptance. Mechanical tests do not establish proposal quality or substitute for inspecting actual outputs.

### Acceptance

- The actual target revision is the generator configuration; the later output contains a proposal generated by that adopted revision and measured downstream benefit rather than a manually substituted task strategy.
- Installed execution imports only public libRSI and standard-library dependencies, works without Graphy/Patent Studio, and retains exact failed and accepted native records across reopen.
- Required focused/fast/affected-slow tests and exact source/outcome review pass; final branch and main contain the reviewed implementation and honest evidence.

### Negative tests

- A missing history signal, failed review/verification, fabricated score or unchanged generator cannot be reported as learned/adopted improvement.
- Keep held-out outcomes out of proposal construction, preserve baseline on rejection and do not treat acceptance rate or proposal count as downstream benefit.

### Completion evidence

Accepted source `2a80219f95497d23148499d41daaf2b6f859a595`, library runtime
`0c629c6`, merged without source changes by
[PR #44](https://github.com/estill01/libRSI/pull/44) to main
`69c370adb029ca92430e25505b83f4d9a5d41773` (tree
`31f25119fb334c912992846626fe8f5454dc2d59`). Independent source receipt
`block2-source-review.md` SHA-256
`16b8e4bc6b70039133f83555bca3ee25d303cd6f07108a3dc2445831f266c486`
and outcome receipt `block2-outcome-review.md` SHA-256
`36b70e1a5b01a04eacd4bcd6873b6ef7907d7153c2dde4ec29722290cb5c54e7`
are retained under the private evidence root in Section 6.

The built wheel SHA-256 is
`071de94003adf7054973516bde74c799b1d526dc31a9b5778b6521f9eb4773d6`;
all 154 installed Python files matched the source, and the copied standalone
example SHA-256 is
`de698be8fc00b7aab929dbc26f311540788f2859e0369a6396312aa4e21a926b`.
A clean installed Python ran it outside the checkout with `-I`, no Graphy,
no Patent Studio, no provider calls, two native learning passes, exit zero and
empty stderr. Wheel/sdist audit and installed dependency check passed.

Observed evidence:

| Measurement | Original generator | Learned generator / control |
|---|---:|---:|
| Fresh held-out case 1, useful proposals out of budget 2 | 0 | 1 |
| Fresh held-out case 2, useful proposals out of budget 2 | 0 | 1 |
| New ordinary case after reopening, same-case comparison | 0 | 1 |
| Valid control without failure history/reflection, four measurements | — | 0 each |

The first native result was inconclusive, with facade disposition
`no-supported-revision`, root
`16f130b42941401ed0fd456dd203610878b4c8c7aaa6064c25ea488a263b57e7`.
Measured failed residuals `[4, 6, 8]` and `[0, 4, 8]` informed the reflection
and affine pair/regression hypotheses. The verified result root
`267a9ce80f0f4df117eebbbf77e1f38e7fe97dbd5dc23b37f57bc875810b846b`
retains independent native review, explicit approval, application and verification.
Its active generator (`affine` / `pair`) is
`75134583b8fd48492cb6af822337e3d0711eda6ab973025d66c82ba852348c0a`;
new ordinary task root
`bb36b0601c046a6344dfe245e603c79180700ca3933f279eb19aa8b634531914`
uses that same revision. Pair/regression tie; pair superiority is not established.
Native verification reuses the fresh outer comparison cases; it is not another
independent sample.

Independent review reopened the installed native store without calling the
producer/evaluator, verified 51 canonical artifacts and the active/task bindings,
recomputed 22 retained measurement rows from actual program outputs, and confirmed
all 54 store files remained byte-identical. Complete raw evidence is
`installed-demo/evidence.json`, SHA-256
`db4ac0e87fabbca479d6496d9a62155283f0754005f5952c61d3267d09cd6d23`;
independent readback is `block2-outcome-readback.json`, SHA-256
`12978a5fc7b3059d47c520a0bed1d70ccdcf527c5dcd7dd74d9bc72800435ad3`.
These support one deterministic synthetic demonstration, not general model quality,
production usefulness, a performance improvement or consumer activation.

The enclosing installed process measured 60.607927 seconds wall and 56.597526
seconds CPU (53.946124 user + 2.651402 system), peak child RSS 129756 KiB,
including startup, admission, controls, ordinary use and final serialization.
The example's 59.192198-second wall / 55.362516-second CPU interval and its
17 native operation scopes are nested, not additive. Provider/other-child usage
remains unknown. Outer cost receipt `block2-process-cost.json` SHA-256 is
`82d05363879a427568de9ed544d30a91469f16c291999f17ffa7433cf8eb888c`.

Validation: six focused example tests passed in 0.32 seconds; unchanged Block 1
runtime proof was reused (615 fast, 31 affected adaptive/history and 18 focused
checks, with overlap). Ruff lint/format over `src tests examples` and mypy over
160 source/example files passed. The 26 static generic-audit checks passed after
reconciling the inherited 102-file fixture to the two previously reviewed
comparison modules; no leakage assertion was relaxed. All three supported-Python
[PR CI jobs passed](https://github.com/estill01/libRSI/actions/runs/34457769680).
The existing full main regression/coverage
[run 34458394485](https://github.com/estill01/libRSI/actions/runs/34458394485)
was still running when this receipt was written; it is preserved, not claimed
passed or waived. The final documentation-only receipt reuses these exact source
and test inputs without starting a duplicate full regression. No release/tag or
consumer pin/environment was changed.

### Stop

Stop before consumer repinning/deployment, paid model experiments or release publication outside this request. This is an internal checkpoint within the full range.

---

## 8. Verification matrix

| Capability/invariant | Primary Block | Integration Blocks | Terminal proof |
|---|---:|---|---:|
| Native history/provenance, truthful scoped telemetry and legacy ordering | 0 | 1, 2 | 2 |
| Frozen historical context, held-out isolation, bounded reflection/follow-up and old-pass replay | 1 | 2 | 2 |
| Actual proposal-generator change, independent acceptance, restart/new ordinary proposal and installed public API | 2 | — | 2 |

## 9. Final completion definition

All three Blocks are accepted against current source. The installed public example
contains a real failed attempt, uses its retained evidence to improve proposal
generation, measures downstream improvement on fresh held-out problems, obtains
native acceptance, reopens and produces a new ordinary proposal with the adopted
generator. Required tests/reviews pass, owned changes are pushed and reviewed main
integration is verified. No Graphy-specific learning semantics or consumer rollout
is required; no general LLM-quality claim is inferred from the offline demonstration.
