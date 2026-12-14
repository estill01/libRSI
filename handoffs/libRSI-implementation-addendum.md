# libRSI implementation addendum

**Requested outcome** · Let a user state an outcome, delegate the experimental work, and decide whether a small additional gain is worth pursuing. This handoff proposes 32 planned items, EXT-001 through EXT-032, in eight blocks. The companion [register extension](libRSI-extension.json) supplies owners, dependencies, implementation references, acceptance tests and proposed verification commands.

## Instruction for the implementation thread

Integrate these items into the current implementation register. Preserve the original 220 items and their evidence. Start with a working path through goal interpretation, independent measurement, capped search, a confirmed target, a user-visible pause and explicit continuation. Use the existing search, evaluator, ledger, evidence, journal and lifecycle components. Expose the same decisions through Python, CLI, HTTP and MCP. Keep all six spending policies in scope.

Use these two requests as separate acceptance scenarios.

> Here is my support agent, ticket history and a $100 limit. Improve customer satisfaction without increasing response latency.

> Increase accuracy by at least 10% relative to the current system. Keep improving while the gains are worthwhile. When further progress becomes small, show what changed, how far we might get and what another round would cost. Wait for my decision.

The second request makes the target a **minimum acceptable gain**. It is a milestone on the way to the stopping decision. The two requests can also be combined when the measurements, costs and permissions are available.

## What the current work delivers

The current register marks 219 items verified at their documented scope. E2E-009 remains inconclusive about general recursive benefit. Existing examples demonstrate portions of the requested workflow. A new end-to-end test is needed before describing either request above as supported from a single submission.

| Existing behavior in the inspected checkout | Remaining integration work |
|---|---|
| `intake/agent.py` and `intake/records.py` route a goal to a registered adapter and propose criteria. `objectives.py` recognizes short metric phrases and otherwise expects a scalar utility. | Resolve text and typed requests into one executable plan. Identify missing definitions before spending on experiments. |
| `search/engine.py` can opt into new dimensions. `autonomous/engine.py` uses the declared target domain. | Carry authorized new dimensions through target execution, independent testing, replay and adoption. |
| `evaluators.py` fits and screens proxy scorers. `autonomous/calibration.py` uses direct measurements for final decisions. | Connect evaluator development and case preparation to the original request. Establish whether new outcomes can actually be observed. |
| `objectives.py` supports vectors, compares the primary metric against an absolute floor and protects secondary metrics. `search/records.py` retains a Pareto frontier. | Define relative thresholds, aggregate constraints, per-metric trade-offs and an explicit decision rule across every gate. |
| `resources/ledger.py`, `resources/allocation.py`, `experimental/statistics.py` and `search/engine.py` offer caps, value estimates, scheduled tests and stagnation detection. | Coordinate rounds. Account for all work, protect fresh evidence, forecast returns, pause and resume with a preserved baseline. |
| `autonomous/maintenance.py` checks a supplied batch. `service/autonomous.py` runs registered operations with operator permissions. | Schedule fresh work under renewable authority and provide a durable, inspectable decision to continue. |

Source paths in this table are relative to `src/librsi/`. Existing demonstrations and limits are recorded in `docs/implementation/verification.md`, `docs/autonomous.md` and `docs/symbolic.md`.

## How the workflow should behave

### 1. Resolve intent into measurements

For each input, accept an explicit value or a request to discover it within registered capabilities. A user can supply the scoring function and delegate case selection, or supply the cases and delegate scorer development. Record the origin, version and permission for each choice. Protect supplied definitions against changes by the optimizer.

| Input | When delegated | If information is missing |
|---|---|---|
| Objective | Match words to registered metrics, priorities, constraints and a baseline. Show a plain-language interpretation. | Ask which measurable outcome matters when multiple meanings remain. |
| Target | Inspect the registered system description. Propose changes to allowed parameters, compatible components or supported new dimensions. | Identify the missing adapter or permission. Unknown fields remain unavailable. |
| Evaluator | Select a trusted scorer or develop a proxy against independent references. Test gaming, calibration and drift. | Offer exploratory results only and identify the missing source of truth. |
| Cases | Inspect approved sources, split by entity and time, then generate or curate tasks with lineage, coverage and uncertainty checks. | Report the number and type of independent cases still needed. |
| Budget | Estimate effort, decide how to allocate it and propose a stopping policy within existing authority. | Surface the missing cap, cost information or economic assumptions. Do not infer unlimited spending. |

