# libRSI project review and Exchange

[Open the interactive review](review.html) · [Use Exchange](../../exchange.md) · [Operate a registry](../../exchange-operations.md) · [Install the standalone server](server.md) · [Inspect the work register](register.json)

**I would start with a private group and require each application to measure the effect locally.** The implementation can share a strategy, qualify it on another instance, influence an actual investigation and stop using it when new evidence arrives. The value of sharing depends on what a recipient could afford to learn on its own. Our matched pilot found no improvement over local screening on the two tasks and found a substantial loss on one shifted workload.

This is a local release candidate for controlled, host-integrated use. No public endpoint was created, no package was published and no customer data entered these experiments. The work does not establish that recursive optimization generally pays for itself.

## What was reviewed

The [original register](../program.json) covers 362 requirements across 51 blocks, 127 dependency edges and 27 integration waves. The [additional register](register.json) covers the review, corrections, shared registry, experiments and release work in seven dependent waves. We kept the original records and historical scorecards intact. Use the **Evidence** section of the [review](review.html) to search either register, inspect a dependency, find an implementation reference, filter by evidence strength, view an import cycle or export the selected rows. The HTML works offline.

**All 362 items have an implementation reference.** The original register marked 361 verified and left E2E-009 inconclusive. The references vary in strength. A command that passed once cannot establish effectiveness on a different population. An executed module can miss a specific acceptance condition. We traced all references and paths, reviewed the cross-module decisions below and exercised the integrated interfaces. We did not independently re-prove 362 scientific claims.

| Strongest recorded link | Items | What to infer |
| --- | ---: | --- |
| Individual Discovery receipt | 90 | Identified task, inputs and recorded outcome |
| Named test | 60 | A specific behavior has an executable check |
| Module-level tests | 196 | Related tests exist. Individual acceptance clauses can share a check |
| Shared benchmark | 15 | Depends on the original study, baseline and population |
| Standalone build utility | 1 | AUD-007 now also has an offline contract check with stubbed external operations |

A high-return maintenance change is to map each acceptance clause in the 196 shared-module rows to an explicit assertion as that area changes. Prioritize recovery, transfer and spending. Keep full-study conclusions scoped to their original inventories. The [crosswalk](evidence/traceability.json.gz) retains the original references and the report derives their current locations from the preserved sources.

## What works together

| Surface | Integration reviewed | Boundary that still matters |
| --- | --- | --- |
| Foundations, B0–B16 | Targets and procedures, objective-aware search, shared accounting, direct comparison, contextual transfer, optional publication, lifecycle monitoring, withdrawal, recovery and rollback | Callers supply a meaningful metric and independent observations. A recommendation alone changes no serving configuration. Legacy profiles retain their original reward semantics. |
| Sessions, B17–B33 | Progressive authority, measurable goals, multi-axis search, operating constraints, economic policies, staged evidence, adaptive patience, ceiling estimates, pause and restart | A forecast depends on its assumptions. Reaching the target and passing the final audit are separate facts. A fresh period or scope expansion still needs the applicable authority. |
| Discovery, B34–B42 | Goal compilation, control comparisons, trace-based diagnosis, priced routes and prerequisites, registered invention, information purchases, conditional routing and ceiling evidence | Turnkey code onboarding covers a restricted integer-list selector. Other applications need adapters. A host supplies possible actions, implements serving, assigns version identities and enforces actual operating constraints. A ceiling from observed alternatives is local unless an independent proof exists. |
| Discovery, B43–B46 | Recorded decisions, approval and handoff, persistent positive and negative findings, conditional research policy learning and common service projections | Hosts must opt into memory and qualify a research policy before adoption. Model fitting, deploying a router and acquiring new sources remain separate host operations. |
| Qualification, B47–B50 | Seven domains, public workflows, paired comparisons, field evidence rules and release receipts | Controlled scenarios and test panels establish software behavior. Field impact needs independent assignment, observed outcomes, cost, attrition and rollback evidence. |
| Exchange | Explicit disclosure from scoped local findings, reviewed release, recipient-side calculation, a paid trial, owner approval, planner selection, replication, veto and withdrawal | A release contains claims about a method the host already implements. The first binding covers comparable static routes in a single-objective investigation. Complex menus retain their own decision policies. |

The Python import inventory grew from 298 to 310 runtime modules. We found no cycle among possible module-level imports. Counting deferred imports, the largest mutually reachable group grew from 16 to 22 modules, mostly at the sessions and discovery boundary. The graph records possible dependencies. A profiler would be needed to measure execution frequency. The Exchange package is optional for existing callers. Keep the local approval check close to dispatch and isolate shared protocols before adding more bidirectional dependencies.

