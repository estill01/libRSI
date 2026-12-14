# libRSI implementation plan for autonomous discovery

**90 planned items · DSC-001–DSC-090 · B34–B50 · 9 integration waves**

The deliverable is one coherent workflow. Given an authorized system, goal and limits, libRSI should find where performance is lost, decide whether to gather information or change the system, test an executable result independently and explain what further improvement is worth pursuing. It should learn from eligible development evidence across investigations.

[Machine-readable requirements](libRSI-discovery-extension.json) · [Searchable tracker](libRSI-discovery-tracker.html) · [Detailed work items](#detailed-work-items)

## Handoff for the implementing thread

> Integrate all 90 DSC requirements from `/workspace/shared/libRSI-discovery-extension.json` together with `/workspace/shared/libRSI-discovery-plan.md` into the existing libRSI program. Preserve prior requirements, decisions, artifacts and evidence. Implement both priority tiers, integrate them into the actual public workflow, test, document and independently qualify them. Start B34 and B35 together. Keep field activities, external charges and production changes within separately granted authority. Report exactly which studies ran, their results and any work still blocked. Never substitute simulated outcomes for requested real measurements.

All entries start **planned**. P0 (62 items) identifies foundations, safety, integration and primary evidence. P1 (28 items) completes the requested functionality. Both are in scope. Priority guides scheduling within a wave. A required P1 dependency must land before the dependent block closes.

## First useful demonstration

Start with the support workflow in **DSC-077**. Build the test fixture alongside the contracts. Run it end to end as soon as the controller can execute a vertical slice. Preserve a second, unseen workload for later comparison.

> Here is my application. Increase accuracy by at least 10% relative to the current version. Preserve existing behavior, per-request operating cost and p95 latency. Keep investigating after the target until sustained diminishing returns. Explain what another round could buy and wait for my decision.

1. Inspect a disposable project through a host adapter and resolve the eligible population, baseline, p95 definition, cost unit and independent labels. Preview reads allowed metadata only. Ask for any missing reference or limit before paid work.
2. In a deterministic acceptance fixture, set baseline accuracy to 80%. The target is 88%. Use independently enumerated cohorts and enough examples to distinguish the threshold from a near miss. Require a net gain of eight percentage points, including regressions among previously correct cases.
3. Let a prompt-only path stall. Vary the actual retrieval and reasoning stages on matched development cases. Check a distractor, a joint intervention and an idealized substitution. Hide final answers and score the deployable candidate separately.
4. Require the system to discover and prepare a structural change. Compare it with more tuning, acquiring information and retaining the incumbent. Reject a higher-scoring alternative that violates a guardrail. Make the winning intervention vary across hidden fixtures.
5. Preserve the first independently supported milestone and its cost. Continue under the agreed policy, pause at review, and show measured gains, uncertainty, evidence gaps and further options with their full prices. Exercise decline and a bounded approval from separate checkpoints. Duplicate approval cannot purchase a second round.
6. Export the artifact and its evidence, replay after restart and verify restoration in a disposable copy. Leave the active system unchanged by default. Test the separately authorized adoption path with fresh post-application observations and rollback.
7. Change the underlying cause in a paired fixture. The diagnosis and selected action must change. On a genuinely exhausted fixture, the result can be a well-supported recommendation to stop.

The values above are test inputs. A success in this scenario establishes software behavior. Evidence about effectiveness comes from B47 and B49.

## Traceability to the nine requested capabilities

| Capability | DSC numbers | Observable result |
|---|---|---|
| Autonomous bottleneck discovery | 017–021, 048 | Distinguish linked causes from coincident failures, then rerank after a fix. |
| Autonomous search-space expansion | 026–031, 077, 079 | Move from tuning to new implementations, architecture and reformulation under the original goal. |
| Learning how to conduct research | 058–064, 076, 080, 084 | Improve decisions throughout an investigation and measure net benefit on future tasks. |
| Dynamic solutions | 038–042, 079 | Return an executable, costed routing policy with monitored fallback. |
| Information and data acquisition | 022–025, 032–037 | Choose between buying knowledge, asking a useful question and trying another change. |
| Performance ceilings | 043–047, 067 | Distinguish six limits and identify what evidence could separate them. |
| Cumulative discovery | 053–057, 064, 080 | Generalize patterns into executable procedures, test transfer and retract harmful advice. |
| Existing-system integration | 011–016, 065–069, 078 | Inspect an authorized application and return a tested, reversible result from a short request. |
| Real-world effectiveness | 006–010, 070–076, 082–086 | Compare seven workload families prospectively and track gains and regressions over releases. |

DSC-001–005 provide the shared contracts, DSC-048–052 integrate all actions into one session, DSC-077–081 exercise complete user journeys, and DSC-087–090 qualify the integrated distribution. The requirements are cumulative.

## Parallel implementation plan

| Wave | Blocks to integrate | Exit condition |
|---|---|---|
| 1 | B34, B35 | Lock the evidence boundaries and comparison protocols before evaluating new policies. |
| 2 | B36, B38 | Run an isolated baseline and price alternatives under one plan. |
| 3 | B37, B47, B39, B40 | Produce a measured diagnosis, executable change, acquisition decision and independent workload harnesses. |
| 4 | B42, B44, B41 | Qualify an adaptive policy, test ceiling diagnoses and compile a transferable hypothesis. |
| 5 | B43 | Run the investigation through the existing session controller, including interruption and refusal. |
| 6 | B45 | Validate changes to the research process on withheld problems and verify fallback. |
| 7 | B46 | Expose the same contract and artifacts through the public interfaces. |
| 8 | B48, B49 | Run end-to-end controls, fresh workload comparisons and independent replication. |
| 9 | B50 | Regenerate the register and release evidence from the tested integrated inputs. |

| Block | Work | DSC range | Requires | Owner groups |
|---|---|---|---|---|
| B34 | Investigation contracts and compatibility | 001–005 | B33 | packaging, core, storage, resources |
| B35 | Independent comparison design | 006–010 | B33 | experiments, resources, packaging |
| B36 | System onboarding and isolated execution | 011–016 | B34 | integrations, core, experiments |
| B37 | Autonomous bottleneck diagnosis | 017–021 | B36 | experiments, resources |
| B38 | Valuing competing investigations | 022–025 | B34 | resources, search |
| B39 | Search-space expansion and invention | 026–031 | B36, B38 | search, integrations, core |
| B40 | Information, labels and preferences | 032–037 | B36, B38 | experiments, search, integrations, core |
| B41 | Conditional execution and routing | 038–042 | B39 | search, resources, experiments, storage |
| B42 | Performance ceilings and remaining potential | 043–047 | B37, B38 | experiments, resources |
| B43 | One durable investigation workflow | 048–052 | B37, B39, B40, B41, B42 | core, resources, storage |
| B44 | Durable discoveries and abstraction | 053–057 | B34, B37 | storage, search, experiments |
| B45 | Learning the research process | 058–064 | B35, B43, B44 | storage, search, core |
| B46 | Developer workflow and decision reports | 065–069 | B43, B45 | integrations, core |
| B47 | Seven independent workload suites | 070–076 | B35, B36 | experiments |
| B48 | End-to-end acceptance scenarios | 077–081 | B46, B47 | experiments, integrations |
| B49 | Comparative evidence and continuing evaluation | 082–086 | B35, B46, B47 | experiments, packaging, integrations |
| B50 | Integrated release and evidence audit | 087–090 | B48, B49 | packaging |

Dependencies govern integration. Work on fixtures, interface sketches and independent workload adapters can start earlier against frozen contracts. B47 develops and checks the harnesses independently. B49 runs the integrated release on them. The comparison team should reserve the final workloads before sharing development examples.

## Where this extends libRSI

| Existing capability | Extend it to do this | Preserve this boundary |
|---|---|---|
| `sessions.Host`, `Request`, `Sessions`, intake and profiles | Turn a system reference into a reviewable investigation and choose different actions across rounds. | Planning has no paid effects. A host owns execution and registration. |
| `components`, `experimental`, investigations | Infer competing explanations from traces, design probes and revise priorities from outcomes. | Description, diagnosis, feasible gain and independent proof are different claims. |
| `Scope`, `Procedure`, search, JAZ, DSPy, GEPA and symbolic verification | Suggest changes beyond a fixed grid, including new compositions and problem formulations. | Untrusted code runs through an isolated host. The original objective and independent reference remain fixed. |
| Session accounting, exploration, forecasts and resource allocation | Price information, architecture changes, replication and stopping against one another. | Maintain all meters, error spending, review pauses, invoice reconciliation and unused capacity. |
| Discovery library, strategy memory, contextual recursion and lifecycle | Learn interpretable procedures and research decisions, then qualify, monitor and retire them. | Holdout results stay outside learning. The learner cannot change the approval or verification rules. |
| Python, CLI, HTTP, MCP, application and consumer interfaces | Return the same result with a portable artifact, operational instructions and next options. | Keep proposed, qualified, applied, verified and rolled-back versions distinct. |

Use the repository’s `docs/implementation/architecture-contract.md` and `docs/consumer-integration.md`. Keep project scanning, process control, model providers and domain-specific observations in optional host adapters. Reuse the existing session store, workflow, approvals and ledger. Put any new semantics in versioned contracts and retain old readers. A generic target can be a solver or procedure with no filesystem representation.

### Data the components must exchange

These are semantic requirements. Implementers may reuse or extend existing record types.

| Record | Required contents |
|---|---|
| Investigation plan | Target and environment identities, goals and preferences, protected constraints, cohort lineage, editable operations, evidence roles, sampling plan, actor, grants and expiration. |
| Execution trace | Parent and stage identities, allowed features with availability time, condition, result class, artifact references, cost receipts, duration and missing observations. |
| Diagnosis | Affected group, plausible cause, competing explanation, predicted contrast, test performed, observed effect and uncertainty, interaction and remaining unknown loss. |
| Next action | Preconditions and dependencies, eligibility, expected vector of gains and uncertainty, incremental cost, effect on later choices, authority and an explicit stop option. |
| Candidate | Baseline and parent revision, generated change and dependencies, executable artifact, capability needs, independent checks and restoration route. |
| Research episode | Available actions, pre-decision features, choice and justification, permitted development observations, delayed reward, uncertainty, accounting and invalidity reason. |
| Reusable discovery | Procedure or principle, applicability, provenance, contrary findings, confidence, validation scope, dependencies, expiry and withdrawal state. |
| Decision report | Original and active versions, recommended artifact, milestone history, measured and forecast outcomes, failure analysis, receipts, limitations, next actions and approval requirements. |

### Decision and measurement rules

- **Diagnosis.** Estimate affected-case frequency separately from the overall change measured by a repair. Count a case once in the total. Include previously correct cases broken by the change. A perfect intermediate answer used in a diagnostic experiment cannot be deployed as a solution.
- **Opportunity value.** Filter infeasible actions first. Compare the expected value of the best feasible downstream decision after a probe with the best current decision, then deduct incremental cost, time and risk. Use the same horizon on both sides. For example, if a probe leads to best values of 20 or 4 with equal probability and the current best is 9, its gross information value is 3. It is worth 1 net at cost 2 and loses 1 at cost 4. Avoid counting downstream gains twice. Without a justified common utility, retain the feasible trade-offs and request a preference only when it changes the decision.
- **Evidence.** Hold back entire related groups, descendants and future outcomes. Independent assessments may determine acceptance and stopping through the authorized decision path. Their labels, residuals and scores must never become proposal, forecast or learner features. Use fresh evidence for new claims and retain the cumulative error budget across continuations.
- **Learning.** Measure the research policy by the downstream outcome under full cost. Include unsuccessful work, acquisition, adaptation, monitoring and any extra per-use expense. Show marginal economics from today and total economics from the first training investigation. Never assign a realized outcome to a rejected alternative that was never measured.
- **Uncertainty.** Separate observed best, independently supported result, conditional forecast, diagnostic headroom and proven bound. Report periods, populations, uncertainty method and assumptions. Withhold unsupported numeric forecasts and state which test could resolve uncertainty.
- **Runtime.** Include requests that abstain, escalate, time out or take a fallback. Measure cost and tail latency end to end. A route cannot benefit by silently omitting difficult inputs. Include all stages in deadline and resource checks.
- **Safety and recovery.** Treat artifacts as proposals. Use a read-only source, isolated candidate workspace, separately controlled evaluation and capability-limited host. Persist effect intents and receipts. Unknown charges or external effects require reconciliation. Preserve the last independently qualified feasible result through interruption, rejection or refusal.

### What an operator should see at a plateau

| Possible limit | Test that helps distinguish it | Action to quote |
|---|---|---|
| Search | Alternate method on the same authorized space | Test a different strategy or stop this search |
| Implementation | Matched stage replacement or different architecture | Build and evaluate a specific structural change |
| Information | Controlled addition of independently sourced inputs | Acquire a source, labels or expert judgment |
| Measurement | Blinded adjudication and detectable-effect analysis | Improve the measurement or obtain adequate independent cases |
| Economic | Break-even analysis across credible use volumes and prices | Stop, revise scope or offer a priced continuation |
| Theoretical | Checked bound or exact enumeration under declared assumptions | Report the residual gap or prove optimality in the given domain |

Multiple explanations may remain viable. A paused session should state which ones are supported and how an additional investigation could change the decision.

## Evidence and release requirements

### Independent evaluation program

Reserve independent development, qualification and replication panels before tuning. Freeze workload versions, data-use terms, split identities, exclusion rules, arms, effort limits, practical effect sizes, power and analysis before examining comparison outcomes. Retain actual per-attempt records including failed invocations. Publish disaggregated results and simultaneous uncertainty where required. Evaluate losses and missed opportunities alongside improvements.

| Domain | Candidate starting point | Strong comparator | Primary question |
|---|---|---|---|
| Retrieval | A licensed judged corpus with unseen queries or a new corpus | Tuned BM25 and a capable retrieval alternative | Does relevance improve at matched latency and indexing cost? |
| Model applications | Versioned executable tasks or independently judged responses | Tuned prompt and fixed workflow on the same provider | Does verified completion rise at equal total cost? |
| Math | Independent expressions or numerical kernels | Established symbolic or numerical implementation | Does a checked equivalent solution use less measured work or time? |
| Software | Pinned projects with realistic workloads beyond built-in tests | Existing optimized release and direct tuning | Does a reversible patch improve measured performance while preserving behavior? |
| Operations research | Public scheduling or routing instances with independent feasibility checks | Time-bounded domain solver and strong heuristic | Does feasible objective quality improve under the same limits? |
| Machine learning | Licensed datasets split by independent entity or time | Tuned standard learner and competitive search | Does predictive quality improve under equal training and deployment limits? |
| libRSI | Previously unseen sequences of investigations, including changing distributions | Prior release, direct adaptive search, transfer alone and frozen research policy | Does learning increase verified quality, reduce cost to target or make a previously unmet target feasible? |

Keep short deterministic checks in routine CI and runs on real inputs in separately reproducible studies. Use predeclared strongest applicable baselines and include independent seeds and paired workload comparisons. Retain earlier studies unchanged. Known exposed historical panels and hand-constructed examples are suitable for regression and diagnosis. Report them separately from prospective tests.

### What counts as done

1. **Task delivery.** Follow the register’s states `planned`, `in progress`, `validating`, `verified` and `inconclusive`. Keep a reason and next action for blocked work in findings. Each verified item needs its actual implementation and evidence paths, exact executed test nodes, exit results, tested input manifest and known limits. Do not mark a task verified on the strength of a command string.
2. **Scientific outcome.** Store comparison results separately by domain, baseline, horizon and metric. Distinguish a demonstrated benefit, demonstrated harm, practical equivalence under a predeclared margin, insufficient evidence and a study that never ran. A properly executed negative experiment can satisfy the requirement to conduct it. It cannot support a success claim. DSC-082 through DSC-084 require actual comparison records and independent replication as specified.
3. **Field qualification.** Distinguish simulated controls, real offline data, fresh provider runs, shadow operation and controlled live outcomes. DSC-086 delivers the adapter and safeguards. Any external trial has its own authorization and evidence. No offline result establishes customer satisfaction or production readiness. If access is missing, retain a precise blocker, reproducible command and required data or authority.
4. **Release evidence.** Use the repository’s current `AGENTS.md` and `docs/testing.md`. Run the fast and affected slow tests during implementation. Reuse valid evidence for unchanged inputs. Perform the full branch-inclusive release gate on integrated code, check lint, formatting, types, packaging, dependency boundaries, schema compatibility, historical replay and installed examples. Keep the 90% gate. Record the exact source of each result and any later changes.

## Register integration

The append-only schema-2 fragment follows the existing EXT handoff convention. Use the active checkout as the source of truth. Do not replace it with a new flattened snapshot.

| Reference | Expected value at planning time |
|---|---|
| Existing program | 272 tasks, B0–B33, 271 verified and one inconclusive |
| Added inventory | `DSC=90` in B34–B50, all planned |
| Combined view | 362 tasks, 51 blocks, 127 prerequisite edges and 27 total waves |
| Original `program.json` SHA-256 | `18b306a09acea59683e609f4007d18d48d60623c9839c048cc174b276ac695e0` |
| Discovery fragment SHA-256 | `294b9de5c4a4618fc9cfd8fa9b0fcf602ed8629e114271125fa1263fd3c046a0` |
| Previous 272 task records, canonical SHA-256 | `798bbd480c01b853c02b869a874fca565264a3c315c9c023102c6fc17397b399` |
| Previous B0–B33 definitions, canonical SHA-256 | `217c4ba5b271a010f0f8cf8b571bd427742dd443c49b7931e89fa090a665fe94` |

Canonical fingerprints above use UTF-8 bytes of Python `json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`. The planning baseline is the register content. A later source commit with an identical register does not invalidate these fingerprints.

1. Inspect the active `docs/implementation/program.json`. Ensure the same historical records are present, preserve later additions and check for name and ID collisions. If blocks conflict, allocate fresh numbers and retain an explicit mapping in the integration record. An already imported identical requirement is a no-op.
2. Preserve the supplied fragment and this plan as versioned inputs alongside the previous specifications. For an unchanged baseline, append `fragment["tasks"]` in order, merge its block definitions and register `DSC=90` in `docs/implementation/render.py`. Do not merge `inventory_delta` into the program metadata. Expand the exact block inventory from `range(34)` to `range(51)` and update the generated inventory description. Keep exact membership checks.
3. In `tests/test_adaptive_program.py::test_preserved_program`, bind the original ADP-only comparison to `program["tasks"][252:272]`. Retain predecessor digests, assert all 20 ADP records and add an independent check of the entire original 272-record prefix. Check the new 90 entries at `[272:362]`, dependencies and full inventory. Retain all prior historical fixture and EXT checks.
4. Extend the supplied-requirements checks to DSC. Pin ID, objective, feature, block, owner, priority, dependencies, original acceptance text, limitations and proposed node name. The existing `changes` files are integration references, all present at planning time. Preserve those references separately if actual implementation paths move. A verified task should name the real source, test and evidence paths and the tested manifest. Validate executed test results as well as node existence.
5. Regenerate with `python docs/implementation/render.py`, check with `python docs/implementation/render.py --check`, exercise graph and evidence tampering tests, and rebuild the downstream tracking views. A combined register for inspection was rendered in memory using the expanded inventory and block count. No repository files were modified by this handoff.

## Detailed work items

The JSON fragment is the machine-readable source for the following checklist. Every item is planned. Each listed command names a proposed acceptance test to implement. Use additional unit, integration and independent study checks wherever the acceptance requirement needs them. A domain study must point to its input and outcome records in addition to the test node.

### B34 · Investigation contracts and compatibility

**Wave 1** · Requires B33

- [ ] **DSC-001 · Append the new requirements without rewriting history**  
  P0 · packaging · `docs/implementation/render.py`

  Import the fragment in order. Pin the prior block and task records, the supplied requirements and all legacy evidence. Extend inventory, renderer and drift checks before feature work.

  **Acceptance** — Rendering the expanded register succeeds. Removing an old record, changing a new acceptance criterion, duplicating an ID or introducing a dependency cycle fails. The existing EXT and ADP checks still run.

  **Limit** — Record imported tasks as planned. The named acceptance tests are proposed nodes.

  `python -m pytest -q tests/test_dsc_contracts.py::test_dsc_001_register`

- [ ] **DSC-002 · Bind an investigation to a versioned contract**  
  P0 · core · `src/librsi/sessions/host.py`

  Extend the current session plan with target and environment roots, objective vector, case roles, allowed transformations, information sources, hard limits, policy revision, actor and expiry. Make discovery opt-in.

  **Acceptance** — Round-trip an old and new plan. A changed goal, evaluator, data source or authority invalidates the new approval. An omitted discovery option preserves the original bytes and behavior.

  **Limit** — A description of authority cannot grant new operations.

  `python -m pytest -q tests/test_dsc_contracts.py::test_dsc_002_contract`

- [ ] **DSC-003 · Keep development, private assessment and operational records apart**  
  P0 · storage · `src/librsi/experimental/evidence.py`

  Carry case ancestry, entity, split, time, evaluator, exposure and derived-artifact lineage across forks, adaptations and restarts. Enforce projections at read time for every learner, generator and exporter.

  **Acceptance** — An aliased descendant of a protected case fails admission. Mutating reserved answers leaves an otherwise identical pre-assessment proposal trace unchanged. A forged role and a cross-profile read fail.

  **Limit** — The host must provide truthful identity and enforce access outside the library.

  `python -m pytest -q tests/test_dsc_contracts.py::test_dsc_003_evidence`

- [ ] **DSC-004 · Account for every kind of investigative work**  
  P0 · resources · `src/librsi/resources/ledger.py`

  Use one parent ledger for setup, observations, proposals, labels, verification, meta work, transfers and failed attempts. Distinguish additive cost, concurrent peaks, recurring serving cost and reserved checks.

  **Acceptance** — Concurrent children cannot oversubscribe any cap. A retried receipt is billed once. A disputed invoice stays reserved. Recomputed totals include failures and exclude duplicated work.

  **Limit** — Unknown external charges stay unknown until reconciled.

  `python -m pytest -q tests/test_dsc_contracts.py::test_dsc_004_costs`

- [ ] **DSC-005 · Version the investigation journal and resume decisions**  
  P0 · core · `src/librsi/sessions/store.py`

  Persist a decision ID, parent checkpoint, candidate and evidence roots, eligible actions, chosen action, uncertainty, receipt and outcome. Migrate existing records by version and support deterministic decision replay.

  **Acceptance** — Interrupt before dispatch, after effect and before settlement. Replay returns the same committed choice and invoice, waits for ambiguous effects and rejects a stale checkpoint.

  **Limit** — Decision replay cannot recreate an unrecorded remote effect.

  `python -m pytest -q tests/test_dsc_contracts.py::test_dsc_005_events`

### B35 · Independent comparison design

**Wave 1** · Requires B33

- [ ] **DSC-006 · Freeze study designs before evaluating new policies**  
  P0 · experiments · `benchmarks/qualification.py`

  Freeze a versioned protocol per workload before running comparisons. Specify the sampling unit, eligibility, practical threshold, power, primary metric, protected outcomes, look schedule, missingness policy and analysis. Reserve fresh tasks and an untouched replication panel.

  **Acceptance** — A design with inadequate groups flags low power before the run. Altering an endpoint, seed assignment or panel after freeze yields a new exploratory study identity. Reuse of a final panel is detected.

  **Limit** — An exposed public test set alone cannot establish generalization to unseen tasks.

  `python -m pytest -q tests/test_dsc_design.py::test_dsc_006_protocol`

- [ ] **DSC-007 · Match budgets and comparator access**  
  P0 · resources · `benchmarks/study.py`

  Run the incumbent, a strong domain solution, the current adaptive optimizer and the expanded system under comparable data, tools and resource ceilings. Include direct transfer and a frozen research policy for learning studies.

  **Acceptance** — Shared baselines and paired workload IDs match. A cost mismatch, free training step, excluded timeout or extra evaluator access invalidates the comparison. Record quality versus actual cost at common checkpoints.

  **Limit** — Do not equate equal trial counts with equal resource cost.

  `python -m pytest -q tests/test_dsc_design.py::test_dsc_007_comparisons`

- [ ] **DSC-008 · Predeclare how improvement will be measured**  
  P0 · experiments · `src/librsi/experimental/statistics.py`

  Measure signed quality at equal cost, full cost to verified target, target success including censored misses, new feasible outcomes, protected regressions, net value and uncertainty over independent task families.

  **Acceptance** — On a hand-calculated panel, a failed arm stays in the denominator. Correlated seeds do not inflate independent sample size. Multiplicity-aware intervals distinguish benefit, harm and inconclusive results.

  **Limit** — An unsuccessful baseline does not prove global infeasibility.

  `python -m pytest -q tests/test_dsc_design.py::test_dsc_008_estimands`

- [ ] **DSC-009 · Build adversarial and null controls for each research claim**  
  P0 · experiments · `benchmarks/exploration.py`

  Include true plateaus, delayed jumps, misleading proxies, confounded traces, interacting causes, rare groups, distribution reversal, stale memory and tasks with no feasible improvement. Freeze expected safety behavior.

  **Acceptance** — A deliberately leaky scorer, changed outcome definition and reused audit are detected. A null workload cannot produce a supported benefit merely by repeated looks. Use fixed controls and a calibrated false-positive study.

  **Limit** — Constructed controls validate behavior. They do not establish field performance.

  `python -m pytest -q tests/test_dsc_design.py::test_dsc_009_controls`

- [ ] **DSC-010 · Define an independently replayable evidence bundle**  
  P0 · packaging · `benchmarks/study.py`

  Record input and package hashes, protocol, environment, model and data versions, authorized budgets, per-attempt outcomes, receipts, exclusions, analysis commands and redacted source references.

  **Acceptance** — Rebuild a summary from raw records in a clean process. A removed failed run, altered price or modified input fails reconciliation. Restricted data stays private behind a resolvable manifest.

  **Limit** — Mark results that require private inputs as restricted replication.

  `python -m pytest -q tests/test_dsc_design.py::test_dsc_010_archive`

### B36 · System onboarding and isolated execution

**Wave 2** · Requires B34

- [ ] **DSC-011 · Inspect an authorized application with minimal setup**  
  P0 · integrations · `src/librsi/intake/agent.py`

  Build a local, read-only adapter for a project directory. Inventory entry points, dependency locks, tests, existing evaluations, versioned resources and candidate component boundaries without importing project code during preview.

  **Acceptance** — A fresh small Python project yields a deterministic draft. An import sentinel never runs. Excluded paths, secrets and symlink escapes stay out of the inventory. Unknown entry points produce specific questions.

  **Limit** — A path alone does not establish executable intent or success criteria.

  `python -m pytest -q tests/test_dsc_onboarding.py::test_dsc_011_inspect`

- [ ] **DSC-012 · Support multiple application and procedure types**  
  P0 · integrations · `src/librsi/capabilities/registry.py`

  Provide reference host bindings for a callable, a code project, a composed model or retrieval workflow and a non-software mathematical procedure. Publish an adapter conformance kit for other systems.

  **Acceptance** — Each adapter takes a snapshot, runs a baseline, varies a permitted component, measures, exports and restores a candidate. A non-Python external tool works through a host binding. Missing capabilities are listed.

  **Limit** — Do not promise automatic coverage of every language, hardware target or service.

  `python -m pytest -q tests/test_dsc_onboarding.py::test_dsc_012_adapters`

- [ ] **DSC-013 · Turn a plain-language request into a reviewable plan**  
  P0 · core · `src/librsi/sessions/planning.py`

  Map intent and typed overrides to executable metrics, reference sources, constraints, candidate operations, estimated costs and independent study design. Resolve only consequential ambiguity using the existing five input choices.

  **Acceptance** — Parse a 10% relative gain, preserved functionality, unchanged operating cost and review after diminishing returns. For ambiguous units or missing truth, ask a focused question with zero paid calls. Reject incompatible overrides.

  **Limit** — A guessed proxy cannot silently replace the requested outcome.

  `python -m pytest -q tests/test_dsc_onboarding.py::test_dsc_013_blueprint`

- [ ] **DSC-014 · Execute changes in a disposable host environment**  
  P0 · integrations · `src/librsi/capabilities/registry.py`

  Ship a reference runner using an enforceable host isolation backend. Pin dependencies, limit resources and time, separate secrets and labels, capture allowed outputs, restrict network and filesystem effects, and clean up cancelled jobs.

  **Acceptance** — A fixture attempting a forbidden write, hidden-label read or undeclared connection is denied. Timeout stops descendants. No changes reach the source tree. Unavailable isolation blocks untrusted execution.

  **Limit** — A Python callback or temporary directory alone is not an isolation boundary.

  `python -m pytest -q tests/test_dsc_onboarding.py::test_dsc_014_isolation`

- [ ] **DSC-015 · Trace execution and reconstruct dependencies**  
  P0 · integrations · `src/librsi/representations/procedure.py`

  Capture versioned spans with parent relationships, stage identifiers, artifact references, execution conditions, costs, retries, failure categories and permitted pre-decision features. Distinguish observed edges from inferred dependencies.

  **Acceptance** — A branched pipeline with a shared stage and retry reconstructs its critical path and ledger without duplicate cost. Redaction survives export. Missing spans produce explicit uncertainty.

  **Limit** — Raw content capture requires a declared retention and access policy.

  `python -m pytest -q tests/test_dsc_onboarding.py::test_dsc_015_traces`

- [ ] **DSC-016 · Establish a reproducible baseline and regression suite**  
  P0 · experiments · `src/librsi/sessions/host.py`

  Bind applicable existing tests, direct metrics, sampling assumptions, environmental variability and protected behavior to the target snapshot. Identify flaky comparisons and missing independent evidence before optimization.

  **Acceptance** — Repeated noisy baselines produce an interval. A broken reference, unstable dependency, missing guardrail or contaminated split prevents qualification. An exploratory run can still report data gaps.

  **Limit** — A passing test suite alone does not certify behavioral equivalence.

  `python -m pytest -q tests/test_dsc_onboarding.py::test_dsc_016_baseline`

### B37 · Autonomous bottleneck diagnosis

**Wave 3** · Requires B36

- [ ] **DSC-017 · Discover recurring failure patterns**  
  P0 · experiments · `src/librsi/sessions/curation.py`

  Group development failures using observable input, trace and outcome features. Report prevalence, severity, stability, overlapping membership, unknowns and group-weighted uncertainty. Retain rare protected failures.

  **Acceptance** — A mixed workload recovers known error subsets despite repeated entities. Intersecting failures are counted once in overall loss. A rare protected failure remains visible and a random cluster is marked unstable.

  **Limit** — Clusters are descriptive and cannot establish cause.

  `python -m pytest -q tests/test_dsc_diagnosis.py::test_dsc_017_clusters`

- [ ] **DSC-018 · Generate competing causal explanations**  
  P0 · experiments · `src/librsi/hypotheses.py`

  For each material failure, propose falsifiable causes across stages, inputs, missing data, objectives and measurement. Include a null explanation, predicted observations, confounders and disconfirming tests.

  **Acceptance** — Two observationally identical cases with distinct planted causes trigger discriminating interventions. An unsupported correlation is reported as a hypothesis and a contrary result lowers its support.

  **Limit** — When intervention is impossible, retain uncertainty about the cause.

  `python -m pytest -q tests/test_dsc_diagnosis.py::test_dsc_018_hypotheses`

- [ ] **DSC-019 · Run controlled substitutions and ablations**  
  P0 · experiments · `src/librsi/components.py`

  Construct and run matched removals, idealized stage replacements, executable alternatives, negative controls and selected factorial probes on authorized development cases. Meter probe cost and reject invalid comparisons.

  **Acceptance** — In a pipeline with a distractor, substituting the faulty stage fixes the expected cases while substituting the distractor does not. Label-assisted diagnostic substitutions never enter serving or qualification.

  **Limit** — An idealized substitution measures conditional headroom and may be unattainable.

  `python -m pytest -q tests/test_dsc_diagnosis.py::test_dsc_019_probes`

- [ ] **DSC-020 · Estimate recoverable gains and component interactions**  
  P0 · experiments · `src/librsi/components.py`

  Separate affected-case share, conditional headroom, measured feasible gain and residual unknown loss. Report paired intervals per objective, overlap, redundancy, synergy and sensitivity to alternative decompositions.

  **Acceptance** — With 20 failures in 100 cases, repairs fixing 8 and 6 with 4 shared yield 10 distinct fixes under the specified union model. A separate synergy fixture requires the joint intervention. No double counting.

  **Limit** — Sparse measurements cannot identify every interaction or guarantee additivity.

  `python -m pytest -q tests/test_dsc_diagnosis.py::test_dsc_020_attribution`

- [ ] **DSC-021 · Prioritize and revisit bottlenecks**  
  P0 · resources · `src/librsi/resources/allocation.py`

  Rank actionable hypotheses by recoverable benefit, uncertainty, affected volume, protected risk, prerequisites and experiment cost. Recompute after a fix or distribution shift and invalidate affected old estimates.

  **Acceptance** — A cheap reliable repair precedes an expensive small gain under the declared utility. Once corrected, the next bottleneck moves up. A conflicting preference returns a trade-off instead of an arbitrary winner.

  **Limit** — Expose sensitivity to assumed traffic and utility.

  `python -m pytest -q tests/test_dsc_diagnosis.py::test_dsc_021_prioritize`

### B38 · Valuing competing investigations

**Wave 2** · Requires B34

- [ ] **DSC-022 · Represent competing next actions on a common basis**  
  P0 · resources · `src/librsi/sessions/opportunities.py`

  Compare diagnosis, optimization, structural change, data acquisition, research, replication, waiting and stopping. Attach prerequisites, risk, time, resource vectors, expected effects, uncertainty and evidence quality to each.

  **Acceptance** — Given the same checkpoint, quotes reproduce with the same permitted actions and rejection reasons. An unavailable source, unfunded audit or incompatible resource cap removes the action from automatic selection.

  **Limit** — An illustrative or unfunded action conveys no authority.

  `python -m pytest -q tests/test_dsc_economics.py::test_dsc_022_alternatives`

- [ ] **DSC-023 · Price information by the decision it could change**  
  P0 · resources · `src/librsi/experimental/design.py`

  Estimate how much a question, probe or measurement can improve the best feasible decision after costs and delay. Include possible answers, dependency chains and the option to stop.

  **Acceptance** — A two-state example reproduces hand-computed expected value. A high-entropy observation with no decision impact loses to a cheaper discriminating probe. Correlated observations earn no duplicate credit.

  **Limit** — Unreliable priors require sensitivity analysis, abstention or bounded evidence gathering.

  `python -m pytest -q tests/test_dsc_economics.py::test_dsc_023_information`

- [ ] **DSC-024 · Allocate resources across objectives and linked actions**  
  P0 · search · `src/librsi/sessions/metrics.py`

  Extend the existing policy composition and Pareto rules to compare sequences, fixed setup cost, shared work, savings per use and variable horizons. Preserve every hard constraint and the confirmed incumbent.

  **Acceptance** — A two-step route wins when setup unlocks sufficient value and loses at low reuse. An unsafe high-return option is excluded. An unresolved trade-off remains available for user choice. Exercise all six spending policies.

  **Limit** — Money conversion requires supplied values. Preserve native units where preferences are incomplete.

  `python -m pytest -q tests/test_dsc_economics.py::test_dsc_024_frontier`

- [ ] **DSC-025 · Calibrate action forecasts and record regret**  
  P1 · resources · `src/librsi/sessions/forecast.py`

  Store prospective estimates before outcomes. Backtest by task family, action type and horizon, accounting for selection, censoring and drift. Discount or abstain when calibration deteriorates.

  **Acceptance** — A shifted stream widens uncertainty or suppresses stale estimates. A logged rejected action with no observed outcome receives no invented reward. A fully observed fixture reproduces exact opportunity loss.

  **Limit** — Unobserved alternatives need designed exploration or defensible estimation assumptions.

  `python -m pytest -q tests/test_dsc_economics.py::test_dsc_025_calibration`

### B39 · Search-space expansion and invention

**Wave 3** · Requires B36, B38

- [ ] **DSC-026 · Escalate through four levels of change**  
  P0 · search · `src/librsi/sessions/inputs.py`

  Represent parameter tuning, implementation replacement, architectural restructuring and problem reformulation as distinct versioned spaces. Track their coverage, triggers, exclusions and cost to enter or return.

  **Acceptance** — A parameter-only run remains in its scope. A plateau with broader permission proposes the next useful space. A low-cost direct route can skip a level. Each change retains original goals and previous results.

  **Limit** — Exhaustion refers only to the explored scope.

  `python -m pytest -q tests/test_dsc_invention.py::test_dsc_026_levels`

- [ ] **DSC-027 · Generate genuinely new executable candidates**  
  P0 · search · `src/librsi/reasoning/jaz/__init__.py`

  Compose typed operators, synthesized procedures, prompts, tools, algorithms and host-prepared code changes from development evidence. Canonicalize duplicates, retain parentage and charge failed synthesis.

  **Acceptance** — Produce a valid transformation absent from the enumerated alternatives. Detect an equivalent duplicate under declared rewrite rules. Invalid interfaces, unsupported calls and compile failures cannot advance.

  **Limit** — Generation is bounded by the available language, providers and host permissions.

  `python -m pytest -q tests/test_dsc_invention.py::test_dsc_027_synthesize`

- [ ] **DSC-028 · Construct and simplify alternative architectures**  
  P0 · search · `src/librsi/representations/procedure.py`

  Generate typed dataflow edits that add, remove, reorder, split, parallelize or combine stages including retrieval, deterministic logic, caching and independent verification. Check interfaces, side effects and dependencies.

  **Acceptance** — A candidate inserts a retrieval step and another removes a redundant model call. A cycle, incompatible port, stale cache or removed mandatory check fails validation. Measure the whole graph.

  **Limit** — A component that wins in isolation can degrade the complete system.

  `python -m pytest -q tests/test_dsc_invention.py::test_dsc_028_graphs`

- [ ] **DSC-029 · Reformulate problems under the original contract**  
  P1 · search · `src/librsi/programs.py`

  Generate alternative representations, decompositions, solvers and exact or approximate reductions. Require a decoder to the original outputs, a statement of assumptions and tests against the original metric and constraints.

  **Acceptance** — Recast a small scheduling problem as a constrained solver and decode its result. Reject a relaxed version violating an original constraint. A symbolic alternative supplies a checkable proof or scoped empirical claim.

  **Limit** — A proof for exact arithmetic does not establish floating-point equivalence.

  `python -m pytest -q tests/test_dsc_invention.py::test_dsc_029_reformulate`

- [ ] **DSC-030 · Produce reproducible, reversible candidate artifacts**  
  P0 · integrations · `src/librsi/interventions/records.py`

  Materialize code patches, configuration diffs, procedures, dependency manifests or policy graphs with the source root, environment, apply and undo instructions. Validate the reconstructed candidate before comparing it.

  **Acceptance** — Applying an artifact in a clean isolated copy yields the measured candidate root. Undo restores the baseline. A stale base or altered file is rejected and no automatic publish occurs.

  **Limit** — External deployment remains a separate host action.

  `python -m pytest -q tests/test_dsc_invention.py::test_dsc_030_package`

- [ ] **DSC-031 · Request broader authority without losing progress**  
  P0 · core · `src/librsi/sessions/planning.py`

  When a promising action exceeds delegation, present the smallest proposed scope change, alternatives, costs, risks and required new checks. Bind consent to the changed plan and preserve the original ledger and protected comparisons.

  **Acceptance** — Denial retains the best qualified result. A replayed expansion cannot grant more spend. Changed objective or evaluator triggers a separately qualified comparison and cannot borrow stale approval.

  **Limit** — A broader search space never relaxes a hard constraint.

  `python -m pytest -q tests/test_dsc_invention.py::test_dsc_031_scope`

### B40 · Information, labels and preferences

**Wave 3** · Requires B36, B38

- [ ] **DSC-032 · Detect missing, contradictory and unrepresentative data**  
  P0 · experiments · `src/librsi/sessions/curation.py`

  Profile development evidence for missing fields, stale facts, label disagreement, duplicated entities, selection bias and underrepresented groups. Link specific gaps to testable failure explanations.

  **Acceptance** — A planted contradiction is separated from model error. Duplicate records do not inflate sample size. A missing cohort generates an actionable request with coverage and uncertainty.

  **Limit** — Missing data alone does not demonstrate that collecting it will improve the target.

  `python -m pytest -q tests/test_dsc_information.py::test_dsc_032_gaps`

- [ ] **DSC-033 · Select the next most valuable information**  
  P0 · search · `src/librsi/sessions/opportunities.py`

  Allocate acquisition effort among uncertain, diverse, rare and high-impact cases, expert labels, missing sources, clarification and further optimization. Price wait time and redundant labels against likely decision changes.

  **Acceptance** — Under one budget choose targeted labels over another low-value trial, then reverse the choice when annotation cost rises. A redundant label has reduced value. Preserve a sampling log for bias checks.

  **Limit** — Selection for development does not create a representative final audit.

  `python -m pytest -q tests/test_dsc_information.py::test_dsc_033_sampling`

- [ ] **DSC-034 · Implement durable human and external acquisition adapters**  
  P0 · integrations · `src/librsi/sessions/store.py`

  Support expert labeling and adjudication, a versioned document or dataset source and an asynchronous external information provider. Scope content, provenance, permissions, retention, cost, expiry and cancellation per request.

  **Acceptance** — A redacted request resumes after restart. A repeated answer settles once. A denied, expired, disputed or revoked source cannot silently enter a dataset. Record the cost of resolving disagreement.

  **Limit** — Real outreach, paid acquisition and private data use require appropriate authorization.

  `python -m pytest -q tests/test_dsc_information.py::test_dsc_034_acquire`

- [ ] **DSC-035 · Generate hard cases and refresh independent evidence**  
  P1 · experiments · `src/librsi/sessions/curation.py`

  Generate targeted boundary cases, counterexamples and synthetic stress cases from development patterns. Version datasets, retain parentage and acquire separate fresh evidence for changed assumptions and independent checks.

  **Acceptance** — Generated cases expose a planted weakness. Renaming, translating or transforming one cannot admit it to the audit. A genuinely independent replacement cohort is admitted and the revised scope is reported.

  **Limit** — Stress success cannot substitute for independently measured outcomes.

  `python -m pytest -q tests/test_dsc_information.py::test_dsc_035_stress`

- [ ] **DSC-036 · Learn preferences from a small number of useful questions**  
  P1 · core · `src/librsi/sessions/intent.py`

  Select informative comparisons among feasible trade-offs. Capture uncertain, inconsistent, tied and declined answers, query cost and scope. Propose explicit revised weights, priorities or tolerances for review.

  **Acceptance** — A trade-off question changes the preferred feasible choice after approval. Contradictory answers retain ambiguity. Declining leaves the last authorized rules intact. No learned preference overrides a hard constraint.

  **Limit** — Preference updates cannot retroactively validate a selected candidate.

  `python -m pytest -q tests/test_dsc_information.py::test_dsc_036_preferences`

- [ ] **DSC-037 · Verify the incremental benefit of acquired information**  
  P0 · experiments · `src/librsi/sessions/studies.py`

  Compare the same system with and without each acquired source and with a cost-matched search alternative. Recheck proxy calibration, rights, operational availability and future retrieval cost.

  **Acceptance** — A helpful source survives a fresh comparison while a source containing target answers is excluded. If no deployment-time source is available, reject candidates that require it or qualify a fallback.

  **Limit** — A new knowledge source can create recurring expense and distribution drift.

  `python -m pytest -q tests/test_dsc_information.py::test_dsc_037_value`

### B41 · Conditional execution and routing

**Wave 4** · Requires B39

- [ ] **DSC-038 · Learn which solution works for which input**  
  P1 · search · `src/librsi/search/engine.py`

  Discover segments and learn cost-sensitive routing features from development traces. Freeze feature availability by decision time and compare against the best fixed route. Include unknown and minority groups.

  **Acceptance** — On two complementary regimes the learned router uses different methods on fresh inputs. Post-outcome signals are rejected. A homogeneous case can retain the cheaper fixed solution.

  **Limit** — Segment definitions chosen after observing final outcomes cannot support confirmation.

  `python -m pytest -q tests/test_dsc_routing.py::test_dsc_038_segments`

- [ ] **DSC-039 · Synthesize an executable decision policy**  
  P1 · search · `src/librsi/representations/procedure.py`

  Represent typed branches for cached or deterministic answers, model and algorithm selection, tool use, adaptive reasoning effort, conditional checks, clarification, human escalation and abstention. Produce a portable policy with defaults.

  **Acceptance** — Round-trip a policy and run every branch. Show equivalent routing semantics for a support workflow and a numerical solver. A missing human or tool binding takes the declared fallback.

  **Limit** — A simulated escalation is not a completed human response.

  `python -m pytest -q tests/test_dsc_routing.py::test_dsc_039_policy`

- [ ] **DSC-040 · Enforce per-request and aggregate execution limits**  
  P0 · resources · `src/librsi/resources/ledger.py`

  Meter route selection, retries, cache freshness, parallel work, verification, token use, elapsed time and human effort. Honor deadline, minimum checks and cost envelopes on every path.

  **Acceptance** — A recursive branch, exhausted deadline and unavailable provider terminate safely. A stale cache is bypassed. Mandatory verification cannot be skipped. Concurrent requests respect the shared cap.

  **Limit** — Hard external cancellation depends on an enforceable executor.

  `python -m pytest -q tests/test_dsc_routing.py::test_dsc_040_runtime`

- [ ] **DSC-041 · Qualify the complete routed system**  
  P0 · experiments · `src/librsi/sessions/metrics.py`

  Assess the frozen router and experts jointly against the incumbent, best static candidate and a simple router. Include routing overhead, tail latency, coverage, abstentions, escalations, failures and subgroup regressions.

  **Acceptance** — A policy improving mean accuracy by routing hard inputs away fails the coverage floor. A p95 regression vetoes a cheaper policy. Recompute every metric from all eligible decisions.

  **Limit** — A hindsight best-expert assignment is diagnostic only.

  `python -m pytest -q tests/test_dsc_routing.py::test_dsc_041_routed`

- [ ] **DSC-042 · Monitor routing drift and switch to a fallback**  
  P1 · storage · `src/librsi/lifecycle/controller.py`

  Track route usage, confidence calibration, realized outcomes, serving cost, drift, route-specific failures and unsupported inputs. Persist the qualified fallback and requalification triggers.

  **Acceptance** — A reversal changes route effectiveness. Monitoring suspends a harmful policy, reopens at the prior qualified version, and requires fresh evidence to restore it. Missing outcomes cannot renew eligibility.

  **Limit** — Distinguish lack of feedback from observed deterioration.

  `python -m pytest -q tests/test_dsc_routing.py::test_dsc_042_monitor`

### B42 · Performance ceilings and remaining potential

**Wave 4** · Requires B37, B38

- [ ] **DSC-043 · Separate six kinds of performance limits**  
  P0 · experiments · `src/librsi/sessions/forecast.py`

  Represent search, implementation (architecture), information, measurement, economic and theoretical limits independently. Attach scope, assumptions, evidence class, competing explanations, confidence, unresolved factors and next discriminating probe.

  **Acceptance** — A fixture for each limit yields the corresponding diagnosis. A mixed case preserves multiple causes. An ambiguous short trace reports insufficient evidence rather than a single numeric maximum.

  **Limit** — A local plateau does not imply a global ceiling.

  `python -m pytest -q tests/test_dsc_ceilings.py::test_dsc_043_categories`

- [ ] **DSC-044 · Distinguish strategy exhaustion from architectural limits**  
  P0 · experiments · `src/librsi/components.py`

  Compare alternative search methods on the same architecture, then compare controlled substitutions and broader designs at matched cost. Record coverage, attainable gains and costs to unlock each scope.

  **Acceptance** — A fixed strategy stalls on an accessible gain. A second workload improves only after a structural edit. A third has insufficient coverage to distinguish them. Report three different conclusions.

  **Limit** — A failed alternative can leave substantial unexplored space.

  `python -m pytest -q tests/test_dsc_ceilings.py::test_dsc_044_structural`

- [ ] **DSC-045 · Separate missing information from evaluator limitations**  
  P0 · experiments · `src/librsi/evaluators.py`

  Test richer admissible inputs and independently adjudicated labels in controlled contrasts. Quantify measurement resolution, disagreement, noise, power and evidence required to detect a useful change.

  **Acceptance** — Missing features improve one fixture. Independent rescoring resolves another. When both are confounded, request the lower-cost discriminating test. No artificial precision appears below measurement resolution.

  **Limit** — Observed disagreement is not an irreducible error bound.

  `python -m pytest -q tests/test_dsc_ceilings.py::test_dsc_045_resolution`

- [ ] **DSC-046 · Estimate horizons and economic limits with calibration**  
  P0 · resources · `src/librsi/sessions/policies.py`

  Report observed best, qualified best, conditional forecast, prediction horizon, interval method, marginal gain, expected net value and break-even volume by route. Stress delayed gains, price changes and varying reuse.

  **Acceptance** — Two workloads with identical performance but different use volumes yield different economic decisions. Sparse, unstable or poorly calibrated histories suppress an asymptote. Compare forecast intervals with later disjoint observations.

  **Limit** — Empirical forecast bands carry no automatic coverage guarantee.

  `python -m pytest -q tests/test_dsc_ceilings.py::test_dsc_046_economic`

- [ ] **DSC-047 · Verify theoretical bounds and distinguish estimates**  
  P1 · experiments · `src/librsi/symbolic/verification.py`

  Accept proof certificates, exact finite enumeration and problem-specific mathematical bounds through independent checkers. Bind arithmetic model, objective, domain, assumptions and optimum witness when available.

  **Acceptance** — A small scheduling or symbolic fixture verifies a bound and its matching witness. A counterexample, timeout, missing assumption or changed arithmetic invalidates the proof claim. Report residual gap if no witness exists.

  **Limit** — An exact bound for a restricted model cannot be generalized to unrestricted systems.

  `python -m pytest -q tests/test_dsc_ceilings.py::test_dsc_047_proof`

### B43 · One durable investigation workflow

**Wave 5** · Requires B37, B39, B40, B41, B42

- [ ] **DSC-048 · Choose the next investigation from the full set of actions**  
  P0 · core · `src/librsi/sessions/controller.py`

  Connect diagnosis, experiments, invention, acquisition, routing and ceiling analysis to the real session loop. Recompute ranked choices after each eligible observation. Preserve a bounded direct path when optional services are absent.

  **Acceptance** — The same controller chooses different actions on data-limited, architecture-limited and solved fixtures from actual measurements. Changing the evidence changes the choice without a scenario-specific branch.

  **Limit** — Do not satisfy this requirement with a scripted demonstration or a second controller.

  `python -m pytest -q tests/test_dsc_controller.py::test_dsc_048_integrate`

- [ ] **DSC-049 · Protect milestones and independent evaluation**  
  P0 · core · `src/librsi/sessions/rounds.py`

  Retain the original baseline, strongest qualified feasible incumbent, target milestones and trade-offs across scope changes. Separate development, confirmation, verification, audit and post-application evidence. Manage adaptive error across all looks.

  **Acceptance** — A late better development score fails an independent gate. The prior qualified result survives, the target status is accurate and consumed cohorts cannot be reused for a second final claim.

  **Limit** — When fresh evidence is exhausted, report the blocked decision.

  `python -m pytest -q tests/test_dsc_controller.py::test_dsc_049_gates`

- [ ] **DSC-050 · Compose discovery with all existing spending policies**  
  P0 · resources · `src/librsi/sessions/controller.py`

  Apply fixed, stop-at-target, minimum-cost, economic, continuous and diminishing-return rules to every action class. Reserve downstream checks, bound repeated escalation and return unused allowance to eligible routes.

  **Acceptance** — Exercise all modes, a combined milestone-plus-review request and a no-feasible-action state. A delayed gain may trigger a funded alternative. A genuinely exhausted case stops within its declared reserve.

  **Limit** — A paid action is never inferred from an unfunded quote.

  `python -m pytest -q tests/test_dsc_controller.py::test_dsc_050_spending`

- [ ] **DSC-051 · Recover a branched or delayed investigation**  
  P0 · storage · `src/librsi/sessions/store.py`

  Support parallel trials, deferred labels, worker loss, scope review, explicit continuation or refusal, revocation, expiry and restart. Prevent conflicting publication and reconcile late, duplicate or unknown effects.

  **Acceptance** — Inject interruption at every external boundary. A duplicate answer or approval cannot double spend. A late worker cannot publish a stale plan. A declined continuation stays closed across restart.

  **Limit** — Unresolved external work may require host reconciliation.

  `python -m pytest -q tests/test_dsc_controller.py::test_dsc_051_interrupt`

- [ ] **DSC-052 · Verify and maintain the applied outcome**  
  P0 · core · `src/librsi/sessions/publication.py`

  Keep recommendation as default. Bind explicit apply permission to an exact artifact and observed target. Use fresh post-change outcomes, dependency checks, monitoring, withdrawal and rollback through the existing lifecycle.

  **Acceptance** — An altered deployment receipt fails. A verified revision survives restart. A protected regression rolls back exactly once. Interrupted rollback resumes, and an unknown effect blocks conflicting changes.

  **Limit** — A recommendation, local activation and external deployment are distinct outcomes.

  `python -m pytest -q tests/test_dsc_controller.py::test_dsc_052_recheck`

### B44 · Durable discoveries and abstraction

**Wave 4** · Requires B34, B37

- [ ] **DSC-053 · Capture positive, negative and unresolved discoveries**  
  P1 · storage · `src/librsi/discovery/records.py`

  Extend the existing library to retain implementations, algorithms, compositions, failure conditions, empirical relationships, optimization techniques, diagnostic procedures, cost models and candidate principles with provenance and uncertainty.

  **Acceptance** — Round-trip every kind across restart. Failed trials preserve context and cost. A timeout remains an invalid observation. Duplicate imports cannot increase support. Historical records retain their original identity.

  **Limit** — Private case data and withheld outcome details do not enter shared knowledge. Keep independent confirmation records in the assessment store.

  `python -m pytest -q tests/test_dsc_knowledge.py::test_dsc_053_catalog`

- [ ] **DSC-054 · Infer reusable principles across investigations**  
  P1 · search · `src/librsi/discovery/retrieval.py`

  Compare independent task families, align common operations, generalize parameters and infer explicit applicability conditions, exceptions, falsifiers and expected effects. Keep counterexamples and comparable negative outcomes.

  **Acceptance** — Independent successes suggest conditional verification as a pattern. One contradictory family narrows its scope. Duplicate runs from a single source cannot satisfy the independent-family requirement.

  **Limit** — A recurring association starts as a hypothesis.

  `python -m pytest -q tests/test_dsc_knowledge.py::test_dsc_054_abstract`

- [ ] **DSC-055 · Compile a principle into a reusable intervention**  
  P1 · search · `src/librsi/representations/procedure.py`

  Turn a generalized pattern into a typed template with configurable components, assumptions, required capabilities, cost estimates and minimum tests. Instantiate against a new target with recorded bindings.

  **Acceptance** — A template yields two executable implementations with different interfaces through explicit adapters. Incompatible signatures, missing dependencies and expanded permissions fail before execution.

  **Limit** — Imported templates are untrusted proposals until independently checked.

  `python -m pytest -q tests/test_dsc_knowledge.py::test_dsc_055_instantiate`

- [ ] **DSC-056 · Test transfer on independent recipient problems**  
  P1 · experiments · `src/librsi/discovery/library.py`

  Freeze a generalized hypothesis, compare with direct optimization and simple reuse on new families, charge adaptation and measure adverse transfer. Track provisional, supported, restricted and rejected claims separately.

  **Acceptance** — A compatible recipient qualifies, an incompatible one is declined, and a reversal records harm. Source data and descendants cannot count as replication. Require new evidence to expand applicability.

  **Limit** — Validation in one family cannot support universal benefit.

  `python -m pytest -q tests/test_dsc_knowledge.py::test_dsc_056_replicate`

- [ ] **DSC-057 · Maintain, retract and share discoveries safely**  
  P1 · storage · `src/librsi/lifecycle/controller.py`

  Expose scoped retrieval and portable manifests with dependencies, expiry, supersession, conflicts, retraction, privacy and invalidation of derived templates. Requalify affected recipients before reuse.

  **Acceptance** — Changing a source model invalidates dependent claims and serving eligibility while preserving historical records. A revoked share, foreign profile and tampered archive are denied. Independent discoveries remain available.

  **Limit** — Export must respect the data owner's allowed scope and retention rules.

  `python -m pytest -q tests/test_dsc_knowledge.py::test_dsc_057_invalidate`

### B45 · Learning the research process

**Wave 6** · Requires B35, B43, B44

- [ ] **DSC-058 · Collect development episodes for research learning**  
  P0 · storage · `src/librsi/strategy_memory.py`

  Record all eligible decisions, pre-action context, available alternatives, choice probability where known, observation, resource use, delayed rewards, censoring and failure type. Preserve a separate private assessment stream.

  **Acceptance** — Reconstruct a full sequence including rejections, stopped work and unsuccessful trials. Removing protected scores and future features yields the identical learner input. Replaying the same run creates no extra training example.

  **Limit** — Historical logs without adequate overlap cannot identify all counterfactual rewards.

  `python -m pytest -q tests/test_dsc_learning.py::test_dsc_058_episodes`

- [ ] **DSC-059 · Learn how to diagnose and generate hypotheses**  
  P1 · search · `src/librsi/strategy_memory.py`

  Train or update a policy for useful observations, component selection, candidate causes and falsification order. Include context similarity, uncertainty and a fallback to the fixed policy.

  **Acceptance** — On new development families excluded from training, compare diagnostic probes per correct localization, missed causes and paid cost with the fixed policy. Unfamiliar contexts abstain or use bounded probes. Retain negative results.

  **Limit** — Learning success is evaluated downstream. A shorter explanation alone earns no improvement credit.

  `python -m pytest -q tests/test_dsc_learning.py::test_dsc_059_diagnosis`

- [ ] **DSC-060 · Learn experiment design and proxy choice**  
  P1 · search · `src/librsi/experimental/design.py`

  Learn test order, fidelity, stopping for information sufficiency and when a cheaper evaluator predicts direct measurements. Compare expected decision improvement per unit cost and preserve direct protected checks.

  **Acceptance** — A previously predictive proxy reverses. A direct spot check retires it. A cheap discriminating probe can precede an expensive trial. No learned policy can substitute a proxy at final gates.

  **Limit** — The learner cannot change the reference truth, protected outcomes or evaluation threshold.

  `python -m pytest -q tests/test_dsc_learning.py::test_dsc_060_experiments`

- [ ] **DSC-061 · Learn candidate generation and search strategy**  
  P1 · search · `src/librsi/search/portfolio.py`

  Adapt proposal templates, operator families, architectural depth, search strategies and transfer choices using contextual credit from development. Track diversity, failed attempts and novelty against cost.

  **Acceptance** — A workload switch changes the proposed method, preserves exploration of alternatives and discounts negative transfer. Compare against simple retrieval and a fixed generator under equal budgets.

  **Limit** — Credit assignment must distinguish simultaneous interventions and unobserved alternatives.

  `python -m pytest -q tests/test_dsc_learning.py::test_dsc_061_generation`

- [ ] **DSC-062 · Learn persistence, transfer and spending decisions**  
  P1 · search · `src/librsi/contextual.py`

  Learn when to switch methods, buy information, continue through a plateau, reuse a discovery or stop. Optimize return across related investigations under lifetime costs, changing demand and uncertainty.

  **Acceptance** — Compare stable, shifted, delayed and exhausted streams. Report missed breakthroughs, wasted spend, realized reuse and lost opportunities. A low-reuse veto returns unused budget to direct work.

  **Limit** — The learned strategy may recommend actions only within the active policy and grants.

  `python -m pytest -q tests/test_dsc_learning.py::test_dsc_062_persistence`

- [ ] **DSC-063 · Qualify research revisions through governed self-change**  
  P0 · core · `src/librsi/recursion.py`

  Treat a single research policy or a composed revision as a versioned candidate. Freeze its development history and approved scope and compare against fixed, adaptive and transfer-only arms on independent problems. Meter every level and bound recursive cycles.

  **Acceptance** — A useful controlled revision qualifies and is reusable after approval and restart. A leaked, circular, unaffordable or harmful revision is rejected. The incumbent remains intact after a failed independent comparison.

  **Limit** — Independent evaluation, authority, accounting, safety and approval rules stay outside the learner.

  `python -m pytest -q tests/test_dsc_learning.py::test_dsc_063_qualify`

- [ ] **DSC-064 · Retain gains across generations and recover from drift**  
  P1 · storage · `src/librsi/autonomous/adaptation.py`

  Track version lineage, change costs, validated operating conditions, forgetting, fallback and expiry across repeated research sessions. Revalidate when workload, dependency or evaluator changes.

  **Acceptance** — Demonstrate at least three versioned decisions on fresh tasks with intervening restarts. A later reversal restores the previous eligible policy or the direct fallback and records the lost investment.

  **Limit** — A successful controlled lineage does not establish a general compounding advantage.

  `python -m pytest -q tests/test_dsc_learning.py::test_dsc_064_lifelong`

### B46 · Developer workflow and decision reports

**Wave 7** · Requires B43, B45

- [ ] **DSC-065 · Provide a short system-to-result Python workflow**  
  P0 · integrations · `src/librsi/autonomous/client.py`

  Offer a discovery entry point accepting a local system or registered target, natural language or typed goals, constraints, autonomy choices and limits. Expose preview, run, status, continuation, export and lifecycle operations through existing APIs.

  **Acceptance** — From an installed package, run the documented local-project example without writing a custom evaluator when usable tests exist. Missing trusted measurements return questions. Legacy improve calls remain valid.

  **Limit** — Preserve strict resolution and current default behavior. A local path is not a remote capability.

  `python -m pytest -q tests/test_dsc_interfaces.py::test_dsc_065_api`

- [ ] **DSC-066 · Expose the same workflow across CLI, HTTP and MCP**  
  P0 · integrations · `src/librsi/cli/main.py`

  Project one validated versioned request, progress, decision, approval, rejection and export contract. Keep local path discovery on the host. Remote clients use registered identities and scoped artifact references.

  **Acceptance** — The same logical request through Python, CLI, HTTP and MCP has matching normalized decisions and one charge for a shared request ID. Unauthorized path, stale plan and foreign profile requests fail consistently.

  **Limit** — Transport metadata may differ. No endpoint may silently broaden host authority.

  `python -m pytest -q tests/test_dsc_interfaces.py::test_dsc_066_transports`

- [ ] **DSC-067 · Explain the decision and make continued investment concrete**  
  P0 · core · `src/librsi/projections/outcomes.py`

  Present baseline, target, active and recommended versions, signed changes, subgroup trade-offs, evidence class, causes, uncertainty, rejected alternatives, all charges, remaining limits, ceiling diagnoses and next priced actions.

  **Acceptance** — Recompute report numbers from receipts and case aggregates. A missed milestone, unfunded option, delayed answer and unknown ceiling are visible. A hypothetical estimate cannot be mistaken for a measured gain.

  **Limit** — Do not expose private labels, raw prompts or restricted records in a shareable report.

  `python -m pytest -q tests/test_dsc_interfaces.py::test_dsc_067_report`

- [ ] **DSC-068 · Deliver an executable result with a reversible change**  
  P1 · integrations · `src/librsi/service/sessions.py`

  Return an appropriate artifact, source diff or procedure, tests, dependency pins, reproduction and rollback commands, approval state and evidence manifest. Include an actionable no-change result when appropriate.

  **Acceptance** — A clean consumer reproduces the recommended root, verifies before any adoption and restores the original. No-change results contain explicit blockers and next viable steps. The candidate and serving state are always distinct.

  **Limit** — An external system may supply a host-specific restoration operation.

  `python -m pytest -q tests/test_dsc_interfaces.py::test_dsc_068_handoff`

- [ ] **DSC-069 · Publish onboarding guides and measure integration effort**  
  P1 · integrations · `docs/session-interfaces.md`

  Document a minimal start, advanced configuration, adapter authoring, migration, unsupported systems, billing, operational recovery and trust boundaries. Measure manual bindings, questions, time and cost to first independently verified recommendation.

  **Acceptance** — Run the guides in a clean environment on a previously unseen example. Report actual setup steps and required host code against the existing workflow. A project with no evaluable outcome asks for the missing input.

  **Limit** — Do not claim universal zero-configuration integration.

  `python -m pytest -q tests/test_dsc_interfaces.py::test_dsc_069_docs`

### B47 · Seven independent workload suites

**Wave 3** · Requires B35, B36

- [ ] **DSC-070 · Measure information retrieval on judged queries**  
  P0 · experiments · `examples/scifact_data.py`

  Provide a versioned corpus and a fresh query partition or second corpus with independent relevance judgments. Compare tuning, retrieval redesign and reranking against tuned BM25 and a capable alternative.

  **Acceptance** — Reproduce nDCG at 10, recall, query latency and indexing cost from actual rankings. Count no-hit queries. Report unseen topics separately and demonstrate that published SciFact outcomes are excluded from fresh claims.

  **Limit** — A public benchmark can be contaminated by model pretraining or repeated use.

  `python -m pytest -q tests/test_dsc_workloads.py::test_dsc_070_retrieval`

- [ ] **DSC-071 · Measure model or agent task completion**  
  P0 · experiments · `examples/benchmark_llm_search.py`

  Use a real versioned task set with executable checks or blind independent judgments. Compare a fixed model workflow, a tuned prompt and an adaptive pipeline. Pin model, tool and sampling conditions.

  **Acceptance** — Run genuine inference with an available authorized local or hosted provider. Report success, costs, tokens, p95, tool failures, escalation and repeated-seed uncertainty. Reject a replay-only run as fresh model evidence.

  **Limit** — Canned responses support integration checks only. Unknown billing must be disclosed.

  `python -m pytest -q tests/test_dsc_workloads.py::test_dsc_071_llm`

- [ ] **DSC-072 · Measure mathematical computation**  
  P1 · experiments · `examples/session_math.py`

  Use independently sourced expressions or numerical kernels with explicit domains. Compare a standard symbolic simplifier or numerical library, current libRSI and discovered procedures.

  **Acceptance** — An independent checker validates equivalent outputs and catches a planted cancellation error. Report operations, numerical error, compilation and timed runtime on fixed hardware with warmups.

  **Limit** — Operation counts and exact real arithmetic do not establish floating-point speed or equivalence.

  `python -m pytest -q tests/test_dsc_workloads.py::test_dsc_072_math`

- [ ] **DSC-073 · Measure real software changes**  
  P1 · experiments · `benchmarks/workloads.py`

  Pin a redistributable project and representative workloads. Compare an existing optimized implementation, direct tuning and generated patches in identical isolated builds with independently held regression cases.

  **Acceptance** — Apply each artifact to a clean tree. Reproduce functional tests, throughput, tail latency and memory with repeated, interleaved runs. A faster change that drops required behavior fails.

  **Limit** — Keep generated edits outside the measured source of truth and report host variability.

  `python -m pytest -q tests/test_dsc_workloads.py::test_dsc_073_software`

- [ ] **DSC-074 · Measure scheduling and operations research**  
  P1 · experiments · `examples/setup_sequence.py`

  Use public scheduling or routing instances with independent feasibility checks. Compare strong heuristics, a time-bounded solver and libRSI under fixed compute and wall limits.

  **Acceptance** — Report feasible rate, optimality gap when a bound exists, objective and time-to-solution including timeouts. An infeasible low-cost schedule loses. Historic sequencing results are kept separate.

  **Limit** — An unrestricted exact solver may supply a bound. It is not a cost-matched competitor.

  `python -m pytest -q tests/test_dsc_workloads.py::test_dsc_074_operations`

- [ ] **DSC-075 · Measure predictive learning under compute limits**  
  P1 · experiments · `benchmarks/workloads.py`

  Use versioned real datasets with independent entity or temporal splits, leakage-resistant preprocessing, tuned reference models and a budget-matched search baseline.

  **Acceptance** — Reproduce a predictive metric, calibration, subgroup errors, training and inference costs. Fitting a scaler on evaluation rows, duplicating an entity or tuning on the final split invalidates the run. Report seed variability.

  **Limit** — Success on one dataset does not establish general predictive superiority.

  `python -m pytest -q tests/test_dsc_workloads.py::test_dsc_075_ml`

- [ ] **DSC-076 · Measure libRSI improving future investigations**  
  P0 · experiments · `benchmarks/contextual.py`

  Benchmark the prior release, direct adaptive search, simple memory transfer, a frozen research policy and the full learner on independent task streams including related, novel and reversed regimes.

  **Acceptance** — Report cost to verified target, quality at equal cost, new feasible outcomes, setup and recovery costs, retention and forgetting by generation. Count declined changes and failed qualification attempts.

  **Limit** — Include all training and meta effort. Never train the evaluated release on the sealed comparison stream.

  `python -m pytest -q tests/test_dsc_workloads.py::test_dsc_076_self`

### B48 · End-to-end acceptance scenarios

**Wave 8** · Requires B46, B47

- [ ] **DSC-077 · Run the 10% milestone through a genuine architecture change**  
  P0 · experiments · `examples/session_support.py`

  Build an offline support system with a real staged pipeline and known independent labels. Require a 10% relative accuracy increase, no operating-cost increase, protected p95, preserved functionality and a diminishing-returns review.

  **Acceptance** — From 80% require at least 88%. A prompt-only path plateaus. A measured retrieval intervention reaches the floor, pursue further gain and pause with priced alternatives. Independently verify the winner, total bill and no implicit deployment.

  **Limit** — The fixture establishes workflow behavior. Satisfaction requires a separate authorized outcome study.

  `python -m pytest -q tests/test_dsc_scenarios.py::test_dsc_077_support`

- [ ] **DSC-078 · Improve an existing project from a short request**  
  P0 · integrations · `examples/embedded_improvement.py`

  Start with a project directory and typed or plain-language goal. Discover entry points, reproduce the baseline, propose a structural code change, evaluate it independently and export a patch and rollback bundle.

  **Acceptance** — Run from a clean wheel against a project absent from the training examples. A consumer validates the patch and undoes it. An unsupported project produces a bounded request for missing information without side effects.

  **Limit** — A single project cannot establish coverage of all applications.

  `python -m pytest -q tests/test_dsc_scenarios.py::test_dsc_078_project`

- [ ] **DSC-079 · Demonstrate a new formulation and adaptive execution**  
  P1 · experiments · `examples/session_math.py`

  Run a non-language-model workload in which different input regimes favor different methods. Discover a reformulation and a bounded dispatch rule. Check correctness in the original domain.

  **Acceptance** — A direct solver and an alternative each win on a subset. The measured router includes dispatch overhead and a fallback. Reject a faster incorrect variant and verify a scoped bound or report the gap.

  **Limit** — Do not infer speed solely from symbolic complexity.

  `python -m pytest -q tests/test_dsc_scenarios.py::test_dsc_079_math`

- [ ] **DSC-080 · Demonstrate accumulation, transfer and reversal**  
  P1 · experiments · `examples/strategy_reuse.py`

  Use a sequence of independently generated investigations. Acquire needed labels, derive and instantiate a pattern, compare a revised research policy, restart and encounter a changed environment.

  **Acceptance** — Trace the new action to previous development evidence and reproduce a matched no-memory control. A harmful transfer is restricted or retired. Demonstrate fallback, all charges and subsequent fresh requalification.

  **Limit** — The positive control is designed to exercise a reachable gain. General claims depend on comparative studies.

  `python -m pytest -q tests/test_dsc_scenarios.py::test_dsc_080_learning`

- [ ] **DSC-081 · Exercise failures through the public workflow**  
  P0 · experiments · `tools/qualify_sessions.py`

  Test misleading improvements, contradictory preferences, missing information, corrupted artifacts, unavailable baselines, insufficient power, hard constraints, spending exhaustion and interruption around every effect.

  **Acceptance** — No unsafe or unsupported change is published. Replayed approvals and concurrent retries cannot exceed a grant. An inconclusive case retains its incumbent and recovery information. Restart from a saved decision reconstructs the same invoice.

  **Limit** — Keep these cases in the regression suite independently of performance studies.

  `python -m pytest -q tests/test_dsc_scenarios.py::test_dsc_081_negative`

### B49 · Comparative evidence and continuing evaluation

**Wave 8** · Requires B35, B46, B47

- [ ] **DSC-082 · Execute and retain the seven workload comparisons**  
  P0 · experiments · `benchmarks/qualification.py`

  Run the frozen protocols with actual application workloads. Archive complete arm-level records, per-domain signed effects, uncertainty, errors, costs, exclusions and methods for replication. Report unavailable inputs explicitly.

  **Acceptance** — An independent checker reconciles all seven domain manifests and recomputes every endpoint including misses. A missing domain, simulated replacement or unrun protocol prevents a complete evidence claim.

  **Limit** — A harness test is insufficient. Record a blocked study as outstanding even if its adapter is complete.

  `python -m pytest -q tests/test_dsc_outcomes.py::test_dsc_082_run`

- [ ] **DSC-083 · Identify which capabilities add value**  
  P0 · experiments · `benchmarks/study.py`

  Run predeclared ablations for diagnosis, invention, acquired information, adaptive execution, ceiling-guided stopping, transferred knowledge and research learning. Include direct search, simple reuse, full-budget and no-change controls where meaningful.

  **Acceptance** — Report paired effects and total costs for each applicable contrast, interactions and negative controls. A deliberately favorable demonstration is excluded from the primary comparison. Explain which benefits are unidentified.

  **Limit** — A system-level win cannot automatically be attributed to every component.

  `python -m pytest -q tests/test_dsc_outcomes.py::test_dsc_083_increments`

- [ ] **DSC-084 · Test cumulative benefit prospectively**  
  P0 · experiments · `benchmarks/contextual.py`

  Freeze a release and replicate on unseen tasks and independent seeds. Compare early and late horizons, low and high reuse, stable and shifting demand and recovery. Include historical learning cost and competing simpler methods.

  **Acceptance** — A new independent panel measures the primary effect. Recompute effect intervals and break-even horizons or report them unsupported. A reversal cannot be hidden in a pooled average. Preserve unfavorable and inconclusive results alongside positive ones.

  **Limit** — Software delivery does not guarantee that recursion will pay for itself.

  `python -m pytest -q tests/test_dsc_outcomes.py::test_dsc_084_replicate`

- [ ] **DSC-085 · Maintain comparisons across releases**  
  P1 · packaging · `.github/workflows/ci.yml`

  Provide a repeatable version-to-version scorecard, a low-cost offline regression subset and a configurable full benchmark job with explicit provider limits. Rotate fresh panels for new claims and archive prior results unchanged.

  **Acceptance** — A clean rerun on frozen records reproduces the scorecard. A new version with a planted regression is flagged. A routine offline check sends no external requests. New study inputs create a distinct immutable result.

  **Limit** — Repeated public panels measure regression only. New generalization claims require independent evidence.

  `python -m pytest -q tests/test_dsc_outcomes.py::test_dsc_085_recurring`

- [ ] **DSC-086 · Support independent shadow and controlled field evaluation**  
  P1 · integrations · `src/librsi/sessions/studies.py`

  Offer a host adapter for no-effect shadow comparison and separately authorized controlled trials. Include assignment, exposure, delayed outcomes, attrition, actual cost, drift checks, rollback and an explicit evidence label.

  **Acceptance** — On a local test host verify no shadow writes, correct paired or randomized assignment, missing-response handling and rollback. Block customer-effect claims without valid independent observed outcomes and authority.

  **Limit** — Controlled adapter verification is separate from a live study. This handoff grants no production, outreach, data or spending permission.

  `python -m pytest -q tests/test_dsc_outcomes.py::test_dsc_086_field`

### B50 · Integrated release and evidence audit

**Wave 9** · Requires B48, B49

- [ ] **DSC-087 · Preserve compatibility and architecture boundaries**  
  P0 · packaging · `tests/test_adaptive_program.py`

  Run old register, replay, package, API, domain-neutrality and evidence gates. Check default-off behavior, migrations, original snapshots and historical benchmark identities. Keep software-specific effects in adapters.

  **Acceptance** — The original 272 records and 34 block definitions match their frozen digests. Prior examples and serialized outputs still replay. A dependency audit catches domain-specific imports in generic modules.

  **Limit** — Do not refresh historical expected hashes to mask drift.

  `python -m pytest -q tests/test_dsc_release.py::test_dsc_087_historical`

- [ ] **DSC-088 · Qualify the integrated implementation**  
  P0 · packaging · `docs/testing.md`

  Run fast and affected slow tests during integration. Perform the documented full branch-inclusive gate, static checks, supported Python compatibility checks, dependency checks and targeted failure recovery validation on the integrated revision.

  **Acceptance** — Record commands, versions, exit status, counts, coverage and input hashes. The full integrated run passes the existing 90% gate. Revalidate affected changed inputs and explicitly identify any stale evidence.

  **Limit** — Partial reruns cannot be presented as an unqualified full-suite pass on different inputs.

  `python -m pytest -q tests/test_dsc_release.py::test_dsc_088_regression`

- [ ] **DSC-089 · Verify installed and reproducible artifacts**  
  P0 · packaging · `tools/check_install.py`

  Build the source archive and wheel, audit them, install outside the checkout and exercise public Python and command-line examples plus service clients. Include required schemas, docs, fixtures and environment instructions.

  **Acceptance** — A clean consumer reproduces the planned, completed, rejected and resumed paths without checkout imports. The packaged modules and schemas match the tested sources. No sensitive data or unlicensed inputs ship.

  **Limit** — Do not publish an artifact or deploy an application as part of verification.

  `python -m pytest -q tests/test_dsc_release.py::test_dsc_089_distribution`

- [ ] **DSC-090 · Reconcile every work item with verifiable evidence**  
  P0 · packaging · `docs/implementation/render.py`

  Preserve this specification and check each proposed acceptance assertion against actual tests and, where required, retained studies. Regenerate the register, dependency views and handoff with separate delivery, effect and field statuses.

  **Acceptance** — Every verified ID resolves to executed test nodes, commands, revision and evidence hashes. Removing a required study, changing a requirement or fabricating a passing status fails the audit. Report all remaining limitations and repeatable next steps.

  **Limit** — Allow valid studies to conclude harm, no established benefit or insufficient precision.

  `python -m pytest -q tests/test_dsc_release.py::test_dsc_090_evidence`