**What “maximize accuracy” means.** An LLM can suggest a registered metric. The evaluator computes it. For a ticket router, a possible definition is the number of correctly routed eligible tickets divided by the number of eligible tickets, with abstentions counted as errors. Eight correct decisions on ten eligible tickets give 80%. That score says nothing by itself about customer satisfaction. Every definition needs a name, formula, unit, comparison direction, sample population, missing-data treatment, independent reference and versioned measurement implementation.

**What “without increasing latency” means.** Pin the measured event, hardware, concurrency and workload. For example, measure milliseconds from request receipt to the last response byte and compare p95 across equivalent loads. If the requirement is strict non-regression, require the upper confidence bound of the difference in p95 to be at most zero. Any allowed increase needs an explicit margin. A favorable average or an inconclusive comparison cannot establish this claim.

**What historical data can establish.** Ratings attached to past replies describe those replies. A new reply needs a new observation. Blind expert ratings can measure judged quality. Actual satisfaction requires a legitimate measurement of satisfaction, such as a permitted controlled trial with a predefined survey and response-bias checks. If that source is unavailable, report the proxy result and what remains unverified. Preserve held-out labels outside the proposal process.

### 2. Compare many factors under one policy

Represent three independent collections. A system can have 20 editable parameters, five measured outcomes and three resource caps. None of these counts dictates either of the others.

For a support system, consider resolution accuracy, satisfaction, p95 latency, inference cost per request and escalation rate. Declare which have thresholds, which may trade off and which apply to protected subgroups. First discard violations. Keep the remaining nondominated alternatives, meaning that improving one outcome would require giving up something on another among those tested. Use only an agreed priority order, constrained optimum or normalized utility to choose between them. Where no choice is authorized, return the alternatives for review.

Use the original baseline for cumulative claims and separately compare each proposed replacement with the current incumbent. At 80% baseline accuracy, +10% relative means 88%, while +10 percentage points means 90%. For a positive higher-is-better baseline, a relative target can be tested using the contrast `candidate − 1.10 × baseline`. For a 10% reduction use `0.90 × baseline − candidate`. Account for baseline uncertainty, pairing or clustering and metric-specific estimators. A point estimate of 88% alone does not establish the required gain. Ask for an absolute target if the denominator is unstable. Flag an impossible 10% relative increase from 95% accuracy.

### 3. Operate under a single durable spending decision

Treat the resource ceiling, success criterion, selection rule, stopping rule and schedule as separate settings. The proposed controls below can be combined. The default behavior of existing calls should remain stable.

| Policy | Decision | Completion evidence |
|---|---|---|
| Fixed budget · EXT-021 | Seek the best feasible result within all caps. Reserve confirmation and verification costs. | Reconciled invoice, unused allowance and best independently supported result. |
| Target improvement · EXT-022 | Stop on confirmation or record a milestone and continue under another rule. | Direct evidence against a frozen reference, metric by metric. |
| Minimum expenditure · EXT-023 | Minimize expected cost to a verified goal, including unsuccessful proposals. | Time and cost to first confirmed success, including unsuccessful runs in comparisons. |
| Economic value · EXT-024 | Compare the next round’s expected future benefit and operating savings with its incremental cost and risk. | Forecast assumptions, traffic horizon, units and next-step decision. |
| Continuous improvement · EXT-025 | Run scheduled or triggered checks with fresh cases, leases, renewable limits, cancellation and expiry. | Restart-safe monitoring and requalification without duplicate spending. |
| Diminishing returns · EXT-019 and EXT-026 | Pause at a sustained decline in useful gains. Ask the user before pursuing smaller gains. | Marginal gains per unit spent, uncertainty, alternatives checked and a checkpoint. |