## Findings and corrections

The [16 findings](review.html#findings) include one critical issue, 11 high priority issues and four medium priority issues. Some arose during integration of Exchange. Priority reflects the potential consequence before correction. The [machine-readable register](register.json) gives the prior behavior, change, affected file and regression selector for each.

- **Serving and withdrawal.** A fallback could be served even after failing its own monitoring check. Review now binds observations to the exact active head and revision. If neither the current nor fallback revision qualifies, serving stops. Withdrawal propagates across dependencies. Both ends of a transfer honor suspensions.
- **Search and recursive credit.** A primary gain could hide a loss on another required metric. Development now screens secondary changes with equal weight per declared group and preserves actual observations while giving the losing proposal no gain. Recursive comparison uses the task's real search context and allowance. For a calibrated recommendation with no passing development option, a separate, already authorized direct validation can adjudicate one feasible provisional choice. The hard cap, independent qualification and prohibition on automatic use remain. The report discloses the development loss.
- **Money and evidence.** Preflight now prices the whole eligible path, shares prerequisite costs once and protects direct checks and the audit. Continuation after restart rechecks authority, scope, remaining funding and the exact panels. An unfunded setup reports budget exhaustion even when old panels are spent. Forecast inputs must come from the same feasible route. Research episodes use the agreed utility, including signed losses and billed development costs.
- **Integration and recovery.** Public summaries preserve registered parameters and numeric meters even when names overlap private evidence keys. Successful parallel scores survive an interrupted batch and replay in issuance order. The three-ticket reproduction needed four total callbacks instead of six. Providers still own reconciliation of unknown external charges.
- **Evidence continuity.** Connected ancestry, duplicate independent groups, contrary local observations, revised packages, expired permissions and retracted reports matter across catalog operations and decisions. An extra pin cannot hide an adverse local result. Sibling applications can corroborate or dispute a result within their organization without inflating outside replication counts.
- **Efficiency and distribution.** Grant lookups are batched within a read. Native records are validated and decoded once per read. Account checksums use the serialized bytes written to storage. Package validation checks exactly which browser assets ship. Historical source reconstruction is separate from the current release check.

The [installed session results](evidence/certified-sessions.json) show simulated accuracy increasing from 80% to 90%, a 12.5% relative change. The first hit cost $10. The run continued until diminishing returns at $83, paused and spent another $13 only after approval. Another candidate failed the tail-latency check. The mathematical case qualified an exact quadratic fit and rejected overfit. These are the session examples. The [separate autonomous support workflow](../../discovery-workflow.md) has a different study design and bill. In the [installed discovery check](evidence/certified-discovery.json) the supported selector reduced mean comparisons from 80.2 to 23, passed all 20 held checks and rolled back on a disposable project. Python, CLI, HTTP and MCP agreed on the exercised public decisions.

## Sharing a lesson

1. Start with the [server kit](server.md) or the [integrated operator commands](../../exchange-operations.md). Use a private registry, one identity per application and a separate reviewer. The public-read mode needs a different registry and independent curator organization.
2. Review an explicit disclosure of aggregate measurements and method descriptions. The registry stores versions and reports. The application supplies the method. The API never sends code to execute, prompts to install or authority to change an application.
3. Assess fit **on the recipient**. Require matching metric semantics, baseline, context, versions, allowed methods, publishers and terms. Check the number of genuinely independent groups, age, evidence type, reported uncertainty, failures, operating deltas and breaches. A positive conservative margin must cover the local trial cost over the expected uses. The browser's optional fit form submits assumptions to its registry. Python assessment can keep these inputs local.
4. Require a fresh paired trial, explicit local approval, a short-lived binding and normal discovery checks. The recommendation can reorder a funded peer method only when every quoted meter is no more expensive. Local adverse evidence can veto it. Publishers reconcile revoked grants. Remote changes block renewal of a lease that lasts 30 seconds by default and at most 60 seconds. No mechanism recalls prior downloads or reverses an already issued action.
5. Use [the working example](../../../examples/shared_learning.py) to inspect the entire loop. Its embedded and installed loopback results agree. The [independent calculation](packing_check.py) reconstructs all five comparisons with a different exact solver. The study totals $33.60 at simulated prices.

The paired evidence bounds describe a fixed comparison using bounded, independent groups, with adjustment across included studies. They cannot cover arbitrary repeated searching across releases. Aggregate submissions cannot independently prove truthful reporting, cohort independence, future compatibility or fitness for deployment. Retain contrary findings and expiration history. Do not pool internal applications as independent organizations.

### Separate public-read check

The [cross-process check](public_check.py) used the final installed client on Python 3.12 and the server kit on Python 3.13 over loopback. The operator created a fresh public-read database and distinct simulated organizations. Each client step ran in a new process. Four disjoint generated panels of 512 cases supplied the [recorded outcomes](evidence/public.json). A separate exact solver reproduces all four gains.

- An anonymous application requiring one outside replication held the approved package. A different organization measured +23.93 points. The result enabled a trial. The reporter could not count its own measurement as external corroboration.
- After its own +23.11-point comparison, the recipient approved the method. The real discovery journal attributed the first action to Exchange. Client decisions and approval stayed local.
- The operator backed up the running service, stopped it, checked the event head and started the saved snapshot. Approval survived a client restart and refresh. A second outside organization measured −91.71 points. The new report disabled renewal. Withdrawal removed the listing and the restored log still included the original checkpoint.

This exercises two separate application environments and process restarts on one machine. It cannot demonstrate network capacity, actual organization independence or paid customer impact. The host provides a single SQLite writer. A public operator remains responsible for review, affiliation, retention, incident handling and the deployment controls in the [operations guide](../../exchange-operations.md). Reviewer reasons are retained in operator events. Send feedback separately through a reviewed operator channel if a rejected contributor needs details.

### Does it help?

The packing exercise measured **method transfer**. Density ordering gained 24.84 points of optimum at the publisher and 24.10 in one application. It lost 91.56 points in another, putting renewed use on hold. A separate frozen comparison gave +26.17 and −91.61 points respectively on two fresh sets of 512 problems. The same advertised compatibility was insufficient to predict the effect.

The [first pilot](evidence/pilot.zip) measured **the value of sharing**. It compared local screening and publisher screening with a $12.28 cap per arm. Both policies knew all four methods. All 24 pairs were retained. Screening, coordination, trial, validation and final measurement were charged. Exchange influenced 17 searches and held seven suggestions. Average performance tied in both packing workloads. Relative to local screening it fell 2.74 points under stable scheduling and 22.36 points after the shift. All six shifted recommendations were held, leaving no independent screen before the ordinary fallback failed. Total simulated spend was $294.72 local and $290.22 with sharing. Six early stops explain the difference. Spreading the research bill over eight recipients saves $5.86 each only if the local policy cannot also reuse its screen.

The [reserve study and runnable recipe](evidence/reserve.zip) used **new scheduling cases**. Sixteen campaign triples compared local screening, Exchange with more publisher data and Exchange with a $9.90 reserve for fresh local investigation after a paid statistical hold. The local arm could also use a reserve. All three had the same $22.18 and 4,292-score maximum. A fallback excluded the rejected method even during screening. Each row below uses eight campaigns and 2,048 terminal batches. Values are average quality as a percentage of exact optimum and simulated spend per campaign.

| Load | Local | More publisher data | Shared screen with local reserve |
| --- | ---: | ---: | ---: |
| Stable | 90.31% · $13.52 | 88.05% · $22.18 | 90.25% · $15.99 |
| Mixed, 80% urgent in expectation | 95.55% · $12.28 | 72.45% · $21.52 | 95.55% · $22.18 |

The reserve gained 23.10 points over extra publisher data on the mixed workload and won all eight comparisons. The adjusted sign test for win frequency gave p = 0.03125. A conservative simultaneous 95% interval for the **mean across new campaigns** spans −89.55 to +100 points. The narrower +16.06 to +30.14 interval conditions on the decisions already made. Local-only search tied the reserve on mixed demand and saved $9.90. One hold drove most of the stable difference. The studies use independent generated batches, simulated prices and a deliberately adverse load. Their protocols, immutable measurement code, raw outcomes, holds, cost assumptions and independent calculations are in the respective archives.

**Decision for a new application.** Compare the cost of local search first. When remote evidence has value, keep enough separately authorized funds for a different local option. The reserve recipe is an opt-in experiment with a fixed method set and explicit prices. It grants no permission to bypass a veto or automatically apply a result.

## Efficiency

The [runtime view](review.html#runtime) exposes all 24 operations. [The timing script](../../../tests/exchange_baseline.py) ran old, new, new and old in that order on one Linux CPU. Each block retained the first measurement and three subsequent samples. The table shows median CPU milliseconds over six subsequent measurements per build. The [reconciler](reconcile.py) checks interpreter, SQLite, Python sources, fixture sizes, call order, spend and retained records. The comparison used the Discovery and first integrated wheels. It excludes provider time, network distance and production capacity claims.

| Work | Earlier | Integrated |
| --- | ---: | ---: |
| Screen a recipient against 32 findings | 340.34 | 14.33 |
| Export the same catalog | 381.64 | 15.85 |
| Import | 369.41 | 33.91 |
| Get a library entry among 128 | 72.37 | 30.64 |
| Complete a 16-round session | 2,480.40 | 1,766.23 |
| Complete a 16-round discovery run | 3,993.43 | 2,745.48 |
| Complete an improvement with 640 observations | 920.14 | 763.56 |
| Capture a catalog | 31.53 | 37.35 |
| Local suggestion | 10.65 | 11.49 |
| Replay the 640-observation run | 5.84 | 6.98 |

Median CPU fell on 21 operations. The last three rows are the regressions. The two 16-round probes each retained 98 evaluator calls and a $49 simulated bill. After the finalist correction we repeated just the affected improvement probe against the original wheel, with 640 identical ordered evaluations. Median start cost was 889.31 → 696.71 ms. Replay was 6.33 → 6.59 ms. The ranges for replay overlap. These measurements are directional on a shared machine.

With 240 synthetic releases and 80 reports, the [selection probe](../../../tests/exchange_performance.py) produced the same top 20 with 20 batched loopback requests versus 245 individual requests. Median elapsed time was 149.63 versus 691.54 ms across five warm trials. Response bodies fell from 556,139 to 298,125 bytes. A separate instrumented read counted 80 SQL selects versus 995. The client has a bounded scan and returns a continuation cursor. It does not certify anything beyond the scanned releases.

Remaining costs include full account rewrites and native library reads that still scale with total history. A small profile can spend more time persisting a cheap evaluation than computing it. Separate immutable records from new receipts only with tested migration, interrupted-write recovery, exact prefix replay and revocation behavior. Measure storage bytes, CPU, p95 and write contention by history size.

## Where to invest next

The [ranked list](review.html#priorities) includes a concrete test, expected impact and effort for each proposal.

1. **Price the local alternative before allocating shared research.** Use the reserve pilot to design a decision rule for unseen populations. Measure regret, missed breakthroughs, unnecessary trials and total lifetime spend.
2. **Track repeated selection.** Record every screened hypothesis, prior exposure, planned horizon, error budget and expiry in a local investigation ledger. Detect drift and test abstention on stable, delayed, adverse and null workloads.
3. **Identify observable conditions for transfer.** Test maximum value concentration or deadline pressure before a decision. Include observation costs and compare against ordinary selection and abstention when the context is unknown.
4. **Give recursive invention a fair, costed comparison.** A three-trial downstream experiment cannot exercise a hybrid first proposed after four observations. Include a longer arm, a cheaper direct arm, held-out tasks and a measured break-even reuse count. Publish the negative result if no reuse count is supported.
5. **Make persistence incremental.** Address the costs above without weakening recovery or revocation.
6. **Unify owner history across applications.** Index goals, prices, evaluator revisions, permissions, recommendations, independent audits, monitoring and rollback separately. Preserve isolation by default.
7. **Qualify a real public community.** Establish reviewer independence, moderation, retention, correction and escalation procedures first. Load-test the chosen deployment. Review more complex distribution and signed provenance if multiple mirrors become necessary.

The earlier [seven-domain study](../../discovery-studies.md) had 18 planned contrasts. Four favored the study arm over its designated alternative, six met equivalence criteria and eight were inconclusive. A direct adaptive strategy found the same software choice. The research policy failed development qualification. The recheck uses original observations and original source inventories. It supplies no new evidence for universal recursive improvement. E2E-009 stays inconclusive.

## Release evidence and limits

The [qualification record](qualification.json) pins the review files. The [tested inventory](evidence/inputs.sha256) separately pins 1,173 inputs including runtime, tests, release configuration, original artifacts and documentation. The report and follow-up tools live outside that input set to avoid circular checksums. The original [program](../program.json) and its generated views remain unchanged.

| Check | Recorded outcome |
| --- | --- |
| Initial integrated Python 3.12.14 run | 2,216 passed, **two failed**, 24 deprecation warnings, no skips. Original branch-inclusive coverage was 93.93%. [Log](evidence/full.log.gz) · [JUnit](evidence/full.xml.gz) · [Coverage](evidence/coverage.json.gz) |
| Paid setup correction | [17 measured checks](evidence/fix.xml.gz) and [eight further cases](evidence/prepare-3.12.xml.gz) passed. The original failure expected budget exhaustion after adoption. |
| Calibrated screening correction | [20 cases](evidence/screen-3.12.xml.gz) passed, including eight new controls. The original failure expected a feasible provisional option to reach two direct checks. |
| Final isolated installation | [Both previously failing cases](evidence/wheel.xml.gz) passed together against the installed wheel. The session, discovery and shared-learning demonstrations also ran from the distribution. |
| Combined result | **2,226 distinct passing cases** across the runs, 192 more than the preceding release. One legacy generated parameter index moved from 15 to 21. The verifier compares the original input syntax and assertion before treating it as the same case. |
| Coverage reconciliation | **93.37%** across 310 modules, 36,411 of 38,279 statements and 13,762 of 15,456 branch exits. Exchange alone reached 95.09%. Both corrected regions have direct line and branch evidence. |
| Other interpreters | 231 distinct cases each on Python 3.13.5 and 3.14.10 across four focused runs per version. |
| Server and browser | Dedicated server measured on all three interpreters with 14 locked web packages. Linux service definitions checked offline. Private and public workflows and the offline review were exercised in headless Chromium, including narrow screens. |

**There was no second full-suite run.** We retained the failing report, repeated the affected cases and reused the other results under the repository's [test selection guidance](../../testing.md). The combined coverage replaces the complete prior measurements of both changed runtime modules with only their measured follow-ups. It never adds overlapping counts. This is a conservative composite with an unchanged 90% threshold. It cannot establish that every case would pass in a single execution on the final wheel.

The [verification code](verify.py) checks the input sets, both deltas, initial failures, actual selected cases, coverage, original requirement references, manifests, dependency graph, sample costs and generated review. It reconstitutes the original Discovery qualification in temporary storage from 1,126 original files, 58 of them recovered from [preserved bytes](../discovery-originals.zip). It does not substitute new results into that qualification. Both studies retain failed or declined decisions.

### Check an extracted handoff

Start in `libRSI/`. Verify the outer archive checksum against a trusted copy before running any supplied script. The basic receipt check uses Python 3.12 and standard library modules. The extended check needs the scientific dependencies and also recomputes both prior scorecards and the independent study calculations. It does not rerun paid or external work.

```sh
python3.12 -IB docs/implementation/exchange/verify.py --dist ../dist --server ../server
python3.12 -m venv ../consumer
py=../consumer/bin/python
"$py" -Im pip install --require-hashes --only-binary=:all: -r docs/implementation/exchange/evidence/runtime.txt
"$py" -Im pip install --no-deps ../dist/librsi-0.3.0-py3-none-any.whl
"$py" -Im pip check
"$py" -IB docs/implementation/exchange/verify.py --dist ../dist --server ../server --outcomes
"$py" -IB examples/shared_learning.py --http
```

The [service environment](evidence/runtime.txt) is for the full application. For registry hosting alone use the much smaller [server kit](server.md). After installing its requirements, the optional process exercise is `"$py" -IB docs/implementation/exchange/public_check.py ../server ../server/.server/bin/python`. It creates and removes disposable loopback services. Its generated affiliations and measurements are for testing only.

For rebuilds use the locked development dependencies, Linux, GNU tar, gzip and `bash docs/implementation/exchange/build.sh /absolute/new/build-directory`. The script makes two separate source stages, canonicalizes archive metadata, compares extracted contents, runs the distribution auditor and requires identical archives and wheels. To create a separate server directory from the supplied wheel use `python -IB docs/implementation/exchange/host.py /absolute/new/kit --build ../dist/librsi-0.3.0-py3-none-any.whl`. Reproduction of the optional UI checks needs local Chromium and Playwright outside the library dependencies. The report is deterministic. Render a copy outside the checkout with `python -IB docs/implementation/exchange/report.py /tmp/librsi-review.html`.

The Discovery, first integrated, intermediate and final builds retain development version 0.3.0. **Match file hashes.** The [first integrated build](evidence/integrated-builds.json) ran the first pilot and the broad comparison. The [intermediate build](evidence/preparation-builds.json) ran the reserve pilot. Both studies used host routes that requested no paid preparation or calibrated finalist. The [final builds](evidence/builds.json) include both corrections. Only the final wheel and source distribution are supplied. No release tag, publication or service deployment is implied.