**Policy precedence.** Enforce cancellation, authority, safety and hard limits first. Check that the next action and mandatory evidence can still be funded. Distinguish confirmed success, unmet target, inadequate evidence, infeasibility, exhausted resources and low returns. A plateau below the target is a missed goal. Once a target qualifies, keep that version available while exploring. A scheduled job cannot bypass a review pause. Automatic application still requires its own verification and authorization.

**Evidence discipline.** Make proposals from development data. Freeze each candidate before opening independent evidence. Use fresh cohorts and control error across candidates, metrics, rounds and planned interim looks. A resumed investigation retains its accumulated testing history. Hold back a final independent audit of the chosen result. Use its outcome for reporting without turning it into a tuning signal. Log the cost of preparation, scoring, failures, nested work and verification exactly once where receipts permit. Reconcile an uncertain external charge before repeating it.

### 4. Decide when to pause and what to show the user

A useful rule can be expressed in user units. For example, consider the next $10 round worthwhile if it can plausibly gain 0.2 percentage points of accuracy. These numbers, a minimum observation count and the number of consecutive checks are configurable assumptions. Estimate incremental gain from measured spend and development trajectories. Confirmed milestones anchor the report. Isolate final audit data from model selection.

1. Track each round’s elapsed time, actual cost, attempts, uncertainty and outcomes, including negative results. Separate historical spend, next-round spend and operating cost per use.
2. Compare a simple local forecast with bounded saturating curves. Test forecasts on later checkpoints held out in time. Use independent runs or appropriately clustered samples to assess uncertainty. Preserve physical bounds, such as 100% accuracy, separately.
3. Pause for diminishing returns when the calibrated upper estimate for the best affordable next step falls below the useful gain across the configured checks. Try an affordable alternative strategy when justified. With wide intervals, changed workloads or insufficient evidence, report uncertainty. A sequence of failed proposals alone cannot establish an asymptote.
4. Report a conditional ceiling with an interval only if supported across models and later observations. Otherwise say “No reliable ceiling estimate” and give a shorter-horizon estimate when available. State the applicable methods, data and operating conditions.
5. Present the best qualified configuration or procedure, a diff from baseline, direct measurements and intervals, constraints, failed attempts, forecast assumptions and the cost of each continuation option. Save a durable checkpoint. Require an explicit continuation decision before additional spending after this pause.

**Illustrative decision report** · The following figures are fictional acceptance-test inputs.

> Accuracy rose from 80% to 90%, a gain of 10 percentage points or 12.5% relative. The adjusted lower confidence bound for the relative gain was 10.4%. The 10% goal first qualified after $43. Total spend reached $68 of $100. No serving changes were authorized.
>
> The last two scheduled checks placed the upper predicted gain for another $10 below 0.2 percentage points. The current forecast for $10 is +0.06 points, with a prediction interval from 0 to +0.16. The long-range models disagree, so there is no reliable ceiling estimate.
>
> Work is paused. Keep the recommendation, authorize another $10 from the remaining $32, or review a different search strategy. No additional work is scheduled.

The full report must also identify each protected outcome, sample size, uncertainty method, active version and restart reference. The forecast is a prediction. The independent measurement is the evidence for the gain.

### 5. Include a mathematical example with a concrete output

The existing `examples/symbolic_rewrite.py` already demonstrates the core mathematics. The extension should let the same workflow plan, evaluate and report this problem.

1. **Input.** Give libRSI the expression `x*x + 2*x + 1`, the real-number domain, permitted algebraic operations and a compute allowance. Ask for fewer operations while preserving the value for every real input.
2. **Discovery.** Evaluate the original at the nine integers from −4 through 4. A polynomial fit can recover the candidate `(x + 1)**2`.
3. **Verification.** Ask Z3 whether any real input makes the expressions differ. For the exact polynomial, no counterexample exists. The example also executes both procedures on 64 new integer inputs from 11 through 74.
4. **Output.** Return the replacement expression, executable procedure or reference, assumptions, certificate reference, numerical checks, resource use and the operation count change from four to two. The existing demo returns the expression and verification summary. An operation reduction alone makes no promise about runtime.
5. **Negative control.** Add the product of `(x − i)` for each training integer `i` to the candidate. The added term vanishes on all nine training points and is nonzero at 5. Reject the rewrite. Separately test rounding, overflow and exceptional inputs if deployed using floating-point arithmetic.

## Integration and verification

The two files are a handoff. The JSON is an additive fragment for the current schema. All new tasks are **planned**. Each `verify` value specifies a proposed test node to implement. No new functionality is claimed as tested.

1. In `docs/implementation/program.json`, confirm schema 2 and free block IDs B17–B24 and task IDs EXT-001–EXT-032. Merge only the extension’s `blocks` and append its `tasks`. Preserve baseline, reconciled revision, existing statuses, evidence and commits. Resolve conflicts explicitly if the live register has advanced.
2. In `docs/implementation/render.py`, extend `INVENTORY` with `EXT=32` from `inventory_delta`. Update the fixed introductory counts to identify the extension separately. Regenerate the human view with `python docs/implementation/render.py`, then run `python docs/implementation/render.py --check`. Do not edit the generated view by hand.
3. Start with B17. Integrate B18 and B19 independently against its contracts. Develop B20 around the existing ledger, evidence checks, workflow and journal. Use deterministic traces for forecasts and policies while integrating both into the same session. Implement the support and math fixtures early and use B24 for final independent qualification. B16 supplies existing comparison infrastructure. Closing E2E-009 is not a prerequisite.
4. Use the paths in `existing` and `changes` as integration references. Add actual changed paths and tests when created. Proposed owners follow the current register’s team names. P0 identifies the first integration path. P1 identifies follow-on work within this same requested scope. All six modes and both examples belong in acceptance.
5. Keep historical replay fixtures and benchmark results intact. Exercise targeted tests for success, rejection, pause, refusal of unsupported actions and recovery. For integrated release evidence, use the repository’s installed-package, slow-test and coverage guidance in `AGENTS.md` and `docs/testing.md`. Record exact revisions, commands and measured results. Keep any inconclusive economic or performance claims visible.

### Acceptance of the whole extension

A new consumer can register a supported system once, then issue either request at the top of this document. Without writing custom orchestration, they receive a plan or a precise question, an auditable bounded experiment, a concrete recommendation, independent evidence, a spending decision and a restartable report. A missing label source, permission or credible ceiling yields an honest partial result. Repeating a request cannot silently spend again. The support and mathematics examples exercise the same controller. Domain-specific measurement remains with the adapter.

## Work items by integration block

The JSON contains the detailed implementation notes, path references, acceptance criteria and proposed verification commands. The block dependencies below control integration order.

### B17 · Goals and executable measurement definitions

Depends on B4, B5, B9, B15. Extends EVA-001–002, API-004, API-007, AUD-004.

| Item | Owner | Priority | Deliverable and acceptance test |
|---|---|---|---|
| EXT-001 | core | P0 | **Bind metric names to executable measurements.** A known-answer fixture produces exact numerator and denominator. Changing seconds to milliseconds, mean to p95 or the label revision changes the contract and prevents stale reuse. Reject a missing binding. |
| EXT-002 | integrations | P0 | **Resolve text, structured goals and mixed requests.** Equivalent supported text and typed inputs resolve to the same executable criteria. Ambiguous “accuracy”, contradictory latency units or an unbound free-form utility yield needs-information before experiments. |
| EXT-003 | core | P0 | **Delegate each of five inputs independently.** Exercise all 32 explicit or delegated combinations against a deterministic host. A proposal to change an explicit scorer, protected field, budget ceiling or adoption permission is rejected. |
| EXT-004 | resources | P0 | **Separate preview, paid discovery and admission.** A dry run has zero provider calls and writes. Metered discovery reduces the remaining cap. Refuse a changed binding or a plan unable to fund independent confirmation. |

### B18 · Delegated targets, evaluators and cases

Depends on B17, B1, B3, B8. Extends SRC-005, EVA-003–010, EXP-007, EXP-012.

| Item | Owner | Priority | Deliverable and acceptance test |
|---|---|---|---|
| EXT-005 | search | P0 | **Discover changes within delegated scope.** A permitted new parameter is proposed, executed, qualified and replayed. Reject protected additions, replacement of an existing dimension, unknown execution semantics and unapproved side effects. |
| EXT-006 | experiments | P0 | **Curate data and generate independent case sets.** Block a paraphrased training case with a shared ancestor, a reused customer and a future outcome visible during search. A synthetic stress test remains labeled separately from real-world qualification. |
| EXT-007 | experiments | P0 | **Develop and qualify a scorer when delegated.** Reject a length-biased proxy and a proxy-only win. A missing direct outcome permits an explicitly exploratory report but prevents a claim of real improvement. |
| EXT-008 | experiments | P0 | **Plan an experiment appropriate to the outcome.** Choose replay for known labels and a new measurement for an unobserved response. Cluster repeat customers. Report inadequate power or unavailable permissions instead of lowering the threshold. |

### B19 · Decisions with multiple objectives

Depends on B17, B3, B7. Extends SRC-010, EVA-011–013, EXP-013.

| Item | Owner | Priority | Deliverable and acceptance test |
|---|---|---|---|
| EXT-009 | experiments | P0 | **Specify any number of outcomes and constraints.** Check 1, 2, 5 and 12 metrics with mixed directions. A fast mean cannot conceal a failed p95 bound. Reject duplicate keys, incompatible scales and missing protected metrics. |
| EXT-010 | experiments | P0 | **Support relative, absolute and level targets.** At 80% accuracy, relative +10% targets 88% and +10 percentage points targets 90%. Reducing 200 ms by 10% targets 180 ms. Flag zero denominators and impossible goals. A noisy point estimate alone cannot qualify. |
| EXT-011 | search | P0 | **Make the choice among trade-offs explicit.** With five competing outcomes, permuting keys preserves the frontier. Explicit preferences can change the winner. No weight compensates for a hard failure. An unresolved trade-off cannot publish. |
| EXT-012 | core | P0 | **Use one decision contract at every gate.** The same evidence yields the same policy result across gates. A protected regression after application rolls back. A migrated historical fixture retains its original interpretation and hash. |

### B20 · Evidence and accounting across rounds

Depends on B18, B19, B12. Extends ECO-001–004, ECO-010, EXP-003, EXP-011–013, LIF-008–009.

| Item | Owner | Priority | Deliverable and acceptance test |
|---|---|---|---|
| EXT-013 | core | P0 | **Coordinate multiple rounds in one durable session.** Interrupt before trial dispatch, after a result and during publication. Resume to identical decisions and recorded costs with replay-safe bindings. Quarantine an unresolved external effect. |
| EXT-014 | resources | P0 | **Enforce one account across every stage.** Under $100, concurrent $60 reservations cannot both succeed. With $80 spent and $15 reserved for testing, deny a $6 search. An interrupted provider bill stays reserved until reconciled. |
| EXT-015 | experiments | P0 | **Control error across rounds and outcomes.** No new challenger reuses an opened cohort. A restart or extension cannot reset error spending. A prespecified null simulation meets its declared false-positive tolerance. Exhausted evidence leads to an inconclusive result. |
| EXT-016 | storage | P0 | **Retain qualified milestones while exploring further.** A later regression, budget stop or crash preserves the eligible earlier result. A change in workload invalidates stale evidence. Recommendation-only mode leaves the serving version untouched. |

### B21 · Marginal returns and forecasts

Depends on B20. Extends MAS-007, ECO-005–007, ECO-011.

| Item | Owner | Priority | Deliverable and acceptance test |
|---|---|---|---|
| EXT-017 | resources | P0 | **Measure incremental benefit per unit of effort.** For a trace with repeated failures and a late win, report exact cost to first goal, total spend and marginal gain over each window. Zero spend, missing invoices and a changed distribution never produce a spurious slope. |
| EXT-018 | experiments | P0 | **Forecast attainable performance and uncertainty.** Known saturating, linear, noisy, delayed-jump and shifted traces test calibration and abstention. Suppress an unstable ceiling when models disagree, data are sparse or the workload changes. Preserve a known mathematical bound separately. |
| EXT-019 | resources | P0 | **Define material diminishing returns in operational units.** Pause only after the configured number of supported low-return windows. A recoverable plateau triggers a bounded alternative when funded. Wide intervals produce uncertainty, never a confident plateau. |
| EXT-020 | core | P1 | **Show the decision to continue at multiple prices.** At the same checkpoint, $0, $10 and $25 scenarios show incremental costs separately from sunk spend and remaining authority. Reject unsupported extrapolation and label an unfunded option. No preview executes work. |

### B22 · Spending and stopping policies

Depends on B21. Extends ECO-005–012, LIF-003–005, MAS-004.

| Item | Owner | Priority | Deliverable and acceptance test |
|---|---|---|---|
| EXT-021 | resources | P0 | **Maximize feasible improvement under hard caps.** Under simultaneous caps, halt before the next unaffordable action, return the best supported feasible recommendation and reconcile unused reservations. Finite search can finish early. |
| EXT-022 | core | P0 | **Stop at a confirmed target or treat it as a milestone.** On the same trace, one policy stops at the first confirmed +10% and the other pursues a later +13%. Reject an apparent +11% that fails independent confirmation. Report an unmet goal separately from the stop reason. |
| EXT-023 | resources | P1 | **Minimize expected search cost to reach the target.** A controlled cheap route reaches the same independently confirmed target for less total spend than a predetermined costly route. Include failed trials and confirmation. Show counterexamples where the heuristic loses. |
| EXT-024 | resources | P1 | **Invest while the next step has positive expected value.** A $12 expected incremental benefit justifies a $9 round and fails a $15 round at zero margin. Missing conversion rates return insufficient information. Recursive gains are valued once downstream. |
| EXT-025 | storage | P1 | **Schedule ongoing improvement within renewable allowances.** Use a fake clock to cover drift, a period rollover, an expired grant and two competing workers. No duplicate run or bill. Do not reuse prior holdouts, restart spending after a pause or reset a lifetime cap. |
| EXT-026 | core | P0 | **Compose a target floor with diminishing returns and review.** Show the full path from 80% to a confirmed 88%, then 90% and a plateau. Preserve the best eligible version, stop spending and report. A plateau below 88% reports the missed target. A hard cap always wins. |

### B23 · Product interfaces and continuation

Depends on B22, B14, B15. Extends API-001, API-005–009, LIF-013.

| Item | Owner | Priority | Deliverable and acceptance test |
|---|---|---|---|
| EXT-027 | integrations | P1 | **Expose one workflow across Python, CLI, HTTP and MCP.** The same fixture yields equal metric, policy and outcome identities through all four interfaces. Unknown bindings, broadening a grant and leaking protected rows or labels fail. Historical clients keep their old behavior. |
| EXT-028 | core | P0 | **Make a pause an explicit user decision.** After a plateau, silence causes no new work. A repeated approval ID buys at most one increment. A stale checkpoint or changed scoring contract requires a new plan. Declining retains the earlier result. |

### B24 · Independent demonstrations and release checks

Depends on B23, B13, B16. Extends SYM-005–009, BEN-007–012, E2E-001–011.

| Item | Owner | Priority | Deliverable and acceptance test |
|---|---|---|---|
| EXT-029 | integrations | P0 | **Demonstrate the support-agent request end to end.** A deterministic simulator tests a win, tail-latency regression, missing labels and an interrupted adoption. Block unsupported CSAT claims. Independently observed service outcomes are required before claiming live benefit. |
| EXT-030 | experiments | P1 | **Carry a mathematical rewrite through the same workflow.** Recover the four-to-two-operation quadratic rewrite and check 64 held-out inputs. Reject an expression that fits the nine training points only. Unknown proof status or a timeout must not authorize exact substitution. |
| EXT-031 | experiments | P0 | **Compare all policies under equal opportunity and evidence rules.** Publish replayable per-run costs, target attainment, time to qualification, false decisions, premature stops, lost gains, interval calibration and abstentions. Include failures and censored runs. Report uncertainty on differences. |
| EXT-032 | packaging | P0 | **Qualify the integrated release and register evidence.** Validate every task ID and dependency, run the register check and installed examples, and pass fast, affected slow, full coverage and package gates for the integrated revision. Attach exact revisions and commands to each verified item. |
