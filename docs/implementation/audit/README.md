# libRSI engineering and evidence review

[Offline interactive graph](graph.html) · [Criterion review](criteria.md) · [Work register](register.json) · [Original inputs](../README.md)

Find changes worth testing, compare them against the best feasible local choice, and preserve the evidence to stop or reverse an unsatisfactory change.

[Release assessment](release.md) · [Verify this snapshot](snapshot.md) · [Check the installed build](build-activation.md) · [Independent review](compatibility/README.md)

## Evidence boundaries

The 362 original requirements, 12 Exchange tasks and 20 transfer tasks retain their original wording, dependencies and status. The review below reads current implementation and test paths. It gives no new credit for the status recorded in an earlier register.

Review | All 394 | Original 196 with module references
--- | ---: | ---:
covered | 382 | 195
partial | 3 | 0
gap | 0 | 0
inconclusive | 3 | 0
external | 6 | 1
unreviewed | 0 | 0

Covered means the reviewer found concrete checks for the stated behavior. Partial means at least one clause, path or comparable setting needs more evidence. A gap lacks a direct implementation or check. An inconclusive result does not establish the proposed effect. An external decision requires independent evidence or authority.

Open **Check locations** under a named test in the graph to inspect its assertions. The [static index](assertion_sites.py) covers 1660 distinct tests across the reviews and work register, including 647 cited by the original 196. It follows 5 explicitly checked helper calls. A location alone establishes neither execution of that branch nor adequacy of the assertion. Use the review and scope alongside the code.

The current work graph distinguishes review, implementation, focused behavioral checks, measurement and release decisions. A measured loss or a null result is a finished measurement. Only separately authorized deployment evidence can establish production readiness. No general release or field claim follows from this graph.

[Trace a criterion to commands, cases and hashes](executions.md) · `python -IB docs/implementation/audit/execution.py --id T-08`

## Which checks have run

One named test can support several criteria. Count each cited function once per criterion, even if it has multiple cases or ran on several builds. A recorded case establishes neither complete branch coverage nor effectiveness. See the [module review](module-results.md) for concrete examples.

Criteria | Total | Any on candidate | All on candidate | All across records | At least one unobserved
--- | ---: | ---: | ---: | ---: | ---:
All series | 394 | 187 | 14 | 201 | 193
Original module references | 196 | 175 | 14 | 80 | 116

## Installed checks

The candidate wheel at `b28c087` has 101 passing cases from 97 distinct functions across [37 cases on CPython 3.12.14](evidence/installed-b28c087.json), [13 cases on CPython 3.12.14](evidence/lifecycle-b28c087.json), [25 cases on CPython 3.12.14](evidence/contracts-b28c087.json), [26 cases on CPython 3.12.14](evidence/operations-b28c087.json). The recorded candidate inputs match. 187 criteria cite at least one such function.

Earlier selections include [39 passing cases on `267148e`](evidence/focused-267148e.json), [20 passing cases on `267148e`](evidence/transfer-checks-267148e.json), [27 passing cases on `c5d2660`](evidence/ranking-c5d2660.json), [26 passing cases on `deea5f9`](evidence/installed-deea5f9.json), [30 passing cases on `bab6fae`](evidence/installed-bab6fae.json), [13 passing cases on `3239f26`](evidence/installed-3239f26.json), [38 passing cases on `eabcdef`](evidence/installed-eabcdef.json), [20 passing cases on `61d6206`](evidence/installed-61d6206.json), [38 passing cases on `2eea04e`](evidence/installed-2eea04e.json), [13 passing cases on `2eea04e`](evidence/lifecycle-2eea04e.json). Across all wheels 234 criteria cite at least one selected function. This does not establish full coverage of those criteria. Use the **Installed case recorded** filter in the graph or `python -IB docs/implementation/audit/plan.py --observed T-08` to inspect exact matches.

[Current build and measured adoption](build-activation.md) · [Previous wheel](build-consumer.md) · [Lifecycle checks](lifecycle.md) · [Application measurements](application-results.md) · [Original serving costs](routing/README.md) · [Matched builds and later checks](routing/serving-results.md) · [Pilot outcomes](pilot-results.md) · [Selection and rejected attempts](observations.md)

## Historical test records

The [19 archived reports](historical-cases.md) from 2026-12-13 UTC record 10,238 passes, 2 failures, 0 errors and 0 skips, counting repeated executions. Both [initial Exchange failures](../exchange/evidence/full.xml.gz) passed in [focused follow-ups](../exchange/evidence/wheel.xml.gz). No second full run followed.

Of 1286 distinct named checks, 469 appear in those reports. For 189 of 394 criteria, every named check has a record. For 67 criteria, every test file and every listed source also match the bytes recorded for each check's latest run. These comparisons leave indirect inputs unverified and establish no current test outcome.

## Work that can proceed in parallel

Only unresolved prerequisites count toward each step. A local task can proceed when all its dependencies are complete. Independent input is needed for external work.

**Locally actionable** · None

**Awaiting independent input** · R-03, X-03, X-04

1. R-03, X-03, X-04
2. X-05

Wave | Task | Needs | State | Effect
--- | --- | --- | --- | ---
1 | [A-01](#a-01) Preserve the baseline | – | reviewed | not applicable
2 | [A-02](#a-02) Verify module-level claims | A-01 | reviewed | not applicable
2 | [A-03](#a-03) Audit the other original claims | A-01 | reviewed | not applicable
2 | [A-04](#a-04) Audit Exchange | A-01 | reviewed | not applicable
2 | [A-05](#a-05) Audit transfer | A-01 | reviewed | not applicable
2 | [D-01](#d-01) Understand an existing project | A-01 | checked | not applicable
2 | [D-02](#d-02) Observe and set objectives | A-01 | checked | not applicable
2 | [E-01](#e-01) Recompute recursive results | A-01 | measured | inconclusive
2 | [E-02](#e-02) Recompute discovery results | A-01 | measured | mixed
2 | [H-01](#h-01) Stop measurement on revocation | A-01 | checked | not applicable
2 | [H-02](#h-02) Account for interrupted calls | A-01 | checked | not applicable
2 | [H-03](#h-03) Bind proposals and split identities | A-01 | checked | not applicable
2 | [H-04](#h-04) Restore only valid reviews | A-01 | checked | not applicable
2 | [H-05](#h-05) Enforce remote worker limits | A-01 | checked | not applicable
2 | [H-06](#h-06) Reject lossy proof inputs | A-01 | checked | not applicable
2 | [H-07](#h-07) Reconcile invoices from receipts | A-01 | checked | not applicable
2 | [H-08](#h-08) Recover interrupted application | A-01 | checked | not applicable
2 | [H-10](#h-10) Incremental durable reads | A-01 | measured | benefit
3 | [A-06](#a-06) Reconcile individual historical test executions | A-02, A-03, A-04, A-05 | checked | not applicable
3 | [D-03](#d-03) Run an independent comparison | D-02, H-02, H-03 | checked | not applicable
3 | [D-06](#d-06) Locate hotspots in an existing trusted workload | D-01, D-02 | checked | not applicable
3 | [D-07](#d-07) Inspect mixed projects without running application code | D-01, D-02 | checked | not applicable
3 | [E-03](#e-03) Freeze recursion comparison | E-01 | reviewed | not applicable
3 | [E-06](#e-06) Repeat the contextual routing study | H-01, A-05 | measured | adverse
3 | [E-11](#e-11) Measure the contribution of nine computational choices | E-01 | measured | mixed
3 | [H-09](#h-09) Settle late native invoices | H-02 | checked | not applicable
3 | [H-11](#h-11) Reject reused cohorts and conflicting reports | A-04 | checked | not applicable
3 | [H-12](#h-12) Limit exported inputs to approved content | A-03 | checked | not applicable
3 | [H-13](#h-13) Test transitions and direct reinvestment | A-03 | checked | not applicable
3 | [H-14](#h-14) Authenticate measured service outcomes | A-03, H-08 | checked | not applicable
3 | [H-15](#h-15) Protect cold starts and failed searches | A-02, H-03 | checked | not applicable
3 | [H-16](#h-16) Measure interactions between adopted revisions | H-04 | checked | not applicable
3 | [H-17](#h-17) Bind generated program review to application | H-04, A-02 | checked | not applicable
3 | [H-19](#h-19) Protect final partitions and distinguish recovery from ordinary work | E-02 | checked | not applicable
3 | [H-20](#h-20) Bind watch deliveries to stored events and a consistent observation time | A-05 | checked | not applicable
3 | [H-21](#h-21) Learn and independently test intermediate objectives | A-02 | checked | not applicable
3 | [H-22](#h-22) Prevent repeated evaluator entry and replay lost settlement replies | H-05 | checked | not applicable
3 | [H-23](#h-23) Keep incomplete project previews private and verify interrupted work | H-02 | checked | not applicable
3 | [H-25](#h-25) Check exported identities with the Lean kernel | A-02 | checked | not applicable
3 | [H-26](#h-26) Ground broad goals in available measurements and compare an admitted alternative | A-02 | checked | not applicable
3 | [H-28](#h-28) Bind versioned internal components to independent downstream tasks | H-08 | checked | not applicable
3 | [H-29](#h-29) Keep large session history off the billing write path | H-08 | measured | mixed
3 | [H-30](#h-30) Review and exercise replaceable computational operations | A-02 | checked | not applicable
3 | [H-31](#h-31) Keep screened advice bound to its owner | H-01 | checked | not applicable
3 | [H-37](#h-37) Prevent trivial aliases from counting as replication | A-02 | checked | not applicable
3 | [H-38](#h-38) Decline a search observation after branch cancellation | H-02 | checked | not applicable
3 | [H-44](#h-44) Stop catalog replication when authority ends | H-01 | checked | not applicable
3 | [H-66](#h-66) Bind the incumbent to the actual procedure the host serves | A-02 | checked | not applicable
3 | [H-73](#h-73) Serialize transactions on a shared runtime store | H-10 | checked | not applicable
3 | [R-00](#r-00) Check installed transport and adaptive examples | H-08, H-05 | checked | not applicable
3 | [R-06](#r-06) Repeat installed Exchange comparisons, interaction and recovery | A-04 | measured | mixed
3 | [R-09](#r-09) Recover the adaptive implementation and package history | A-03 | checked | not applicable
3 | [X-01](#x-01) Prepare an independent field study | H-01, H-07 | checked | not applicable
3 | [X-02](#x-02) Challenge the portable contract | H-06 | checked | not applicable
4 | [A-07](#a-07) Inspect assertion locations behind each reference | A-06 | checked | not applicable
4 | [D-04](#d-04) Connect project evidence | D-01, D-03 | checked | not applicable
4 | [D-05](#d-05) Verify replaceable providers | D-03, H-05 | checked | not applicable
4 | [D-16](#d-16) Connect project entry points to methods on locally constructed Python services | D-01, D-06 | checked | not applicable
4 | [E-04](#e-04) Measure the value of recursion | E-03 | measured | adverse
4 | [E-08](#e-08) Measure a ticket queue under a write surge | D-03 | measured | adverse
4 | [E-09](#e-09) Measure crash recovery and checkpoint frequency | D-03 | measured | mixed
4 | [E-10](#e-10) Price repeated downloads on real source packages | D-03 | measured | adverse
4 | [H-18](#h-18) Keep field evidence and authorization distinct | X-01 | checked | not applicable
4 | [H-24](#h-24) Consolidate transfer evidence without hiding earlier losses | H-11 | checked | not applicable
4 | [H-32](#h-32) Bind repeated inputs, substitutes and exact baseline prices | D-03 | checked | not applicable
4 | [H-33](#h-33) Avoid repeated serialization of unchanged evidence | H-10, H-29 | measured | benefit
4 | [H-36](#h-36) Carry calibrated custom fits into native evaluation | H-30 | checked | not applicable
4 | [H-42](#h-42) Recheck authority through the final Exchange refresh | H-31, H-01 | checked | not applicable
4 | [H-63](#h-63) Keep exact named amounts across owner recovery | H-09 | checked | not applicable
4 | [H-71](#h-71) Keep final cases out of optimizer reflections | H-19, H-37 | checked | not applicable
4 | [H-74](#h-74) Continue constrained search past ineligible models | H-38 | checked | not applicable
4 | [H-87](#h-87) Reconcile exact meter totals across worker settlement | H-05, H-22 | checked | not applicable
4 | [R-04](#r-04) Check clean base installs across Python versions | H-09 | checked | not applicable
4 | [R-05](#r-05) Run independent consumer programs | H-05, H-09 | checked | not applicable
4 | [R-10](#r-10) Make current source releases repeatable | R-09 | checked | not applicable
4 | [R-11](#r-11) Navigate remaining work and inspect each evidence claim | A-06 | checked | not applicable
4 | [X-06](#x-06) Package a blind review of scoped claims | X-02 | checked | not applicable
5 | [D-11](#d-11) Pick a comparison directly from a workload profile | D-06, D-04 | checked | not applicable
5 | [D-24](#d-24) Trace guarded constructors and exclude mutually exclusive repeated calls | D-16 | checked | not applicable
5 | [E-05](#e-05) Evaluate applications | D-04, D-05, E-08, E-09, E-10 | measured | mixed
5 | [E-07](#e-07) Trace two real selector adoptions on a favorable fixture | E-04 | measured | mixed
5 | [H-27](#h-27) Decide whether recursive pilots justify more work | E-04 | checked | not applicable
5 | [H-34](#h-34) Account for dispatch before abrupt process failure | H-33, H-02 | checked | not applicable
5 | [H-41](#h-41) Count independent support across knowledge records | H-24 | checked | not applicable
5 | [H-64](#h-64) Reconcile pending work and retries against native limits | H-63 | checked | not applicable
5 | [H-89](#h-89) Resolve same-context source observations during replication review | H-71 | checked | not applicable
5 | [R-07](#r-07) Install direct minima and alternate backend combinations | R-04 | checked | not applicable
5 | [R-08](#r-08) Measure guided and manual registration on the same new project | R-05 | checked | not applicable
5 | [X-07](#x-07) Test whether the desired field effect is even possible | X-01, H-18 | checked | not applicable
5 | [X-08](#x-08) Challenge full subgroup graph receipts and selective invalidation | X-06 | checked | not applicable
6 | [D-08](#d-08) Challenge recommendations on fresh workload and cost panels | D-04, E-05 | checked | not applicable
6 | [E-13](#e-13) Bound the value of selector research for checkpoint recovery | H-27, E-09 | measured | mixed
6 | [H-40](#h-40) Settle interrupted monitoring and selector spending | H-34 | checked | not applicable
6 | [H-43](#h-43) Reserve independent local transfer work across writers | H-41 | checked | not applicable
6 | [H-51](#h-51) Stop field measurements at a family boundary and reconcile the full roster | H-18, X-07 | checked | not applicable
6 | [H-65](#h-65) Carry a remaining resource cap through the improvement workflow | H-64 | checked | not applicable
6 | [H-72](#h-72) Honor historical terminal decisions and exact native accounting together | H-64 | checked | not applicable
6 | [X-03](#x-03) Obtain independent field outcomes | X-01, H-18, X-07 | external | untested
6 | [X-04](#x-04) Obtain independent review | X-02, X-06, X-08 | external | not applicable
6 | [X-09](#x-09) Preserve graph inputs separately from the learned condition set | X-08 | checked | not applicable
6 | [X-10](#x-10) Reject provably impossible learning bounds with incomplete controls | X-07 | checked | not applicable
7 | [D-09](#d-09) Start from bounded local observations | D-08, D-02 | checked | not applicable
7 | [D-10](#d-10) Connect an independently implemented operation | D-08, D-07 | checked | not applicable
7 | [E-18](#e-18) Bound returns against the last known restore count | E-13 | measured | adverse
7 | [H-35](#h-35) Preserve strict economic comparisons at break-even | H-27, D-08 | checked | not applicable
7 | [H-39](#h-39) Avoid repeated writes of immutable split identities | H-34, H-40 | measured | mixed
7 | [H-67](#h-67) Carry adverse fallback evidence into an authorized rollback | H-40 | checked | not applicable
7 | [H-69](#h-69) Resume a learning pass across the change to retry accounting | H-65 | checked | not applicable
7 | [X-05](#x-05) Decide transfer scope | X-03, X-04 | planned | untested
7 | [X-11](#x-11) Let an installed recipient assess field feasibility locally | X-07, X-09, X-10 | checked | not applicable
7 | [X-12](#x-12) Reduce matched, priced observations from a field host | X-09, X-10 | checked | not applicable
8 | [D-12](#d-12) Find and investigate controls in trusted workflows | D-09, D-11 | checked | not applicable
8 | [D-25](#d-25) Use a host-supplied search policy for external operations | D-05, D-10 | checked | not applicable
8 | [E-14](#e-14) Screen the best possible return before spending | E-13, H-35 | checked | not applicable
8 | [H-56](#h-56) Reprice the final independent evidence with the original invoice | D-08, H-35 | checked | not applicable
8 | [H-70](#h-70) Order measured opportunities before rounding display shares | D-11, D-09 | checked | not applicable
8 | [H-75](#h-75) Compare expected value and costs before rounding | H-35, H-63 | checked | not applicable
8 | [H-88](#h-88) Bind maintenance evidence to current component dependencies | H-66, H-67 | checked | not applicable
9 | [D-22](#d-22) Choose an affordable trial by its expected incremental value | H-70, H-75, D-11 | checked | not applicable
9 | [E-15](#e-15) Specify order-aware direct controls for the 512-use result | E-01, E-14 | reviewed | not applicable
9 | [H-45](#h-45) Keep profiling and control discovery fresh across interpreter versions | D-12 | checked | not applicable
9 | [H-49](#h-49) Use the review population and exact values to freeze finalists | D-12, H-19 | checked | not applicable
9 | [H-76](#h-76) Preserve actual stage costs and exact session decisions | H-75 | checked | not applicable
9 | [H-86](#h-86) Honor exact probe prices and preserve intervention evidence | H-75 | checked | not applicable
10 | [D-13](#d-13) Find substitutes for functions without tuning parameters | H-45, D-12, D-09 | checked | not applicable
10 | [D-14](#d-14) Account for repeated requests in local recommendations | H-49, D-12 | checked | not applicable
10 | [E-16](#e-16) Test whether the long-horizon result beats simpler policies | E-15 | measured | mixed
10 | [E-34](#e-34) Evaluate a local opportunity choice on the framework's own storage | D-22, H-72, H-73 | reviewed | untested
11 | [D-15](#d-15) Learn bounded setting changes from request sizes | D-14, D-12 | checked | not applicable
11 | [D-17](#d-17) Preserve captured inputs through request corrections and check explicit project settings | D-12, D-13 | checked | not applicable
11 | [E-35](#e-35) Compare measured storage returns and actual restoration on fresh search results | E-34 | measured | mixed
11 | [H-46](#h-46) Challenge contextual proposals against direct policies before use | E-16, H-40 | checked | not applicable
11 | [H-50](#h-50) Compare recursive investment to direct methods that stop early | E-14, E-16 | checked | not applicable
12 | [D-18](#d-18) Resolve multiple requests with a shared source check | D-15 | checked | not applicable
12 | [D-21](#d-21) Find settings in existing functions with an explicit menu | D-12, D-17 | checked | not applicable
12 | [D-23](#d-23) Price a small paired pilot before choosing a larger trial | D-22, E-35 | checked | not applicable
12 | [E-36](#e-36) Freeze a comparison of pilot pricing and simpler direct policies | E-35 | reviewed | untested
12 | [R-13](#r-13) Freeze the candidate and compare independent builds | A-07, D-10, D-12, D-13, E-13, E-14, E-15, E-16, H-39, H-42, H-43, H-44, H-45, H-46, R-10, R-11 | checked | not applicable
13 | [E-12](#e-12) Repeat the seven application protocols | E-02, R-13 | measured | mixed
13 | [E-37](#e-37) Measure where a priced pilot helps and where its cost dominates | D-23, E-36 | measured | mixed
13 | [H-53](#h-53) Match every charged request to the behavior the host would serve | D-14, D-15, D-18 | checked | not applicable
13 | [H-54](#h-54) Avoid scanning unchanged project content on every advisory lookup | H-45, D-18 | checked | not applicable
13 | [H-77](#h-77) Keep pilot authorization and exposure boundaries after restart | D-23, H-72 | checked | not applicable
13 | [H-79](#h-79) Price the requests the chosen trial can actually serve | D-23 | checked | not applicable
13 | [H-85](#h-85) Use outer requests when projecting repeated work | D-22, D-23, H-70 | checked | not applicable
13 | [R-01](#r-01) Verify an isolated installation | D-04, H-08, H-09, R-13 | checked | not applicable
13 | [R-12](#r-12) Bind focused checks and measured outcomes to a candidate | R-11, R-13 | checked | not applicable
14 | [D-28](#d-28) Optionally attribute immediately consumed generator expressions | H-85, D-21 | checked | not applicable
14 | [E-17](#e-17) Reconstruct the recursive workload's missing prediction labels | E-12 | checked | not applicable
14 | [H-47](#h-47) Reduce retry work on completed sessions | R-06, R-01, H-29 | measured | benefit
14 | [H-48](#h-48) Support write-ahead logging on local investigation journals | R-06, R-01, H-39, H-40 | measured | benefit
14 | [H-68](#h-68) Check guardrails on the exact typed candidate | H-53 | checked | not applicable
14 | [H-78](#h-78) Bind a paid pilot to the same profile and request through handover | H-77 | checked | not applicable
14 | [H-81](#h-81) Retain exposure to related pilots when confirming future outcomes | H-77, H-79 | checked | not applicable
15 | [E-19](#e-19) Verify measured release differences and price cache warming | E-17 | measured | mixed
15 | [H-57](#h-57) Reserve follow-up exposures before starting host measurements | H-34, H-40, H-48 | checked | not applicable
15 | [H-83](#h-83) Bound the cost of checking large local evidence reservations | H-81, H-72 | checked | not applicable
15 | [R-14](#r-14) Qualify follow-up storage and replay changes | H-47, H-48, R-12, E-17 | checked | not applicable
16 | [A-08](#a-08) Resolve an installed case for every transfer criterion | A-05, R-14 | checked | not applicable
16 | [H-80](#h-80) Isolate project regression families throughout a measured study | D-17, H-57 | checked | not applicable
16 | [R-15](#r-15) Separate Discovery replay latency from retry costs | R-14 | measured | mixed
16 | [R-16](#r-16) Identify the candidate after the independent application review | R-14, H-49, D-14, H-50 | checked | not applicable
16 | [X-13](#x-13) Keep prior screen cohorts out of new recipient trials | H-83 | checked | not applicable
17 | [A-09](#a-09) Resolve each acceptance review to executed cases and accountable inputs | A-06, A-07, A-08 | checked | not applicable
17 | [E-20](#e-20) Check a new application mix and include host preparation in repayment | D-14, R-14, R-16 | measured | mixed
17 | [E-24](#e-24) Check conditional decisions under realistic serving costs | D-18, R-16 | reviewed | not applicable
17 | [X-14](#x-14) Check consistency of local stratum evidence | X-13 | checked | not applicable
18 | [E-21](#e-21) Freeze a test of a learned two-probe search on larger schedules | E-06, E-20 | reviewed | not applicable
18 | [R-17](#r-17) Resolve installed ranking and pricing checks to the updated build | R-16, A-09 | checked | not applicable
18 | [X-15](#x-15) Bind prior local evidence to retained trial and monitoring records | X-14 | checked | not applicable
19 | [E-22](#e-22) Separate the cost of refusing a revision from its measured downstream effect | E-21 | measured | mixed
19 | [X-16](#x-16) Recover missing exposure commitments from a matching historical slate | X-13, X-15 | checked | not applicable
20 | [E-23](#e-23) Make the direct scheduling comparator reusable on other finite menus | E-22 | checked | not applicable
20 | [H-92](#h-92) Invalidate stale use after a failed Exchange refresh | X-15, X-16 | checked | not applicable
21 | [E-29](#e-29) Check whether a simple direct policy already chooses the proposed actions | E-22, E-23 | reviewed | not applicable
21 | [H-52](#h-52) Preserve large counts from proposal comparison through history replay | H-49, E-23 | checked | not applicable
21 | [H-93](#h-93) Propagate confirmed registry changes to matching recipient leases | H-92 | checked | not applicable
22 | [H-55](#h-55) Settle recursive utility before rounding large observations | H-52, H-46 | checked | not applicable
22 | [H-94](#h-94) Apply confirmed changes during an exact replay of the original screen | H-93 | checked | not applicable
22 | [R-18](#r-18) Rebuild the public candidate after the field, search and application changes | R-16, H-51, H-52, D-16, D-17, E-24 | checked | not applicable
23 | [E-25](#e-25) Compare serving costs to fixed and direct rules on fresh stores | E-24, R-18 | measured | mixed
23 | [H-58](#h-58) Reject unsupported historical spending and preserve exact repayment limits | H-55, E-23 | checked | not applicable
23 | [R-19](#r-19) Associate isolated field, history and application checks with their wheel | R-17, R-18 | checked | not applicable
24 | [D-19](#d-19) Freeze a comparison of the host's actual use of a recommendation | D-18, H-53, E-25 | checked | not applicable
24 | [E-26](#e-26) Specify a fresh matched cost check for project screening | H-54, E-25 | reviewed | not applicable
24 | [E-30](#e-30) Offer a bounded, cost-aware screen against cheaper two-call policies | E-29, H-58 | checked | not applicable
25 | [D-20](#d-20) Measure the recommended path under real serving and monitoring costs | D-19, H-56, H-57 | checked | not applicable
25 | [E-33](#e-33) Compare forecast and funded searches before studying a selector | E-04, E-14, E-16, E-30 | checked | not applicable
26 | [E-38](#e-38) Test a fixed expert shortlist inside both selector evidence gates | E-33 | checked | not applicable
26 | [H-59](#h-59) Reconcile a later decision from the prior result, frozen plan and retained observations | D-20, H-57 | checked | not applicable
26 | [H-82](#h-82) Price all measured pilot work in later evaluations | H-81, D-20 | checked | not applicable
27 | [H-60](#h-60) Keep advice and actual dispatch identical for type-sensitive settings | D-20, H-59 | checked | not applicable
27 | [H-91](#h-91) Settle direct and recursive probe differences before display rounding | E-38, H-75 | checked | not applicable
28 | [E-40](#e-40) Check whether additional search can recover its cost on lossless release delivery | H-91, E-37 | measured | adverse
28 | [H-61](#h-61) Validate each serving alternative on the requests it can receive | H-60 | checked | not applicable
28 | [H-84](#h-84) Compare observable Python answers and defaults consistently | H-60, D-14 | checked | not applicable
28 | [H-96](#h-96) Keep exact ties out of paid and thresholded optimizer decisions | H-91 | checked | not applicable
28 | [H-99](#h-99) Compare recursion against direct options with different setup and per-job work | H-50, H-91 | checked | not applicable
29 | [D-26](#d-26) Collect and price several approved operations in one fresh workflow | D-12, D-21, D-22, H-84, H-85, D-28 | checked | not applicable
29 | [D-27](#d-27) Handle local integer-indexed records with stable evidence identities | H-84 | checked | not applicable
29 | [E-42](#e-42) Bound the gains needed to recover failed recursive investment | E-01, H-99 | measured | inconclusive
29 | [H-90](#h-90) Avoid durable disk traffic for a disposable comparison | H-83, H-84 | checked | not applicable
29 | [H-95](#h-95) Bind external operation advice to a live host revision | D-25, H-84 | checked | not applicable
29 | [R-20](#r-20) Rebuild and consume the public API after field and monitoring corrections | H-53, H-54, H-55, H-56, H-58, H-59, H-60, H-61, D-20, E-30, R-19 | checked | not applicable
30 | [D-29](#d-29) Feed measured investigation costs back into opportunity estimates | D-26, H-75 | checked | not applicable
30 | [D-31](#d-31) Find eligible functions in a trusted loaded module | D-26, D-28 | checked | not applicable
30 | [E-27](#e-27) Measure lookup costs on the same data in isolated builds | E-26, R-20 | measured | mixed
30 | [E-28](#e-28) Check the value of a frozen recommendation on a fresh application panel | D-20, H-54, H-59, E-26, R-20 | measured | adverse
30 | [E-31](#e-31) Exercise the cheaper policy and economic screen from an installed package | E-30, R-20 | checked | not applicable
30 | [H-97](#h-97) Count comparable uses before pricing grouped work | D-26, H-85 | checked | not applicable
30 | [H-98](#h-98) Recheck cancellation after the final host revision read | H-95, H-78 | checked | not applicable
31 | [D-32](#d-32) Prepare usable comparisons and retain every hold in a collection | D-31, H-97 | checked | not applicable
31 | [E-39](#e-39) Compare observed and estimated investigation costs on a shipping workflow | D-29, H-90 | measured | mixed
31 | [H-62](#h-62) Settle a serving recommendation against the complete host clock | E-28, H-59, H-60, H-61 | checked | not applicable
32 | [D-30](#d-30) Independently qualify a fixed setting for a versioned job | E-39, H-84, H-82 | checked | not applicable
32 | [D-33](#d-33) Share a checked inventory during bulk planning | D-31, D-32 | checked | not applicable
32 | [H-100](#h-100) Separate accounting regressions from noisy host performance | D-32, D-29 | checked | not applicable
32 | [R-21](#r-21) Verify the host accounting interface in an isolated install | R-20, H-62 | checked | not applicable
33 | [E-32](#e-32) Reconcile the three observed follow-up invoices with inclusive elapsed time | R-21, E-28 | checked | not applicable
33 | [E-41](#e-41) Check the same fixed option with and without a direct comparator | D-30, D-31, E-39 | measured | mixed
33 | [R-22](#r-22) Qualify the revised budget and onboarding paths in a fresh installation | R-21, H-65, D-21, H-66, H-67, H-68, E-33, H-69, H-70, H-71, H-72, H-73, H-74, H-75, H-76, D-22, E-34 | checked | not applicable
34 | [R-23](#r-23) Rebuild and verify latest opportunity selection from a clean consumer | D-23, H-77, R-22 | checked | not applicable
35 | [R-25](#r-25) Check installed utility artifacts against approved digests | R-23 | checked | not applicable
36 | [R-24](#r-24) Exercise pilot handover, workload isolation, discovery and direct controls in the next wheel | D-24, D-25, D-26, D-27, D-28, D-29, D-30, D-31, D-32, D-33, E-38, E-39, E-40, E-41, E-42, H-100, H-78, H-79, H-80, H-81, H-82, H-83, H-84, H-85, H-86, H-87, H-88, H-89, H-90, H-91, H-92, H-93, H-94, H-95, H-96, H-97, H-98, H-99, R-23, R-25, X-09, X-10, X-11, X-12, X-13, X-14, X-15, X-16 | checked | not applicable
37 | [R-26](#r-26) Recheck goal intake through maintenance on the installed consumer | A-02, A-03, R-24 | checked | not applicable
38 | [H-101](#h-101) Reduce repeated evidence reconstruction inside a synchronous decision | R-26, H-73 | checked | not applicable
38 | [H-102](#h-102) Reduce repeated traversal of shared canonical records | R-26, H-73 | checked | not applicable
38 | [H-103](#h-103) Reject ambiguous records and distinguish exact metadata during decode | R-26 | checked | not applicable
39 | [H-104](#h-104) Require unambiguous public workflow inputs | H-103 | checked | not applicable
39 | [H-105](#h-105) Limit transient work when reading repeated record data | H-102, H-103 | checked | not applicable
40 | [H-106](#h-106) Persist a workflow update in one checked runtime transaction | H-105 | checked | not applicable
41 | [R-27](#r-27) Measure native adoption costs and check upgraded readers | H-101, H-102, H-103, H-104, H-105, H-106 | measured | benefit
41 | [R-28](#r-28) Track repeated installed checks across independent builds | R-26, H-106 | checked | not applicable
42 | [R-29](#r-29) Exercise typed methods and backend limits from an installed wheel | A-02, R-28 | checked | not applicable
42 | [R-30](#r-30) Follow installed experimental evidence through recovery and change | A-02, R-28 | checked | not applicable
42 | [R-32](#r-32) Exercise both getting-started guides on three base installations | D-07, D-31, R-28 | checked | not applicable
43 | [R-31](#r-31) Distinguish one observed citation from all recorded checks | R-29, R-30 | checked | not applicable
44 | [R-02](#r-02) Assess remaining release risks | A-02, A-03, A-04, A-05, A-06, A-07, A-08, A-09, D-06, D-07, D-08, D-09, D-10, D-11, D-12, D-13, D-14, D-15, D-16, D-17, D-18, D-19, D-20, D-21, D-22, D-23, E-02, E-04, E-05, E-06, E-07, E-11, E-12, E-13, E-14, E-15, E-16, E-17, E-18, E-19, E-20, E-21, E-22, E-23, E-24, E-25, E-26, E-27, E-28, E-29, E-30, E-31, E-32, E-33, E-34, E-35, E-36, E-37, H-10, H-11, H-12, H-13, H-14, H-15, H-16, H-17, H-18, H-19, H-20, H-21, H-22, H-23, H-24, H-25, H-26, H-27, H-28, H-29, H-30, H-31, H-32, H-33, H-34, H-35, H-36, H-37, H-38, H-39, H-40, H-41, H-42, H-43, H-44, H-45, H-46, H-47, H-48, H-49, H-50, H-51, H-52, H-53, H-54, H-55, H-56, H-57, H-58, H-59, H-60, H-61, H-62, H-63, H-64, H-65, H-66, H-67, H-68, H-69, H-70, H-71, H-72, H-73, H-74, H-75, H-76, H-77, H-82, H-83, R-01, R-04, R-05, R-06, R-07, R-08, R-09, R-10, R-11, R-12, R-13, R-14, R-15, R-16, R-17, R-18, R-19, R-20, R-21, R-22, R-23, R-24, R-26, R-27, R-28, R-31, R-32, X-01, X-02, X-06, X-07, X-08 | reviewed | not applicable
45 | [R-03](#r-03) Production qualification | R-02 | external | not applicable

## Checking the plan

Use Python 3.12 or later from this directory. Regenerating the views uses only the standard library. It does not execute a referenced test, application or experiment.

```sh
python -IB plan.py --check
python -IB plan.py --ready
python -IB plan.py --awaiting
python -IB plan.py --remaining R-02 X-05
python -IB plan.py --id E2E-009
python -IB plan.py --checks E2E-009
python -IB plan.py --impact H-01
python -IB historical_cases.py --details
```

For an optional offline browser check use a Python with Playwright installed and run `python -IB verify_graph.py --chromium /path/to/chromium`. This loads the generated HTML in memory at desktop and mobile widths, with the network disabled.

Edit [register.json](register.json) and [criterion reviews](reviews/), then run `python -IB plan.py`. Add `--complete` to require a judgment for every historical ID. The checker rejects duplicate reviews, stale views, missing symbols and edges, dependency cycles and changed historical register digests. The original evidence remains available even when its illustrative case supplies little support for an individual claim.

The [snapshot verifier](snapshot.md) checks a frozen revision. Rebuilding the views does not refresh the reviewed manifest. Keep the previous qualification attached to its own revision until a new assessment is complete.

When changing a previously qualified source, stage the intended edits first. Run `python -IB retain.py --write` and stage `retained.zip`. The [retention tool](retain.py) copies only additional matched original inputs from the pinned Git revision. `python -IB ../verify_predecessor.py` checks the reconstructed historical candidate.

## Acceptance, evidence and limits

### A-01

**Preserve the baseline**

Resolve all 394 criteria, register edges and the original 196 module references. Keep every historical hash intact.

The recovered snapshot says nothing about successor performance.

Related work includes REV-1.

- [`plan.py`](../../../docs/implementation/audit/plan.py)
- [`retain.py`](../../../docs/implementation/audit/retain.py)
- [`verify_predecessor.py`](../../../docs/implementation/verify_predecessor.py)

### A-02

**Verify module-level claims**

Inspect every historical S criterion, trace named assertions and record any uncovered clause.

A named test can establish only the behavior it actually asserts.

Review [all 196 criteria](graph.html#A-02) in this group.

- [`core.json`](../../../docs/implementation/audit/reviews/core.json)
- [`controls.json`](../../../docs/implementation/audit/reviews/controls.json)
- [`lifecycle.json`](../../../docs/implementation/audit/reviews/lifecycle.json)
- [`runtime.json`](../../../docs/implementation/audit/reviews/runtime.json)

### A-03

**Audit the other original claims**

Independently inspect 166 named, benchmark, utility and receipt-backed requirements.

Separate historical effects from present-day executable evidence.

Review [all 166 criteria](graph.html#A-03) in this group.

- [`sessions.json`](../../../docs/implementation/audit/reviews/sessions.json)
- [`discovery.json`](../../../docs/implementation/audit/reviews/discovery.json)
- [`installed-8cf4dd4.json`](../../../docs/implementation/audit/evidence/installed-8cf4dd4.json)

### A-04

**Audit Exchange**

Check all 12 handoffs against actual publication, transport, local adoption, persistence and study behavior.

Imported measurements retain their original environment.

Review [all 12 criteria](graph.html#A-04) in this group.

- [`exchange.json`](../../../docs/implementation/audit/reviews/exchange.json)
- [`test_exchange_crosswalk_resolves_the_archived_program_and_its_measured_cases`](../../../tests/test_audit_exchange.py#L23)
- [`test_live_package_responses_match_their_advertised_schema`](../../../tests/test_audit_exchange.py#L146)

### A-05

**Audit transfer**

Trace all 20 transfer decisions to executable tests or precisely named missing inputs.

Reproducing a wire contract cannot establish net field benefit.

Review [all 20 criteria](graph.html#A-05) in this group.

- [`transfer.json`](../../../docs/implementation/audit/reviews/transfer.json)
- [`test_crossed_audience_and_added_flags_fail_before_local_use`](../../../tests/test_audit_transfer.py#L12)
- [`test_seven_recipient_projects_keep_the_equal_ceilings_and_failed_trial_costs`](../../../tests/test_audit_transfer.py#L45)

### H-01

**Stop measurement on revocation**

Test prepayment denial and a committed stop from another handle or process between callbacks. Preserve full prior exposure.

The host must interrupt an action already in flight.

Related work includes EX-5, T-08, T-09.

- [`test_committed_revocation_stops_remaining_callbacks_across_handles`](../../../tests/test_exchange_live_revocation.py#L42)
- [`test_stop_in_second_arm_never_calls_reducer_or_commits_incomplete_data`](../../../tests/test_exchange_live_revocation.py#L112)
- [`test_corrupt_revocation_log_during_trial_fails_closed`](../../../tests/test_exchange_live_revocation.py#L134)

### H-02

**Account for interrupted calls**

Reconcile uncapped and capped model usage after cancellation and prevent dispatch after a veto.

Unreported external work requires independent reconciliation.

Related work includes ECO-001, B5.

- [`test_model_settles_the_entire_invoice_before_reporting_failure`](../../../tests/test_audit_controls.py#L13)
- [`test_cancellation_during_before_send_refunds_without_invoking_provider`](../../../tests/test_audit_controls.py#L48)

### H-03

**Bind proposals and split identities**

Validate expanded conditional spaces on proposal, observation and restart. Detect shared evidence and procedure aliases.

Opaque host implementations still require provenance review.

Related work includes B1, B2, B3, B4.

- [`test_discovered_child_survives_issue_observation_and_restart`](../../../tests/test_audit_core.py#L371)
- [`test_evidence_resume_rejects_noncanonical_identity_aliases`](../../../tests/test_audit_controls.py#L151)
- [`test_revision_resolves_active_children_with_normalized_real_parent`](../../../tests/test_audit_core.py#L89)

### H-04

**Restore only valid reviews**

Keep still-live approvals, invalidate stale dependent confirmations, recheck donor eligibility after restart and bind evaluator plans.

Changes already applied outside the local registry need independent reconciliation.

Related work includes B8, B9, B12.

- [`test_dependency_recovery_invalidates_reviews_sampled_while_unavailable`](../../../tests/test_audit_lifecycle.py#L73)
- [`test_interrupted_transfer_rechecks_invalidation_before_retry`](../../../tests/test_audit_lifecycle.py#L153)
- [`test_qualified_evaluator_cannot_be_rebound_to_a_changed_plan`](../../../tests/test_audit_lifecycle.py#L118)

### H-05

**Enforce remote worker limits**

Recheck capability, environment, scope, lease and simultaneous capacity at a real worker and schedule work after other leases close.

A worker cannot prove the absence of unreported external effects.

Related work includes B14.

- [`test_remote_assignment_is_checked_against_capacity_and_authorized_scope`](../../../tests/test_audit_runtime.py#L51)
- [`test_heterogeneous_workers_revisit_work_blocked_by_a_reservation`](../../../tests/test_audit_runtime.py#L119)
- [`test_fractional_concurrent_capacity_is_exact_at_the_limit`](../../../tests/test_audit_runtime.py#L156)

### H-06

**Reject lossy proof inputs**

Use source precision when admitting a rational proof. Refuse values silently rounded by the parser.

The supported algebra covers a bounded expression language.

Related work includes B13.

- [`test_exact_verification_rejects_silently_rounded_literals`](../../../tests/test_audit_runtime.py#L26)

### H-07

**Reconcile invoices from receipts**

Verify settled payloads, outstanding reservations, caps and lost or duplicate receipts under independent numeric settings.

External signatures and escrow of trusted roots remain host choices.

Related work includes B20, B43.

- [`test_open_receipts_reconcile_count_and_concurrent_holds`](../../../tests/test_audit_discovery.py#L12)
- [`test_replay_rejects_replaced_settlement_payload`](../../../tests/test_audit_discovery.py#L41)
- [`test_open_receipts_can_be_verified_under_low_host_precision`](../../../tests/test_audit_discovery.py#L192)

### H-08

**Recover interrupted application**

Reconcile an expired adoption without a new effect. Protect probe budgets from fallback routes and preserve exact arithmetic.

Host crash recovery depends on idempotent effect records.

Related work includes B23, ADP-002.

- [`test_expired_publication_reconciles_without_new_review`](../../../tests/test_audit_sessions.py#L118)
- [`test_ordinary_routes_preserve_unspent_probe_dollars`](../../../tests/test_audit_sessions.py#L70)
- [`test_low_precision_does_not_change_probe_or_approval_limits`](../../../tests/test_audit_sessions.py#L45)

### H-09

**Settle late native invoices**

Distinguish admission from accounting for a completed action. Charge late usage exactly once, then report authority failures.

A local ledger needs the actual authoritative receipt.

Related work includes ECO-001.

- [`resources.md`](../../../docs/resources.md)
- [`Ledger.account_usage`](../../../src/librsi/resources/ledger.py#L322)
- [`ExperimentQueue._settle`](../../../src/librsi/distributed/queue.py#L282)
- [`test_late_action_is_recorded_once_before_stopping`](../../../tests/test_audit_invoices.py#L31)
- [`test_overrun_blocks_authority_without_losing_other_meters`](../../../tests/test_audit_invoices.py#L55)
- [`test_concurrent_retries_do_not_reopen_a_late_invoice`](../../../tests/test_audit_invoices.py#L75)
- [`test_worker_failure_reconciles_overrun_and_freezes_siblings`](../../../tests/test_audit_invoices.py#L94)
- [`test_replayed_overrun_failure_cannot_reopen_or_retry`](../../../tests/test_audit_invoices.py#L135)

### H-10

**Incremental durable reads**

Measure real read and write costs, improve repeated operations and test invalidation across writers and corruption.

The 128-record example reduced median screening from 39.89 to 2.61 ms over five samples. The full chain is still checked. Cost remains linear and gains depend on reuse and record size.

Related work includes REV-3, B43.

- [`scaling.py`](../../../docs/implementation/audit/scaling.py)
- [`scaling.json`](../../../docs/implementation/audit/evidence/scaling.json)
- [`Catalog._findings`](../../../src/librsi/discovery/knowledge.py#L112)
- [`test_screen_rechecks_every_event_but_decodes_only_new_findings`](../../../tests/test_audit_scaling.py#L43)
- [`test_screen_checks_replaced_file_and_interior_corruption`](../../../tests/test_audit_scaling.py#L101)

### D-01

**Understand an existing project**

Map multiple components, tests, calls and static opportunities without executing or exporting project code.

Static costs are hypotheses. Resolve ambiguous evidence with the host.

Related work includes B36, DSC-012.

- [`understand.md`](../../../docs/understand.md)
- [`understand`](../../../src/librsi/discovery/understand/__init__.py#L361)
- [`literal_examples`](../../../src/librsi/discovery/understand/__init__.py#L366)
- [`test_multiple_scripts_aliases_graph_and_measurement_priorities`](../../../tests/test_understand.py#L95)
- [`test_cli_offers_read_only_json_and_measurement_summary`](../../../tests/test_understand.py#L542)
- [`test_untrusted_sources_never_execute_or_leak_values`](../../../tests/test_understand.py#L285)
- [`test_conflicts_use_parameter_binding_and_reject_invalid_calls`](../../../tests/test_understand.py#L448)

### D-02

**Observe and set objectives**

Accept explicit metrics or prioritize measured bottlenecks automatically, with bounded private observation and clear provenance.

Labels and aggregates may be sensitive. Shares are leads within the observed window. They do not predict gains. Tail estimates require individual observations.

Related work includes DSC-012, DSC-013, B37.

- [`activity.md`](../../../docs/activity.md)
- [`Activity.rank`](../../../src/librsi/tuning/activity.py#L253)
- [`test_observed_bottlenecks_support_automatic_and_targeted_discovery`](../../../tests/test_tuning_activity.py#L12)
- [`test_decorators_count_awaited_time_and_propagate_the_original_private_failure`](../../../tests/test_tuning_activity.py#L38)
- [`test_rotation_concurrency_and_tail_rank_are_bounded`](../../../tests/test_tuning_activity.py#L69)
- [`test_failed_clock_cannot_replace_an_application_failure_or_contaminate_rankings`](../../../tests/test_tuning_activity.py#L89)

### D-03

**Run an independent comparison**

Turn a selected target into bounded local comparison and validate the frozen winner on disjoint families with guardrails and a fallback.

Only registered, trusted pure callables. Cancellation fences later dispatch. Results are recommendations. Clocks, unobserved dependency drift and true group independence need host checks.

Related work includes B4, B17, B19, B22.

- [`tuning.md`](../../../docs/tuning.md)
- [`prepare`](../../../src/librsi/tuning/study.py#L425)
- [`test_plan_discovers_literal_choices_then_tests_only_a_frozen_winner_on_unseen_groups`](../../../tests/test_tuning_study.py#L16)
- [`test_held_out_failure_retains_priced_incumbent_and_cannot_trigger_reranking`](../../../tests/test_tuning_study.py#L51)
- [`test_defaults_time_exact_answers_on_copies_and_never_accept_a_fast_boolean`](../../../tests/test_tuning_study.py#L73)
- [`test_persistent_replay_excludes_arguments_answers_and_family_names`](../../../tests/test_tuning_study.py#L113)
- [`test_repeated_inputs_changed_labels_and_correlated_group_cannot_buy_evidence`](../../../tests/test_tuning_study.py#L149)
- [`test_budget_refusal_precedes_execution_and_stale_defaults_invalidate_the_plan`](../../../tests/test_tuning_study.py#L180)
- [`test_cancellation_before_start_and_during_host_callback_prevent_further_dispatch`](../../../tests/test_tuning_study.py#L195)

### D-04

**Connect project evidence**

Connect trusted callable bindings and literal contracts into a minimal local workflow and check a changed project before use.

Trusted plain functions and direct literal assertions only. The host owns globals, external resources and representative cases. Historical test cases can stop a change without increasing the qualification count.

Related work includes B36, B46.

- [`tuning-project.md`](../../../docs/tuning-project.md)
- [`Project.bind`](../../../src/librsi/tuning/project.py#L220)
- [`select`](../../../src/librsi/tuning/selection.py#L26)
- [`test_a_faster_incompatible_method_is_not_efficacy_evidence`](../../../tests/test_tuning_project.py#L47)
- [`test_contracts_cannot_become_holdouts_or_bypass_the_call_cap`](../../../tests/test_tuning_project.py#L125)
- [`test_registration_rejects_source_drift_before_running_a_single_callback`](../../../tests/test_tuning_project.py#L103)
- [`test_explicit_priorities_change_the_choice_without_autorunning_or_ignoring_drops`](../../../tests/test_tuning_project.py#L150)
- [`test_three_file_project_guide_recommends_only_after_all_paid_checks`](../../../tests/test_tuning_project.py#L190)

### D-05

**Verify replaceable providers**

Exercise optional intelligence, computational knowledge and remote execution through host-controlled interfaces without a required endpoint.

Synthetic data and simulated inference charges. The transports are host adapters on one machine. External providers cannot authorize changes or spend beyond the host allowance.

Related work includes B2, B14, T-01.

- [`tuning-providers.md`](../../../docs/tuning-providers.md)
- [`build`](../../../examples/provider_tuning.py#L162)
- [`test_host_qualifies_three_sources_and_rejects_after_drift`](../../../tests/test_tuning_providers.py#L17)
- [`test_replacing_or_disabling_the_model_preserves_host_checks`](../../../tests/test_tuning_providers.py#L67)
- [`test_model_cannot_grant_authority_or_change_the_menu`](../../../tests/test_tuning_providers.py#L117)
- [`test_model_reservation_precedes_inference`](../../../tests/test_tuning_providers.py#L123)
- [`test_defective_calibration_cannot_supply_a_candidate`](../../../tests/test_tuning_providers.py#L142)
- [`test_worker_output_cannot_raise_its_allocation`](../../../tests/test_tuning_providers.py#L149)
- [`test_worker_overrun_fails_without_retry`](../../../tests/test_tuning_providers.py#L162)

### E-01

**Recompute recursive results**

Recompute archived contrasts and consumed effort independently from individual trials.

Equal ceilings did not produce equal realized resource use. The adjusted interval contains zero.

Related work includes E2E-009, B16.

- [`recheck_qualification.py`](../../../docs/implementation/audit/recheck_qualification.py)
- [`qualification.json`](../../../docs/implementation/audit/evidence/qualification.json)

### E-02

**Recompute discovery results**

Reconcile each primary comparator, censored observations and actual setup costs in both retained studies.

Preserve all losses and null results.

Related work includes B47, B49.

- [`recheck_discovery.py`](../../../docs/implementation/audit/recheck_discovery.py)
- [`discovery.json`](../../../docs/implementation/audit/evidence/discovery.json)

### E-03

**Freeze recursion comparison**

Specify independent tasks, caps, net utility, direct controls, reuse horizons, adverse shift and the avoidance rule before evaluation.

An analytic break-even is conditional on future workload volume.

Related work includes E2E-009, B11.

- [`recursion-protocol.md`](../../../docs/implementation/audit/recursion-protocol.md)
- [`recursion-amendment.md`](../../../docs/implementation/audit/recursion-amendment.md)
- [`test_stalled_search_reinvests_exact_remainder_without_repeated_configurations`](../../../tests/test_audit_reuse.py#L70)

### E-04

**Measure the value of recursion**

Run the actual selector and direct optimizer on matched workloads. Report uncertainty, failures, setup, verification and fallback costs.

No revision passed. Setup made recursion worse than direct search at both horizons. The value of a qualified revision on unseen applications remains unknown.

Related work includes E2E-009, RSI-013, RSI-014, AUD-011.

- [`execute`](../../../benchmarks/recursion/run.py#L178)
- [`test_protocol_has_no_repeated_sample_seeds_across_partitions`](../../../tests/test_audit_reuse.py#L13)
- [`test_reuse_payments_match_and_memory_flows_from_development_only`](../../../tests/test_audit_reuse.py#L34)
- [`recursion-results.md`](../../../docs/implementation/audit/recursion-results.md)
- [`reuse-2cf60f0.json`](../../../docs/implementation/audit/evidence/reuse-2cf60f0.json)
- [`replay`](../../../benchmarks/recursion/analysis.py#L249)
- [`test_measured_recursion_pays_for_attempts_and_reports_all_32_controls`](../../../tests/test_audit_reuse.py#L92)
- [`test_reuse_archive_reconciles_all_effects_and_rejects_altered_claims`](../../../tests/test_audit_recheck_reuse.py#L21)

### E-05

**Evaluate applications**

Measure diverse complete applications with separate references, disjoint evaluation groups, held-out losses and paid overhead.

One conditional improvement at the longer ordinary recovery horizon. No live traffic, independent operator or real deployment. Different study units cannot be pooled.

Related work includes B47, B48.

- [`application-evaluations.md`](../../../docs/application-evaluations.md)
- [`test_archived_ar1_reconciles_every_charge_shift_and_conditional_decision`](../../../tests/test_tuning_artifacts.py#L344)
- [`test_registered_checkpoint_receipts_match_prefix_costs_and_decisions`](../../../tests/test_tuning_batching.py#L219)
- [`test_archived_sq1_replays_every_python_answer_and_reconciles_qualification_and_net_decisions`](../../../tests/test_tuning_sqlite.py#L142)

### X-01

**Prepare an independent field study**

Freeze independent families, strongest feasible local choices, protections, uncertainty, costs and stopping rules before reading outcomes.

Synthetic checks cannot establish a field result.

Related work includes T-13, T-15.

- [`exchange-field.md`](../../../docs/exchange-field.md)
- [`Ledger.register`](../../../src/librsi/exchange/field/_ledger.py#L124)
- [`project`](../../../src/librsi/exchange/field/_analysis.py#L49)
- [`test_worked_generated_lookup_study_cannot_grant_scope`](../../../tests/test_exchange_field.py#L407)
- [`test_pre_enrollment_projection_exposes_infeasible_mix_and_exact_power_threshold`](../../../tests/test_exchange_field.py#L516)
- [`test_sealed_panel_uses_strongest_feasible_local_and_replays_after_restart`](../../../tests/test_exchange_field.py#L211)
- [`test_protected_loss_cannot_be_pooled_away`](../../../tests/test_exchange_field.py#L262)

### X-02

**Challenge the portable contract**

Compare normalized contracts against independently derived answers and adverse corrections. Retain unsupported cases and mismatches.

A second implementation in this repository cannot provide external sign-off.

Related work includes T-14, T-16.

- [`README.md`](../../../docs/implementation/audit/compatibility/README.md)
- [`reference.py`](../../../docs/implementation/audit/compatibility/reference.py)
- [`compatibility.json`](../../../docs/implementation/audit/evidence/compatibility.json)
- [`test_complete_public_wire_vectors_and_refusal_codes`](../../../tests/test_audit_compatibility.py#L24)
- [`test_disagreements_preserve_types_missing_fields_and_unsupported_answers`](../../../tests/test_audit_compatibility.py#L119)

### X-03

**Obtain independent field outcomes**

Run the frozen study on new consenting project families and account for every assigned family.

Requires independent projects and authorized measurements.

Related work includes T-13.

- [`field-readiness.md`](../../../docs/implementation/audit/field-readiness.md)

### X-04

**Obtain independent review**

Review source meaning, fidelity, revision handling, disagreements and adverse recipient mappings.

Requires a reviewer independent of this implementation.

Related work includes T-14.

- [`README.md`](../../../docs/implementation/audit/compatibility/README.md)

### X-05

**Decide transfer scope**

Decide whether to narrow or retire each condition on independently measured net effects and protected error strata.

No unrestricted claim follows from a single population.

Related work includes T-15.

### R-01

**Verify an isolated installation**

Test real installed workflows and independent imports away from the development tree. Identify the exact artifacts.

22ee979 passed three locked base installations and five additional dependency resolutions on one Linux machine. The service and provider scenarios used local fixtures.

Related work includes B0, B15, B33, T-12.

- [`installed-22ee979.md`](../../../docs/implementation/audit/installed-22ee979.md)
- [`validate`](../../../docs/implementation/audit/installed_candidate.py#L233)
- [`examples-22ee979.json`](../../../docs/implementation/audit/evidence/examples-22ee979.json)
- [`discovery-runtime-22ee979.json`](../../../docs/implementation/audit/evidence/discovery-runtime-22ee979.json)
- [`ranges-22ee979.json`](../../../docs/implementation/audit/evidence/ranges-22ee979.json)
- [`test_installed_qualification_preserves_refusals_bills_and_artifacts`](../../../tests/test_audit_installed_candidate.py#L17)
- [`test_installed_timing_and_decision_cannot_be_substituted`](../../../tests/test_audit_installed_candidate.py#L35)
- [`test_first_build_rejects_mixed_or_partial_installed_results`](../../../tests/test_audit_installed_candidate.py#L51)
- [`test_a_skipped_installed_transport_cannot_be_counted`](../../../tests/test_audit_installed_candidate.py#L63)

### R-02

**Assess remaining release risks**

Summarize current behaviors, changed evidence, open risks, install checks and the scope of measured effects.

Use this build for bounded local evaluation. No broad coverage run, current CI result or production qualification is claimed. T-13 through T-15 remain open.

Related work includes REV-4, B50.

- [`release.md`](../../../docs/implementation/audit/release.md)
- [`snapshot.md`](../../../docs/implementation/audit/snapshot.md)
- [`verify_release.py`](../../../docs/implementation/audit/verify_release.py)
- [`test_audit_release.py`](../../../tests/test_audit_release.py)
- [`executions.md`](../../../docs/implementation/audit/executions.md)
- [`build-activation.md`](../../../docs/implementation/audit/build-activation.md)
- [`revision-cost.md`](../../../docs/implementation/audit/revision-cost.md)
- [`field-readiness.md`](../../../docs/implementation/audit/field-readiness.md)
- [`README.md`](../../../docs/implementation/audit/compatibility/README.md)
- [`test_changed_requirement_missing_study_or_fabricated_pass_stops_before_import`](../../../tests/test_audit_release.py#L66)
- [`test_editing_expected_digest_cannot_reseal_the_manifest`](../../../tests/test_audit_release.py#L79)
- [`test_identical_bytes_through_a_symlink_are_rejected`](../../../tests/test_audit_release.py#L92)
- [`test_noncanonical_inventories_fail_even_when_the_pin_matches`](../../../tests/test_audit_release.py#L100)
- [`test_generation_requires_matching_staged_bytes_and_complete_inventory`](../../../tests/test_audit_release.py#L135)
- [`test_unmerged_duplicate_and_nonregular_index_entries_fail`](../../../tests/test_audit_release.py#L158)
- [`test_detached_tree_reconciles_views_execution_and_criterion_trace`](../../../tests/test_audit_release.py#L170)
- [`test_detached_cli_uses_only_the_verified_fixture_and_standard_library`](../../../tests/test_audit_release.py#L220)
- [`onboarding.md`](../../../docs/implementation/audit/onboarding.md)

### R-03

**Production qualification**

Establish compatibility across supported environments, reliability under representative load and rollback in an authorized deployment.

This review does not grant deployment authority. Broad validation requires a separate run.

Related work includes B50.

### R-00

**Check installed transport and adaptive examples**

Load the CLI, HTTP and MCP binding in a separate environment. Check both adaptive examples from the source distribution and repeat a completed run.

This early wheel verifies two installation paths on Linux and Python 3.12.

Related work includes ADP-018, B15.

- [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184)
- [`test_packaged_examples`](../../../tests/test_adaptive_program.py#L94)
- [`installed-8cf4dd4.json`](../../../docs/implementation/audit/evidence/installed-8cf4dd4.json)

### H-11

**Reject reused cohorts and conflicting reports**

Preserve expiry and disclosure scopes across metadata revisions. Prevent inactive cohorts from returning as independent support.

Two different identifiers can still refer to partially overlapping cases.

Related work includes EX-2, EX-3.

- [`Release.__post_init__`](../../../src/librsi/exchange/contracts.py#L434)
- [`registry.py`](../../../src/librsi/exchange/registry.py)
- [`test_inactive_publisher_cohort_cannot_reappear_as_outside_evidence`](../../../tests/test_audit_exchange.py#L201)
- [`test_attributed_direct_report_matches_origin_contract`](../../../tests/test_audit_exchange.py#L274)
- [`test_preexisting_duplicate_report_becomes_a_blocking_gap_on_read`](../../../tests/test_audit_exchange.py#L308)

### H-12

**Limit exported inputs to approved content**

Exclude unregistered files, verify approved bytes and require current permission to resolve a restricted reference.

Only the trusted host can supply restricted content and authorization. The export test runs zero benchmark attempts.

Related work includes DSC-010.

- [`test_export_never_copies_unregistered_private_inputs`](../../../tests/test_audit_journey.py#L36)
- [`test_export_rejects_substituted_public_input`](../../../tests/test_audit_journey.py#L64)
- [`test_private_reference_requires_host_permission_and_unchanged_bytes`](../../../tests/test_audit_journey.py#L82)
- [`prepare`](../../../benchmarks/discovery/archive.py#L133)
- [`resolve_input`](../../../benchmarks/discovery/archive.py#L240)
- [`RestrictedInput.resolve`](../../../benchmarks/discovery/evidence.py#L65)

### H-13

**Test transitions and direct reinvestment**

Retain prior evidence during transitions, requalify changed goals and spend the capacity released by rejecting reuse.

Fresh groups and transfer horizons come from the registered applications.

Related work includes DSC-026, DSC-031, DSC-062.

- [`test_plateau_through_controller_keeps_goal_and_prior_results`](../../../tests/test_audit_journey.py#L162)
- [`test_changed_contract_requires_a_separate_qualified_comparison`](../../../tests/test_audit_journey.py#L254)
- [`test_low_reuse_returns_shared_capacity_to_direct_work`](../../../tests/test_audit_journey.py#L327)

### H-14

**Authenticate measured service outcomes**

Require a fresh, separately signed service survey for each audit arm, keep claims tied to the current recommendation and exclude private evidence from public reports.

The operator pins keys, sampling and independence. A synthetic signature test verifies the gate only.

Related work includes EXT-027, EXT-029.

- [`session-interfaces.md`](../../../docs/session-interfaces.md)
- [`OutcomeSource.authenticate`](../../../src/librsi/sessions/outcomes.py#L105)
- [`test_simulator_cannot_authorize_its_own_claim`](../../../tests/test_audit_live.py#L249)
- [`test_signed_audit_requires_both_arms_and_expires_on_read`](../../../tests/test_audit_live.py#L151)
- [`test_invalid_or_unfavorable_audit_cannot_claim_live_benefit`](../../../tests/test_audit_live.py#L193)
- [`test_receipt_replay_cannot_cross_profiles_with_identical_sessions`](../../../tests/test_audit_live.py#L202)
- [`test_host_must_pin_an_independent_fresh_survey`](../../../tests/test_audit_live.py#L222)
- [`test_weighted_gain_cannot_certify_a_flat_survey`](../../../tests/test_audit_live.py#L213)

### H-15

**Protect cold starts and failed searches**

Isolate the exploration term, reproduce a full cold schedule in a new family and reconstruct invalid proposal lineage without an extra paid call.

Failure trace capture is explicit and private. Provider failure cannot be independently reproduced from a recorded error alone.

Related work includes MAS-005, MAS-013, DSP-007.

- [`test_exploration_pays_for_untried_methods_at_equal_development_cost`](../../../tests/test_audit_search_paths.py#L14)
- [`test_changed_family_matches_the_entire_cold_schedule_including_reinvented_methods`](../../../tests/test_audit_search_paths.py#L53)
- [`test_legacy_catalog_prefix_replays_strictly_without_recharging_the_pending_ticket`](../../../tests/test_audit_search_paths.py#L90)
- [`test_gepa_failed_second_edit_replays_exact_lineage_and_charges_once`](../../../tests/test_audit_search_paths.py#L161)
- [`test_gepa_proposer_preserves_host_failures_without_replaying_callbacks`](../../../tests/test_audit_search_paths.py#L241)
- [`test_gepa_trace_sink_error_cannot_replace_or_disclose_a_paid_failure`](../../../tests/test_audit_search_paths.py#L291)
- [`test_propagate_first_evaluation_failure_without_private_trace`](../../../tests/test_audit_search_paths.py#L313)

### H-16

**Measure interactions between adopted revisions**

Compare the two live revisions, each separately and neither on a paired panel. Bind the evidence atomically to both histories and require fresh authorization for rollback.

Host-supplied safety measurements need a meaningful rule. A negative interaction alone does not justify withdrawal.

Related work includes LIF-011.

- [`lifecycle.md`](../../../docs/lifecycle.md)
- [`Lifecycle.investigate_adoptions`](../../../src/librsi/lifecycle/controller.py#L524)
- [`Lifecycle.interaction_result`](../../../src/librsi/lifecycle/controller.py#L519)
- [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604)
- [`_interaction_report`](../../../src/librsi/lifecycle/components.py#L126)
- [`test_measured_joint_failure_ties_rollback_and_recovery_to_two_verified_passes`](../../../tests/test_audit_joint.py#L84)
- [`test_joint_study_refuses_unverified_stale_or_incomplete_inputs`](../../../tests/test_audit_joint.py#L146)
- [`test_negative_contrast_or_unsafe_control_cannot_authorize_joint_rollback`](../../../tests/test_audit_joint.py#L194)
- [`test_joint_comparison_rejects_a_transitive_dependency_before_spending`](../../../tests/test_audit_joint.py#L214)
- [`test_joint_commit_rolls_back_both_histories_on_second_append_failure`](../../../tests/test_audit_joint.py#L242)

### H-17

**Bind generated program review to application**

Use only a currently reviewed generated procedure. A newer rejection blocks delayed approvals. Interrupted writes release the temporary guard.

Operator-authored procedures are trusted. Review independence is a host responsibility. Reviews are process-local.

Related work includes JAZ-012.

- [`computational-procedures.md`](../../../docs/computational-procedures.md)
- [`test_generated_versions_cannot_bypass_review_by_registration_or_composition`](../../../tests/test_audit_jaz.py#L73)
- [`test_review_is_live_bound_to_the_final_proposal_and_revoked_by_rejection`](../../../tests/test_audit_jaz.py#L98)
- [`test_failed_review_or_edited_evidence_withdraws_registration`](../../../tests/test_audit_jaz.py#L140)
- [`test_historical_jaz_outputs_remain_development_data_and_keep_their_examples`](../../../tests/test_audit_jaz.py#L166)
- [`test_native_adoption_rechecks_the_exact_review_before_the_store_effect`](../../../tests/test_audit_jaz.py#L271)
- [`test_late_passing_reviewer_cannot_override_a_newer_rejection`](../../../tests/test_audit_jaz.py#L187)
- [`test_applying_a_review_excludes_replacement_and_releases_after_interruption`](../../../tests/test_audit_jaz.py#L216)

### R-04

**Check clean base installs across Python versions**

Check both built artifacts, installed backends, cold imports, computation, transport isolation and state recovery on CPython 3.12 to 3.14.

This checkpoint covers one locked resolution on Linux x86-64. The optional transfer examples used CPython 3.12.

Related work includes DEP-001, DEP-002, DEP-003, DEP-004, DEP-005, DEP-006, DEP-007, DEP-008, T-12.

- [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json)
- [`main`](../../../tools/check_install.py#L51)
- [`audit_distributions`](../../../tests/block26_release_audit.py#L659)
- [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33)
- [`test_wheel_transfer_example_retains_refusals_and_withdrawal`](../../../tests/test_audit_installation.py#L56)

### R-05

**Run independent consumer programs**

Start the same consumer integration from each transport, pin its goals and role, check the worker and execution bill, then replay.

In-process transports and synthetic costs verify behavior. They cannot establish network availability or model effectiveness.

Related work includes API-003, API-004, API-007, API-009, API-010.

- [`consumer-8dea86f.json`](../../../docs/implementation/audit/evidence/consumer-8dea86f.json)
- [`bakery`](../../../examples/provider_binding.py#L141)
- [`recycling`](../../../examples/provider_binding.py#L184)
- [`providers.md`](../../../docs/providers.md)
- [`test_consumer_programs_run_and_replay_on_every_transport`](../../../tests/test_audit_provider.py#L78)
- [`test_transferred_policy_is_retested_and_loses_on_fresh_contamination`](../../../tests/test_audit_provider.py#L266)

### E-06

**Repeat the contextual routing study**

Run all seven registered projects and compare the final choices and costs of the three policies under the original ceiling.

The context rule skipped three trials but left all chosen actions unchanged. It lost 15.36 simulated units relative to local selection. No field claim is warranted.

Related work includes T-11.

- [`consumer-8dea86f.json`](../../../docs/implementation/audit/evidence/consumer-8dea86f.json)
- [`benchmark`](../../../examples/recipient_study.py#L419)
- [`test_seven_recipient_projects_keep_the_equal_ceilings_and_failed_trial_costs`](../../../tests/test_audit_transfer.py#L45)

### H-18

**Keep field evidence and authorization distinct**

Prevent source reuse as a new measurement or clearance, retain adverse evidence under censoring and recheck authority after observation.

Both host checks require a trusted idempotent permission function. Earlier studies cannot acquire new authority by being replayed.

Related work includes T-13, T-15.

- [`_reserve_clearance`](../../../src/librsi/exchange/field/_ledger.py#L73)
- [`_case`](../../../src/librsi/exchange/field/_analysis.py#L178)
- [`test_compilation_or_training_cannot_supply_new_clearance`](../../../tests/test_audit_field_limits.py#L16)
- [`test_ancestral_source_identity_cannot_be_a_fresh_measurement`](../../../tests/test_audit_field_limits.py#L31)
- [`test_preregistration_is_rechecked_after_authorization`](../../../tests/test_audit_field_limits.py#L45)
- [`test_missing_comparator_cannot_hide_known_out_of_bound_loss`](../../../tests/test_audit_field_limits.py#L57)
- [`test_revocation_during_collection_keeps_costs_and_adverse_evidence`](../../../tests/test_audit_field_limits.py#L81)
- [`test_changed_postcheck_blocks_passing_scope_and_is_bound_on_replay`](../../../tests/test_audit_field_limits.py#L107)
- [`test_review_reuse_requires_matching_author_and_a_fresh_grant`](../../../tests/test_audit_field_limits.py#L125)

### H-19

**Protect final partitions and distinguish recovery from ordinary work**

Catch early final exposure, extra fits and repriced tuning. Isolate post-loss work, keep censored failures, preserve original cost semantics and exclude favorable demonstrations.

Origin labels are host claims. Recovery time is descriptive. These checks do not identify a positive effect.

Related work includes DSC-075, DSC-076, DSC-083.

- [`test_repriced_tuning_row_after_exposure_fails_replay`](../../../tests/test_audit_discovery_measurement.py#L87)
- [`test_verified_recovery_only_charges_work_after_target_loss`](../../../tests/test_audit_discovery_measurement.py#L141)
- [`test_favorable_demonstration_cannot_improve_the_primary_comparison`](../../../tests/test_audit_discovery_measurement.py#L203)

### H-20

**Bind watch deliveries to stored events and a consistent observation time**

Reject damaged subscriptions before acknowledging or delivering. Preserve cursors, retention bounds and cancellation through a guarded upgrade.

Migration trusts the old file and requires stopping older writers. The local digest cannot detect deliberate resealing or whole-file rollback.

Related work includes T-18.

- [`test_changed_event_id_and_document_cannot_be_delivered_or_acknowledged`](../../../tests/test_audit_watch.py#L87)
- [`test_missing_release_cannot_be_retired_from_an_altered_snapshot`](../../../tests/test_audit_watch.py#L127)
- [`test_legacy_upgrade_resumes_original_cursor_and_preserves_retention`](../../../tests/test_audit_watch.py#L244)
- [`test_normal_reads_and_pruning_validate_only_requested_rows`](../../../tests/test_audit_watch.py#L302)

### H-21

**Learn and independently test intermediate objectives**

Compare a frozen diagnostic rule against both constant predictions on unseen families. Preserve guardrails, direct evidence custody and the final gate.

The host supplies truthful observations, independently sampled families and durable evidence storage. No inference about deployed accuracy.

Related work includes EVA-002.

- [`test_intake_goal_infers_one_threshold_then_only_reorders_fresh_development`](../../../tests/test_audit_intermediate.py#L232)
- [`test_fast_responses_overfit_then_fail_without_selecting_another_rule_on_holdout`](../../../tests/test_audit_intermediate.py#L282)
- [`test_one_urgent_miss_vetoes_a_predictor_with_good_aggregate_skill`](../../../tests/test_audit_intermediate.py#L319)

### H-22

**Prevent repeated evaluator entry and replay lost settlement replies**

Confirm a claim once before invoking the worker. Compare a real two-process Dask execution to native operation with retries and cancellation.

Different attempts require idempotent host effects. Upgrade remote handlers before workers. Older three-method coordinators must supply unique delivery.

Related work includes DST-010, DST-012.

- [`test_duplicate_delivery_never_enters_second_evaluator`](../../../tests/test_audit_distributed.py#L105)
- [`test_retry_on_another_worker_uses_one_host_effect`](../../../tests/test_audit_distributed.py#L160)
- [`test_cached_start_reply_cannot_admit_a_second_call`](../../../tests/test_audit_distributed.py#L202)
- [`test_two_process_dask_matches_native_cost_and_outputs`](../../../tests/test_audit_distributed.py#L277)
- [`test_cancel_reaches_live_child_and_blocks_delayed_delivery`](../../../tests/test_audit_distributed.py#L123)
- [`test_retry_identical_invoice_without_rerunning_evaluator`](../../../tests/test_audit_distributed.py#L177)

### H-23

**Keep incomplete project previews private and verify interrupted work**

Check registration and role boundaries through all transports, interrupt each external operation and recover committed decisions once.

These checks exercise specific callback and transaction boundaries. Hosts still reconcile uncertain external charges.

Related work includes DSC-051, DSC-066.

- [`test_interruption_at_each_host_callback`](../../../tests/test_audit_discovery_boundaries.py#L255)
- [`test_recovery_at_each_durable_execution_boundary`](../../../tests/test_audit_discovery_boundaries.py#L279)
- [`test_lost_post_application_observation_is_never_reissued`](../../../tests/test_audit_discovery_boundaries.py#L406)
- [`test_foreign_profile_and_unauthorized_path_on_all_transports`](../../../tests/test_audit_discovery_boundaries.py#L88)
- [`test_incomplete_registration_keeps_private_inventory_local`](../../../tests/test_audit_discovery_boundaries.py#L36)
- [`test_incomplete_registration_refuses_foreign_paths_and_read_only_run`](../../../tests/test_audit_discovery_boundaries.py#L62)

### H-24

**Consolidate transfer evidence without hiding earlier losses**

Reject stale transfers after history changes on either side. Restore the exact publication decision and adverse result after interruption.

The two stores are separate. Withdrawal prevents later use at checked boundaries but cannot atomically cancel work in flight.

Related work includes KNW-010.

- [`test_automatic_consolidation_keeps_one_proposal_and_preserves_earlier_losses`](../../../tests/test_audit_joint.py#L281)
- [`test_donor_success_cannot_hide_the_recipients_own_contrary_result`](../../../tests/test_audit_joint.py#L505)
- [`test_a_preexisting_pass_with_the_same_id_cannot_skip_transfer_revalidation`](../../../tests/test_audit_joint.py#L388)
- [`test_withdrawal_during_native_verification_prevents_publication`](../../../tests/test_audit_joint.py#L429)
- [`test_publication_recovery_preserves_a_measured_loss_after_source_withdrawal`](../../../tests/test_audit_joint.py#L454)

### H-25

**Check exported identities with the Lean kernel**

Replay the source proof, export the same integer-polynomial statement and compile it independently. Reject a changed coefficient and prevent assumption loss.

Opt-in tests require a local Lean executable. Only the core export was compiled. Lean 4.21 describes the grind tactic as experimental.

Related work includes SYM-010.

- [`test_lean_kernel_checks_export_and_independent_integer_specializations`](../../../tests/test_audit_symbolic_lean.py#L95)
- [`test_lean_rejects_a_changed_coefficient_in_the_proof_itself`](../../../tests/test_audit_symbolic_lean.py#L126)
- [`test_lean_export_rejects_forged_proofs_and_a_counterexample_with_a_witness`](../../../tests/test_audit_symbolic_lean.py#L41)
- [`test_lean_core_refuses_to_drop_conditions_or_round_coefficients`](../../../tests/test_audit_symbolic_lean.py#L56)

### H-26

**Ground broad goals in available measurements and compare an admitted alternative**

Reach a native decision on distinct application workflows. Keep holdouts out of intake, retain floors and decline unclear requests before measurement.

The local interpreter uses registered English vocabulary and host-supplied independent cases. Synthetic workflows demonstrate behavior only.

Related work includes E2E-001.

- [`test_unfamiliar_support_goal_reaches_independent_native_outcome`](../../../tests/test_grounded_intake.py#L302)
- [`test_queue_dispatch_uses_the_same_planner_and_real_paired_guardrail`](../../../tests/test_grounded_intake.py#L367)
- [`test_unclear_target_or_measurement_stops_before_any_native_run`](../../../tests/test_grounded_intake.py#L174)
- [`test_independent_cases_budget_and_registered_configurations_checked_before_work`](../../../tests/test_grounded_intake.py#L438)
- [`test_a_changed_baseline_or_failed_scorer_stops_without_consuming_fresh_cases`](../../../tests/test_grounded_intake.py#L482)

### H-27

**Decide whether recursive pilots justify more work**

Use matched independent streams, predeclared assignments and adjusted bounds. Stop on insufficient gain, incomplete evidence, changed scope, additional cost or protected failures.

A decision is conditional on the measured horizon and host data. It grants no execution or publication authority.

Related work includes E2E-009, AUD-011.

- [`reuse.md`](../../../docs/reuse.md)
- [`test_positive_pilot_plans_only_at_observed_horizon_without_running_host`](../../../tests/test_reuse_decision.py#L30)
- [`test_critical_failures_overhead_and_uncertainty_override_positive_means`](../../../tests/test_reuse_decision.py#L69)
- [`test_declined_jobs_missing_controls_and_mismatched_invoices_cannot_be_hidden`](../../../tests/test_reuse_decision.py#L77)

### H-28

**Bind versioned internal components to independent downstream tasks**

Expose the tuning inventory, bind real component alternatives, require independent review and demonstrate service and rollback beyond the selector.

Built-in studies demonstrate search, design and procedure integrations. Additional roles require trusted measurement and explicit host routing.

Related work includes RSI-001.

- [`component-tuning.md`](../../../docs/component-tuning.md)
- [`test_two_native_components_verify_serve_and_restore_only_the_affected_prior`](../../../tests/test_audit_components.py#L31)
- [`test_inventory_reserves_the_native_selector_and_excludes_protected_roles`](../../../tests/test_audit_components.py#L110)
- [`test_authorization_overlap_and_budget_checks_precede_any_component_call`](../../../tests/test_audit_components.py#L202)
- [`test_native_program_revisions_pin_the_actual_code_and_protected_interface`](../../../tests/test_audit_components.py#L292)
- [`test_aliases_cannot_fill_both_native_finalist_slots`](../../../tests/test_audit_components.py#L192)

### H-29

**Keep large session history off the billing write path**

Match historical state and receipts across a lazy upgrade. Reject tampering and stale owner writes. Limit readiness work to the requested validated records.

The 20-round median CPU fell from 18.224 to 1.953 ms locally. Two rounds regressed slightly. Hashing still reads all bytes and selective queries can still scan. Older readers reject split accounts.

Related work includes AUD-009, ADP-014, API-008.

- [`session-storage.md`](../../../docs/session-storage.md)
- [`session_storage.py`](../../../benchmarks/session_storage.py)
- [`test_billing_never_reencodes_or_updates_large_controller_state`](../../../tests/test_session_checkpoints.py#L32)
- [`test_legacy_inline_snapshot_migrates_only_on_successful_write`](../../../tests/test_session_checkpoints.py#L70)
- [`test_checkpoint_damage_blocks_dispatch_and_replacement`](../../../tests/test_session_checkpoints.py#L106)
- [`test_lease_renewal_and_owner_cas_preserve_each_other`](../../../tests/test_session_checkpoints.py#L149)
- [`test_latest_read_does_not_scan_all_prior_occurrences`](../../../tests/test_knowledge_window.py#L28)
- [`test_last_row_and_projections_share_the_same_read_snapshot`](../../../tests/test_knowledge_window.py#L62)

### E-07

**Trace two real selector adoptions on a favorable fixture**

Recompute realized downstream changes against the same initial policy on unseen cases. Include accumulated charges, break-even sensitivity, lost gains, native review and previous fallback.

A controlled engineering example only. Eight of 24 mixed tasks lost prior gains and doubling the prices erased both net gains. Exclude this example from the registered comparison.

Related work includes RSI-013, E2E-009.

- [`selector-generations.md`](../../../docs/selector-generations.md)
- [`selector-generations.json`](../../../docs/implementation/audit/evidence/selector-generations.json)
- [`test_successive_adoptions_recover_independent_native_reviews_and_fallbacks`](../../../tests/test_audit_selector_generations.py#L27)
- [`test_remeasure_against_fixed_initial_after_all_costs_and_detect_forgetting`](../../../tests/test_audit_selector_generations.py#L83)
- [`test_synthetic_study_cannot_change_an_existing_profile`](../../../tests/test_audit_selector_generations.py#L145)

### H-30

**Review and exercise replaceable computational operations**

Check retained implementations against library references, preserve conditional ordering and isolate host solvers and rewrites from protected inputs and proof authority.

The bounded references test numerical and protocol behavior. Installed compatibility requires separate release evidence.

Related work includes DEP-006, DEP-008.

- [`computation-review.md`](../../../docs/computation-review.md)
- [`test_space_order_matches_networkx_generations_and_preserves_condition_checks`](../../../tests/test_audit_computation.py#L46)
- [`test_information_gain_matches_scipy_entropy_with_dependent_probes`](../../../tests/test_audit_computation.py#L71)
- [`test_search_swaps_library_program_and_host_strategies_under_one_scoring_contract`](../../../tests/test_audit_computation.py#L247)
- [`test_host_polynomial_fit_matches_sklearn_and_preserves_rank_error_and_budget`](../../../tests/test_audit_computation.py#L149)
- [`test_custom_rewrite_must_pass_grammar_and_separate_domain_proof`](../../../tests/test_audit_computation.py#L208)

### R-06

**Repeat installed Exchange comparisons, interaction and recovery**

Match outputs before comparing CPU and elapsed time. Run the shipped interface and exercise a live local backup and restore across the interpreter matrix.

22ee979 matched all outputs. Three median CPU regressions and four wall-time increases, including 32% longer improvement startup. One Chromium version, synthetic local inputs and unit-file syntax checks only.

Related work includes REV-3, EX-6, EX-7.

- [`exchange-times-ecc6adf.json`](../../../docs/implementation/audit/evidence/exchange-times-ecc6adf.json)
- [`exchange-runtime-ecc6adf.json`](../../../docs/implementation/audit/evidence/exchange-runtime-ecc6adf.json)
- [`verify`](../../../docs/implementation/audit/verify_exchange_runtime.py#L401)
- [`check`](../../../docs/implementation/audit/compare_exchange.py#L348)
- [`installed-22ee979.md`](../../../docs/implementation/audit/installed-22ee979.md)
- [`exchange-runtime-22ee979.json`](../../../docs/implementation/audit/evidence/exchange-runtime-22ee979.json)
- [`exchange-times-22ee979.json`](../../../docs/implementation/audit/evidence/exchange-times-22ee979.json)
- [`test_first_build_rejects_mixed_or_partial_installed_results`](../../../tests/test_audit_installed_candidate.py#L51)

### D-06

**Locate hotspots in an existing trusted workload**

Map calling-thread execution to inspected source. Separate inclusive and exclusive time, retain unmapped coverage, and restore the profiler on failure or contention.

Profiler overhead changes timings. Coverage excludes suspended frames and unrelated threads. File identity alone cannot prove a running import is fresh.

Related work includes DSC-012, DSC-013.

- [`tuning-profile.md`](../../../docs/tuning-profile.md)
- [`test_nested_self_time_recursion_and_static_leads`](../../../tests/test_tuning_profile.py#L28)
- [`test_unmapped_coverage_no_import_or_values`](../../../tests/test_tuning_profile.py#L72)
- [`test_changed_or_replaced_files_and_exclusions`](../../../tests/test_tuning_profile.py#L115)
- [`test_duplicate_code_aliases_and_stale_locations`](../../../tests/test_tuning_profile.py#L145)
- [`test_leave_existing_cprofile_and_legacy_hooks_intact`](../../../tests/test_tuning_profile.py#L234)
- [`test_concurrent_measurement_cannot_steal_the_active_slot`](../../../tests/test_tuning_profile.py#L323)

### E-08

**Measure a ticket queue under a write surge**

Use an independent oracle for query results and final state. Include index creation, updates, all development calls and a strong fixed control.

All 148 executions matched the oracle. The selected index lost on net at the registered horizon against both controls, including on read-heavy traffic. Synthetic in-memory VM steps only.

Related work includes B47, B48.

- [`sqlite-application.md`](../../../docs/sqlite-application.md)
- [`sqlite_workload.py`](../../../benchmarks/applications/sqlite_workload.py)
- [`sqlite-application.json`](../../../docs/implementation/audit/evidence/sqlite-application.json)
- [`test_archived_sq1_replays_every_python_answer_and_reconciles_qualification_and_net_decisions`](../../../tests/test_tuning_sqlite.py#L142)

### E-09

**Measure crash recovery and checkpoint frequency**

Independently verify exact rollups and include all replay, checkpoint, investigation and verification bytes on unseen logs.

A 32-record interval won on 24 ordinary tenants and lost on 20 of 24 with frequent interruptions. Projected savings paid for setup only at 2,048 ordinary streams. Synthetic byte costs.

Related work includes B47, B48.

- [`batching-application.md`](../../../docs/batching-application.md)
- [`batching.py`](../../../benchmarks/applications/batching.py)
- [`batching-application.json`](../../../docs/implementation/audit/evidence/batching-application.json)
- [`test_registered_checkpoint_receipts_match_prefix_costs_and_decisions`](../../../tests/test_tuning_batching.py#L219)

### D-07

**Inspect mixed projects without running application code**

Read Python, Node, Cargo and Go declarations in one bounded pass. Expose stable activity names and a metadata-only mode. Refuse changed descriptors, secrets and unsupported files.

Static manifests declare potential entry points. Source coverage and behavior require runtime measurements. Descriptor-safe traversal needs platform support.

Related work includes DSC-012, B37.

- [`tuning-workspace.md`](../../../docs/tuning-workspace.md)
- [`test_mixed_workspace_ranks_python_and_named_foreign_targets_on_one_window`](../../../tests/test_tuning_workspace.py#L28)
- [`test_manifest_only_opens_no_source_lockfile_secret_or_link`](../../../tests/test_tuning_workspace.py#L137)
- [`test_replaced_manifest_descriptor_is_rejected_before_read`](../../../tests/test_tuning_workspace.py#L328)
- [`test_cli_mixed_and_metadata_only_projections_do_not_expose_or_execute_scripts`](../../../tests/test_tuning_workspace.py#L364)

### E-10

**Price repeated downloads on real source packages**

Group 81 pinned source files by package. Verify each decoded packet, include measurement overhead, compare fixed controls and vary download mix and bandwidth.

All 18 operating scenarios held despite 7.23% fewer bytes in one balanced mix. One host and 27 final files. Delivery times depend on assumed serial links.

Related work includes B47, B48.

- [`artifact-application.md`](../../../docs/artifact-application.md)
- [`artifacts.py`](../../../benchmarks/applications/artifacts.py)
- [`artifact-application.json`](../../../docs/implementation/audit/evidence/artifact-application.json)
- [`test_archived_ar1_reconciles_every_charge_shift_and_conditional_decision`](../../../tests/test_tuning_artifacts.py#L344)

### E-11

**Measure the contribution of nine computational choices**

Turn each mechanism on and off and separately pay for it without using it. Record protected outcomes after verification and compare matched costs, including under shift.

Eight matched seeds per setting. Exact adjusted sign probabilities cannot reach 5%. The rare pole and operation costs are constructed. The changed reduction workload regressed in every arm.

Related work includes BEN-006, B16.

- [`ablation-protocol.md`](../../../docs/ablation-protocol.md)
- [`study.py`](../../../benchmarks/ablations/study.py)
- [`check.py`](../../../benchmarks/ablations/check.py)
- [`run_arm`](../../../benchmarks/ablations/study.py#L224)
- [`audit`](../../../benchmarks/ablations/check.py#L143)
- [`summarize`](../../../benchmarks/ablations/check.py#L230)
- [`reconcile`](../../../docs/implementation/audit/recheck_ablations.py#L308)
- [`ablation-switches.json.gz`](../../../docs/implementation/audit/evidence/ablation-switches.json.gz)
- [`ablation-results.md`](../../../docs/ablation-results.md)
- [`test_acquisition_cannot_leak_to_the_masked_decision`](../../../tests/test_audit_ablations.py#L51)
- [`test_solver_veto_protects_against_an_unseen_failure_with_a_real_opportunity_cost`](../../../tests/test_audit_ablations.py#L73)
- [`test_replay_rejects_false_scores_costs_exposures_decisions_and_proof_metadata`](../../../tests/test_audit_ablations.py#L103)

### H-31

**Keep screened advice bound to its owner**

A lower-level recipient cannot reserve a screened trial or authorize its result even after a suspended monitor, withdrawal or expired advice. Keep historical readback and independent v1 studies.

Previously granted remote advice can remain live until its next refresh. Local revocations and suspended monitors take effect at the next admission check.

Related work includes EX-5, T-08, T-09.

- [`Recipient._require_owner`](../../../src/librsi/exchange/bridge.py#L398)
- [`_StudyRecipient._require_owner`](../../../src/librsi/exchange/recipient/workflow.py#L219)
- [`test_raw_trial_cannot_claim_a_screened_id_before_its_grant_or_upgrade_its_result`](../../../tests/test_audit_recipient_guard.py#L21)
- [`test_direct_rebinding_cannot_restore_a_suspended_agent_route`](../../../tests/test_audit_recipient_guard.py#L49)
- [`test_missing_original_grant_blocks_both_lease_paths`](../../../tests/test_audit_recipient_guard.py#L89)
- [`test_standalone_recipient_still_supports_digest_ids_and_revocation`](../../../tests/test_audit_recipient_guard.py#L108)
- [`exchange-recipient.md`](../../../docs/exchange-recipient.md)

### H-32

**Bind repeated inputs, substitutes and exact baseline prices**

Conserve input exposure under alternative call signatures. Reject lossy settings and malformed strategies before dispatch. Separate request forms in replay and remove rounding windfalls at break-even.

Use a fresh study and independent cases for changed callable conventions. Host dependencies and implicit state require explicit versioning.

Related work includes B36, B46.

- [`validate_calls`](../../../src/librsi/tuning/_binding.py#L192)
- [`Recommendation.net_lower`](../../../src/librsi/tuning/study.py#L216)
- [`test_pricing_preserves_exact_decimal_break_even_and_refuses_overflow`](../../../tests/test_tuning_study.py#L259)
- [`test_case_representation_and_shared_containers_cannot_replay_old_scores`](../../../tests/test_tuning_study.py#L299)
- [`test_registration_refuses_lossy_baselines_and_invalid_proposers_before_any_calls`](../../../tests/test_tuning_study.py#L332)
- [`test_persistent_comparisons_share_one_unambiguous_exposure_definition`](../../../tests/test_tuning_study.py#L370)
- [`test_timed_repeats_isolate_mutable_knobs_and_require_boolean_authority`](../../../tests/test_tuning_study.py#L278)

### R-07

**Install direct minima and alternate backend combinations**

Verify resolved distributions against supported interpreter minors and execute backend calculations outside the checkout.

Five pinned Linux x86-64 configurations, with the full minimum vector on all three supported interpreter minors.

Related work includes DEP-005, DEP-006, DEP-008.

- [`README.md`](../../../docs/implementation/audit/ranges/README.md)
- [`main`](../../../docs/implementation/audit/ranges/check_ranges.py#L70)
- [`ranges-15e7674.json`](../../../docs/implementation/audit/evidence/ranges-15e7674.json)
- [`check_ranges`](../../../docs/implementation/audit/installed_results.py#L28)
- [`test_lower_bounds_check_every_backend_and_keep_distinct_resolutions`](../../../tests/test_audit_installed_results.py#L14)

### R-08

**Measure guided and manual registration on the same new project**

Verify and undo a packaged example and generated local project. Compare setup effort, measurements, authority and charged units.

The generated task checks novelty against shipped examples only. Two isolated runs of one project do not measure general ease of use.

Related work includes DSC-065, DSC-069, DSC-078, DSC-089.

- [`installation-notes.md`](../../../docs/implementation/audit/installation-notes.md)
- [`discovery-runtime-15e7674.json`](../../../docs/implementation/audit/evidence/discovery-runtime-15e7674.json)
- [`check_discovery`](../../../docs/implementation/audit/installed_results.py#L80)
- [`verify`](../../../docs/implementation/audit/verify_discovery_runtime.py#L550)
- [`test_guided_and_manual_binding_compare_same_work_and_independent_undo`](../../../tests/test_audit_installed_results.py#L26)
- [`test_incomplete_services_different_artifacts_and_unaccounted_resume_are_rejected`](../../../tests/test_audit_installed_results.py#L36)

### A-06

**Reconcile individual historical test executions**

Resolve dated test outcomes and direct input hashes from original reports. Preserve failures and distinguish missing evidence from a failed test.

A matching source and test file do not establish unchanged indirect dependencies or a new execution.

Related work includes DSC-090, REV-4, ADP-020.

- [`historical-cases.md`](../../../docs/implementation/audit/historical-cases.md)
- [`inspect`](../../../docs/implementation/audit/historical_cases.py#L245)
- [`test_preserved_failures_and_runs_for_all_referenced_cases`](../../../tests/test_audit_historical_cases.py#L15)
- [`test_mixed_class_outcomes_are_not_promoted_and_inputs_use_the_same_run`](../../../tests/test_audit_historical_cases.py#L55)
- [`test_reject_duplicate_observations_counts_and_modified_archives`](../../../tests/test_audit_historical_cases.py#L99)
- [`test_historical_records_stay_separate_and_use_only_selected_metadata`](../../../tests/test_audit_plan.py#L37)

### D-08

**Challenge recommendations on fresh workload and cost panels**

Verify the frozen winner against fixed alternatives, charge the entire measured invoice, test adverse scenarios and prevent a rejected change from becoming the recommendation.

Prices are operator inputs. The final simultaneous intervals use independent group means and a fixed number of comparisons. A passing decision cannot deploy a setting.

Related work includes B46, B47, B48.

- [`ImpactPolicy`](../../../src/librsi/autonomous/impact.py#L37)
- [`verify_impact`](../../../src/librsi/autonomous/impact.py#L199)
- [`tuning-impact.md`](../../../docs/tuning-impact.md)
- [`test_frozen_winner_must_beat_all_controls_after_paying_for_all_three_phases`](../../../tests/test_tuning_impact.py#L36)
- [`test_qualification_survives_but_shift_or_a_stronger_local_option_blocks_use`](../../../tests/test_tuning_impact.py#L68)
- [`test_exact_price_tie_and_case_loss_veto_even_economically_positive_mean`](../../../tests/test_tuning_impact.py#L92)
- [`test_changed_prices_are_new_requests_and_held_out_groups_stay_protected`](../../../tests/test_tuning_impact.py#L180)
- [`test_native_reopens_paid_review_without_repeating_completed_measurements`](../../../tests/test_tuning_impact.py#L323)
- [`test_cancellation_during_verification_stops_future_measurements`](../../../tests/test_tuning_impact.py#L218)
- [`test_true_group_difference_controls_the_net_decision_at_large_offsets`](../../../tests/test_impact_precision.py#L24)
- [`test_single_unit_violation_survives_native_measurement_and_custom_scoring`](../../../tests/test_impact_precision.py#L53)
- [`test_exact_break_even_cannot_be_rounded_into_a_positive_recommendation`](../../../tests/test_impact_precision.py#L86)

### D-09

**Start from bounded local observations**

Observe an explicitly registered function, minimize and bound local retention and convert one window into an authorized experiment. Preserve caller behavior and stop on contradictory evidence.

Capture holds approved input and answer snapshots locally. Replaying the same answers only establishes compatibility. Independence requires fresh host evidence. Running calls remain cooperative.

Related work includes B36, B46.

- [`capture`](../../../src/librsi/tuning/capturing.py#L451)
- [`Capture.prepare`](../../../src/librsi/tuning/capturing.py#L369)
- [`tuning-capture.md`](../../../docs/tuning-capture.md)
- [`test_capture_replays_pre_call_inputs_and_original_answers_on_a_frozen_split`](../../../tests/test_tuning_capture.py#L25)
- [`test_no_hooks_payload_serialization_or_silent_omissions`](../../../tests/test_tuning_capture.py#L108)
- [`test_failure_and_contradictory_duplicate_do_not_leave_bad_evidence`](../../../tests/test_tuning_capture.py#L155)
- [`test_cancel_while_planning_cannot_deliver_a_trial`](../../../tests/test_tuning_capture.py#L250)
- [`test_aggregate_quota_reserves_inputs_and_releases_a_rejected_answer`](../../../tests/test_tuning_capture.py#L431)
- [`test_native_impact_receives_only_fresh_families_and_can_veto_a_fast_replay`](../../../tests/test_tuning_capture.py#L383)

### D-10

**Connect an independently implemented operation**

Send only a typed configuration and one input to a registered operation. Validate replies and qualify against host-owned criteria. Demonstrate outside Python.

The JavaScript demonstration saved 84 bytes per synthetic log. The host owns transport authority, timeouts, disclosure and independent scoring. Matching a request hash does not authenticate a service.

Related work includes B36, B46.

- [`prepare_operation`](../../../src/librsi/tuning/operation.py#L114)
- [`tuning-operation.md`](../../../docs/tuning-operation.md)
- [`operation_tuning.py`](../../../examples/operation_tuning.py)
- [`test_workspace_ranking_delivers_only_the_validated_point_and_a_fresh_input`](../../../tests/test_tuning_operation.py#L48)
- [`test_request_digest_refuses_a_crossed_reply_before_the_judge_sees_it`](../../../tests/test_tuning_operation.py#L138)
- [`test_verification_charges_fixed_control_and_preserves_hidden_panels`](../../../tests/test_tuning_operation.py#L250)
- [`test_fixed_javascript_encoder_qualifies_after_independent_round_trip`](../../../tests/test_tuning_operation.py#L298)

### D-11

**Pick a comparison directly from a workload profile**

Prioritize registered, affordable targets by self time and block selection from another inventory or a poorly covered workload.

By default at least half of all observed self time must map to the inspected application. Shares describe the observed window and cannot predict gains.

Related work includes B36, B46.

- [`ProfileReport.rank`](../../../src/librsi/tuning/profiling.py#L228)
- [`select`](../../../src/librsi/tuning/selection.py#L26)
- [`tuning-profile.md`](../../../docs/tuning-profile.md)
- [`test_choose_measured_profile_under_budget_before_running`](../../../tests/test_tuning_profile.py#L405)
- [`test_profile_selection_requires_the_same_source_inventory`](../../../tests/test_tuning_profile.py#L425)
- [`test_coverage_uses_all_frames_and_rejects_malformed_profile_totals`](../../../tests/test_tuning_profile.py#L453)

### E-12

**Repeat the seven application protocols**

Compare the candidate against the exact prior distribution and independently reconcile all receipts, endpoints, misses, recovery and native effects.

All 9,987 attempts on 22ee979 reconciled. Four primary benefits, six practically equivalent results and eight inconclusive results. The same public input panels support regression checks only.

Related work includes DSC-082, DSC-084.

- [`repeat-domains.md`](../../../docs/implementation/audit/repeat-domains.md)
- [`domains-22ee979.zip`](../../../docs/implementation/audit/evidence/domains-22ee979.zip)
- [`domains-22ee979.json`](../../../docs/implementation/audit/evidence/domains-22ee979.json)
- [`measure`](../../../docs/implementation/audit/repeat_domains.py#L487)
- [`reconcile`](../../../docs/implementation/audit/repeat_domains.py#L440)
- [`reconcile`](../../../docs/implementation/audit/replay_study.py#L245)
- [`test_registered_arms_and_original_labels_reconcile`](../../../tests/test_audit_replay_study.py#L14)
- [`test_missing_domain_or_rewritten_result_does_not_replay`](../../../tests/test_audit_replay_study.py#L40)

### H-33

**Avoid repeated serialization of unchanged evidence**

Validate unchanged durable checkpoints across rollback, replay and historical consumers. Measure cost against the same work without caching.

Two order-reversed pairs at 300 cases per split averaged 2,488 to 992 ms CPU with identical persisted format. Logical body writes remained quadratic. The timing predates dispatch reservation.

Related work includes AUD-009, ADP-014.

- [`Journal._body`](../../../src/librsi/autonomous/journal.py#L404)
- [`EvidenceLedger._checkpoint_revision`](../../../src/librsi/experimental/evidence.py#L68)
- [`journal.py`](../../../benchmarks/journal.py)
- [`journal.md`](../../../docs/journal.md)
- [`test_large_checkpoints_preserve_every_legacy_byte_and_refresh_evidence`](../../../tests/test_journal_checkpoints.py#L49)
- [`test_large_interruption_resumes_across_writers`](../../../tests/test_journal_checkpoints.py#L86)
- [`test_large_interrupted_evidence_is_verified_before_reuse`](../../../tests/test_journal_checkpoints.py#L101)
- [`test_large_checkpoint_failure_rolls_back_sample_and_retains_attempt`](../../../tests/test_journal_checkpoints.py#L116)
- [`journal-cache.json`](../../../docs/implementation/audit/evidence/journal-cache.json)

### H-34

**Account for dispatch before abrupt process failure**

End a process between sample dispatch and result commit. Fail closed when callback cost is unknown. Never exceed the authorized budget on recovery.

A trusted host must recover missing invoices. An upgrade cannot reconstruct earlier unmarked attempts. See H-40 for selector and monitoring protocols.

Related work includes ECO-001, ADP-014.

- [`Journal.issue`](../../../src/librsi/autonomous/journal.py#L592)
- [`RSI.reconcile_measurement`](../../../src/librsi/autonomous/client.py#L402)
- [`test_hard_exit_requires_exact_receipt_and_new_paid_attempt`](../../../tests/test_measurement_issuance.py#L89)
- [`test_hard_exit_cannot_renew_exhausted_compute`](../../../tests/test_measurement_issuance.py#L136)
- [`test_hard_exit_after_commit_replays_without_renewing_attempt`](../../../tests/test_measurement_issuance.py#L152)
- [`test_reconciliation_records_actual_overrun_and_revokes_authority`](../../../tests/test_measurement_issuance.py#L161)
- [`test_reconciliation_cannot_restore_stale_authority`](../../../tests/test_measurement_issuance.py#L182)
- [`test_issue_failure_prevents_execution_and_releases_unused_charge`](../../../tests/test_measurement_issuance.py#L201)
- [`journal.md`](../../../docs/journal.md)
- [`journal-issuance.json`](../../../docs/implementation/audit/evidence/journal-issuance.json)

### H-35

**Preserve strict economic comparisons at break-even**

Test exact ties, large offsets, grouped outcomes and hard limits. Block recommendations when a rounded comparison would turn a loss into a gain.

Decision thresholds use decimal settlement and retained ratios when needed. Student quantiles are approximate and the evidence still depends on accurate inputs and independent groups.

Related work includes E2E-009, AUD-011, B48.

- [`assess_reuse`](../../../src/librsi/reuse.py#L170)
- [`analysis.py`](../../../benchmarks/recursion/analysis.py)
- [`reuse.md`](../../../docs/reuse.md)
- [`test_decimal_ties_cannot_clear_the_nominal_or_stress_margin`](../../../tests/test_reuse_decision.py#L109)
- [`test_large_common_invoice_preserves_integer_receipts_and_small_real_advantages`](../../../tests/test_reuse_decision.py#L137)
- [`test_v1_reporting_is_limited_to_the_exact_archive`](../../../tests/test_audit_reuse.py#L123)
- [`test_measured_recursion_pays_for_attempts_and_reports_all_32_controls`](../../../tests/test_audit_reuse.py#L92)
- [`Objective.compare`](../../../src/librsi/objectives.py#L276)
- [`ImpactPolicy._project`](../../../src/librsi/autonomous/impact.py#L131)
- [`Ledger._invoice_snapshot`](../../../src/librsi/resources/ledger.py#L198)
- [`test_true_group_difference_controls_the_net_decision_at_large_offsets`](../../../tests/test_impact_precision.py#L24)
- [`test_single_unit_violation_survives_native_measurement_and_custom_scoring`](../../../tests/test_impact_precision.py#L53)
- [`test_exact_break_even_cannot_be_rounded_into_a_positive_recommendation`](../../../tests/test_impact_precision.py#L86)
- [`test_centering_preserves_group_variation_and_adjusted_student_uncertainty`](../../../tests/test_impact_precision.py#L119)
- [`test_reopened_review_keeps_sub_ulp_charges_and_the_interrupted_call`](../../../tests/test_impact_precision.py#L138)
- [`test_extreme_measurements_are_either_finite_or_refused_before_reporting`](../../../tests/test_impact_precision.py#L183)
- [`tuning-impact.md`](../../../docs/tuning-impact.md)

### H-36

**Carry calibrated custom fits into native evaluation**

Run a supplied solver through development, qualification and reuse by an evaluator. Recheck the exposure, solver and challenger identities.

Old custom reports lack the solver seal. Requalify custom fits before binding them. Default report format is unchanged.

Related work includes DEP-008, EVA-009.

- [`EvaluatorResult._require_plan`](../../../src/librsi/evaluators.py#L235)
- [`CalibratedEvaluator`](../../../src/librsi/autonomous/calibration.py#L18)
- [`test_versioned_fitted_proxy_guides_development_only`](../../../tests/test_fitter_and_replication.py#L33)
- [`test_fitter_binding_rejects_stale_exposures_and_substituted_solver`](../../../tests/test_fitter_and_replication.py#L63)
- [`computation-review.md`](../../../docs/computation-review.md)
- [`ScorerPreparation`](../../../src/librsi/sessions/studies.py#L478)
- [`_restore_report`](../../../src/librsi/sessions/studies.py#L432)
- [`test_registered_solver_survives_process_restart_and_rejects_rebinding`](../../../tests/test_fitter_and_replication.py#L126)

### H-37

**Prevent trivial aliases from counting as replication**

Treat repeated direct, bound, callable and partial references to one implementation as one source. Preserve distinct configured methods.

Code identity is insufficient to establish independent evidence.

Related work includes EXP-016.

- [`_executor_key`](../../../src/librsi/experimental/design.py#L273)
- [`test_replication_rejects_transparent_aliases_but_accepts_different_runners`](../../../tests/test_fitter_and_replication.py#L165)
- [`experimental-design.md`](../../../docs/experimental-design.md)

### H-38

**Decline a search observation after branch cancellation**

Check the billed branch when sequential, parallel and delayed observations return. Reject late data before learning and preserve charges.

A running callback must return or cooperate before search can settle.

Related work includes SRC-008, ECO-010.

- [`SearchSession._completed`](../../../src/librsi/search/engine.py#L314)
- [`search.md`](../../../docs/search.md)
- [`test_final_score_from_a_stopped_strategy_is_neither_applied_nor_saved`](../../../tests/test_search_branch_completion.py#L20)
- [`test_manual_tell_after_parent_cancellation_does_not_update_portfolio`](../../../tests/test_search_branch_completion.py#L67)
- [`test_previously_saved_peer_answer_survives_later_branch_cancellation`](../../../tests/test_search_branch_completion.py#L80)

### H-39

**Avoid repeated writes of immutable split identities**

Offer compact checkpoints while preserving exact request and exposure checks on resume. Exercise legacy replay and interrupted mixed-version readers. Measure writes, time and memory.

For 300 cases per split, compact mode reduced committed body bytes from 299.62 to 8.98 MB with the same 2,408 saves. CPU rose slightly for 128 cases per split. Upgrade all readers before using unfinished compact runs.

Related work includes ADP-014, AUD-009.

- [`Journal._body`](../../../src/librsi/autonomous/journal.py#L404)
- [`RSI.open`](../../../src/librsi/autonomous/client.py#L89)
- [`test_mixed_checkpoint_writers_verify_each_root_and_publish_full_evidence`](../../../tests/test_compact_checkpoints.py#L46)
- [`test_compact_checkpoint_rejects_inconsistent_evidence_before_more_work`](../../../tests/test_compact_checkpoints.py#L86)
- [`test_compact_preserves_older_split_descriptors_absent_from_request`](../../../tests/test_compact_checkpoints.py#L116)
- [`test_compact_crash_validates_nested_bill_and_settles_with_default_reader`](../../../tests/test_compact_checkpoints.py#L133)
- [`test_compact_is_explicit_and_reduces_logical_bytes`](../../../tests/test_compact_checkpoints.py#L170)
- [`journal.md`](../../../docs/journal.md)
- [`journal.py`](../../../benchmarks/journal.py)
- [`journal-compact.json`](../../../docs/implementation/audit/evidence/journal-compact.json)
- [`journal_memory.py`](../../../docs/implementation/audit/journal_memory.py)
- [`journal-memory.json`](../../../docs/implementation/audit/evidence/journal-memory.json)

### E-13

**Bound the value of selector research for checkpoint recovery**

Price a minimum research invoice against an optimistic ceiling available from all legal intervals. Compare frozen direct choices with fair reinvestment under normal and adverse faults.

Across 2,240 invocations, the optimistic bound rules out a strict expected advantage over fixed 32 before 12,400 ordinary uses. Frequent interruptions leave 2,048 uses unresolved. No learner gain follows.

Related work includes E2E-009.

- [`checkpoint-ceiling.md`](../../../docs/implementation/audit/checkpoint-ceiling.md)
- [`ceiling.py`](../../../benchmarks/recursion/ceiling.py)
- [`test_closed_form_matches_every_practice_fault_draw_and_its_exact_probability`](../../../tests/test_recursion_ceiling.py#L20)
- [`test_incremental_cost_floor_and_strict_crossover`](../../../tests/test_recursion_ceiling.py#L50)
- [`test_practice_archive_rechecks_without_running_the_processor`](../../../tests/test_recursion_ceiling.py#L72)
- [`checkpoint-results.md`](../../../docs/implementation/audit/checkpoint-results.md)
- [`_summary`](../../../benchmarks/recursion/ceiling.py#L187)
- [`recheck`](../../../docs/implementation/audit/recheck_ceiling.py#L219)
- [`checkpoint-ceiling.json.gz`](../../../docs/implementation/audit/evidence/checkpoint-ceiling.json.gz)
- [`checkpoint-report.json`](../../../docs/implementation/audit/evidence/checkpoint-report.json)

### R-09

**Recover the adaptive implementation and package history**

Replay the preserved dependencies and five study inventories. Verify the handoff and rebuild the original wheel, installed examples, source archive and tracker identities where possible.

Recovered the exact historical wheel and integrated dashboard. The original compressed source archive and earlier generator remain missing. This qualifies historical identities only.

Related work includes ADP-019, ADP-020.

- [`retained`](../../../docs/implementation/audit/recheck_adaptive.py#L109)
- [`recover`](../../../docs/implementation/audit/recheck_adaptive.py#L314)
- [`adaptive-history.md`](../../../docs/implementation/audit/adaptive-history.md)
- [`adaptive-history.json`](../../../docs/implementation/audit/evidence/adaptive-history.json)
- [`test_preserved_tasks_dependencies_and_five_study_archives`](../../../tests/test_audit_adaptive_history.py#L14)
- [`test_report_separates_the_two_releases_and_archive_mismatch`](../../../tests/test_audit_adaptive_history.py#L33)
- [`test_recovery_rejects_substituted_handoff_and_changed_patch_context`](../../../tests/test_audit_adaptive_history.py#L54)
- [`test_consumer_must_match_both_installed_source_and_examples`](../../../tests/test_audit_adaptive_history.py#L73)

### H-40

**Settle interrupted monitoring and selector spending**

Recover a hard exit after authorizing a monitor observation, selector trial and contextual search. Require a receipt for missing bills. Retain actual overruns without renewing authority.

Paid monitor and selector operations are fenced across hard exits. Older unmarked interruptions and any unreported host charges need independent receipts.

Related work includes ECO-001, ADP-014.

- [`RSI.reconcile_monitoring`](../../../src/librsi/autonomous/client.py#L422)
- [`MonitoringJournal.reconcile`](../../../src/librsi/autonomous/monitoring_journal.py#L54)
- [`reconcile`](../../../src/librsi/autonomous/adaptation.py#L443)
- [`_selector`](../../../src/librsi/autonomous/engine.py#L48)
- [`test_hard_exit_blocks_unpaid_retries_across_native_callbacks`](../../../tests/test_callback_issuance.py#L120)
- [`test_monitoring_receipt_retains_charge_and_permits_funded_retry`](../../../tests/test_callback_issuance.py#L162)
- [`test_legacy_contextual_receipt_includes_unknown_native_charge`](../../../tests/test_callback_issuance.py#L186)
- [`test_reconciled_selector_keeps_its_charge_and_abandons_interrupted_panel`](../../../tests/test_callback_issuance.py#L213)
- [`test_contextual_overrun_revokes_authority_and_preserves_actual_bill`](../../../tests/test_callback_issuance.py#L233)
- [`journal.md`](../../../docs/journal.md)

### H-41

**Count independent support across knowledge records**

Traverse evidence cited through previous findings and prevent common observations from buying extra replications. Check withdrawals and preserve independent outcomes.

Typed support is traced across visible discoveries. Opaque imports and undisclosed correlations still need host review. Legacy transfer rows expose only whole-case digests.

Related work includes KNW-004, KNW-007, KNW-008, KNW-010, KNW-014.

- [`DiscoveryLibrary._replication`](../../../src/librsi/discovery/library.py#L307)
- [`_claim_evidence`](../../../src/librsi/discovery/retrieval.py#L81)
- [`DiscoveryLibrary.test_transfer`](../../../src/librsi/discovery/library.py#L372)
- [`test_replicas_cannot_restate_their_source_or_a_withdrawn_peer`](../../../tests/test_discovery_support.py#L38)
- [`test_visible_imports_and_active_peers_retain_their_shared_evidence`](../../../tests/test_discovery_support.py#L77)
- [`test_consolidation_counts_support_once_including_the_rest_of_an_overlapping_row`](../../../tests/test_discovery_support.py#L95)
- [`test_evidence_walk_handles_deep_and_cyclic_links_without_recursion`](../../../tests/test_discovery_support.py#L110)
- [`test_transfer_rejects_known_case_reuse_before_spending_and_can_retry_a_failed_call`](../../../tests/test_discovery_support.py#L119)
- [`test_old_measurements_with_the_same_case_digest_do_not_buy_extra_evidence`](../../../tests/test_discovery_support.py#L160)
- [`discovery.md`](../../../docs/discovery.md)

### R-10

**Make current source releases repeatable**

Build twice, compare all source payloads, normalize variable archive metadata in a separate artifact and rebuild the wheel from it. Keep upstream build products unchanged.

57a8392, 6dd322a and 22ee979 reproduced with umask 022. Toolchain, zlib, epoch and file modes matter. The earlier historical archive remains unavailable.

Related work includes REV-4, ADP-020.

- [`normalize`](../../../tools/reproducible_sdist.py#L123)
- [`reproducible-builds.md`](../../../docs/reproducible-builds.md)
- [`test_independent_archive_builds_have_identical_bytes_and_preserve_payloads`](../../../tests/test_reproducible_sdist.py#L73)
- [`test_reject_unsafe_or_ambiguous_members_before_publishing`](../../../tests/test_reproducible_sdist.py#L113)
- [`test_require_consistent_filename_project_and_package_identities`](../../../tests/test_reproducible_sdist.py#L143)
- [`test_check_gzip_footer_and_trailing_tar_data_and_refuse_overwrite`](../../../tests/test_reproducible_sdist.py#L163)
- [`test_require_one_explicit_epoch`](../../../tests/test_reproducible_sdist.py#L185)
- [`build.md`](../../../docs/implementation/audit/build.md)

### H-42

**Recheck authority through the final Exchange refresh**

Cancel or revoke while a final source refresh is returning. Reject stale retention, approval or trial state and prevent cached replay from restoring a missing grant.

Final reads and grant transactions check local authority. A remote change can still occur between renewals, and running host code remains cooperative.

Related work includes EX-5, T-08, T-09.

- [`Agent._finish`](../../../src/librsi/exchange/recipient/workflow.py#L709)
- [`Recipient.approve`](../../../src/librsi/exchange/bridge.py#L634)
- [`Recipient.review`](../../../src/librsi/exchange/bridge.py#L608)
- [`test_cancellation_during_final_refresh_cannot_authorize_advice`](../../../tests/test_exchange_live_revocation.py#L180)
- [`test_monitor_cannot_outlive_earlier_advice_approval_at_refresh`](../../../tests/test_exchange_live_revocation.py#L225)
- [`test_monitor_replay_checks_withdrawal_after_refresh`](../../../tests/test_exchange_live_revocation.py#L249)
- [`test_review_sees_local_revocation_committed_during_registry_lookup`](../../../tests/test_exchange_live_revocation.py#L266)
- [`test_replay_does_not_recreate_missing_trial_authority`](../../../tests/test_exchange_live_revocation.py#L277)
- [`test_local_veto_arriving_during_registry_refresh_blocks_authority`](../../../tests/test_exchange_live_revocation.py#L295)
- [`test_pending_monitor_blocks_an_in_flight_advice_renewal`](../../../tests/test_exchange_live_revocation.py#L325)
- [`test_withdrawal_on_final_observation_retains_costs_and_vetoes_transfer`](../../../tests/test_exchange_live_revocation.py#L355)
- [`exchange-recipient.md`](../../../docs/exchange-recipient.md)

### R-11

**Navigate remaining work and inspect each evidence claim**

Keep full labels visible and make local tasks, externally blocked work, dependencies and historical references distinguishable in the offline graph. Check mobile and desktop interaction.

Offline interaction checked at 390 and 1,410 pixels. Only the listed historical tests have archived observations. Source links need network access.

Related work includes DSC-090, EXT-032.

- [`graph.in.html`](../../../docs/implementation/audit/graph.in.html)
- [`inspect`](../../../docs/implementation/audit/verify_graph.py#L14)
- [`frontier`](../../../docs/implementation/audit/plan.py#L209)
- [`test_frontier_separates_actionable_work_from_independent_decisions`](../../../tests/test_audit_plan.py#L128)

### R-12

**Bind focused checks and measured outcomes to a candidate**

Record exact selected tests, observations, archive digests and implementation revision. Detect missing or substituted evidence and unsupported status upgrades. Keep previous and current executions separate.

39 exact cases from 25 selected functions on 267148e. Keep the first 32-case build and both rejected attempts separate. No full regression or coverage claim.

Related work includes DSC-090, EXT-032, REV-4.

- [`archive_check`](../../../docs/implementation/audit/observe.py#L154)
- [`verify_phases`](../../../docs/implementation/audit/observe.py#L254)
- [`test_expected_failure_deselection_and_unexpected_phase_do_not_count`](../../../tests/test_audit_observe.py#L37)
- [`test_pinned_observation_separates_input_drift_from_a_forged_pass`](../../../tests/test_audit_observe.py#L62)
- [`test_candidate_sources_and_installed_bytes_must_match`](../../../tests/test_audit_observe.py#L96)
- [`observations.md`](../../../docs/implementation/audit/observations.md)
- [`focused-22ee979.json`](../../../docs/implementation/audit/evidence/focused-22ee979.json)
- [`installed_record`](../../../docs/implementation/audit/plan.py#L233)
- [`test_same_count_with_an_unreviewed_parameter_is_rejected_before_execution`](../../../tests/test_audit_observe.py#L131)
- [`test_installed_observations_resolve_to_exact_parameter_variants`](../../../tests/test_audit_plan.py#L171)
- [`focused-267148e.json`](../../../docs/implementation/audit/evidence/focused-267148e.json)

### D-12

**Find and investigate controls in trusted workflows**

Identify tunable controls among allowed host functions and choose an affordable measured lead. Keep observation, replay and scoring separate, refuse ambiguous samples and preserve an independent check.

CPython monitoring observes explicitly approved, synchronous module-level code. Check the replay budget after selecting examples. Separate populations, trusted controls and independent correctness checks remain host responsibilities.

Related work includes B36, B46.

- [`scout`](../../../src/librsi/tuning/scouting.py#L162)
- [`collect`](../../../src/librsi/tuning/_collection.py#L121)
- [`Capture.collect`](../../../src/librsi/tuning/capturing.py#L358)
- [`run.py`](../../../examples/stockroom/run.py)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`test_rank_collect_then_qualify_a_fresh_workflow`](../../../tests/test_tuning_scout.py#L65)
- [`test_coverage_and_eligibility_fail_closed_before_execution`](../../../tests/test_tuning_scout.py#L101)
- [`test_permission_to_observe_never_approves_replay_or_expands_the_budget`](../../../tests/test_tuning_scout.py#L132)
- [`test_capture_thread_depth_drops_and_cleanup`](../../../tests/test_tuning_scout.py#L147)
- [`test_ambiguous_alias_never_supplies_examples_or_breaks_workload`](../../../tests/test_tuning_scout.py#L179)
- [`test_workload_cancellation_and_exception_keep_the_original_callable`](../../../tests/test_tuning_scout.py#L195)
- [`test_disabling_local_events_cannot_silently_truncate_evidence`](../../../tests/test_tuning_scout.py#L373)
- [`test_frame_access_refusal_never_changes_the_workload`](../../../tests/test_tuning_scout.py#L389)
- [`test_scout_limits_a_measured_shortlist_and_preserves_provenance`](../../../tests/test_tuning_scout.py#L407)
- [`test_stockroom_oracle_checks_multiplicity_absence_and_order`](../../../tests/test_tuning_scout.py#L436)

### R-13

**Freeze the candidate and compare independent builds**

Bind a clean public Git tree to repeatable source and wheel digests before running independent experiments, registrations and smoke tests. Verify public package boundaries.

Two independent exports, both direct wheels, both rebuilt wheels and both normalized archives agreed at 22ee979 and again at 267148e. Only unnormalized tar metadata differed within each pair.

Related work includes REV-4, DSC-089.

- [`build.md`](../../../docs/implementation/audit/build.md)
- [`build-22ee979.json`](../../../docs/implementation/audit/evidence/build-22ee979.json)
- [`assemble`](../../../docs/implementation/audit/candidate.py#L271)
- [`rebuild.sh`](../../../docs/implementation/audit/rebuild.sh)
- [`test_record_binds_sources_generated_members_and_both_wheels`](../../../tests/test_audit_candidate.py#L15)
- [`test_one_replaced_member_cannot_pass_as_an_independent_rebuild`](../../../tests/test_audit_candidate.py#L69)
- [`build-267148e.json`](../../../docs/implementation/audit/evidence/build-267148e.json)

### H-43

**Reserve independent local transfer work across writers**

Prevent two SQLite-backed reviewers of the same procedure and context from paying simultaneously for overlapping local cases. Release on failure without holding the state store during callbacks.

A sidecar lease coordinates native SQLite writers per context and procedure. Custom stores, direct writes, imports and external invoices after a crash remain host responsibilities.

Related work includes KNW-014.

- [`SQLiteKnowledgeStore._replication_owner`](../../../src/librsi/sqlite_knowledge.py#L77)
- [`DiscoveryLibrary._owner`](../../../src/librsi/discovery/library.py#L302)
- [`test_transfer_checks_and_publishes_under_one_scoped_owner`](../../../tests/test_discovery_support.py#L187)
- [`test_custom_store_keeps_its_own_coordination`](../../../tests/test_discovery_support.py#L246)
- [`discovery.md`](../../../docs/discovery.md)

### H-44

**Stop catalog replication when authority ends**

Withdraw a source or refuse measurement during a running comparison. Prevent further callbacks, preserve reservations and withhold eligibility.

A restricted panel retains its reserved bill and discards its effects. The host must stop in-flight work. The next invocation is blocked after detected withdrawal, refusal or lost issuer access.

Related work includes DSC-056, DSC-057.

- [`Catalog.replicate`](../../../src/librsi/discovery/knowledge.py#L568)
- [`test_source_withdrawal_during_transfer_blocks_the_next_arm_and_late_result`](../../../tests/test_dsc_transfer_authority.py#L31)
- [`test_permission_refusal_is_terminal_but_an_ordinary_failure_is_local`](../../../tests/test_dsc_transfer_authority.py#L70)
- [`test_issuer_permission_loss_during_first_arm_stops_imported_transfer`](../../../tests/test_dsc_transfer_authority.py#L111)
- [`discovery.md`](../../../docs/discovery.md)

### A-07

**Inspect assertion locations behind each reference**

Resolve every named check in individual reviews and work evidence to source lines. Reject absent, empty and ambiguous test bodies. Label delegation and distinguish source inspection from observation.

A static match cannot show that a branch ran or that the check measures a useful outcome.

Related work includes DSC-090.

- [`inspect`](../../../docs/implementation/audit/assertion_sites.py#L261)
- [`verify_graph.py`](../../../docs/implementation/audit/verify_graph.py)
- [`test_check_locations_cover_each_cited_test_including_delegated_cases`](../../../tests/test_audit_plan.py#L146)
- [`test_rechecks_current_bytes_and_rejects_bare_or_disappeared_tests`](../../../tests/test_audit_assertion_sites.py#L49)
- [`test_only_verified_scenario_helpers_supply_wrapper_ranges`](../../../tests/test_audit_assertion_sites.py#L89)
- [`_local_async`](../../../docs/implementation/audit/assertion_sites.py#L151)
- [`test_only_an_immediately_run_local_coroutine_contributes_checks`](../../../tests/test_audit_assertion_sites.py#L126)

### H-45

**Keep profiling and control discovery fresh across interpreter versions**

Compare loaded and declared choices before replay, clear abandoned callbacks without disturbing another profiler and compile each module at most once per matching pass.

The focused cases ran on CPython 3.12.14, 3.13.5 and 3.14.10. In a local 27,940-byte module with 64 approved functions, full-length compile or parse events went from 262 to 10. A deferred Python 3.14 declaration can hide an in-place edit to a cached annotation dictionary. Use a stable trusted application and review the frozen options.

Related work includes DSC-089.

- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`_checked_controls`](../../../src/librsi/tuning/scouting.py#L36)
- [`_monitor`](../../../src/librsi/tuning/profiling.py#L90)
- [`test_scout_rejects_stale_literal_choices_before_the_replay`](../../../tests/test_tuning_scout.py#L234)
- [`test_scout_checks_literal_controls_without_evaluating_other_annotations`](../../../tests/test_tuning_scout.py#L243)
- [`test_scout_compiles_each_module_once_per_inventory_and_rechecks_defaults`](../../../tests/test_tuning_scout.py#L267)
- [`test_abandoned_profiler_slot_releases_callbacks_and_allows_retry`](../../../tests/test_tuning_scout.py#L300)
- [`test_collection_cleanup_leaves_new_profiler_owner_in_place`](../../../tests/test_tuning_scout.py#L329)

### D-13

**Find substitutes for functions without tuning parameters**

Accept explicit alternative implementations or infer a shortlist among approved functions with equivalent supported regression panels. Keep the profiler, capture, budget, fresh input, answer and verification gates.

Requires an explicitly trusted caller and stable application. Matching tests authorize no replay, deployment or general equivalence claim. The image demo compares exact integer distances with an independent oracle on a small public panel.

Related work includes DSC-089.

- [`match`](../../../src/librsi/tuning/_peers.py#L52)
- [`scout`](../../../src/librsi/tuning/scouting.py#L162)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`main`](../../../examples/digit_search/lookup.py#L66)
- [`test_matching_assertions_shortlist_without_running_a_substitute`](../../../tests/test_tuning_substitutes.py#L75)
- [`test_permission_budget_and_fresh_answers_still_govern_an_inferred_comparison`](../../../tests/test_tuning_substitutes.py#L113)
- [`test_distinct_supported_tests_and_consistent_evidence_required`](../../../tests/test_tuning_substitutes.py#L142)
- [`test_reject_stale_substitute_and_project_inputs_in_fresh_panel`](../../../tests/test_tuning_substitutes.py#L159)
- [`test_explicit_alternative_capture_keeps_real_method_argument`](../../../tests/test_tuning_substitutes.py#L178)
- [`test_image_search_oracle_matches_every_request_and_breaks_ties_in_order`](../../../tests/test_tuning_substitutes.py#L195)

### E-14

**Screen the best possible return before spending**

Account for fixed and recurring costs and all direct controls including doing nothing. Derive the common interval of possible improvement with exact arithmetic. Permit a preflight to veto a matched pilot, never to establish benefit.

Only defensible stationary input bounds support an impossibility result. The checker reproduces all 32 checkpoint margins and 16 thresholds. An open window still requires a fresh matched experiment.

Related work includes E2E-009.

- [`screen_reuse`](../../../src/librsi/_reuse_ceiling.py#L109)
- [`assess_reuse`](../../../src/librsi/reuse.py#L170)
- [`reuse.md`](../../../docs/reuse.md)
- [`test_checkpoint_receipts_reproduce_all_thresholds_and_net_bounds_without_a_workload`](../../../tests/test_reuse_ceiling.py#L21)
- [`test_money_ties_large_integers_and_no_change_are_strict`](../../../tests/test_reuse_ceiling.py#L53)
- [`test_all_alternatives_share_a_single_strict_integer_window`](../../../tests/test_reuse_ceiling.py#L79)
- [`test_ceiling_vetoes_conflicts_but_never_upgrades_pilot_support`](../../../tests/test_reuse_ceiling.py#L160)
- [`test_pilot_binding_rejects_unrelated_or_changed_preflight`](../../../tests/test_reuse_ceiling.py#L184)

### E-15

**Specify order-aware direct controls for the 512-use result**

Fix the policies, complete panel, paired contrasts, cost model and evidentiary limits before calculating new policy totals.

Secondary analysis. The headline result and catalog structure are already public.

Related work includes E2E-009.

- [`direct-controls.md`](../../../docs/implementation/audit/direct-controls.md)

### E-16

**Test whether the long-horizon result beats simpler policies**

Verify every recorded target action and charge, price the four frozen controls, retain 32 effects and require simultaneous support over every alternative.

Reconstructed controls on 256 historical streams. The positive result against adaptive search failed to hold against simple ordering rules. No new population, hardware price or independent replication.

Related work includes E2E-009.

- [`direct-results.md`](../../../docs/implementation/audit/direct-results.md)
- [`block`](../../../docs/implementation/audit/direct_controls.py#L177)
- [`direct-controls.json`](../../../docs/implementation/audit/evidence/direct-controls.json)
- [`direct-controls.json.gz`](../../../docs/implementation/audit/evidence/direct-controls.json.gz)
- [`test_responsive_policy_only_needs_observed_probes_and_stops_at_its_budget`](../../../tests/test_audit_direct_controls.py#L18)
- [`test_observed_action_failure_budget_and_stage_receipts_cannot_be_substituted`](../../../tests/test_audit_direct_controls.py#L28)
- [`test_every_paired_effect_and_volume_uses_an_independent_stream`](../../../tests/test_audit_direct_controls.py#L48)
- [`test_new_actions_agree_with_the_original_task_implementation_for_all_streams`](../../../tests/test_audit_direct_controls.py#L92)

### H-46

**Challenge contextual proposals against direct policies before use**

Opt into paid direct arms, declare the full quote in advance, reject a development tie, require adjusted wins against all controls twice, and check repayment against actual charges. Preserve prior default behavior and profile recovery.

The controls compare per-task caps. A full lifetime claim also requires including direct reinvestment of saved setup expenditure and all unpriced costs. No authorization to deploy or general gain is implied.

Related work includes E2E-009.

- [`contextual-recursion.md`](../../../docs/contextual-recursion.md)
- [`evaluate_direct`](../../../src/librsi/recursion.py#L369)
- [`optimize_contextual`](../../../src/librsi/contextual.py#L457)
- [`OrderedProbe`](../../../src/librsi/search/strategies.py#L35)
- [`ContextualPolicy`](../../../src/librsi/autonomous/adaptation.py#L35)
- [`test_ordered_probe_follows_the_stronger_end_without_reading_hidden_options`](../../../tests/test_contextual_controls.py#L22)
- [`test_direct_control_stops_after_development_without_reopening_the_panel`](../../../tests/test_contextual_controls.py#L45)
- [`test_protected_control_can_veto_a_positive_incumbent_contrast`](../../../tests/test_contextual_controls.py#L74)
- [`test_unrecovered_comparison_cost_cannot_be_hidden_by_optimistic_history`](../../../tests/test_contextual_controls.py#L102)
- [`test_direct_controls_require_a_supported_task_and_honor_cancellation`](../../../tests/test_contextual_controls.py#L131)
- [`test_direct_veto_and_committed_invoice_survive_profile_reopen`](../../../tests/test_contextual_controls.py#L153)
- [`test_interrupted_direct_attempt_is_billed_without_opening_later_stages`](../../../tests/test_contextual_controls.py#L191)
- [`test_direct_method_respects_excluded_points_and_hard_constraints`](../../../tests/test_contextual_controls.py#L216)

### E-17

**Reconstruct the recursive workload's missing prediction labels**

Rebuild the UCI streams and independently check the two probes, proposed change, fallback and downstream digit in each generation. Keep original and recomputed labels separate.

Both builds agree for 7,152 reconstructed generations each. The same 2,384 streams were reused. Derived predictions are distinct from independent observations.

Related work includes DSC-082, DSC-084, E2E-009.

- [`labels`](../../../docs/implementation/audit/replay_study.py#L197)
- [`outcomes`](../../../docs/implementation/audit/replay_study.py#L160)
- [`digits-22ee979.json.gz`](../../../docs/implementation/audit/evidence/digits-22ee979.json.gz)
- [`test_scalar_replay_requires_real_gate_and_retained_answer`](../../../tests/test_audit_replay_study.py#L59)
- [`test_all_reconstructed_generation_records_have_observation_keys`](../../../tests/test_audit_replay_study.py#L86)
- [`digits-267148e.json.gz`](../../../docs/implementation/audit/evidence/digits-267148e.json.gz)

### H-47

**Reduce retry work on completed sessions**

Retain both validated account reads, refreshed receipts and unchanged bills. Eliminate the unused deep copy. Exercise stopped, running, mismatched and altered records.

One fewer detached history for a stopped retry. Median CPU on 32 later retries fell from 29.96 to 23.92 ms on one machine across four fresh processes per build. First calls are sensitive to garbage collection.

Related work includes REV-3, EXT-032.

- [`Sessions.start`](../../../src/librsi/sessions/controller.py#L190)
- [`SessionStore._load_running`](../../../src/librsi/sessions/store.py#L249)
- [`test_stopped_retry_detaches_one_report_and_keeps_the_original_bill`](../../../tests/test_session_retry.py#L16)
- [`test_second_handle_can_cancel_between_validation_and_the_fresh_report`](../../../tests/test_session_retry.py#L104)
- [`test_retry_recovers_an_interruption_before_the_first_dispatch`](../../../tests/test_session_retry.py#L65)
- [`test_stopped_retry_still_checks_the_checkpoint_and_receipt_keys`](../../../tests/test_session_retry.py#L88)
- [`storage-results.md`](../../../docs/implementation/audit/storage-results.md)
- [`summarize`](../../../docs/implementation/audit/profile_modes.py#L139)
- [`profile-modes-267148e.json`](../../../docs/implementation/audit/evidence/profile-modes-267148e.json)
- [`test_reviewed_modes_keep_same_work_and_dispatch_counts`](../../../tests/test_audit_profile_modes.py#L21)
- [`test_weak_sync_missing_observations_or_changed_work_invalidate_a_comparison`](../../../tests/test_audit_profile_modes.py#L32)

### H-48

**Support write-ahead logging on local investigation journals**

Keep durable issuance and outcome commits, serialize configuration changes, verify readers and recover from abrupt exits either side of a result commit.

On local storage, four balanced pairs retained all 1,288 commits. Median startup fell from 2.20 to 1.14 s. Use idle profiles and full backups. Process exit tests cannot establish power-loss safety.

Related work includes REV-3.

- [`journal.md`](../../../docs/journal.md)
- [`RSI.configure_journal`](../../../src/librsi/autonomous/client.py#L100)
- [`_connection`](../../../src/librsi/autonomous/journal.py#L675)
- [`test_mode_is_explicit_persistent_and_limited_to_the_investigation_db`](../../../tests/test_journal_wal.py#L25)
- [`test_mode_changes_reject_active_owners_and_sqlite_transactions`](../../../tests/test_journal_wal.py#L56)
- [`test_wal_snapshot_stays_consistent_during_an_independent_commit`](../../../tests/test_journal_wal.py#L80)
- [`test_process_exit_preserves_issued_and_committed_work_under_wal`](../../../tests/test_journal_wal.py#L181)
- [`test_offline_profile_copy_recovers_outstanding_wal_receipt`](../../../tests/test_journal_wal.py#L118)
- [`test_sqlite_refusing_requested_mode_or_sync_fails_before_work`](../../../tests/test_journal_wal.py#L152)
- [`storage-results.md`](../../../docs/implementation/audit/storage-results.md)
- [`summarize`](../../../docs/implementation/audit/profile_modes.py#L139)
- [`profile-modes-267148e.json`](../../../docs/implementation/audit/evidence/profile-modes-267148e.json)
- [`test_reviewed_modes_keep_same_work_and_dispatch_counts`](../../../tests/test_audit_profile_modes.py#L21)
- [`test_weak_sync_missing_observations_or_changed_work_invalidate_a_comparison`](../../../tests/test_audit_profile_modes.py#L32)

### R-14

**Qualify follow-up storage and replay changes**

Recheck impacted packaging, installed calls, studies and timing comparisons on the final public revision. Keep the initial 22ee979 results.

267148e matched both rebuilds, passed 39 installed cases, five alternate dependency resolutions and reproduced all 18 primary workload classifications. The default full journal spends more elapsed time than f8d87c0. Discovery replay alone also regressed.

Related work includes REV-4, DSC-089, DSC-090.

- [`test_only_pinned_first_build_can_use_the_previous_selection`](../../../tests/test_audit_observe.py#L141)
- [`storage-results.md`](../../../docs/implementation/audit/storage-results.md)
- [`summarize`](../../../docs/implementation/audit/profile_modes.py#L139)
- [`profile-modes-267148e.json`](../../../docs/implementation/audit/evidence/profile-modes-267148e.json)
- [`test_reviewed_modes_keep_same_work_and_dispatch_counts`](../../../tests/test_audit_profile_modes.py#L21)
- [`test_weak_sync_missing_observations_or_changed_work_invalidate_a_comparison`](../../../tests/test_audit_profile_modes.py#L32)
- [`build-267148e.json`](../../../docs/implementation/audit/evidence/build-267148e.json)
- [`examples-267148e.json`](../../../docs/implementation/audit/evidence/examples-267148e.json)
- [`focused-267148e.json`](../../../docs/implementation/audit/evidence/focused-267148e.json)
- [`domains-267148e.json`](../../../docs/implementation/audit/evidence/domains-267148e.json)
- [`exchange-runtime-267148e.json`](../../../docs/implementation/audit/evidence/exchange-runtime-267148e.json)
- [`exchange-times-267148e.json`](../../../docs/implementation/audit/evidence/exchange-times-267148e.json)
- [`ranges-267148e.json`](../../../docs/implementation/audit/evidence/ranges-267148e.json)
- [`discovery-runtime-267148e.json`](../../../docs/implementation/audit/evidence/discovery-runtime-267148e.json)
- [`domains-267148e.zip`](../../../docs/implementation/audit/evidence/domains-267148e.zip)
- [`digits-267148e.json.gz`](../../../docs/implementation/audit/evidence/digits-267148e.json.gz)
- [`test_installed_qualification_preserves_refusals_bills_and_artifacts`](../../../tests/test_audit_installed_candidate.py#L17)
- [`test_installed_timing_and_decision_cannot_be_substituted`](../../../tests/test_audit_installed_candidate.py#L35)

### R-15

**Separate Discovery replay latency from retry costs**

Record first and isolated replays with normal garbage collection, the same callback order, fresh profiles and unchanged results. Preserve adverse timings.

The first replay still cost 25.73 versus 17.84 CPU ms and included a full collection in six of six measured profiles. The median of 48 subsequent reads fell to 14.44 versus 17.80 ms. Collection timing is associated, not causal proof.

Related work includes REV-3.

- [`storage-results.md`](../../../docs/implementation/audit/storage-results.md)
- [`measure`](../../../docs/implementation/audit/replay_cost.py#L139)
- [`replay-cost-267148e.json`](../../../docs/implementation/audit/evidence/replay-cost-267148e.json)
- [`test_first_and_repeated_replays_have_distinct_denominators`](../../../tests/test_audit_replay_cost.py#L11)
- [`test_missing_replay_or_shifted_meter_cannot_improve_a_report`](../../../tests/test_audit_replay_cost.py#L24)

### A-08

**Resolve an installed case for every transfer criterion**

Bind each reviewed ID to one distinct cited function in the installed selection. Check source and wheel identity, phase outcomes and links in the graph.

Local checks include retained measurements and refusal paths. A fresh recipient population and independent semantic review remain external.

Review [all 20 criteria](graph.html#A-08) in this group.

- [`transfer_observe.py`](../../../docs/implementation/audit/transfer_observe.py)
- [`transfer-selection.json`](../../../docs/implementation/audit/transfer-selection.json)
- [`observations.md`](../../../docs/implementation/audit/observations.md)
- [`transfer-checks-267148e.json`](../../../docs/implementation/audit/evidence/transfer-checks-267148e.json)
- [`installed_record`](../../../docs/implementation/audit/plan.py#L233)
- [`verify_graph.py`](../../../docs/implementation/audit/verify_graph.py)
- [`test_exact_transfer_receipt_binds_one_reviewed_case_per_criterion`](../../../tests/test_audit_transfer_observe.py#L14)
- [`test_mismatched_or_incomplete_observation_is_rejected`](../../../tests/test_audit_transfer_observe.py#L29)
- [`test_installed_observations_resolve_to_exact_parameter_variants`](../../../tests/test_audit_plan.py#L171)

### A-09

**Resolve each acceptance review to executed cases and accountable inputs**

Require at least one named passing execution per criterion. Join exact variants to matching commands, revision or base, manifests, reports and outcomes. Expose unobserved citations and changed files.

A successful join establishes traceability only. It leaves both unobserved checks and acceptance clauses beyond those tests open to inspection.

Related work includes DSC-090, EXT-032, REV-4.

- [`reconcile`](../../../docs/implementation/audit/execution.py#L149)
- [`trace`](../../../docs/implementation/audit/execution.py#L217)
- [`executions.md`](../../../docs/implementation/audit/executions.md)
- [`test_every_criterion_resolves_to_a_report_with_exact_executions`](../../../tests/test_audit_execution.py#L16)
- [`test_earlier_failures_and_current_external_status_survive_the_join`](../../../tests/test_audit_execution.py#L78)
- [`test_removing_or_inventing_execution_evidence_fails`](../../../tests/test_audit_execution.py#L107)

### H-49

**Use the review population and exact values to freeze finalists**

Qualify the same eligible finalist when a group supplies more rows or two distinct integer means round to one search score. Preserve hard vetoes, old journal rules and the charge on each attempted case.

This corrects selection among tried configurations. Search heuristics and proposal credit still receive floats. Group definitions and independence require local judgment.

Related work includes EVA-011, SRC-010, EVA-010.

- [`Development`](../../../src/librsi/autonomous/ranking.py#L19)
- [`ordinal`](../../../src/librsi/autonomous/ranking.py#L85)
- [`Objective._rank`](../../../src/librsi/objectives.py#L209)
- [`test_finalist_weights_independent_groups_even_when_large_group_favors_wrong_arm`](../../../tests/test_development_ranking.py#L34)
- [`test_large_integer_tie_survives_optimizer_restart_and_preserves_frontier`](../../../tests/test_development_ranking.py#L98)
- [`test_lost_score_cannot_authorize_fresh_calls_to_reconstruct_a_sealed_trial`](../../../tests/test_development_ranking.py#L128)
- [`test_earlier_admission_keeps_its_original_row_rule`](../../../tests/test_development_ranking.py#L158)
- [`test_exact_order_never_converts_hard_violations_to_eligibility`](../../../tests/test_development_ranking.py#L189)
- [`autonomous.md`](../../../docs/autonomous.md)

### D-14

**Account for repeated requests in local recommendations**

Retain duplicate frequencies without counting them as independent examples. Reject a harmful mix at development, qualification and fresh impact review. Bind counts to a single request and keep them off the operation wire.

The per-request veto describes the observed counts only. Confidence limits and net projections use the declared group unit. Counts cannot authorize automatic adoption or establish behavior after a demand shift.

Related work includes EVA-011, EVA-012, DSC-089.

- [`Objective._request_mix`](../../../src/librsi/objectives.py#L242)
- [`Development.regresses`](../../../src/librsi/autonomous/ranking.py#L46)
- [`Capture._finish`](../../../src/librsi/tuning/capturing.py#L304)
- [`verify_impact`](../../../src/librsi/autonomous/impact.py#L199)
- [`test_repeated_traffic_vetoes_an_apparent_win_without_inflating_groups`](../../../tests/test_request_mix.py#L16)
- [`test_upfront_counts_choose_a_safer_finalist_without_sending_counts_to_the_operation`](../../../tests/test_request_mix.py#L72)
- [`test_final_impact_panel_can_refuse_a_profitable_group_projection`](../../../tests/test_request_mix.py#L122)
- [`test_frequency_changes_bind_profiles_without_redefining_a_fresh_case`](../../../tests/test_request_mix.py#L148)
- [`test_exact_counts_reject_secondary_loss_masked_by_rounded_absolute_means`](../../../tests/test_request_mix.py#L173)
- [`test_invalid_split_counts_and_unreviewed_automatic_use_stop_before_dispatch`](../../../tests/test_request_mix.py#L186)
- [`tuning-capture.md`](../../../docs/tuning-capture.md)

### H-50

**Compare recursive investment to direct methods that stop early**

Keep the original and equal-effort controls. Charge each cheaper comparator on actual receipts, enforce the common job assignment and per-stream cap, test all contrasts jointly, and preserve exact large-offset differences.

The caller must predeclare stopping rules and verify each receipt. An aggregate decision supplies no live budget or proof of attribution.

Related work includes E2E-009.

- [`assess_reuse`](../../../src/librsi/reuse.py#L170)
- [`ReuseDecision.to_dict`](../../../src/librsi/reuse.py#L148)
- [`reuse.md`](../../../docs/reuse.md)
- [`test_returned_calls_reverse_the_decision_and_count_in_the_comparison_family`](../../../tests/test_reuse_capped.py#L24)
- [`test_budget_declaration_binds_even_at_full_spend_and_old_roots_survive`](../../../tests/test_reuse_capped.py#L53)
- [`test_each_stream_pays_its_own_bill_and_each_cap_is_bound_in_v3`](../../../tests/test_reuse_capped.py#L73)
- [`test_ceiling_checks_the_direct_option_at_actual_spend`](../../../tests/test_reuse_capped.py#L141)
- [`test_large_common_gain_cannot_hide_stream_variation`](../../../tests/test_reuse_capped.py#L176)
- [`test_finite_mean_despite_overflowing_sum_and_reject_unreportable_bounds`](../../../tests/test_reuse_capped.py#L189)

### E-18

**Bound returns against the last known restore count**

Check all 32 fixed choices and a rule using only the last fault count. Reconcile correction costs, cold starts and limits after switching against exact short schedules.

Secondary analysis after viewing the 32 logs. Accurate prior fault counts and the fixed mix are assumptions. The rule prices logical bytes. No policy was deployed.

Related work includes E2E-009.

- [`restore-rule.md`](../../../docs/implementation/audit/restore-rule.md)
- [`sensitivity`](../../../docs/implementation/audit/restore_rule.py#L125)
- [`choose`](../../../docs/implementation/audit/restore_rule.py#L23)
- [`checkpoint-ceiling.json.gz`](../../../docs/implementation/audit/evidence/checkpoint-ceiling.json.gz)
- [`test_every_fixed_interval_uses_pre_fault_expectations`](../../../tests/test_audit_restore_rule.py#L19)
- [`test_switch_cost_matches_every_short_schedule`](../../../tests/test_audit_restore_rule.py#L50)
- [`test_joint_comparison_respects_the_same_mix_and_integer_ties`](../../../tests/test_audit_restore_rule.py#L73)
- [`test_cold_start_switches_and_overhead_preserve_strict_ties`](../../../tests/test_audit_restore_rule.py#L89)
- [`test_restore_events_can_be_counted_before_selecting_next_log`](../../../tests/test_audit_restore_rule.py#L133)

### E-19

**Verify measured release differences and price cache warming**

Independently reconstruct all 18 changes and failure flags against the original release. Distinguish first-touch losses from recurring savings and charge each setup bill.

On the retained software workload the exploratory time crossover takes about 4.5 to 4.6 million warm calls against the release. Adaptive search obtained the same cache more cheaply. No fresh cold-start distribution was sampled.

Related work includes DSC-084, DSC-090, E2E-009.

- [`verify_deltas`](../../../docs/implementation/audit/replay_study.py#L290)
- [`analyze`](../../../docs/implementation/audit/software_timing.py#L107)
- [`software-timing.md`](../../../docs/implementation/audit/software-timing.md)
- [`domains-267148e.zip`](../../../docs/implementation/audit/evidence/domains-267148e.zip)
- [`test_warm_time_crossover_charges_setup_and_both_panels`](../../../tests/test_audit_software_timing.py#L13)
- [`test_payback_must_beat_the_fixed_cost_even_on_exact_ties`](../../../tests/test_audit_software_timing.py#L46)
- [`test_unpinned_or_inconsistent_observations_are_rejected`](../../../tests/test_audit_software_timing.py#L53)
- [`test_replay_checks_target_deltas_against_the_original_release`](../../../tests/test_audit_study_deltas.py#L26)
- [`test_mismatched_build_source_or_fresh_archive_rejected`](../../../tests/test_audit_study_deltas.py#L49)
- [`test_self_consistent_log_cannot_rewrite_a_loss_or_a_panel`](../../../tests/test_audit_study_deltas.py#L72)
- [`test_strict_margin_and_an_extra_failure_independently_determine_regression`](../../../tests/test_audit_study_deltas.py#L86)

### E-20

**Check a new application mix and include host preparation in repayment**

Repeat the installed cases with explicit cost evidence. Verify both independent stock panels including small requests, on fresh store IDs. Recompute entailed payback and include the total host clock.

The index won every bulk query but lost every single-item query. Independent groups reuse the same inputs across interpreters. Host preparation raised estimated digit payback to 22,453–25,242 uses. No deployment occurred.

Related work includes DSC-089, DSC-084.

- [`application-scope.md`](../../../docs/implementation/audit/application-scope.md)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`main`](../../../examples/stockroom/run.py#L75)
- [`main`](../../../examples/digit_search/lookup.py#L66)
- [`measure_apps.sh`](../../../docs/implementation/audit/measure_apps.sh)
- [`application-results.md`](../../../docs/implementation/audit/application-results.md)
- [`verify`](../../../docs/implementation/audit/application_costs.py#L247)
- [`applications-c5d2660.json`](../../../docs/implementation/audit/evidence/applications-c5d2660.json)
- [`test_all_three_installations_preserve_the_demand_reversal_and_charge_the_host`](../../../tests/test_audit_application_costs.py#L10)
- [`test_strict_breakeven_and_independent_student_critical_values`](../../../tests/test_audit_application_costs.py#L25)
- [`test_rehashing_cannot_turn_a_withheld_change_into_a_paid_win`](../../../tests/test_audit_application_costs.py#L46)

### R-16

**Identify the candidate after the independent application review**

Produce identical wheel bytes directly and via each normalized source archive. Check payloads, installation target and license. Make both historical and current checks reproducible.

The local c5d2660 build retains version 0.3.0. Identify development products by digest. The 267148e observations have different inputs.

Related work includes REV-4, DEP-004, DSC-090.

- [`build-current.md`](../../../docs/implementation/audit/build-current.md)
- [`validate`](../../../docs/implementation/audit/candidate.py#L358)
- [`build-c5d2660.json`](../../../docs/implementation/audit/evidence/build-c5d2660.json)
- [`rebuild.sh`](../../../docs/implementation/audit/rebuild.sh)
- [`test_record_binds_sources_generated_members_and_both_wheels`](../../../tests/test_audit_candidate.py#L15)
- [`test_one_replaced_member_cannot_pass_as_an_independent_rebuild`](../../../tests/test_audit_candidate.py#L69)

### R-17

**Resolve installed ranking and pricing checks to the updated build**

Check the exact installed wheel and every setup, call and teardown on the 27 revised cases. Keep earlier receipts attached to their tested builds. Display a separate candidate filter.

This covers the changed ranking, frequency and capped spending cases on one Linux interpreter. The wider evidence remains historical.

Related work includes DSC-090, EVA-011, SRC-010, E2E-009.

- [`ranking_observe.py`](../../../docs/implementation/audit/ranking_observe.py)
- [`ranking-c5d2660.json`](../../../docs/implementation/audit/evidence/ranking-c5d2660.json)
- [`observations.md`](../../../docs/implementation/audit/observations.md)
- [`ranking-selection.json`](../../../docs/implementation/audit/ranking-selection.json)
- [`test_new_case_list_and_distribution_cannot_be_swapped`](../../../tests/test_audit_ranking_observe.py#L15)
- [`test_incomplete_or_unrelated_ranking_run_is_rejected`](../../../tests/test_audit_ranking_observe.py#L31)
- [`test_real_fees_stress_and_protected_losses_still_apply`](../../../tests/test_reuse_capped.py#L38)
- [`test_bad_direct_telemetry_cannot_supply_a_receipt`](../../../tests/test_reuse_capped.py#L126)
- [`test_budget_classes_are_disjoint_and_all_streams_must_match`](../../../tests/test_reuse_capped.py#L89)
- [`test_secondary_loss_respects_direction_groups_and_fresh_decisions`](../../../tests/test_exchange_lifecycle.py#L392)

### X-06

**Package a blind review of scoped claims**

Preserve every input under a content-based key, withhold expected evaluations and detect missing, differing or stale replies. A perfect score leaves independent review outstanding.

Synthetic records exercise the protocol. A reviewer must supply fresh challenges and a separate assessment of meaning and provenance.

Related work includes T-14, T-15.

- [`README.md`](../../../docs/implementation/audit/compatibility/README.md)
- [`packet.py`](../../../docs/implementation/audit/compatibility/packet.py)
- [`test_blind_archive_reproduces_every_input_without_case_names_or_answers`](../../../tests/test_audit_packet.py#L16)
- [`test_matching_all_cases_cannot_establish_independence_or_hide_disagreement`](../../../tests/test_audit_packet.py#L52)

### X-07

**Test whether the desired field effect is even possible**

Check distinct favorable limits for selected and held families and unavoidable charges. Preserve the declared mix, power, censor count and every protected stratum. Recheck the projection before opening a panel.

The generated example's prospective effect of 55 exceeds the ceiling of 33 at its mix. Planning limits can reject a design. They cannot predict a benefit or establish independence.

Related work includes T-13, T-15.

- [`field-readiness.md`](../../../docs/implementation/audit/field-readiness.md)
- [`field_plan.py`](../../../docs/implementation/audit/field_plan.py)
- [`test_generic_bound_misses_a_structurally_impossible_lookup_target`](../../../tests/test_audit_field_plan.py#L14)
- [`test_exact_first_balanced_size_and_fixed_reservation`](../../../tests/test_audit_field_plan.py#L29)
- [`test_no_aggregate_can_rescue_an_adverse_stratum_or_spend`](../../../tests/test_audit_field_plan.py#L48)
- [`test_host_can_reject_infeasible_or_changed_registration_before_observation`](../../../tests/test_audit_field_plan.py#L66)

### X-08

**Challenge full subgroup graph receipts and selective invalidation**

Reproduce all five panels, ten original revisions and new adverse cases by enumerating feasible allocations. Compare bindings, findings, replay and complete results against separate installed readers.

The comparison is internal and specialized to one synthetic graph. Full evaluation of the source and field-specific mappings still requires outside review.

Related work includes T-04, T-14, T-15.

- [`README.md`](../../../docs/implementation/audit/compatibility/README.md)
- [`subgroup.py`](../../../docs/implementation/audit/compatibility/subgroup.py)
- [`subgroup_reader.py`](../../../docs/implementation/audit/compatibility/subgroup_reader.py)
- [`test_full_receipts_match_enumeration_and_original_controls`](../../../tests/test_audit_subgroup.py#L15)
- [`test_revised_scope_invalidates_unchanged_arithmetic_and_withholds_bad_counts`](../../../tests/test_audit_subgroup.py#L53)
- [`test_compare_changed_dependencies_even_when_receipt_id_matches`](../../../tests/test_audit_subgroup.py#L69)

### E-21

**Freeze a test of a learned two-probe search on larger schedules**

Predeclare source and protected panels, complete solution witnesses, quality gates, rejected attempts, conditional and screened effects, per-arm accounting and equal-budget reinvestment before measuring the 50 larger problems.

This benchmark can test a change in how the solver searches. It cannot establish a population of independent production environments.

Related work includes E2E-009, DSC-084.

- [`protocol.md`](../../../docs/implementation/audit/scheduling/protocol.md)
- [`collect.py`](../../../docs/implementation/audit/scheduling/collect.py)
- [`estimate.py`](../../../docs/implementation/audit/scheduling/estimate.py)
- [`test_negative_pilot_pays_full_setup_and_uses_fallback_even_after_rejection`](../../../tests/test_audit_dispatch.py#L26)

### E-22

**Separate the cost of refusing a revision from its measured downstream effect**

Reconcile every schedule, charge, held-out decision, reinvestment, direct policy and protected contrast. Keep the counterfactual separate from the prespecified fallback.

The rejected pair beat adaptive reinvestment in the pooled comparison but lost to reusing the best individual rules. No group established a robust advantage. The original transfer question remains open.

Related work includes E2E-009, DSC-084.

- [`README.md`](../../../docs/implementation/audit/scheduling/README.md)
- [`source.md`](../../../docs/implementation/audit/scheduling/source.md)
- [`verify.py`](../../../docs/implementation/audit/scheduling/verify.py)
- [`replay_orders.py`](../../../docs/implementation/audit/scheduling/replay_orders.py)
- [`dispatch-source-1a9b21a.json.gz`](../../../docs/implementation/audit/evidence/dispatch-source-1a9b21a.json.gz)
- [`dispatch-target-1a9b21a.json.gz`](../../../docs/implementation/audit/evidence/dispatch-target-1a9b21a.json.gz)
- [`dispatch-report-1a9b21a.json`](../../../docs/implementation/audit/evidence/dispatch-report-1a9b21a.json)
- [`test_independent_checker_rejects_wrong_priority_missing_jobs_and_changed_screen`](../../../tests/test_audit_dispatch_checks.py#L9)
- [`test_challenger_cannot_erase_a_better_control_or_an_adverse_stratum`](../../../tests/test_audit_dispatch_checks.py#L30)

### D-15

**Learn bounded setting changes from request sizes**

Infer cutoffs using development requests alone. Check independent support per branch, charge routing and fallback calls, verify the fixed rule against fresh groups, and withhold the change on reversal or outside its measured range.

One explicit argument and a finite settings menu. A threshold interpolates between observations. Resolving a recommendation incurs separate host costs and conveys no deployment authority.

Related work includes EVA-011, EVA-012, DSC-089.

- [`bind_route`](../../../src/librsi/tuning/routing.py#L296)
- [`Trial.choice_for`](../../../src/librsi/tuning/study.py#L383)
- [`tuning-route.md`](../../../docs/tuning-route.md)
- [`test_cutoffs_only_from_development_and_charge_every_call_including_holds`](../../../tests/test_tuning_routing.py#L39)
- [`test_changed_traffic_vetoes_qualified_route_and_default_is_preserved`](../../../tests/test_tuning_routing.py#L96)
- [`test_unsupported_groups_cannot_suggest_different_cuts_from_held_out_inputs`](../../../tests/test_tuning_routing.py#L113)
- [`test_integer_route_can_reuse_a_prepared_alternative_with_explicit_maximum`](../../../tests/test_tuning_routing.py#L136)
- [`test_capture_route_enforces_reference_on_active_branch`](../../../tests/test_tuning_routing.py#L167)
- [`test_persistent_route_replay_binds_measurement_range_without_rebilling`](../../../tests/test_tuning_routing.py#L188)
- [`test_support_formula_matches_group_enumeration_when_one_group_uses_both_routes`](../../../tests/test_tuning_routing.py#L219)
- [`test_live_call_must_fit_both_the_current_and_selected_signature`](../../../tests/test_tuning_routing.py#L238)
- [`test_omitted_default_matches_frame_observations_and_ordinary_cases`](../../../tests/test_tuning_routing.py#L257)
- [`test_unseen_forms_cannot_swap_inputs_or_change_an_omitted_default`](../../../tests/test_tuning_routing.py#L311)
- [`test_automatic_frames_cannot_distinguish_changed_defaults_before_collection`](../../../tests/test_tuning_routing.py#L364)

### E-23

**Make the direct scheduling comparator reusable on other finite menus**

Rank complete, independent, compatible development groups after their local fallback. Hold the proposal count fixed, bind the history on resume, respect filters and budgets, and reproduce the recorded order and best score on each of the 50 larger tasks.

One scalar score on one fixed finite space. The host establishes independence, objective meaning and target identity. Replaying 212 scores adds no new observations or evidence of transfer to another domain.

Related work includes E2E-009, DSC-084.

- [`Development`](../../../src/librsi/search/history.py#L57)
- [`shortlist`](../../../src/librsi/search/history.py#L283)
- [`search-history.md`](../../../docs/search-history.md)
- [`history.py`](../../../docs/implementation/audit/scheduling/history.py)
- [`test_fallback_changes_order_and_parallel_target_can_lose_under_shift`](../../../tests/test_search_history.py#L61)
- [`test_identity_rejects_duplicate_groups_and_retimed_copies`](../../../tests/test_search_history.py#L128)
- [`test_exclusions_and_filters_skip_without_expanding_the_shortlist`](../../../tests/test_search_history.py#L249)
- [`test_budget_cancellation_and_scalar_target_checks`](../../../tests/test_search_history.py#L263)
- [`test_history_name_pins_resume_and_aliases_fail_before_work`](../../../tests/test_search_history.py#L288)
- [`test_history_reconstructs_the_original_order_and_measured_outcomes`](../../../tests/test_audit_history.py#L8)
- [`test_history_does_not_use_a_held_out_task_or_reorder_a_recorded_outcome`](../../../tests/test_audit_history.py#L17)

### H-51

**Stop field measurements at a family boundary and reconcile the full roster**

Check live permissions, cutoff and cancellation before and after each measurement. Refuse new dispatch after the first stop. Keep paid and adverse outcomes, require host settlement for every unobserved assignment and preserve the batch replay format.

No forced interruption of a running function. The host controls live spending, termination and truth of receipts. Invalid settlement leaves a spent panel with no final report. Generated inputs cannot clear field gates.

Related work includes T-13, T-15.

- [`Ledger.run_each`](../../../src/librsi/exchange/field/_ledger.py#L295)
- [`collect`](../../../src/librsi/exchange/field/_collection.py#L21)
- [`exchange-field.md`](../../../docs/exchange-field.md)
- [`field-readiness.md`](../../../docs/implementation/audit/field-readiness.md)
- [`test_each_uses_the_batch_report_and_checks_each_held_or_selected_family`](../../../tests/test_field_dispatch.py#L94)
- [`test_first_loss_and_every_remaining_assignment_survive_a_stop`](../../../tests/test_field_dispatch.py#L140)
- [`test_last_family_cancellation_holds_even_a_complete_favorable_panel`](../../../tests/test_field_dispatch.py#L177)
- [`test_permission_lookup_can_outlast_access_to_the_next_family`](../../../tests/test_field_dispatch.py#L187)
- [`test_overrun_never_substitutes_a_cheaper_settlement_for_an_actual_result`](../../../tests/test_field_dispatch.py#L212)
- [`test_missing_result_requires_host_accounting_for_that_attempt_and_the_rest`](../../../tests/test_field_dispatch.py#L227)
- [`test_invalid_evidence_or_settlement_stops_access_and_keeps_the_reservation`](../../../tests/test_field_dispatch.py#L260)
- [`test_opening_wait_cannot_bypass_the_frozen_cutoff`](../../../tests/test_field_dispatch.py#L302)
- [`test_attempted_settlement_cannot_predate_dispatch`](../../../tests/test_field_dispatch.py#L323)

### D-16

**Connect project entry points to methods on locally constructed Python services**

Link an inline or singly assigned plain service to its visible bound methods, including eager comprehension calls. Preserve entry, test and benchmark reachability. Suppress ambiguous, incompatible or dynamic dispatch without importing any code.

The static links describe possible calls. Constructors, unknown wrappers, state and external dispatch still require local review. Method links grant no additional replay or literal-test permissions.

Related work includes B36, DSC-012, DSC-013.

- [`instance_calls`](../../../src/librsi/discovery/understand/_services.py#L105)
- [`analyze`](../../../src/librsi/discovery/understand/_signals.py#L342)
- [`tuning-service.md`](../../../docs/tuning-service.md)
- [`test_local_service_connects_entry_test_and_benchmark_to_real_work`](../../../tests/test_service_map.py#L18)
- [`test_only_the_visible_instance_receives_links`](../../../tests/test_service_map.py#L87)
- [`test_ambiguous_receivers_and_nonlocal_control_flow_stay_unresolved`](../../../tests/test_service_map.py#L115)
- [`test_reject_custom_dispatch_and_wrong_arguments_without_importing`](../../../tests/test_service_map.py#L196)

### D-17

**Preserve captured inputs through request corrections and check explicit project settings**

Report ineligible functions before running a profile. Refuse contradictory or incomplete control-specific assertions, reconcile invariant examples without pooling their evidence, charge each tested arm, and let a host correct a missing scorer before consuming a window.

Only supported literal assertions and up to 256 independent, scalar settings. Test inspection for matching requires permission. After native planning begins, errors still consume the window to prevent replay of held-out evidence.

Related work includes B36, DSC-089.

- [`normalize`](../../../src/librsi/tuning/_regressions.py#L20)
- [`NoEligibleControls`](../../../src/librsi/tuning/scouting.py#L26)
- [`Capture.prepare`](../../../src/librsi/tuning/capturing.py#L369)
- [`tuning-project.md`](../../../docs/tuning-project.md)
- [`test_control_specific_contract_is_paid_per_candidate_and_can_veto`](../../../tests/test_tuning_preflight.py#L55)
- [`test_incomplete_contradictory_or_unregistered_test_rows_fail_before_collect`](../../../tests/test_tuning_preflight.py#L89)
- [`test_stripping_a_control_loses_no_freshness_fence_or_override_check`](../../../tests/test_tuning_preflight.py#L102)
- [`test_default_test_counts_as_one_of_the_settings_and_double_counts_are_avoided`](../../../tests/test_tuning_preflight.py#L116)
- [`test_correcting_the_goal_reuses_the_unopened_window_without_new_calls`](../../../tests/test_tuning_preflight.py#L126)
- [`test_all_skipped_controls_report_reason_before_profiling`](../../../tests/test_tuning_preflight.py#L148)

### H-52

**Preserve large counts from proposal comparison through history replay**

Keep exact integer counts through choice, Pareto membership, normalized gain, checkpoint recovery and history. Reconcile mixed endpoints with the stored float. Refuse out-of-range values before ranking and keep ordinary receipts unchanged.

Numerical proposals still use approximations. Prior float receipts cannot restore precision already lost. A baseline that changes type above the exact float range needs a new checkpoint.

Related work includes EVA-011, SRC-010.

- [`scores`](../../../src/librsi/search/records.py#L22)
- [`reward`](../../../src/librsi/search/portfolio.py#L173)
- [`_value`](../../../src/librsi/search/history.py#L34)
- [`search.md`](../../../docs/search.md)
- [`test_adjacent_counts_reach_best_front_and_portfolio_history`](../../../tests/test_search_counts.py#L33)
- [`test_reward_uses_first_changed_component_and_exact_mixed_endpoints`](../../../tests/test_search_counts.py#L47)
- [`test_finite_range_rejects_overflow_before_rounding_and_charges_bad_answers`](../../../tests/test_search_counts.py#L62)
- [`test_ordinary_scores_and_existing_float_receipts_retain_their_roots`](../../../tests/test_search_counts.py#L85)
- [`test_checkpoint_keeps_adjacent_counts_and_rejects_a_rounded_baseline`](../../../tests/test_search_counts.py#L99)
- [`test_legacy_float_checkpoint_cannot_restore_lost_counts`](../../../tests/test_search_counts.py#L132)
- [`test_parallel_recovery_preserves_paid_integer_answer_behind_failed_peer`](../../../tests/test_search_counts.py#L145)
- [`test_history_preserves_an_advantage_of_half_a_count`](../../../tests/test_search_counts.py#L173)
- [`test_large_float_history_does_not_reverse_the_measured_integer_winner`](../../../tests/test_search_counts.py#L186)

### D-18

**Resolve multiple requests with a shared source check**

Return the same settings as individual decisions on a stable snapshot. Check source at both boundaries and stop on cancellation without returning partial decisions or executing an application operation.

A host must keep the snapshot and inputs stable. Advice does not confer execution or deployment authority. Batching trades repeated source checks for delay and memory.

Related work includes EVA-012, DSC-089.

- [`Trial.choices_for`](../../../src/librsi/tuning/study.py#L388)
- [`tuning-route.md`](../../../docs/tuning-route.md)
- [`test_batch_uses_the_same_frozen_advice_with_two_inventory_checks`](../../../tests/test_tuning_batch.py#L48)
- [`test_no_partial_advice_on_cancellation_or_source_change`](../../../tests/test_tuning_batch.py#L75)

### E-24

**Check conditional decisions under realistic serving costs**

Freeze new stores, comparison arms, group units, horizons, cost definitions and adverse traffic before collecting. Measure a direct rule, static controls and three ways of using the local recommendation.

Generated stores with independently calculated answers on one host. Interpreters share cases and repeats. This protocol cannot establish value on another distribution.

Related work includes EVA-011, EVA-012, DSC-089.

- [`routed`](../../../examples/stockroom/run.py#L141)
- [`protocol.md`](../../../docs/implementation/audit/routing/protocol.md)
- [`collect.py`](../../../docs/implementation/audit/routing/collect.py)
- [`test_stockroom_oracle_checks_multiplicity_absence_and_order`](../../../tests/test_tuning_scout.py#L436)

### R-18

**Rebuild the public candidate after the field, search and application changes**

Pin source and distributions, reconcile every shipped member, verify clean installations and replay the scheduling comparator. Keep all earlier evidence on its own revision.

Local qualification only. No registry publication, CI run, comprehensive suite or production readiness is implied.

Related work includes DEP-004, REV-4.

- [`candidate.py`](../../../docs/implementation/audit/candidate.py)
- [`history.py`](../../../docs/implementation/audit/scheduling/history.py)
- [`build-routing.md`](../../../docs/implementation/audit/build-routing.md)
- [`build-deea5f9.json`](../../../docs/implementation/audit/evidence/build-deea5f9.json)
- [`run.sh`](../../../docs/implementation/audit/routing/run.sh)
- [`test_record_binds_sources_generated_members_and_both_wheels`](../../../tests/test_audit_candidate.py#L15)
- [`test_new_case_list_and_distribution_cannot_be_swapped`](../../../tests/test_audit_ranking_observe.py#L15)
- [`test_history_reconstructs_the_original_order_and_measured_outcomes`](../../../tests/test_audit_history.py#L8)

### R-19

**Associate isolated field, history and application checks with their wheel**

Pin the selection and complete phases, reject changes, trace each variant to its wheel and filter by every reviewed build.

This consumer exercised 26 cases from 22 functions on one Linux interpreter. It provides local checks for field handling and no external observations.

Related work includes SRC-008, DSC-089, T-13, T-15, EVA-011.

- [`wheel_checks.py`](../../../docs/implementation/audit/wheel_checks.py)
- [`routing-selection.json`](../../../docs/implementation/audit/routing-selection.json)
- [`installed-deea5f9.json`](../../../docs/implementation/audit/evidence/installed-deea5f9.json)
- [`observations.md`](../../../docs/implementation/audit/observations.md)
- [`executions.md`](../../../docs/implementation/audit/executions.md)
- [`test_isolated_distribution_is_bound_to_the_selected_cases`](../../../tests/test_audit_wheel_checks.py#L15)
- [`test_incomplete_or_changed_execution_is_rejected`](../../../tests/test_audit_wheel_checks.py#L48)

### H-53

**Match every charged request to the behavior the host would serve**

Keep related inputs in the same exposure. Never raise a frequency for different replay semantics, including a pending call or substitute defaults. Reject a gain on a held-out call form where advice would keep the incumbent.

Strict conflicts discard the window. The host still supplies a representative workload, checks new call forms and owns the meaning of returned values.

Related work includes DSC-016, EVA-011, EVA-012.

- [`Capture._same_request`](../../../src/librsi/tuning/capturing.py#L239)
- [`Resolution.prepare`](../../../src/librsi/tuning/routing.py#L127)
- [`tuning-capture.md`](../../../docs/tuning-capture.md)
- [`test_no_projected_gain_for_a_form_that_live_advice_would_decline`](../../../tests/test_tuning_exposure.py#L18)
- [`test_related_inputs_with_distinct_replays_cannot_increase_frequency`](../../../tests/test_tuning_exposure.py#L79)
- [`test_wrapper_cannot_hide_a_changed_default_for_a_substitute`](../../../tests/test_tuning_exposure.py#L96)
- [`test_matching_bindings_can_still_count_equivalent_spellings`](../../../tests/test_tuning_exposure.py#L114)
- [`test_scout_keeps_a_tie_breaker_from_qualifying_on_reordered_requests`](../../../tests/test_tuning_exposure.py#L131)
- [`test_conflicting_replay_discards_pending_rows_without_stopping_the_host`](../../../tests/test_tuning_exposure.py#L161)

### H-54

**Avoid scanning unchanged project content on every advisory lookup**

Preserve reads, bounds, links, policy and complete hash comparisons. Reuse only an earlier positive check on the same path and contents within one inspection. Recheck cancellation, simultaneous projects and same-size edits.

Assumes a trusted host and a stable project between checks. No cross-process cache or proof of behavior for dependencies outside the inventory.

Related work includes DSC-011, DSC-089.

- [`_Screened.accepts`](../../../src/librsi/discovery/onboarding.py#L66)
- [`Project._current`](../../../src/librsi/tuning/project.py#L114)
- [`tuning-project.md`](../../../docs/tuning-project.md)
- [`test_choice_screen_reuse_keeps_fresh_reads_and_cancellation`](../../../tests/test_tuning_screen.py#L40)
- [`test_constructed_or_replaced_projects_cannot_claim_a_previous_screen`](../../../tests/test_tuning_screen.py#L64)
- [`test_additions_and_previously_filtered_files_are_screened_by_exact_path`](../../../tests/test_tuning_screen.py#L95)
- [`test_changed_content_policy_invalidates_unchanged_bytes`](../../../tests/test_tuning_screen.py#L128)
- [`test_screen_reuse_never_bypasses_descriptor_or_size_checks`](../../../tests/test_tuning_screen.py#L141)
- [`test_concurrent_project_checks_share_no_mutable_file_state`](../../../tests/test_tuning_screen.py#L159)

### E-25

**Compare serving costs to fixed and direct rules on fresh stores**

Check installed package and history receipts. Reconstruct all 77,760 serving answers by block, preserve the 135 paired comparisons and price investigation, lookup and full pilot costs.

Against scanning on mixed orders, resolving once repaid even pilot cost, batch advice repaid investigation on two interpreters and individual calls lost on all three. No path cleared all three direct controls. Synthetic cases on one host.

Related work includes EVA-011, EVA-012, DSC-089.

- [`README.md`](../../../docs/implementation/audit/routing/README.md)
- [`assemble.py`](../../../docs/implementation/audit/routing/assemble.py)
- [`verify`](../../../docs/implementation/audit/routing/analyze.py#L375)
- [`routing-deea5f9.json`](../../../docs/implementation/audit/evidence/routing-deea5f9.json)
- [`results.csv`](../../../docs/implementation/audit/routing/results.csv)
- [`test_paid_gain_against_scan_never_clears_all_direct_policies`](../../../tests/test_audit_serving.py#L12)
- [`test_strict_whole_request_threshold_uses_paired_blocks_and_all_135_contrasts`](../../../tests/test_audit_serving.py#L51)
- [`test_changed_installation_bills_inputs_and_witnesses_are_rejected`](../../../tests/test_audit_serving.py#L83)
- [`test_retained_files_round_trip_and_duplicate_keys_are_refused`](../../../tests/test_audit_serving.py#L124)

### H-55

**Settle recursive utility before rounding large observations**

Retain exact paired utility under adjacent counts, mixed prices and direct controls. Reject a spurious improvement before exposing protected data.

A settled score cannot restore precision lost by an upstream evaluator.

Related work includes SRC-010, EVA-012, E2E-009.

- [`_measure_method`](../../../src/librsi/recursion.py#L388)
- [`_Comparison.measure`](../../../src/librsi/contextual.py#L343)
- [`test_direct_and_adaptive_use_the_same_exact_score_difference_and_real_invoice`](../../../tests/test_recursion_counts.py#L31)
- [`test_decimal_tariff_and_mixed_gain_retain_their_exact_fraction`](../../../tests/test_recursion_counts.py#L48)
- [`test_unreportable_gain_fails_closed_after_the_actual_charge`](../../../tests/test_recursion_counts.py#L61)
- [`test_one_count_does_not_buy_a_ten_count_development_or_held_out_win`](../../../tests/test_recursion_counts.py#L100)
- [`test_large_gain_offset_does_not_erase_held_out_uncertainty`](../../../tests/test_recursion_counts.py#L118)
- [`test_contextual_direct_contrast_cannot_round_a_one_count_margin_to_128`](../../../tests/test_recursion_counts.py#L157)
- [`test_contextual_positive_win_repays_the_whole_comparison_at_the_true_margin`](../../../tests/test_recursion_counts.py#L176)

### H-56

**Reprice the final independent evidence with the original invoice**

Keep all panels, current holds and exact charges. Reconstruct strict break-even under revised volume and inclusive host or additional costs. Never replace the original recommendation or active version.

These are conditional estimates at the original measured effects.

Related work includes EVA-011, DSC-089, B48.

- [`reprice_impact`](../../../src/librsi/autonomous/scenario.py#L288)
- [`Result.reprice_impact`](../../../src/librsi/autonomous/contracts.py#L552)
- [`Recommendation.reprice_impact`](../../../src/librsi/tuning/study.py#L198)
- [`tuning-impact.md`](../../../docs/tuning-impact.md)
- [`test_short_horizon_reverses_the_verification_projection_without_another_call`](../../../tests/test_impact_scenarios.py#L24)
- [`test_inclusive_host_time_and_advice_cost_apply_once_to_every_panel`](../../../tests/test_impact_scenarios.py#L92)
- [`test_original_vetoes_survive_improving_prices`](../../../tests/test_impact_scenarios.py#L123)
- [`test_exact_group_bound_and_extra_per_use_cost_preserve_strict_ties`](../../../tests/test_impact_scenarios.py#L175)
- [`test_exact_prior_bill_survives_round_trip_and_low_decimal_precision`](../../../tests/test_impact_scenarios.py#L212)
- [`test_missing_paid_impact_is_distinct_from_a_bad_receipt`](../../../tests/test_impact_scenarios.py#L240)
- [`test_nonsensical_or_nonfinite_scenarios_fail_closed`](../../../tests/test_impact_scenarios.py#L270)
- [`test_rounded_worst_gain_cannot_rewrite_the_original_case_limit`](../../../tests/test_impact_scenarios.py#L148)

### H-57

**Reserve follow-up exposures before starting host measurements**

Fence later measurements using the same persistent target, locked source and approved plan. Exclude prior cases, preserve unsuccessful attempts, recover finished results without calls and block automatic retry after a crash.

The host must reconcile actual work in progress at a hard exit.

Related work includes DSC-010, DSC-016, B46.

- [`open_followup`](../../../src/librsi/tuning/_follow_journal.py#L262)
- [`Slot.finish`](../../../src/librsi/tuning/_follow_journal.py#L230)
- [`record`](../../../src/librsi/tuning/_follow_journal.py#L199)
- [`test_one_atomic_claim_and_exact_completed_replay`](../../../tests/test_tuning_follow_journal.py#L116)
- [`test_parent_family_overlap_rolls_back_plan_and_every_new_case`](../../../tests/test_tuning_follow_journal.py#L157)
- [`test_component_lease_excludes_writers_without_blocking_accounting`](../../../tests/test_tuning_follow_journal.py#L175)
- [`test_aborted_and_unsettled_slots_cannot_become_successes`](../../../tests/test_tuning_follow_journal.py#L203)
- [`test_preaccess_cancellation_preserves_the_unspent_quote`](../../../tests/test_tuning_follow_journal.py#L222)
- [`test_exception_before_settlement_preserves_claim_and_closes_slot`](../../../tests/test_tuning_follow_journal.py#L237)
- [`test_terminal_receipt_requires_the_exact_roster_and_single_assessment`](../../../tests/test_tuning_follow_journal.py#L250)
- [`test_charges_must_be_whole_bounded_and_complete_on_success`](../../../tests/test_tuning_follow_journal.py#L275)
- [`test_hard_exit_keeps_quote_and_protected_inputs_without_permitting_redispatch`](../../../tests/test_tuning_follow_journal.py#L295)
- [`test_only_the_sealed_fresh_plan_for_the_completed_source_can_open`](../../../tests/test_tuning_follow_journal.py#L338)
- [`test_parent_tampering_blocks_reservation_even_with_a_recomputed_checkpoint`](../../../tests/test_tuning_follow_journal.py#L384)
- [`test_interference_cannot_replace_or_replay_a_followup`](../../../tests/test_tuning_follow_journal.py#L410)

### D-19

**Freeze a comparison of the host's actual use of a recommendation**

Require disjoint independently checked inputs, fixed controls, bounded work and no further optimization. Preserve input identity and application constraints from the original plan.

Host-supplied answers, independence and safety of repeated execution are assumptions.

Related work includes DSC-016, EVA-011, EVA-012.

- [`tuning-followup.md`](../../../docs/tuning-followup.md)
- [`design`](../../../src/librsi/tuning/_follow_plan.py#L281)
- [`Trial.prepare_followup`](../../../src/librsi/tuning/study.py#L320)
- [`distinct_calls`](../../../src/librsi/tuning/_binding.py#L208)
- [`test_refuse_reused_inputs_families_or_insufficient_authority_before_measurement`](../../../tests/test_tuning_followup.py#L168)
- [`test_prior_hold_cannot_be_overridden_by_a_new_review`](../../../tests/test_tuning_followup.py#L201)
- [`test_rechecks_capture_group_on_both_anonymous_and_renamed_families`](../../../tests/test_tuning_followup.py#L311)
- [`test_reject_a_direct_control_that_aliases_distinct_requests_before_dispatch`](../../../tests/test_tuning_followup.py#L459)
- [`test_completed_review_remains_bound_to_prices_references_and_direct_implementation`](../../../tests/test_tuning_followup.py#L538)

### D-20

**Measure the recommended path under real serving and monitoring costs**

Run a separate opt-in trial against direct paths. Include lookup and execution, report protected or subgroup losses, and charge original and new work once. Enforce cancellation and prohibit deployment.

The later handle can withhold advice. It cannot change the original trial or deploy changes. Costs of waiting, implementation and unmetered resources inside trusted callbacks require host estimates.

Related work includes DSC-016, EVA-011, EVA-012.

- [`tuning-followup.md`](../../../docs/tuning-followup.md)
- [`FollowUp.run`](../../../src/librsi/tuning/followup.py#L193)
- [`_Measurement.observe`](../../../src/librsi/tuning/followup.py#L318)
- [`_comparisons`](../../../src/librsi/autonomous/impact.py#L272)
- [`test_paid_followup_binds_every_group_and_both_bills_without_adopting`](../../../tests/test_tuning_followup.py#L49)
- [`test_elapsed_objective_charges_real_lookup_at_its_independent_group_size`](../../../tests/test_tuning_followup.py#L106)
- [`test_followup_correctness_blocks_a_cheaper_method_on_later_data`](../../../tests/test_tuning_followup.py#L141)
- [`test_stopping_inside_an_operation_preserves_actual_spend_and_exhausts_the_panel`](../../../tests/test_tuning_followup.py#L212)
- [`test_two_previews_cannot_dispatch_the_same_unfinished_window`](../../../tests/test_tuning_followup.py#L238)
- [`test_reopen_recovers_without_calls_and_reserves_families_for_later_native_search`](../../../tests/test_tuning_followup.py#L265)
- [`test_fresh_direct_control_can_refuse_a_strong_setting_after_prior_verification`](../../../tests/test_tuning_followup.py#L340)
- [`test_regressions_are_charged_but_never_add_to_the_sample_size`](../../../tests/test_tuning_followup.py#L371)
- [`test_foreign_operation_uses_the_same_validation_and_charges_one_call_each`](../../../tests/test_tuning_followup.py#L414)
- [`test_routed_comparison_charges_fallback_and_loses_to_direct_on_long_orders`](../../../tests/test_tuning_followup.py#L484)

### E-26

**Specify a fresh matched cost check for project screening**

Freeze comparison arms, snapshots, fresh workloads, clocks and interpretation before comparing the installed versions.

The purpose is local serving cost. No change to the prior study's conclusions.

Related work includes DSC-011, DSC-089.

- [`overhead.md`](../../../docs/implementation/audit/routing/overhead.md)
- [`compare`](../../../docs/implementation/audit/routing/overhead.py#L220)
- [`later`](../../../docs/implementation/audit/routing/overhead.py#L54)
- [`test_paired_blocks_alternate_and_unmatched_trials_survive_without_reopening`](../../../tests/test_audit_overhead_plan.py#L10)

### E-27

**Measure lookup costs on the same data in isolated builds**

Keep deployment semantics fixed while checking policy choices and answer equivalence and measuring overhead against direct implementations.

All 12 simultaneous intervals supported lower overhead. No implementation of the rule cleared all direct controls. The complete builds differ in more than one code change.

Related work includes DSC-011, DSC-089.

- [`serving-results.md`](../../../docs/implementation/audit/routing/serving-results.md)
- [`serving-bab6fae.json.gz`](../../../docs/implementation/audit/evidence/serving-bab6fae.json.gz)
- [`verify`](../../../docs/implementation/audit/routing/review_serving.py#L477)
- [`pack`](../../../docs/implementation/audit/routing/pack_overhead.py#L48)
- [`test_same_answers_less_overhead_and_no_complete_win_against_direct_controls`](../../../tests/test_audit_review_serving.py#L8)
- [`test_wrong_branch_unmatched_work_and_missing_measurement_cannot_keep_the_result`](../../../tests/test_audit_review_serving.py#L33)

### E-28

**Check the value of a frozen recommendation on a fresh application panel**

Preserve all control results including holds and measure the complete cost of verifying advice alongside its value to a consumer.

All three installations held. Under changed traffic even the original scan won on every store. On one interpreter, planning and final review costs reversed an apparent gain against the ordinary scan.

Related work includes DSC-089, EVA-011, EVA-012.

- [`serving-results.md`](../../../docs/implementation/audit/routing/serving-results.md)
- [`serving-bab6fae.json.gz`](../../../docs/implementation/audit/evidence/serving-bab6fae.json.gz)
- [`verify`](../../../docs/implementation/audit/routing/review_serving.py#L477)
- [`reconcile`](../../../docs/implementation/audit/routing/review_serving.py#L327)
- [`test_same_answers_less_overhead_and_no_complete_win_against_direct_controls`](../../../tests/test_audit_review_serving.py#L8)
- [`test_paid_groups_loss_and_exact_fraction_survive_the_reconstruction`](../../../tests/test_audit_review_serving.py#L50)

### R-20

**Rebuild and consume the public API after field and monitoring corrections**

Verify source and distribution hashes and reproduce the changed application and numeric cases as independent consumers. Keep the earlier reports on their own builds.

Two full rebuild passes, an independent repeat, three local Linux base installs and 30 selected cases on one development install. This does not cover CI, the entire suite, other operating systems or a registry release.

Related work includes DEP-004, DSC-089, REV-4.

- [`candidate.py`](../../../docs/implementation/audit/candidate.py)
- [`validate`](../../../docs/implementation/audit/wheel_checks.py#L63)
- [`test_runner_pins_are_scoped_to_the_observed_distribution`](../../../tests/test_audit_wheel_checks.py#L69)
- [`followup-selection.json`](../../../docs/implementation/audit/followup-selection.json)
- [`install-bases.sh`](../../../docs/implementation/audit/install-bases.sh)
- [`build-followup.md`](../../../docs/implementation/audit/build-followup.md)
- [`build-bab6fae.json`](../../../docs/implementation/audit/evidence/build-bab6fae.json)
- [`installed-bab6fae.json`](../../../docs/implementation/audit/evidence/installed-bab6fae.json)
- [`test_installed_observations_resolve_to_exact_parameter_variants`](../../../tests/test_audit_plan.py#L171)

### H-58

**Reject unsupported historical spending and preserve exact repayment limits**

Keep real differences through historical comparison and pricing. Preserve paired support, stop on ambiguous large legacy gains and apply the same protected limit to repayment.

Eight recorded searches forecast a one-count gain and did not open a 72-call comparison. Existing small gains from previously rounded inputs may be indistinguishable from valid ones. Discounts and uncertainty still use numerical approximations.

Related work includes E2E-009, DSC-084, SRC-010.

- [`observe`](../../../src/librsi/_strategy_evidence.py#L281)
- [`_forecast`](../../../src/librsi/strategy_memory.py#L135)
- [`_settle`](../../../src/librsi/contextual.py#L204)
- [`strategy-memory.md`](../../../docs/strategy-memory.md)
- [`test_history_cannot_authorize_a_72_call_invoice_on_a_one_count_advantage`](../../../tests/test_strategy_forecast_counts.py#L49)
- [`test_mixed_search_preserves_ties_dispersion_and_success_credit`](../../../tests/test_strategy_forecast_counts.py#L67)
- [`test_equal_int_and_float_endpoints_cannot_duplicate_a_trace_or_round_a_paid_count`](../../../tests/test_strategy_forecast_counts.py#L84)
- [`test_historical_decimal_subtraction_and_unequal_invoices_survive_disk`](../../../tests/test_strategy_forecast_counts.py#L103)
- [`test_legacy_rounded_large_gain_retains_memory_but_cannot_fund_comparison`](../../../tests/test_strategy_forecast_counts.py#L123)
- [`test_shifted_estimate_applies_student_radius_before_pricing`](../../../tests/test_strategy_forecast_counts.py#L162)
- [`test_exact_protected_margin_and_repayment_share_one_floor`](../../../tests/test_strategy_forecast_counts.py#L181)

### H-59

**Reconcile a later decision from the prior result, frozen plan and retained observations**

With independent commitments, reject altered prior results, controls, group membership, prices, charges, objectives, effects and decisions without invoking the application.

Review requires authorized retention of objective measurements and a separately trusted root for replacement detection. It cannot attest to host observations, task independence or coverage outside the panels.

Related work includes EVA-011, EVA-012, DSC-016.

- [`verify_followup`](../../../src/librsi/tuning/_follow_verify.py#L375)
- [`tuning-followup.md`](../../../docs/tuning-followup.md)
- [`test_verify_paid_followup_json_offline_with_separate_root`](../../../tests/test_tuning_follow_verify.py#L82)
- [`test_reprice_unpriced_source_and_replay_hold_including_fractional_debits`](../../../tests/test_tuning_follow_verify.py#L135)
- [`test_named_route_replays_both_served_branches_and_adverse_direct_comparison`](../../../tests/test_tuning_follow_verify.py#L170)
- [`test_followup_verifier_requires_completed_and_retained`](../../../tests/test_tuning_follow_verify.py#L215)
- [`test_rejects_changed_report_even_with_recomputed_hashes`](../../../tests/test_tuning_follow_verify.py#L246)
- [`test_rejects_resealed_followup_that_conflicts_with_source_or_panel_design`](../../../tests/test_tuning_follow_verify.py#L281)
- [`test_equal_rounded_large_means_preserve_exact_matched_gain`](../../../tests/test_tuning_follow_verify.py#L108)

### H-60

**Keep advice and actual dispatch identical for type-sensitive settings**

Exercise both paths and compare actual calls with retained setting counts when a host distinguishes 1, True, 1.0 or signed zeros. Recompute a hold on the fallback-only panel.

Check the original application's type semantics. Old records without the explicit routed flag cannot establish a new verification.

Related work includes EVA-011, EVA-012, DSC-016.

- [`_paths`](../../../src/librsi/tuning/_follow_plan.py#L219)
- [`_Measurement.advice`](../../../src/librsi/tuning/followup.py#L265)
- [`_usage`](../../../src/librsi/tuning/_follow_verify.py#L163)
- [`test_fallback_and_active_setting_keep_distinct_types_on_the_measured_path`](../../../tests/test_tuning_followup.py#L584)

### H-61

**Validate each serving alternative on the requests it can receive**

Allow the actual fallback on a new call form. Check all direct methods and bound signatures before dispatch, and prevent redundant direct controls from consuming the host allowance.

Distinct functions can still implement the same algorithm. The host determines scientific independence and cost.

Related work includes DSC-016, EVA-012.

- [`_applicable`](../../../src/librsi/tuning/_follow_plan.py#L167)
- [`_direct_key`](../../../src/librsi/tuning/_follow_plan.py#L204)
- [`FollowUp._batch`](../../../src/librsi/tuning/followup.py#L141)
- [`prepare`](../../../src/librsi/tuning/study.py#L425)
- [`test_only_validate_substitutes_on_new_calls_they_would_receive`](../../../tests/test_tuning_followup.py#L642)
- [`test_one_direct_path_cannot_be_billed_twice_as_callback_and_as_setting`](../../../tests/test_tuning_followup.py#L698)
- [`test_cannot_register_the_incumbent_twice_in_the_original_pricing`](../../../tests/test_tuning_followup.py#L729)
- [`test_an_advice_handle_checks_direct_defaults_too`](../../../tests/test_tuning_followup.py#L743)
- [`test_direct_function_with_implicit_defaults_duplicates_a_raw_control_only_at_those_defaults`](../../../tests/test_tuning_followup.py#L763)

### E-29

**Check whether a simple direct policy already chooses the proposed actions**

Reproduce the historical 91 fitted pairs without opening the target archive. Identify the contribution of each development group, test order-independent equivalence and price the extra probe.

A 13-comparison greedy addition and exhaustive fitting chose the same two rules. The whole 0.0752 fitted gain over history came from one job, less than the 0.1 second-probe price when compared with the leader alone. This is a retrospective source diagnostic.

Related work includes E2E-009, DSC-084.

- [`complement.md`](../../../docs/implementation/audit/scheduling/complement.md)
- [`check`](../../../docs/implementation/audit/scheduling/complement.py#L96)
- [`test_greedy_recovers_the_exhaustive_pair_and_only_one_source_job_improves`](../../../tests/test_scheduling_complement.py#L10)
- [`test_changed_source_receipt_missing_probe_and_wrong_pair_score_are_rejected`](../../../tests/test_scheduling_complement.py#L31)
- [`test_an_optimal_pair_can_exclude_the_best_individual`](../../../tests/test_scheduling_complement.py#L45)

### E-30

**Offer a bounded, cost-aware screen against cheaper two-call policies**

Construct a linear-work complement to the historical leader. Compare a declared pair with the leader, top two and best addition after explicit costs. Distinguish an identical action set from a tie on fitted scores.

Offline development statistics cannot establish transfer. Equivalence requires mandatory independent probes, order-independent scoring and a common fallback.

Related work includes E2E-009, DSC-084, SRC-010.

- [`complement`](../../../src/librsi/search/history.py#L351)
- [`screen_pair`](../../../src/librsi/search/history.py#L416)
- [`search-history.md`](../../../docs/search-history.md)
- [`test_best_addition_uses_fallback_and_grid_ties_without_changing_shortlist`](../../../tests/test_search_complement.py#L43)
- [`test_equal_actions_differ_from_equal_fits_and_charges_are_independent`](../../../tests/test_search_complement.py#L59)
- [`test_pair_excluding_leader_can_win_by_half_a_count_and_only_break_even`](../../../tests/test_search_complement.py#L80)
- [`test_typed_grid_identity_rejects_duplicates_unknown_points_and_unsafe_costs`](../../../tests/test_search_complement.py#L100)
- [`test_real_search_and_checkpoint_bind_method_even_with_identical_action_order`](../../../tests/test_search_complement.py#L123)
- [`test_work_is_bounded_checked_and_never_invents_an_evaluation`](../../../tests/test_search_complement.py#L171)

### E-31

**Exercise the cheaper policy and economic screen from an installed package**

Reconstruct development snapshots in each isolated consumer, require the original comparator order and exact typed matches, count the avoided calls and compare the resulting decisions to the independent source analysis.

Uses only the development outcomes and registered costs. No target reanalysis or credit for hypothetical deployment.

Related work includes E2E-009, DSC-084, SRC-010.

- [`review`](../../../docs/implementation/audit/scheduling/pair_consumer.py#L21)
- [`test_paid_pair_has_equal_quality_at_higher_cost_without_calling_a_target`](../../../tests/test_audit_pair_consumer.py#L8)
- [`serving-results.md`](../../../docs/implementation/audit/routing/serving-results.md)
- [`serving-bab6fae.json.gz`](../../../docs/implementation/audit/evidence/serving-bab6fae.json.gz)
- [`verify`](../../../docs/implementation/audit/routing/review_serving.py#L477)
- [`test_equal_quality_pair_cannot_charge_fewer_or_more_calls_than_declared`](../../../tests/test_audit_review_serving.py#L73)

### H-62

**Settle a serving recommendation against the complete host clock**

Reconcile a later receipt with all elapsed time and explicit incremental costs. Never subtract previously recorded spend or reverse a hold. Make revised advice available locally and from saved evidence without dispatching the application.

The host has to bound all unknown implementation costs and disclose which interval includes data preparation. Causal attribution remains outside this local comparison.

Related work includes EVA-011, EVA-012, DSC-016.

- [`account_followup`](../../../src/librsi/tuning/accounting.py#L92)
- [`FollowUp.account`](../../../src/librsi/tuning/followup.py#L171)
- [`_project`](../../../src/librsi/autonomous/scenario.py#L155)
- [`tuning-followup.md`](../../../docs/tuning-followup.md)
- [`test_automatic_clock_prices_planning_and_first_execution_without_approval_wait`](../../../tests/test_tuning_accounting.py#L50)
- [`test_extra_per_request_cost_recomputes_repayment_and_blocks_the_batch`](../../../tests/test_tuning_accounting.py#L116)
- [`test_pricing_a_hold_cannot_erase_reasons_or_change_the_frozen_comparisons`](../../../tests/test_tuning_accounting.py#L138)
- [`test_precise_ledger_and_clock_disallow_a_positive_rounded_tie`](../../../tests/test_tuning_accounting.py#L154)
- [`test_archived_comparison_rejects_incomplete_clocks_or_invalid_prices`](../../../tests/test_tuning_accounting.py#L177)
- [`test_reopened_result_needs_a_saved_clock_and_exact_replay_before_repricing`](../../../tests/test_tuning_accounting.py#L185)

### E-32

**Reconcile the three observed follow-up invoices with inclusive elapsed time**

Use installed code and the frozen measurements. Match the independent host-only reversal on Python 3.12 without changing the statistical interval. Preserve every original hold.

All nine replays matched their input records, including one reversal against scanning. The host checks used three saved receipts. No new application observations, field qualification or realized benefit.

Related work includes EVA-011, DSC-089.

- [`review`](../../../docs/implementation/audit/routing/price_consumer.py#L72)
- [`compare`](../../../docs/implementation/audit/routing/price_consumer.py#L33)
- [`test_full_clock_alone_erases_one_gain_without_changing_an_overall_hold`](../../../tests/test_audit_price_consumer.py#L19)
- [`test_rehashed_price_cannot_hide_double_charging_or_changing_the_interval`](../../../tests/test_audit_price_consumer.py#L44)
- [`build-accounting.md`](../../../docs/implementation/audit/build-accounting.md)
- [`verify`](../../../docs/implementation/audit/routing/review_prices.py#L27)
- [`price-3239f26.json`](../../../docs/implementation/audit/evidence/price-3239f26.json)
- [`test_saved_replays_identify_all_wheels_and_reject_one_dissenting_result`](../../../tests/test_audit_price_consumer.py#L67)

### R-21

**Verify the host accounting interface in an isolated install**

Reproduce the public wheel and source distribution and exercise the new interface outside the checkout. Keep the earlier wheel and measurements independently traceable.

The repeat build matched. All 13 selected cases passed on the development install. Three Linux base installs replayed the earlier receipts. Full regression, coverage, CI and release to a registry remain open.

Related work includes DEP-004, REV-4, DSC-089.

- [`price-selection.json`](../../../docs/implementation/audit/price-selection.json)
- [`test_automatic_clock_prices_planning_and_first_execution_without_approval_wait`](../../../tests/test_tuning_accounting.py#L50)
- [`test_extra_per_request_cost_recomputes_repayment_and_blocks_the_batch`](../../../tests/test_tuning_accounting.py#L116)
- [`test_pricing_a_hold_cannot_erase_reasons_or_change_the_frozen_comparisons`](../../../tests/test_tuning_accounting.py#L138)
- [`test_precise_ledger_and_clock_disallow_a_positive_rounded_tie`](../../../tests/test_tuning_accounting.py#L154)
- [`test_archived_comparison_rejects_incomplete_clocks_or_invalid_prices`](../../../tests/test_tuning_accounting.py#L177)
- [`test_reopened_result_needs_a_saved_clock_and_exact_replay_before_repricing`](../../../tests/test_tuning_accounting.py#L185)
- [`test_short_horizon_reverses_the_verification_projection_without_another_call`](../../../tests/test_impact_scenarios.py#L24)
- [`test_original_vetoes_survive_improving_prices`](../../../tests/test_impact_scenarios.py#L123)
- [`test_exact_group_bound_and_extra_per_use_cost_preserve_strict_ties`](../../../tests/test_impact_scenarios.py#L175)
- [`test_exact_prior_bill_survives_round_trip_and_low_decimal_precision`](../../../tests/test_impact_scenarios.py#L212)
- [`build-accounting.md`](../../../docs/implementation/audit/build-accounting.md)
- [`candidate.py`](../../../docs/implementation/audit/candidate.py)
- [`rebuild.sh`](../../../docs/implementation/audit/rebuild.sh)
- [`build-3239f26.json`](../../../docs/implementation/audit/evidence/build-3239f26.json)
- [`installed-3239f26.json`](../../../docs/implementation/audit/evidence/installed-3239f26.json)

### H-63

**Keep exact named amounts across owner recovery**

Restore both neighboring whole amounts above 2^53, preserve a one-unit overrun and its cancellation, reject incomplete invoices, and leave the published remainder spendable.

Older operation records that rounded their amount require the original bills. Totals in usage can round a fractional amount.

Related work includes ECO-001, ECO-002, ECO-004, ECO-010.

- [`resources.md`](../../../docs/resources.md)
- [`display`](../../../src/librsi/_metering.py#L31)
- [`available`](../../../src/librsi/_metering.py#L38)
- [`test_named_charges_round_trip_without_hiding_a_unit_or_billing_twice`](../../../tests/test_ledger_invoices.py#L15)
- [`test_metered_overrun_remains_stopped_and_deduplicated_after_owner_recovery`](../../../tests/test_ledger_invoices.py#L37)
- [`test_spendable_remainder_never_rounds_past_a_parent_limit`](../../../tests/test_ledger_invoices.py#L49)
- [`test_recovery_requires_every_meter_even_with_a_fresh_digest`](../../../tests/test_ledger_invoices.py#L65)

### H-64

**Reconcile pending work and retries against native limits**

Check concurrent reservations, successful and failed results and retries at decimal and integer limits. Preserve exact invoices during native replay and owner import.

An action with no reservation still needs an independent dispatch limit. Incurred overruns go to the owner even when a proposed transition is refused.

Related work includes ECO-001, ECO-002, ECO-004.

- [`_accumulate`](../../../src/librsi/runtime/records.py#L98)
- [`RunState.exact_resource_usage`](../../../src/librsi/runtime/records.py#L433)
- [`RuntimeEngine.request`](../../../src/librsi/runtime/engine.py#L194)
- [`RuntimeEngine.submit`](../../../src/librsi/runtime/engine.py#L230)
- [`RuntimeEngine._assert_resource_budget`](../../../src/librsi/runtime/engine.py#L150)
- [`resources.md`](../../../docs/resources.md)
- [`test_parallel_charges_and_owner_restart_share_the_decimal_limit`](../../../tests/test_runtime_amounts.py#L57)
- [`test_neither_pending_nor_reported_work_can_round_below_the_cap`](../../../tests/test_runtime_amounts.py#L87)
- [`test_retry_is_issued_at_exact_limit_and_refused_one_increment_above`](../../../tests/test_runtime_amounts.py#L103)
- [`test_result_detail_survives_an_unchanged_v1_summary_and_governs_the_next_action`](../../../tests/test_runtime_amounts.py#L123)
- [`test_integer_native_bill_import_keeps_the_last_token_and_its_action_identity`](../../../tests/test_runtime_amounts.py#L148)
- [`test_budget_and_bills_reject_colliding_normalized_names`](../../../tests/test_runtime_amounts.py#L171)
- [`test_exact_meter_appears_on_a_persisted_large_aggregate`](../../../tests/test_runtime_amounts.py#L182)

### H-65

**Carry a remaining resource cap through the improvement workflow**

Apply the same comparison at admission, when allocating attempts and when checking returned charges. Reconcile the final workflow bill through restart.

The host supplies actual invoices and limits physical execution. Version 1 quotes retain their original rounding and may not leave room for every retry. Exact runtime admission applies to both versions.

Related work includes ECO-001, ECO-002, B20.

- [`resources.md`](../../../docs/resources.md)
- [`ImprovementBudget._allocation`](../../../src/librsi/improvement/records.py#L103)
- [`ImprovementWorkflow.run_managed`](../../../src/librsi/improvement/workflow.py#L280)
- [`next_improvement_action`](../../../src/librsi/improvement/replay.py#L21)
- [`_within_limits`](../../../src/librsi/protocol/controller.py#L79)
- [`_limits`](../../../src/librsi/protocol/records.py#L152)
- [`number`](../../../src/librsi/_metering.py#L13)
- [`test_three_full_quotes_fit_and_survive_each_retry`](../../../tests/test_improvement_amounts.py#L32)
- [`test_prior_quoted_attempt_remains_identifiable_and_replayable`](../../../tests/test_improvement_amounts.py#L66)
- [`test_managed_provider_cannot_round_its_claim_down_to_match_the_authorized_cap`](../../../tests/test_improvement_amounts.py#L94)
- [`test_controller_checks_distinct_large_amounts_before_creating_a_run`](../../../tests/test_improvement_amounts.py#L116)
- [`test_resource_names_cannot_mask_a_limit`](../../../tests/test_improvement_amounts.py#L146)
- [`test_second_cycle_takes_its_remainder_from_real_charges`](../../../tests/test_improvement_amounts.py#L156)
- [`test_decimal_exponent_does_not_grant_extra_units_at_admission`](../../../tests/test_improvement_amounts.py#L185)

### D-21

**Find settings in existing functions with an explicit menu**

Accept a bounded menu of approved settings on a trusted function without a literal type annotation. Reject unapproved and unstable inputs before dispatch. Verify the chosen change against independent checks.

Only fixed synchronous functions and approved defaulted keyword-only settings are eligible for automatic capture.

Related work includes DSC-016, B36, B46.

- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`_menu`](../../../src/librsi/tuning/scouting.py#L56)
- [`test_frozen_explicit_switches_survive_profiling_collection_and_qualification`](../../../tests/test_tuning_scout_spaces.py#L46)
- [`test_menu_replaces_only_its_function_controls_and_respects_project_tests`](../../../tests/test_tuning_scout_spaces.py#L95)
- [`test_invalid_function_controls_defaults_and_choices_never_start_workload`](../../../tests/test_tuning_scout_spaces.py#L135)
- [`test_explicit_menu_does_not_waive_source_and_default_checks`](../../../tests/test_tuning_scout_spaces.py#L168)

### R-22

**Qualify the revised budget and onboarding paths in a fresh installation**

Build and reproduce the revised public distributions. Check the current workflow and recovery from an installed consumer and compare supported local dependency configurations.

Five Linux dependency resolutions, 38 cases and two interrupted applications on eabcdef. Only the tested interruption, hosts and version transition are covered.

Related work includes DEP-004, REV-4, DSC-089, ECO-001.

- [`authority-selection.json`](../../../docs/implementation/audit/authority-selection.json)
- [`upgrade_consumer.py`](../../../docs/implementation/audit/upgrade_consumer.py)
- [`test_enforce_after_restart_never_dispatches_to_the_failed_fallback`](../../../tests/test_monitor_fallback.py#L98)
- [`test_silence_elapsed_time_and_expired_clearance_cannot_reopen_a_fallback`](../../../tests/test_monitor_fallback.py#L170)
- [`test_upgrade_inflight_pair_uses_only_paid_samples_and_the_original_head`](../../../tests/test_monitor_fallback.py#L268)
- [`test_boolean_candidate_cannot_inherit_integer_baselines_guardrail`](../../../tests/test_autonomous_config_identity.py#L47)
- [`test_transfer_and_rejection_history_separate_typed_choices`](../../../tests/test_autonomous_config_identity.py#L150)
- [`test_profile_cannot_supply_the_assumed_searches_or_count_target_calls`](../../../tests/test_selector_preflight.py#L43)
- [`test_paid_comparison_respects_the_affordable_candidate_limit_and_replays`](../../../tests/test_selector_preflight.py#L161)
- [`test_plausible_forecast_cannot_bypass_an_observed_direct_veto`](../../../tests/test_selector_preflight.py#L203)
- [`test_frozen_explicit_switches_survive_profiling_collection_and_qualification`](../../../tests/test_tuning_scout_spaces.py#L46)
- [`test_menu_replaces_only_its_function_controls_and_respects_project_tests`](../../../tests/test_tuning_scout_spaces.py#L95)
- [`test_host_receives_original_revision_for_serving_and_comparison`](../../../tests/test_procedure_baseline.py#L47)
- [`test_expression_report_replays_but_changed_host_adapter_requires_new_profile`](../../../tests/test_procedure_baseline.py#L73)
- [`test_named_charges_round_trip_without_hiding_a_unit_or_billing_twice`](../../../tests/test_ledger_invoices.py#L15)
- [`test_metered_overrun_remains_stopped_and_deduplicated_after_owner_recovery`](../../../tests/test_ledger_invoices.py#L37)
- [`test_parallel_charges_and_owner_restart_share_the_decimal_limit`](../../../tests/test_runtime_amounts.py#L57)
- [`test_result_detail_survives_an_unchanged_v1_summary_and_governs_the_next_action`](../../../tests/test_runtime_amounts.py#L123)
- [`test_three_full_quotes_fit_and_survive_each_retry`](../../../tests/test_improvement_amounts.py#L32)
- [`test_controller_checks_distinct_large_amounts_before_creating_a_run`](../../../tests/test_improvement_amounts.py#L116)
- [`test_resume_after_receipt_requires_the_original_improvement_request`](../../../tests/test_learning_quote_recovery.py#L24)
- [`test_historical_binary_summary_never_grants_an_overrun_on_resume`](../../../tests/test_runtime_recovery.py#L197)
- [`test_terminal_v1_rounding_refusal_can_only_replay_the_original_stop`](../../../tests/test_runtime_recovery.py#L256)
- [`test_large_float_result_cannot_round_down_to_the_providers_integer_cap`](../../../tests/test_runtime_recovery.py#L361)
- [`test_independent_handles_recover_an_interrupted_writer_and_serialize_competitors`](../../../tests/test_runtime_concurrency.py#L110)
- [`test_zero_and_decimal_margins_hold_at_exact_break_even`](../../../tests/test_allocation_precision.py#L16)
- [`test_depth_discounts_only_gains_and_never_known_costs`](../../../tests/test_allocation_precision.py#L67)
- [`test_session_rejects_full_obligation_before_dispatch_and_on_reopen`](../../../tests/test_session_value_precision.py#L100)
- [`test_unaffordable_fractional_charge_cannot_displace_a_funded_route`](../../../tests/test_session_value_precision.py#L146)
- [`test_profile_selection_and_scout_check_the_unrounded_coverage`](../../../tests/test_opportunity_order.py#L90)
- [`test_failed_reflection_keeps_its_reservations_across_reopen`](../../../tests/test_gepa_evidence.py#L168)
- [`test_gepa_inputs_are_frozen_reserved_and_replayed_without_more_calls`](../../../tests/test_gepa_evidence.py#L208)
- [`test_registered_solver_continues_past_rejected_symbolic_models`](../../../tests/test_solver_filters.py#L16)
- [`test_busiest_trial_loses_to_a_better_net_and_only_the_winner_runs`](../../../tests/test_tuning_priorities.py#L41)
- [`test_positive_forecast_does_not_weaken_qualification_or_retry_the_runner_up`](../../../tests/test_tuning_priorities.py#L75)
- [`test_measured_upper_bound_keeps_an_indivisible_unit_and_blocks_ties`](../../../tests/test_tuning_priorities.py#L145)
- [`test_short_reuse_window_stops_after_sampling`](../../../tests/test_runtime_storage_example.py#L13)
- [`test_installed_upgrade_keeps_prior_receipts_and_accounting`](../../../tests/test_audit_upgrade.py#L8)
- [`test_upgrade_rejects_missing_or_repeated_effects`](../../../tests/test_audit_upgrade.py#L20)
- [`test_cannot_hide_a_lost_price_panel_or_bad_restore`](../../../tests/test_audit_upgrade.py#L33)
- [`test_missing_fixture_correction_cannot_change_the_selection`](../../../tests/test_audit_upgrade.py#L44)
- [`validate`](../../../docs/implementation/audit/review_upgrade.py#L113)
- [`build-readiness.md`](../../../docs/implementation/audit/build-readiness.md)
- [`recovery`](../../../docs/implementation/audit/review_upgrade.py#L46)
- [`prices`](../../../docs/implementation/audit/review_upgrade.py#L83)
- [`rejected-eabcdef.json.gz`](../../../docs/implementation/audit/evidence/rejected-eabcdef.json.gz)
- [`build-eabcdef.json`](../../../docs/implementation/audit/evidence/build-eabcdef.json)
- [`discovery-runtime-eabcdef.json`](../../../docs/implementation/audit/evidence/discovery-runtime-eabcdef.json)
- [`exchange-runtime-eabcdef.json`](../../../docs/implementation/audit/evidence/exchange-runtime-eabcdef.json)
- [`installed-eabcdef.json`](../../../docs/implementation/audit/evidence/installed-eabcdef.json)
- [`ranges-eabcdef.json`](../../../docs/implementation/audit/evidence/ranges-eabcdef.json)
- [`price-eabcdef.json`](../../../docs/implementation/audit/evidence/price-eabcdef.json)
- [`upgrade-eabcdef.json`](../../../docs/implementation/audit/evidence/upgrade-eabcdef.json)

### H-66

**Bind the incumbent to the actual procedure the host serves**

Preserve the original implementation root for every unmodified call and a distinct version for a changed procedure. Reject ineligible changes before measurement.

A host must resolve the registered procedure and independently attest any implementation outside the stored definition.

Related work includes REP-005, REP-006, REP-010.

- [`computational-procedures.md`](../../../docs/computational-procedures.md)
- [`Target.procedure`](../../../src/librsi/autonomous/contracts.py#L108)
- [`test_host_receives_original_revision_for_serving_and_comparison`](../../../tests/test_procedure_baseline.py#L47)
- [`test_expression_report_replays_but_changed_host_adapter_requires_new_profile`](../../../tests/test_procedure_baseline.py#L73)
- [`test_normalized_initial_point_preserves_original_types_and_distinct_choices`](../../../tests/test_procedure_baseline.py#L103)
- [`test_substitution_only_procedure_is_executable_but_not_a_tuning_target`](../../../tests/test_procedure_baseline.py#L124)

### H-67

**Carry adverse fallback evidence into an authorized rollback**

Reopen a review that rejected both paths. Stop serving the failed fallback after enforcement and distinguish a fresh healthy measurement from an empty or unrelated observation.

Monitoring remains cooperative. Independently check which revision an external host actually serves.

Related work includes LIF-009.

- [`_fallback`](../../../src/librsi/lifecycle/controller.py#L42)
- [`_decision`](../../../src/librsi/autonomous/maintenance.py#L183)
- [`_measure`](../../../src/librsi/autonomous/maintenance.py#L106)
- [`lifecycle.md`](../../../docs/lifecycle.md)
- [`test_enforce_after_restart_never_dispatches_to_the_failed_fallback`](../../../tests/test_monitor_fallback.py#L98)
- [`test_authorized_retain_withdraws_a_serving_fallback_and_suspends_dependents`](../../../tests/test_monitor_fallback.py#L125)
- [`test_a_healthy_tracked_revision_keeps_serving_without_the_bad_fallback`](../../../tests/test_monitor_fallback.py#L142)
- [`test_fresh_later_paired_check_can_clear_a_pending_review`](../../../tests/test_monitor_fallback.py#L151)
- [`test_silence_elapsed_time_and_expired_clearance_cannot_reopen_a_fallback`](../../../tests/test_monitor_fallback.py#L170)
- [`test_paired_claim_rejects_an_unbound_stale_or_repeated_observation`](../../../tests/test_monitor_fallback.py#L183)
- [`test_restart_after_same_tick_check_recovers_measurement_and_distinct_withdrawal`](../../../tests/test_monitor_fallback.py#L219)
- [`test_restart_cannot_substitute_a_tracked_only_decision_for_a_paired_check`](../../../tests/test_monitor_fallback.py#L250)
- [`test_upgrade_inflight_pair_uses_only_paid_samples_and_the_original_head`](../../../tests/test_monitor_fallback.py#L268)

### E-33

**Compare forecast and funded searches before studying a selector**

Report the break-even count and preflight a proposed selector study against funded comparable searches. Check case granularity, probe depth, price and direct alternatives without giving unearned credit for adoption.

An application call is not necessarily a search. The host must identify genuinely comparable future work. A plausible investment does not establish transfer.

Related work includes E2E-009, DSC-084.

- [`SelectorPreflight._screen`](../../../src/librsi/autonomous/preflight.py#L79)
- [`select`](../../../src/librsi/autonomous/adaptation.py#L278)
- [`Request.plan`](../../../src/librsi/autonomous/contracts.py#L403)
- [`adaptive-search.md`](../../../docs/adaptive-search.md)
- [`selector_preflight.py`](../../../examples/selector_preflight.py)
- [`test_profile_cannot_supply_the_assumed_searches_or_count_target_calls`](../../../tests/test_selector_preflight.py#L43)
- [`test_depth_workload_and_real_compute_limits_veto_a_good_forecast`](../../../tests/test_selector_preflight.py#L74)
- [`test_immutable_bounds_require_all_direct_options_and_finite_amounts`](../../../tests/test_selector_preflight.py#L99)
- [`test_price_risk_discount_and_independent_direct_invoices_apply_before_history`](../../../tests/test_selector_preflight.py#L122)
- [`test_discount_roundoff_cannot_fund_a_tie_against_a_direct_alternative`](../../../tests/test_selector_preflight.py#L145)
- [`test_paid_comparison_respects_the_affordable_candidate_limit_and_replays`](../../../tests/test_selector_preflight.py#L161)
- [`test_strong_direct_option_holds_selector_only_and_ordinary_search_still_runs`](../../../tests/test_selector_preflight.py#L188)
- [`test_plausible_forecast_cannot_bypass_an_observed_direct_veto`](../../../tests/test_selector_preflight.py#L203)
- [`test_example_keeps_an_open_question_separate_from_funded_evidence`](../../../tests/test_selector_preflight.py#L220)

### H-68

**Check guardrails on the exact typed candidate**

Avoid treating False, zero and other numerically equal but distinct settings as a shared baseline. Verify that a challenger violating a constraint on fresh observations cannot become active.

Preserving typed identities cannot establish that an external evaluator was correct or that its cases were independent.

Related work includes EVA-012, LIF-008.

- [`_check_verification`](../../../src/librsi/autonomous/engine.py#L447)
- [`_recover_mix`](../../../src/librsi/autonomous/engine.py#L407)
- [`Survey.evaluate_stage`](../../../src/librsi/autonomous/qualification.py#L114)
- [`Development.score`](../../../src/librsi/autonomous/ranking.py#L32)
- [`RSI.improve`](../../../src/librsi/autonomous/client.py#L253)
- [`autonomous.md`](../../../docs/autonomous.md)
- [`test_typed_change_between_serving_reads_stops_before_evaluation`](../../../tests/test_autonomous_config_identity.py#L23)
- [`test_boolean_candidate_cannot_inherit_integer_baselines_guardrail`](../../../tests/test_autonomous_config_identity.py#L47)
- [`test_validation_of_noisy_integer_winner_does_not_cover_steady_boolean`](../../../tests/test_autonomous_config_identity.py#L113)
- [`test_transfer_and_rejection_history_separate_typed_choices`](../../../tests/test_autonomous_config_identity.py#L150)
- [`test_frequency_veto_and_recovery_use_paid_typed_measurements`](../../../tests/test_autonomous_config_identity.py#L190)

### H-69

**Resume a learning pass across the change to retry accounting**

Reopen an already applied pass after verification was recorded on the prior version. Preserve the native request and reject unrelated drift without repeating the external effects.

This applies to the fixed one-cycle learning pass. Other clients still need the exact request used for their native run.

Related work includes AUD-002, AUD-010.

- [`improve`](../../../src/librsi/facade/learning_workflows.py#L160)
- [`test_resume_after_receipt_requires_the_original_improvement_request`](../../../tests/test_learning_quote_recovery.py#L24)
- [`resources.md`](../../../docs/resources.md)

### H-70

**Order measured opportunities before rounding display shares**

For coincident floating-point shares, choose the largest exact measured share. Apply coverage gates to the raw totals.

Aggregate counters are observations of this window. Their relative size does not predict savings.

Related work includes B36, B46.

- [`Activity.rank`](../../../src/librsi/tuning/activity.py#L253)
- [`ProfileReport._covers`](../../../src/librsi/tuning/profiling.py#L222)
- [`scout`](../../../src/librsi/tuning/scouting.py#L162)
- [`select`](../../../src/librsi/tuning/selection.py#L26)
- [`test_automatic_and_direct_selection_distinguish_equal_display_shares`](../../../tests/test_opportunity_order.py#L40)
- [`test_zero_totals_error_thresholds_and_true_ties`](../../../tests/test_opportunity_order.py#L68)
- [`test_profile_selection_and_scout_check_the_unrounded_coverage`](../../../tests/test_opportunity_order.py#L90)
- [`activity.md`](../../../docs/activity.md)

### H-71

**Keep final cases out of optimizer reflections**

For a registered GEPA proposer, check the actual examples available to its reflection callback against the declared development cases. Stop overlap before exposing any data.

Opaque wrappers and host callbacks can introduce other data. Pre-upgrade histories cannot recover undeclared private examples. Callable tuning refuses a selected direct GEPA method because its case identities are encoded.

Related work includes DSP-008, EVA-010.

- [`GEPAProposer._binding`](../../../src/librsi/reasoning/dspy/optimization.py#L331)
- [`_gepa_inputs`](../../../src/librsi/autonomous/client.py#L34)
- [`Request.development_evidence`](../../../src/librsi/autonomous/contracts.py#L228)
- [`Request.gepa_payloads`](../../../src/librsi/autonomous/contracts.py#L243)
- [`_fingerprints`](../../../src/librsi/autonomous/journal.py#L737)
- [`prepare`](../../../src/librsi/tuning/study.py#L425)
- [`test_reflection_overlap_stops_before_dispatch`](../../../tests/test_gepa_evidence.py#L92)
- [`test_stage_tags_cannot_hide_identical_untagged_inputs`](../../../tests/test_gepa_evidence.py#L109)
- [`test_tagged_private_examples_cannot_cross_runs_in_either_direction`](../../../tests/test_gepa_evidence.py#L122)
- [`test_callable_tuning_declines_only_selected_gepa_before_dispatch`](../../../tests/test_gepa_evidence.py#L148)
- [`test_failed_reflection_keeps_its_reservations_across_reopen`](../../../tests/test_gepa_evidence.py#L168)
- [`test_undeclared_groups_and_calibration_references_are_not_private_training`](../../../tests/test_gepa_evidence.py#L192)
- [`test_gepa_inputs_are_frozen_reserved_and_replayed_without_more_calls`](../../../tests/test_gepa_evidence.py#L208)
- [`test_private_cases_and_protected_groups_stay_disjoint_across_runs`](../../../tests/test_gepa_evidence.py#L246)
- [`test_old_report_without_private_case_binding_is_historical_only`](../../../tests/test_gepa_evidence.py#L268)
- [`autonomous.md`](../../../docs/autonomous.md)

### H-72

**Honor historical terminal decisions and exact native accounting together**

Replay prior large amounts and terminal retry refusals with exact identity. Reconcile mixed large integer totals and later fractional charges without granting extra work.

Event-only replay can derive today's integer summary from ambiguous old events. Use the verified store to recover a historical state identity. Overdrawn histories require reconciliation.

Related work includes ECO-001, ECO-002, ECO-004.

- [`RuntimeEngine._original_refusal`](../../../src/librsi/runtime/engine.py#L504)
- [`RunState._original_usage`](../../../src/librsi/runtime/records.py#L437)
- [`SQLiteRuntimeStore._check_projections`](../../../src/librsi/runtime/sqlite.py#L170)
- [`_within_limits`](../../../src/librsi/protocol/controller.py#L79)
- [`ImprovementWorkflow.run_managed`](../../../src/librsi/improvement/workflow.py#L280)
- [`test_original_v1_prefix_resumes_exactly_and_accepts_a_current_append`](../../../tests/test_runtime_recovery.py#L175)
- [`test_historical_binary_summary_never_grants_an_overrun_on_resume`](../../../tests/test_runtime_recovery.py#L197)
- [`test_terminal_v1_rounding_refusal_can_only_replay_the_original_stop`](../../../tests/test_runtime_recovery.py#L256)
- [`test_modern_mixed_invoices_preserve_exact_remainder_across_restart`](../../../tests/test_runtime_recovery.py#L293)
- [`test_external_limits_compare_the_decimal_amount_of_an_existing_large_float`](../../../tests/test_runtime_recovery.py#L329)
- [`test_large_float_result_cannot_round_down_to_the_providers_integer_cap`](../../../tests/test_runtime_recovery.py#L361)
- [`resources.md`](../../../docs/resources.md)

### H-73

**Serialize transactions on a shared runtime store**

Share one SQLite runtime store across reader and writer threads without nested transactions. Check separate connections and committed visibility as well.

SQLite contention and external side effects are still host responsibilities.

Related work includes AUD-009, REV-3.

- [`SQLiteRuntimeStore.append`](../../../src/librsi/runtime/sqlite.py#L292)
- [`SQLiteRuntimeStore._read_history`](../../../src/librsi/runtime/sqlite.py#L452)
- [`SQLiteRuntimeStore.close`](../../../src/librsi/runtime/sqlite.py#L485)
- [`test_shared_connection_waits_for_the_complete_transaction`](../../../tests/test_runtime_concurrency.py#L76)
- [`test_independent_handles_recover_an_interrupted_writer_and_serialize_competitors`](../../../tests/test_runtime_concurrency.py#L110)

### H-74

**Continue constrained search past ineligible models**

Apply feasibility and equivalence filters to successive satisfying integer models for a registered constraint strategy. Bound the search, retain cancellation and charge only for issued evaluations.

A finite scan can miss eligible models. Host predicates must be stable and the external proposer budget cannot expand.

Related work includes SRC-006, SRC-009.

- [`ConstraintStrategy.first_eligible`](../../../src/librsi/search/strategies.py#L248)
- [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342)
- [`test_registered_solver_continues_past_rejected_symbolic_models`](../../../tests/test_solver_filters.py#L16)
- [`test_solver_honors_equivalence_across_pending_and_recovered_tickets`](../../../tests/test_solver_filters.py#L38)
- [`test_solver_caps_filter_work_without_retrying_the_symbolic_predicate`](../../../tests/test_solver_filters.py#L71)
- [`test_solver_stops_between_models_on_cancellation`](../../../tests/test_solver_filters.py#L101)
- [`test_solver_provider_can_still_abstain_after_one_proposal`](../../../tests/test_solver_filters.py#L122)
- [`search.md`](../../../docs/search.md)

### H-75

**Compare expected value and costs before rounding**

Stop on exact ties, keep real one-unit gains, preserve failures and discount only potential benefits in a recursive forecast.

The host supplies traffic, costs, qualification and gains. Very deep discount powers round conservatively.

Related work includes ECO-005, ECO-006, ECO-007, ECO-008, ECO-011, ECO-012.

- [`AllocationPolicy._estimate`](../../../src/librsi/resources/allocation.py#L159)
- [`AllocationPolicy.choose`](../../../src/librsi/resources/allocation.py#L200)
- [`_discount`](../../../src/librsi/resources/allocation.py#L30)
- [`resources.md`](../../../docs/resources.md)
- [`test_zero_and_decimal_margins_hold_at_exact_break_even`](../../../tests/test_allocation_precision.py#L16)
- [`test_integer_volumes_and_history_keep_the_last_spendable_unit`](../../../tests/test_allocation_precision.py#L35)
- [`test_choose_uses_exact_returns_and_costs_before_display_rounding`](../../../tests/test_allocation_precision.py#L52)
- [`test_depth_discounts_only_gains_and_never_known_costs`](../../../tests/test_allocation_precision.py#L67)
- [`test_nonterminating_mean_and_discount_do_not_authorize_a_tie`](../../../tests/test_allocation_precision.py#L89)
- [`test_consumable_records_keep_failures_and_require_real_traffic`](../../../tests/test_allocation_precision.py#L112)

### H-76

**Preserve actual stage costs and exact session decisions**

Reconcile all stage charges and control strict margins and cost-per-success ties in session decisions. Inspect actual activation of funded work.

Estimates cannot establish traffic or success probability. New decision reports include exact ratios for rounded numbers. Discovery has a separate ranker.

Related work includes ECO-005, ECO-008, EXT-024.

- [`Policy._value`](../../../src/librsi/sessions/policies.py#L139)
- [`Policy._estimate`](../../../src/librsi/sessions/policies.py#L200)
- [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280)
- [`Investigation._options`](../../../src/librsi/sessions/rounds.py#L125)
- [`total`](../../../src/librsi/sessions/host.py#L46)
- [`test_large_integer_traffic_gain_and_margin_ties_never_buy`](../../../tests/test_session_value_precision.py#L18)
- [`test_exact_net_order_and_strict_margin_survive_equal_display_values`](../../../tests/test_session_value_precision.py#L32)
- [`test_underflowing_surplus_requests_no_further_intervention`](../../../tests/test_session_value_precision.py#L53)
- [`test_rank_exact_cost_per_success_before_stable_ties`](../../../tests/test_session_value_precision.py#L63)
- [`test_risk_retains_adverse_costs_and_all_invoice_components`](../../../tests/test_session_value_precision.py#L77)
- [`test_session_rejects_full_obligation_before_dispatch_and_on_reopen`](../../../tests/test_session_value_precision.py#L100)
- [`test_session_least_cost_distinguishes_small_confirmation_prices`](../../../tests/test_session_value_precision.py#L127)
- [`test_unaffordable_fractional_charge_cannot_displace_a_funded_route`](../../../tests/test_session_value_precision.py#L146)
- [`session-policies.md`](../../../docs/session-policies.md)

### D-22

**Choose an affordable trial by its expected incremental value**

Connect a measured window and separate opportunity assumptions to a prepared trial, keep the call ceiling, explain abstentions, run only the chosen comparison and leave the application unchanged.

A measurement window supports prioritization. It cannot establish transfer or net improvement by itself.

Related work includes B36, B46, ECO-007, ECO-008.

- [`prioritize`](../../../src/librsi/tuning/priorities.py#L115)
- [`TrialEstimate._ceiling`](../../../src/librsi/tuning/priorities.py#L64)
- [`TrialDecision.run`](../../../src/librsi/tuning/priorities.py#L93)
- [`_candidates`](../../../src/librsi/tuning/selection.py#L59)
- [`AllocationPolicy._estimate`](../../../src/librsi/resources/allocation.py#L159)
- [`test_busiest_trial_loses_to_a_better_net_and_only_the_winner_runs`](../../../tests/test_tuning_priorities.py#L41)
- [`test_positive_forecast_does_not_weaken_qualification_or_retry_the_runner_up`](../../../tests/test_tuning_priorities.py#L75)
- [`test_inadequate_dropped_or_cancelled_work_cannot_consume_an_alternative`](../../../tests/test_tuning_priorities.py#L92)
- [`test_declared_utility_requires_a_ceiling_and_retains_failed_history`](../../../tests/test_tuning_priorities.py#L121)
- [`test_measured_upper_bound_keeps_an_indivisible_unit_and_blocks_ties`](../../../tests/test_tuning_priorities.py#L145)
- [`test_profile_self_time_can_supply_a_cap_only_with_adequate_coverage`](../../../tests/test_tuning_priorities.py#L161)
- [`activity.md`](../../../docs/activity.md)

### E-34

**Evaluate a local opportunity choice on the framework's own storage**

Freeze the same new search results for both archive types. Compare post-cost file volume with the strongest qualified alternative and keeping current storage.

Synthetic orders, local file lengths and three related interpreters cannot establish field usefulness or timing guarantees.

Related work includes ECO-008, AUD-009.

- [`runtime-protocol.md`](../../../docs/implementation/audit/runtime-protocol.md)
- [`run`](../../../examples/tune_runtime.py#L83)
- [`activity.md`](../../../docs/activity.md)
- [`test_short_reuse_window_stops_after_sampling`](../../../tests/test_runtime_storage_example.py#L13)
- [`test_actual_sqlite_files_restore_the_same_evidence_and_reconcile_the_trial`](../../../tests/test_runtime_storage_example.py#L24)

### E-35

**Compare measured storage returns and actual restoration on fresh search results**

Apply the frozen protocol to the installed candidate. Keep every loss, report file-volume break-even and compare the forecast to the alternative.

The first choice leaves 53.65 MB of projected file savings unused. Two of 48 short answers grew. There is no measured overall latency gain or field qualification.

Related work includes ECO-008, AUD-009.

- [`runtime_observe.py`](../../../docs/implementation/audit/runtime_observe.py)
- [`runtime-results.md`](../../../docs/implementation/audit/runtime-results.md)
- [`review`](../../../docs/implementation/audit/review_runtime.py#L193)
- [`ledger`](../../../docs/implementation/audit/review_runtime.py#L101)
- [`test_both_prices_and_every_loss_on_fresh_orders`](../../../tests/test_audit_storage_panel.py#L8)
- [`test_storage_panel_rejects_replacement_and_content_mismatch`](../../../tests/test_audit_storage_panel.py#L26)
- [`test_cannot_hide_a_file_or_rewrite_the_original_decision`](../../../tests/test_audit_storage_panel.py#L46)
- [`storage-eabcdef-312.json.gz`](../../../docs/implementation/audit/evidence/storage-eabcdef-312.json.gz)
- [`storage-eabcdef-313.json.gz`](../../../docs/implementation/audit/evidence/storage-eabcdef-313.json.gz)
- [`storage-eabcdef-314.json.gz`](../../../docs/implementation/audit/evidence/storage-eabcdef-314.json.gz)

### D-23

**Price a small paired pilot before choosing a larger trial**

Allow a separately authorized, bounded comparison of approved settings on disjoint inputs. Retain losses and vetoes, charge the pilot and choose at most one later trial. Preserve qualification and leave the active settings alone.

In-memory pilot pricing and replay. Use actual whole-study costs and separate confirmation before any adoption. Host prices are estimates and recorded outcomes may be noisy.

Related work includes ECO-008, AUD-009, EVA-012.

- [`test_prices_all_pilots_then_runs_only_one_fresh_comparison`](../../../tests/test_tuning_pilot.py#L79)
- [`test_pilot_replay_rejects_edited_claims_even_with_new_digests`](../../../tests/test_tuning_pilot.py#L123)
- [`test_call_and_cost_caps_are_inclusive_and_apply_before_sampling`](../../../tests/test_tuning_pilot.py#L148)
- [`test_ceiling_tie_and_historical_failures_leave_the_pilot_unstarted`](../../../tests/test_tuning_pilot.py#L169)
- [`test_positive_pilot_can_fail_qualification_without_funding_second_choice`](../../../tests/test_tuning_pilot.py#L186)
- [`test_hard_constraints_and_reference_veto_override_large_primary_gain`](../../../tests/test_tuning_pilot.py#L197)
- [`test_same_input_or_group_never_counts_as_later_evidence`](../../../tests/test_tuning_pilot.py#L211)
- [`test_cancellation_blocks_concurrent_trial_and_preserves_the_first_charge`](../../../tests/test_tuning_pilot.py#L241)
- [`test_failed_pilot_cannot_resample_or_silently_change_reports`](../../../tests/test_tuning_pilot.py#L275)
- [`test_per_use_price_and_measured_work_keep_exact_large_unit`](../../../tests/test_tuning_pilot.py#L297)
- [`test_pay_for_actual_project_calls_and_keep_tests_out_of_effect`](../../../tests/test_tuning_pilot_hosts.py#L35)
- [`test_operation_uses_matched_output_identity_and_exact_quote`](../../../tests/test_tuning_pilot_hosts.py#L98)
- [`test_repeated_timing_paid_once_per_dispatch_and_groups_collapse`](../../../tests/test_tuning_pilot_hosts.py#L142)
- [`test_dropped_window_or_one_ineligible_member_holds_the_entire_family`](../../../tests/test_tuning_pilot_hosts.py#L164)
- [`tuning-pilot.md`](../../../docs/tuning-pilot.md)
- [`design`](../../../src/librsi/tuning/_pilot_plan.py#L343)
- [`PilotStudy.run`](../../../src/librsi/tuning/pilot.py#L218)
- [`assess`](../../../src/librsi/tuning/_pilot_review.py#L49)
- [`verify_pilot`](../../../src/librsi/tuning/_pilot_review.py#L135)

### E-36

**Freeze a comparison of pilot pricing and simpler direct policies**

Use new groups and a changed mix. Compare against doing nothing, the original forecast and simple direct alternatives under explicit prices.

The first comparison informed this design. It cannot supply new evaluation data.

Related work includes ECO-008, AUD-009.

- [`pilot-protocol.md`](../../../docs/implementation/audit/pilot-protocol.md)
- [`runtime-results.md`](../../../docs/implementation/audit/runtime-results.md)
- [`tune_runtime.py`](../../../examples/tune_runtime.py)

### E-37

**Measure where a priced pilot helps and where its cost dominates**

Measure all policies as registered, including pilot overhead and any negative results. Report conditions where a direct option is preferable.

The pilot beat the ordinary forecast in one of four scenarios. It lost to the better direct rule in three. No estimate of frequency in the field.

Related work includes ECO-008, AUD-009.

- [`pilot_observe.py`](../../../docs/implementation/audit/pilot_observe.py)
- [`pilot-protocol.md`](../../../docs/implementation/audit/pilot-protocol.md)
- [`pilot-results.md`](../../../docs/implementation/audit/pilot-results.md)
- [`review_pilot.py`](../../../docs/implementation/audit/review_pilot.py)
- [`pilot-61d6206.json.gz`](../../../docs/implementation/audit/evidence/pilot-61d6206.json.gz)
- [`test_priced_screen_can_earn_its_cost_or_decline_at_a_loss`](../../../tests/test_audit_pilot_results.py#L11)
- [`test_reordering_omission_or_optimistic_repricing_cannot_pass_review`](../../../tests/test_audit_pilot_results.py#L49)

### R-23

**Rebuild and verify latest opportunity selection from a clean consumer**

Check both source artifacts, the isolated selection, and the separation between pilot evidence and independent qualification.

The isolated pilot checks missed unequal group sizes, shared substitutes and moving a profile. Keep this build as a measurement reference.

Related work includes DEP-004, REV-4, DSC-089.

- [`pilot-selection.json`](../../../docs/implementation/audit/pilot-selection.json)
- [`test_prices_all_pilots_then_runs_only_one_fresh_comparison`](../../../tests/test_tuning_pilot.py#L79)
- [`test_pilot_replay_rejects_edited_claims_even_with_new_digests`](../../../tests/test_tuning_pilot.py#L123)
- [`test_call_and_cost_caps_are_inclusive_and_apply_before_sampling`](../../../tests/test_tuning_pilot.py#L148)
- [`test_positive_pilot_can_fail_qualification_without_funding_second_choice`](../../../tests/test_tuning_pilot.py#L186)
- [`test_hard_constraints_and_reference_veto_override_large_primary_gain`](../../../tests/test_tuning_pilot.py#L197)
- [`test_same_input_or_group_never_counts_as_later_evidence`](../../../tests/test_tuning_pilot.py#L211)
- [`test_cancellation_blocks_concurrent_trial_and_preserves_the_first_charge`](../../../tests/test_tuning_pilot.py#L241)
- [`test_per_use_price_and_measured_work_keep_exact_large_unit`](../../../tests/test_tuning_pilot.py#L297)
- [`test_pay_for_actual_project_calls_and_keep_tests_out_of_effect`](../../../tests/test_tuning_pilot_hosts.py#L35)
- [`test_operation_uses_matched_output_identity_and_exact_quote`](../../../tests/test_tuning_pilot_hosts.py#L98)
- [`test_repeated_timing_paid_once_per_dispatch_and_groups_collapse`](../../../tests/test_tuning_pilot_hosts.py#L142)
- [`test_atomic_family_recovers_once_without_spending_again`](../../../tests/test_tuning_pilot_journal.py#L76)
- [`test_cannot_sample_an_already_exposed_group_even_under_another_run`](../../../tests/test_tuning_pilot_journal.py#L107)
- [`test_shared_profile_claim_excludes_competing_studies_until_abort`](../../../tests/test_tuning_pilot_journal.py#L125)
- [`test_uncertain_dispatch_survives_process_exit_without_another_callback`](../../../tests/test_tuning_pilot_journal.py#L197)
- [`test_edited_journal_or_missing_reservation_refuses_replay`](../../../tests/test_tuning_pilot_journal.py#L224)
- [`test_resume_selected_trial_without_unrelated_activity_or_pilot_records`](../../../tests/test_tuning_pilot_journal.py#L250)
- [`test_failed_later_binding_cannot_claim_an_earlier_name_or_its_evidence`](../../../tests/test_tuning_pilot_journal.py#L280)
- [`build-pilot.md`](../../../docs/implementation/audit/build-pilot.md)
- [`build-61d6206.json`](../../../docs/implementation/audit/evidence/build-61d6206.json)
- [`installed-61d6206.json`](../../../docs/implementation/audit/evidence/installed-61d6206.json)

### H-77

**Keep pilot authorization and exposure boundaries after restart**

Reserve the complete measured family before application calls and keep results and charges under the corresponding target leases. Reject a changed plan or uncertain attempt and enforce the same group fences after reopening.

One trusted local profile at a time. A process cannot force an arbitrary external callback to stop.

Related work includes ECO-008, AUD-009, REP-006, EVA-012.

- [`_open`](../../../src/librsi/tuning/_pilot_journal.py#L345)
- [`pilot_record`](../../../src/librsi/tuning/_pilot_journal.py#L270)
- [`resume_pilot`](../../../src/librsi/tuning/pilot.py#L296)
- [`bind_all`](../../../src/librsi/autonomous/journal.py#L51)
- [`tuning-pilot.md`](../../../docs/tuning-pilot.md)
- [`test_atomic_family_recovers_once_without_spending_again`](../../../tests/test_tuning_pilot_journal.py#L76)
- [`test_cannot_sample_an_already_exposed_group_even_under_another_run`](../../../tests/test_tuning_pilot_journal.py#L107)
- [`test_shared_profile_claim_excludes_competing_studies_until_abort`](../../../tests/test_tuning_pilot_journal.py#L125)
- [`test_uncertain_dispatch_survives_process_exit_without_another_callback`](../../../tests/test_tuning_pilot_journal.py#L197)
- [`test_edited_journal_or_missing_reservation_refuses_replay`](../../../tests/test_tuning_pilot_journal.py#L224)
- [`test_one_local_profile_and_distinct_run_ids_required`](../../../tests/test_tuning_pilot_journal.py#L239)
- [`test_resume_selected_trial_without_unrelated_activity_or_pilot_records`](../../../tests/test_tuning_pilot_journal.py#L250)
- [`test_failed_later_binding_cannot_claim_an_earlier_name_or_its_evidence`](../../../tests/test_tuning_pilot_journal.py#L280)

### D-24

**Trace guarded constructors and exclude mutually exclusive repeated calls**

Connect an early-return entry point to the observed leaf on the continuing path. Suppress leads based only on different branches of a conditional expression.

Only simple leading return or raise guards support service binding. Separate statements can still depend on related conditions. Host measurements remain necessary.

Related work includes DSC-012, DSC-013, B36.

- [`instance_calls`](../../../src/librsi/discovery/understand/_services.py#L105)
- [`Analysis._branches`](../../../src/librsi/discovery/understand/_signals.py#L192)
- [`understand.md`](../../../docs/understand.md)
- [`tuning-service.md`](../../../docs/tuning-service.md)
- [`test_terminal_guards_preserve_entry_test_and_benchmark_paths`](../../../tests/test_understand_branches.py#L34)
- [`test_guards_do_not_authorize_conditional_or_ambiguous_dispatch`](../../../tests/test_understand_branches.py#L87)
- [`test_only_compatible_repeat_sites_contribute_to_priority`](../../../tests/test_understand_branches.py#L124)

### H-78

**Bind a paid pilot to the same profile and request through handover**

Refuse an inconsistent profile, a second request claiming the run ID and a missing or changed decision before paying for work. A rejected concurrent attempt must report zero spend.

Coordination requires the original local profile. Replicated files are outside its control.

Related work includes ECO-008, REP-006, AUD-009.

- [`check_pilot`](../../../src/librsi/autonomous/journal.py#L259)
- [`check_main`](../../../src/librsi/tuning/_pilot_journal.py#L210)
- [`resume_pilot`](../../../src/librsi/tuning/pilot.py#L296)
- [`tuning-pilot.md`](../../../docs/tuning-pilot.md)
- [`test_selected_main_requires_its_profile_at_dispatch`](../../../tests/test_tuning_pilot_authority.py#L23)
- [`test_profile_object_cannot_redirect_sampling_or_handoff`](../../../tests/test_tuning_pilot_authority.py#L48)
- [`test_resume_rechecks_exact_receipt_under_the_native_lease`](../../../tests/test_tuning_pilot_authority.py#L66)
- [`test_live_claim_blocks_conflicting_targets_and_refused_attempt_bills_nothing`](../../../tests/test_tuning_pilot_authority.py#L92)
- [`test_claim_arriving_between_preflight_and_reservation_wins`](../../../tests/test_tuning_pilot_authority.py#L132)
- [`test_aborted_retry_cannot_claim_old_charges_or_grant_main_authority`](../../../tests/test_tuning_pilot_authority.py#L160)
- [`test_legacy_receipts_are_verifiable_but_cannot_fund_new_work`](../../../tests/test_tuning_pilot_authority.py#L190)
- [`test_prior_native_collision_flags_review_without_changing_the_receipt`](../../../tests/test_tuning_pilot_authority.py#L215)

### H-79

**Price the requests the chosen trial can actually serve**

Reject a negative request mix even when the average family improves. Check substitute call forms, bound defaults and deterministic eligibility, preserving the older evidence format for review.

An adaptive search can decide to try a different setting. The pilot never grants deployment.

Related work includes ECO-008, EVA-012, AUD-009.

- [`_roster`](../../../src/librsi/tuning/_pilot_plan.py#L224)
- [`_identity_parts`](../../../src/librsi/tuning/_pilot_plan.py#L111)
- [`_grid_rank`](../../../src/librsi/tuning/_pilot_plan.py#L191)
- [`assess`](../../../src/librsi/tuning/_pilot_review.py#L49)
- [`tuning-pilot.md`](../../../docs/tuning-pilot.md)
- [`test_request_losses_veto_a_positive_group_estimate`](../../../tests/test_tuning_pilot_review.py#L72)
- [`test_request_ceiling_and_decimal_conversion_keep_the_exact_tie`](../../../tests/test_tuning_pilot_review.py#L87)
- [`test_v1_verifies_the_original_group_only_decision`](../../../tests/test_tuning_pilot_review.py#L103)
- [`test_substitute_must_match_lookup_without_expanding_development_forms`](../../../tests/test_tuning_pilot_review.py#L137)
- [`test_routed_fallback_can_handle_a_new_form_outside_the_active_branch`](../../../tests/test_tuning_pilot_review.py#L164)
- [`test_shared_substitute_binds_hidden_defaults_across_components`](../../../tests/test_tuning_pilot_review.py#L188)
- [`test_shared_method_is_tunable_elsewhere_and_accepts_named_inputs`](../../../tests/test_tuning_pilot_review.py#L218)
- [`test_typed_grid_rank_and_no_second_pilot_on_a_sampled_trial`](../../../tests/test_tuning_pilot_review.py#L254)
- [`test_real_grid_checks_reachability_without_expanding_large_grids`](../../../tests/test_tuning_pilot_review.py#L283)

### H-80

**Isolate project regression families throughout a measured study**

A fresh input sharing a declared family with a project check must be kept out of estimation, qualification, pilot and later confirmation before invoking the application.

A declared input argument connects project tests and requests. Arbitrary host labels alone cannot identify every related project case.

Related work includes EVA-012, DSC-016, DSC-089.

- [`grouped`](../../../src/librsi/tuning/_cases.py#L201)
- [`freeze_calls`](../../../src/librsi/tuning/_cases.py#L284)
- [`test_capture_keeps_project_families_out_of_each_split`](../../../tests/test_tuning_project_families.py#L63)
- [`test_pilot_and_later_panels_cannot_reuse_related_project_checks`](../../../tests/test_tuning_project_families.py#L82)
- [`test_explicit_grouping_applies_to_keywords_defaults_and_caller_labels`](../../../tests/test_tuning_project_families.py#L118)
- [`test_default_argument_and_textual_alias_share_a_project_family`](../../../tests/test_tuning_project_families.py#L141)
- [`test_matching_labels_dont_make_two_grouping_rules_interchangeable`](../../../tests/test_tuning_project_families.py#L158)
- [`tuning.md`](../../../docs/tuning.md)
- [`tuning-capture.md`](../../../docs/tuning-capture.md)
- [`tuning-followup.md`](../../../docs/tuning-followup.md)

### H-81

**Retain exposure to related pilots when confirming future outcomes**

A shared challenger cannot reuse the other pilots’ measurements or group labels as fresh follow-up evidence, including after reopen.

A local pilot knows only explicit groups, bound case identities and the candidates in its family.

Related work includes DSC-016, EVA-012, AUD-009.

- [`test_sibling_requests_and_groups_never_become_confirmation`](../../../tests/test_tuning_pilot_family.py#L92)
- [`test_unselected_sibling_reservations_survive_a_new_native_id`](../../../tests/test_tuning_pilot_family.py#L112)
- [`test_early_abort_still_protects_the_whole_registered_family`](../../../tests/test_tuning_pilot_family.py#L122)
- [`test_missing_peer_reservation_after_planning_stops_dispatch`](../../../tests/test_tuning_pilot_family.py#L137)
- [`test_other_method_default_cannot_return_disguised_as_a_new_input`](../../../tests/test_tuning_pilot_family.py#L151)
- [`test_deleted_claim_cannot_silently_erase_the_attached_history`](../../../tests/test_tuning_pilot_family.py#L191)
- [`_protect`](../../../src/librsi/tuning/_pilot_plan.py#L158)
- [`fresh_panel`](../../../src/librsi/tuning/_pilot_journal.py#L248)
- [`_Source.verify`](../../../src/librsi/tuning/_follow_journal.py#L41)
- [`tuning-pilot.md`](../../../docs/tuning-pilot.md)
- [`tuning-followup.md`](../../../docs/tuning-followup.md)

### E-38

**Test a fixed expert shortlist inside both selector evidence gates**

Bind known direct choices, costs and order into the selector study. Check both gates, excluded configurations, interrupted work and the price of stronger direct controls.

The fixed two-point rule weakly dominates the recorded synthetic proposals on their designed support at equal probe cost. No new qualification or general gain follows.

Related work includes E2E-009, DSC-084, AUD-011.

- [`test_direct_order_is_immutable_exact_and_bound_to_the_source`](../../../tests/test_fixed_probes.py#L32)
- [`test_unsafe_declarations_are_rejected_before_running`](../../../tests/test_fixed_probes.py#L70)
- [`test_capped_order_pays_only_its_points_and_preserves_constraints_and_counts`](../../../tests/test_fixed_probes.py#L92)
- [`test_every_panel_must_fit_and_exclude_training_before_the_first_probe`](../../../tests/test_fixed_probes.py#L119)
- [`test_quotes_seals_repayment_and_reserve_include_the_exact_shorter_control`](../../../tests/test_fixed_probes.py#L161)
- [`test_a_lower_gross_score_wins_by_returning_two_probes`](../../../tests/test_fixed_probes.py#L197)
- [`test_paid_direct_tie_blocks_each_held_out_gate`](../../../tests/test_fixed_probes.py#L235)
- [`test_failed_or_cancelled_fixed_probes_remain_charged`](../../../tests/test_fixed_probes.py#L259)
- [`test_profile_preflight_prices_one_probe_and_holds_a_changed_or_excluded_list`](../../../tests/test_fixed_probes.py#L290)
- [`test_profile_distinguishes_pinned_development_from_protected_and_ambiguous_sources`](../../../tests/test_fixed_probes.py#L352)
- [`FixedProbes`](../../../src/librsi/recursion.py#L204)
- [`evaluate_direct`](../../../src/librsi/recursion.py#L369)
- [`_Comparison.measure`](../../../src/librsi/contextual.py#L343)
- [`optimize_contextual`](../../../src/librsi/contextual.py#L457)
- [`_probe_claims`](../../../src/librsi/autonomous/adaptation.py#L187)
- [`select`](../../../src/librsi/autonomous/adaptation.py#L278)
- [`Request.plan`](../../../src/librsi/autonomous/contracts.py#L403)
- [`contextual-recursion.md`](../../../docs/contextual-recursion.md)
- [`selector-generations.md`](../../../docs/selector-generations.md)
- [`reuse.md`](../../../docs/reuse.md)
- [`contextual-study.md`](../../../docs/contextual-study.md)

### R-24

**Exercise pilot handover, workload isolation, discovery and direct controls in the next wheel**

Rebuild the affected consumer and run selected regressions in isolation. Confirm that earlier reports remain readable without turning them into new authority.

This is a focused release check on named local environments.

Related work includes DSC-089, DEP-004, REV-4.

- [`pilot_upgrade.py`](../../../docs/implementation/audit/pilot_upgrade.py)
- [`test_audit_pilot_upgrade.py`](../../../tests/test_audit_pilot_upgrade.py)
- [`consumer-selection.json`](../../../docs/implementation/audit/consumer-selection.json)
- [`test_archived_pilots_recompute_both_selections_and_both_holds`](../../../tests/test_audit_pilot_upgrade.py#L10)
- [`test_missing_held_scenario_or_changed_measurement_fails`](../../../tests/test_audit_pilot_upgrade.py#L21)
- [`test_only_the_pinned_fixture_can_run_at_the_shared_path`](../../../tests/test_audit_pilot_upgrade.py#L36)
- [`test_only_a_legacy_refusal_without_dispatch_counts`](../../../tests/test_audit_pilot_upgrade.py#L46)
- [`build-consumer.md`](../../../docs/implementation/audit/build-consumer.md)
- [`test_audit_consumers.py`](../../../tests/test_audit_consumers.py)
- [`plan.py`](../../../docs/implementation/audit/plan.py)
- [`candidate.py`](../../../docs/implementation/audit/candidate.py)
- [`rebuild.sh`](../../../docs/implementation/audit/rebuild.sh)
- [`observations.md`](../../../docs/implementation/audit/observations.md)
- [`executions.md`](../../../docs/implementation/audit/executions.md)
- [`verify_graph.py`](../../../docs/implementation/audit/verify_graph.py)
- [`build-2eea04e.json`](../../../docs/implementation/audit/evidence/build-2eea04e.json)
- [`installed-2eea04e.json`](../../../docs/implementation/audit/evidence/installed-2eea04e.json)
- [`pilot-upgrade-2eea04e.json`](../../../docs/implementation/audit/evidence/pilot-upgrade-2eea04e.json)
- [`consumers-2eea04e.json`](../../../docs/implementation/audit/evidence/consumers-2eea04e.json)
- [`test_audit_plan.py`](../../../tests/test_audit_plan.py)
- [`test_audit_candidate.py`](../../../tests/test_audit_candidate.py)
- [`test_new_attempt_retains_all_cases_and_prices_both_stopping_decisions`](../../../tests/test_audit_consumers.py#L27)
- [`test_legacy_receipt_replayed_with_no_authority_on_either_installation`](../../../tests/test_audit_consumers.py#L60)
- [`test_installed_host_examples_use_the_reviewed_inputs_and_keep_the_incumbent`](../../../tests/test_audit_consumers.py#L96)
- [`test_three_preserved_registers_and_review_coverage`](../../../tests/test_audit_plan.py#L18)
- [`test_historical_records_stay_separate_and_use_only_selected_metadata`](../../../tests/test_audit_plan.py#L37)
- [`test_standalone_plan_preserves_failures_from_other_directories`](../../../tests/test_audit_plan.py#L78)
- [`test_graph_rejects_cycles_and_unknown_work`](../../../tests/test_audit_plan.py#L95)
- [`test_reviews_reject_forged_assertions_and_collisions`](../../../tests/test_audit_plan.py#L111)
- [`test_frontier_separates_actionable_work_from_independent_decisions`](../../../tests/test_audit_plan.py#L128)
- [`test_check_locations_cover_each_cited_test_including_delegated_cases`](../../../tests/test_audit_plan.py#L146)
- [`test_installed_observations_resolve_to_exact_parameter_variants`](../../../tests/test_audit_plan.py#L171)
- [`test_record_binds_sources_generated_members_and_both_wheels`](../../../tests/test_audit_candidate.py#L15)
- [`test_one_replaced_member_cannot_pass_as_an_independent_rebuild`](../../../tests/test_audit_candidate.py#L69)
- [`test_duplicate_archive_entries_are_not_silently_collapsed`](../../../tests/test_audit_candidate.py#L84)

### H-82

**Price all measured pilot work in later evaluations**

Account for every sampled component once at the actual follow-up prices, including restart and a hold after all costs. Do not substitute a forecast for measured usage.

Quotes do not measure external spending. The host still supplies any unreported cost. Each separate outcome covers all sampling work once.

Related work includes ECO-008, EVA-011, AUD-009.

- [`test_charging_the_whole_pilot_reverses_a_favorable_followup`](../../../tests/test_tuning_pilot_charges.py#L50)
- [`test_impact_can_hold_on_pilot_cost_and_cannot_be_repriced_into_approval`](../../../tests/test_tuning_pilot_charges.py#L93)
- [`test_followup_after_priced_verification_never_charges_pilot_or_setup_twice`](../../../tests/test_tuning_pilot_charges.py#L121)
- [`test_inclusive_host_time_covers_both_ledger_intervals_only_once`](../../../tests/test_tuning_pilot_charges.py#L138)
- [`test_exact_cost_survives_a_displayed_tie_above_two_to_the_53`](../../../tests/test_tuning_pilot_charges.py#L167)
- [`test_abandoned_measurements_carry_actual_spend_into_independent_main`](../../../tests/test_tuning_pilot_charges.py#L190)
- [`_pilot_charge`](../../../src/librsi/autonomous/impact.py#L182)
- [`charged`](../../../src/librsi/tuning/_pilot_review.py#L119)
- [`_rates`](../../../src/librsi/tuning/_follow_plan.py#L128)
- [`_policy`](../../../src/librsi/tuning/_follow_verify.py#L70)
- [`_invoice`](../../../src/librsi/autonomous/scenario.py#L52)
- [`tuning-followup.md`](../../../docs/tuning-followup.md)
- [`tuning-pilot.md`](../../../docs/tuning-pilot.md)

### H-83

**Bound the cost of checking large local evidence reservations**

Verify existing and new fingerprints in bounded batches with unchanged overlap, rollback and replay behavior. Record SQLite work at two sizes.

Statement counts describe specific local paths and cannot guarantee a deployment latency.

Related work includes AUD-009, EVA-012.

- [`journal.py`](../../../src/librsi/autonomous/journal.py)
- [`_follow_journal.py`](../../../src/librsi/tuning/_follow_journal.py)
- [`test_batched_reservations.py`](../../../tests/test_batched_reservations.py)
- [`reservation-results.md`](../../../docs/implementation/audit/reservation-results.md)
- [`test_many_inputs_use_bounded_indexed_queries_and_one_receipt`](../../../tests/test_batched_reservations.py#L45)
- [`test_low_parameter_limit_new_and_reused_fingerprints`](../../../tests/test_batched_reservations.py#L78)
- [`test_late_overlap_restores_all_pages_and_keeps_independent_parent_work`](../../../tests/test_batched_reservations.py#L96)
- [`test_explicit_development_protection_and_missing_last_group_are_observed`](../../../tests/test_batched_reservations.py#L115)
- [`test_storage_failure_inside_batch_does_not_leave_partial_reservations`](../../../tests/test_batched_reservations.py#L133)
- [`test_invalid_protection_is_not_a_valid_receipt`](../../../tests/test_batched_reservations.py#L146)

### H-84

**Compare observable Python answers and defaults consistently**

Protect mapping iteration order, literal types and the sign of zero in capture, trial, pilot and confirmation. Reject stale proofs from earlier comparison rules.

Exact value comparisons do not establish arbitrary application semantics, purity or runtime side effects.

Related work includes EVA-011, EVA-012, DSC-016.

- [`study.py`](../../../src/librsi/tuning/study.py)
- [`test_tuning_answer_fidelity.py`](../../../tests/test_tuning_answer_fidelity.py)
- [`tuning.md`](../../../docs/tuning.md)
- [`tuning-capture.md`](../../../docs/tuning-capture.md)
- [`test_cheaper_method_must_preserve_invoices_in_every_panel`](../../../tests/test_tuning_answer_fidelity.py#L41)
- [`test_duplicate_answers_with_observable_variation_close_the_window`](../../../tests/test_tuning_answer_fidelity.py#L79)
- [`test_explicit_negative_zero_change_is_not_the_default_fee`](../../../tests/test_tuning_answer_fidelity.py#L99)
- [`test_legacy_comparisons_cannot_authorize_a_new_run`](../../../tests/test_tuning_answer_fidelity.py#L124)
- [`test_pilot_cannot_turn_a_swapped_header_into_an_opportunity`](../../../tests/test_tuning_answer_fidelity.py#L154)

### H-85

**Use outer requests when projecting repeated work**

Distinguish recursive frames from independent uses in screening, cost estimates, ranking and pilot proposals. Retain raw call counts.

Caller-supplied usage and cost assumptions still determine estimates.

Related work includes B36, B46, ECO-007, ECO-008.

- [`activity.py`](../../../src/librsi/tuning/activity.py)
- [`priorities.py`](../../../src/librsi/tuning/priorities.py)
- [`scouting.py`](../../../src/librsi/tuning/scouting.py)
- [`profiling.py`](../../../src/librsi/tuning/profiling.py)
- [`_pilot_plan.py`](../../../src/librsi/tuning/_pilot_plan.py)
- [`test_tuning_recursive_traffic.py`](../../../tests/test_tuning_recursive_traffic.py)
- [`activity.md`](../../../docs/activity.md)
- [`tuning-profile.md`](../../../docs/tuning-profile.md)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`test_billing_profile_counts_one_use_for_each_collectible_request`](../../../tests/test_tuning_recursive_traffic.py#L51)
- [`test_recursive_measured_ceiling_and_pilot_history_use_the_same_call_unit`](../../../tests/test_tuning_recursive_traffic.py#L78)
- [`test_aggregate_recursion_keeps_raw_totals_and_breaks_ties_by_outer_volume`](../../../tests/test_tuning_recursive_traffic.py#L121)

### H-86

**Honor exact probe prices and preserve intervention evidence**

Compare cumulative costs before rounding. Check concurrent dispatch and protect controlled observations, grouped replication and mixture inputs from mutation.

These checks establish local protocol integrity. They cannot prove causal identification in a new application.

Related work includes EXP-004, EXP-005, EXP-006, EXP-007, EXP-009, EXP-010, EXP-011, EXP-014, EXP-015, EXP-016.

- [`design.py`](../../../src/librsi/experimental/design.py)
- [`test_experiment_integrity.py`](../../../tests/test_experiment_integrity.py)
- [`experimental-design.md`](../../../docs/experimental-design.md)
- [`test_local_allowance_matches_exact_probe_invoices`](../../../tests/test_experiment_integrity.py#L42)
- [`test_equal_information_prefers_lower_cost_even_when_float_ratios_tie`](../../../tests/test_experiment_integrity.py#L65)
- [`test_only_dispatched_attempts_consume_a_family_even_on_failure`](../../../tests/test_experiment_integrity.py#L76)
- [`test_concurrent_and_reentrant_writers_cannot_duplicate_probe_work`](../../../tests/test_experiment_integrity.py#L113)
- [`test_one_executor_cannot_add_a_replica_during_measurement`](../../../tests/test_experiment_integrity.py#L145)
- [`test_later_executor_cannot_become_an_alias_of_the_first_at_dispatch`](../../../tests/test_experiment_integrity.py#L160)
- [`test_callbacks_cannot_drop_an_unfavorable_cell_or_change_the_reference_population`](../../../tests/test_experiment_integrity.py#L176)
- [`test_equal_gain_does_not_clear_the_counterfactual_threshold`](../../../tests/test_experiment_integrity.py#L214)
- [`test_finite_population_mean_equal_to_the_gate_is_not_a_robust_gain`](../../../tests/test_experiment_integrity.py#L232)
- [`test_population_comparison_requires_labels_and_normalizes_roundoff`](../../../tests/test_experiment_integrity.py#L250)

### H-87

**Reconcile exact meter totals across worker settlement**

Carry non-round-tripping usage through the worker protocol, reject disagreement with displayed totals, stop the group on overrun and replay lost replies without double billing.

Legacy peers can only report the precision they retained.

Related work includes B14, DST-010, DST-012.

- [`_usage.py`](../../../src/librsi/distributed/_usage.py)
- [`queue.py`](../../../src/librsi/distributed/queue.py)
- [`workers.py`](../../../src/librsi/distributed/workers.py)
- [`distributed.md`](../../../docs/distributed.md)
- [`test_distributed_precision.py`](../../../tests/test_distributed_precision.py)
- [`test_remote_overrun_fences_siblings_and_replays_one_exact_invoice`](../../../tests/test_distributed_precision.py#L28)
- [`test_successful_receipt_controls_the_next_reservation_after_restart`](../../../tests/test_distributed_precision.py#L87)
- [`test_precision_requires_every_numeric_meter_and_a_matching_nonredundant_decimal`](../../../tests/test_distributed_precision.py#L112)
- [`test_legacy_coordinator_receives_ordinary_invoices_and_never_a_rounded_substitute`](../../../tests/test_distributed_precision.py#L147)

### D-25

**Use a host-supplied search policy for external operations**

Feed a selected search strategy through the same budget, telemetry, change detection, replay and cancellation checks as the application operation.

Hosts own service deadlines, consent and actual remote enforcement.

Related work includes B2, B14, T-01, B36, B46.

- [`operation.py`](../../../src/librsi/tuning/operation.py)
- [`study.py`](../../../src/librsi/tuning/study.py)
- [`test_tuning_operation_providers.py`](../../../tests/test_tuning_operation_providers.py)
- [`tuning-operation.md`](../../../docs/tuning-operation.md)
- [`test_same_proposer_and_host_qualification_across_operation_and_callable`](../../../tests/test_tuning_operation_providers.py#L84)
- [`test_builtin_operation_search_needs_no_provider_or_discretionary_spend`](../../../tests/test_tuning_operation_providers.py#L123)
- [`test_explicit_allowance_and_reservation_precede_proposal`](../../../tests/test_tuning_operation_providers.py#L133)
- [`test_proposer_cannot_add_controls_or_grant_permission`](../../../tests/test_tuning_operation_providers.py#L146)
- [`test_cancellation_during_inference_stops_challenger_dispatch`](../../../tests/test_tuning_operation_providers.py#L154)
- [`test_change_during_scoring_blocks_the_next_paid_proposal`](../../../tests/test_tuning_operation_providers.py#L170)
- [`test_replay_reuses_the_invoice_only_for_the_same_proposer`](../../../tests/test_tuning_operation_providers.py#L185)

### D-26

**Collect and price several approved operations in one fresh workflow**

Observe a set of distinct approved functions once with per-function caps, preserve explicit grouping and independent verification, and connect local plans to opportunity pricing without duplicate host dispatch.

A workflow is trusted host code. Observations, search, deployment and disclosure require separate decisions.

Related work includes B36, B46, ECO-007, ECO-008.

- [`_collection.py`](../../../src/librsi/tuning/_collection.py)
- [`collection.py`](../../../src/librsi/tuning/collection.py)
- [`scouting.py`](../../../src/librsi/tuning/scouting.py)
- [`__init__.py`](../../../src/librsi/tuning/__init__.py)
- [`priorities.py`](../../../src/librsi/tuning/priorities.py)
- [`test_tuning_collection.py`](../../../tests/test_tuning_collection.py)
- [`README.md`](../../../README.md)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`test_one_fresh_workflow_handles_nesting_recursion_and_independent_quotas`](../../../tests/test_tuning_collection.py#L68)
- [`test_measured_caps_host_prices_and_impact_horizon_can_reverse_the_ranking`](../../../tests/test_tuning_collection.py#L122)
- [`test_missing_approval_duplicate_or_mixed_keys_never_run_the_application`](../../../tests/test_tuning_collection.py#L174)
- [`test_failure_or_monitor_change_discards_all_retained_rows`](../../../tests/test_tuning_collection.py#L190)
- [`test_no_second_dispatch_or_leaked_rows_after_cancellation`](../../../tests/test_tuning_collection.py#L222)
- [`test_refuse_partial_tool_setup_without_leaving_events`](../../../tests/test_tuning_collection.py#L254)
- [`test_omissions_in_one_window_do_not_contaminate_another`](../../../tests/test_tuning_collection.py#L277)
- [`test_an_unfundable_quote_does_not_suppress_a_sibling`](../../../tests/test_tuning_collection.py#L298)
- [`test_screen_cannot_send_a_short_forecast_to_a_more_optimistic_review`](../../../tests/test_tuning_collection.py#L324)
- [`test_fixed_study_cost_must_survive_into_the_actual_impact_check`](../../../tests/test_tuning_collection.py#L348)

### D-27

**Handle local integer-indexed records with stable evidence identities**

Accept bounded integer record keys alongside strings without aliasing literal types, invalidating earlier supported identities or loosening the external JSON contract.

Boolean, unbounded and custom keys are unsupported.

Related work includes B36, B46, EVA-011, EVA-012.

- [`_cases.py`](../../../src/librsi/tuning/_cases.py)
- [`capturing.py`](../../../src/librsi/tuning/capturing.py)
- [`test_tuning_local_records.py`](../../../tests/test_tuning_local_records.py)
- [`tuning.md`](../../../docs/tuning.md)
- [`tuning-capture.md`](../../../docs/tuning-capture.md)
- [`test_invalid_group_or_literal_tree_cannot_supply_an_example`](../../../tests/test_tuning_capture.py#L449)
- [`test_wire_rejects_ambiguous_nonportable_oversized_and_extra_fields`](../../../tests/test_tuning_operation.py#L158)
- [`test_indexed_answers_survive_capture_qualification_and_private_replay`](../../../tests/test_tuning_local_records.py#L24)
- [`test_input_exposure_ignores_order_preserving_preexisting_text_commitments`](../../../tests/test_tuning_local_records.py#L71)
- [`test_no_implicit_key_coercion_on_capture_or_native_cases`](../../../tests/test_tuning_local_records.py#L88)
- [`test_equivalent_numeric_keys_are_wrong_answers_and_cannot_cross_json`](../../../tests/test_tuning_local_records.py#L97)

### X-09

**Preserve graph inputs separately from the learned condition set**

Evaluate the full portable input set and bind a small preregistered training projection. Reject altered, selectively missing or substituted facts and replay prior records.

Local checks use generated controls only. They are not independent host observations.

Related work includes T-04, T-13, T-14, T-15.

- [`_records.py`](../../../src/librsi/exchange/field/_records.py)
- [`_analysis.py`](../../../src/librsi/exchange/field/_analysis.py)
- [`exchange-field.md`](../../../docs/exchange-field.md)
- [`test_field_graph.py`](../../../tests/test_field_graph.py)
- [`test_full_base_screen_frozen_feature_projection_and_replay`](../../../tests/test_field_graph.py#L99)
- [`test_projected_inputs_cannot_be_rebound_dropped_or_partially_padded`](../../../tests/test_field_graph.py#L152)
- [`test_portable_input_limit_does_not_expand_the_search_or_outcome`](../../../tests/test_field_graph.py#L181)
- [`test_legacy_study_with_all_base_facts_in_outcome_keeps_its_pins`](../../../tests/test_field_graph.py#L202)

### X-10

**Reject provably impossible learning bounds with incomplete controls**

Apply the same conservative bound in training and field evaluation. Keep genuinely unknown comparisons unresolved.

Economic identifiers and cost estimates still require host confirmation.

Related work includes T-13, T-15.

- [`_records.py`](../../../src/librsi/exchange/conditions/_records.py)
- [`_fit.py`](../../../src/librsi/exchange/conditions/_fit.py)
- [`exchange-conditions.md`](../../../docs/exchange-conditions.md)
- [`test_exchange_condition_bounds.py`](../../../tests/test_exchange_condition_bounds.py)
- [`test_obvious_bound_violations_cannot_disappear_into_incomplete_controls`](../../../tests/test_exchange_condition_bounds.py#L15)

### X-11

**Let an installed recipient assess field feasibility locally**

Use the installed package to evaluate field sample sizes against the planned costs, uncertainty, multiplicity and family limits. Check parity with the original audit tool.

Feasibility calculations supply no recipient consent or field evidence.

Related work includes T-13, T-15.

- [`planning.py`](../../../src/librsi/exchange/field/planning.py)
- [`__init__.py`](../../../src/librsi/exchange/field/__init__.py)
- [`field_plan.py`](../../../docs/implementation/audit/field_plan.py)
- [`test_field_planning.py`](../../../tests/test_field_planning.py)
- [`exchange-field.md`](../../../docs/exchange-field.md)
- [`field-readiness.md`](../../../docs/implementation/audit/field-readiness.md)
- [`test_preserve_original_scenario_and_projection_in_logarithmic_work`](../../../tests/test_field_planning.py#L21)
- [`test_first_size_matches_exhaustive_affordable_multiples`](../../../tests/test_field_planning.py#L44)
- [`test_preserve_every_cell_including_held_and_sparse_populations`](../../../tests/test_field_planning.py#L77)

### H-88

**Bind maintenance evidence to current component dependencies**

Refuse stale and in-flight changes before the next call and recheck dependencies at publication, including advisories, retries and reactivation.

An executing host callback can finish. A matching current implementation still needs independent measurements.

Related work includes LIF-002, LIF-010, LIF-012, E2E-011.

- [`controller.py`](../../../src/librsi/lifecycle/controller.py)
- [`journal.py`](../../../src/librsi/lifecycle/journal.py)
- [`maintenance.py`](../../../src/librsi/autonomous/maintenance.py)
- [`test_review_dependencies.py`](../../../tests/test_review_dependencies.py)
- [`lifecycle.md`](../../../docs/lifecycle.md)
- [`test_wrong_parent_rejected_before_spending_or_reserving`](../../../tests/test_review_dependencies.py#L97)
- [`test_resumed_advice_binds_current_pins_for_later_authorization`](../../../tests/test_review_dependencies.py#L116)
- [`test_replaying_an_unbound_review_cannot_relabel_its_dependency`](../../../tests/test_review_dependencies.py#L155)
- [`test_parent_change_stops_further_work_and_reuse`](../../../tests/test_review_dependencies.py#L221)
- [`test_legacy_interrupted_review_rechecks_parent_before_another_sample`](../../../tests/test_review_dependencies.py#L252)
- [`test_first_registration_refuses_an_unavailable_parent_without_sampling`](../../../tests/test_review_dependencies.py#L278)
- [`test_independent_head_change_stops_an_unrelated_next_case`](../../../tests/test_review_dependencies.py#L289)
- [`test_change_after_durable_issuance_stops_target_dispatch`](../../../tests/test_review_dependencies.py#L305)

### H-89

**Resolve same-context source observations during replication review**

Trace support to the declared local raw inputs across restart, count shared support once and propagate withdrawals to affected uses only.

Undisclosed and foreign ancestors cannot be treated as independently audited local evidence.

Related work includes KNW-007, KNW-008, KNW-009, KNW-013, KNW-014.

- [`library.py`](../../../src/librsi/discovery/library.py)
- [`_support.py`](../../../src/librsi/discovery/_support.py)
- [`discovery.md`](../../../docs/discovery.md)
- [`test_discovery_observation_support.py`](../../../tests/test_discovery_observation_support.py)
- [`test_derived_scores_share_one_failure_and_cannot_replicate_it`](../../../tests/test_discovery_observation_support.py#L34)
- [`test_export_grants_no_access_to_host_measurement_ancestry`](../../../tests/test_discovery_observation_support.py#L90)
- [`test_withdrawal_respects_record_type_and_requires_reachable_inputs`](../../../tests/test_discovery_observation_support.py#L115)
- [`test_invalid_measurement_keeps_its_exposure_and_late_inputs_revoke_a_score`](../../../tests/test_discovery_observation_support.py#L135)
- [`test_filtered_and_unscoped_observations_stay_opaque_in_a_single_store_snapshot`](../../../tests/test_discovery_observation_support.py#L165)

### D-28

**Optionally attribute immediately consumed generator expressions**

Attribute measured self time only while an eligible expression runs in its known synchronous parent. Test suspension gaps, escaped iterators, code identity, unsupported sites and workload failures.

This is an opt-in observation mode. The observer changes timings and cannot infer the cost of arbitrary iterators.

Related work includes B36, B46.

- [`scouting.py`](../../../src/librsi/tuning/scouting.py)
- [`profiling.py`](../../../src/librsi/tuning/profiling.py)
- [`test_tuning_inline_generators.py`](../../../tests/test_tuning_inline_generators.py)
- [`tuning-profile.md`](../../../docs/tuning-profile.md)
- [`test_scout_counts_expression_segments_for_coverage_only`](../../../tests/test_tuning_inline_generators.py#L90)
- [`test_nested_segments_exclude_external_calls_and_caught_unwinds`](../../../tests/test_tuning_inline_generators.py#L131)
- [`test_only_supported_direct_sites_can_authorize_expression_time`](../../../tests/test_tuning_inline_generators.py#L153)
- [`test_missing_instruction_positions_leave_the_work_unmapped`](../../../tests/test_tuning_inline_generators.py#L177)
- [`test_generator_suspension_does_not_run_the_expression_clock`](../../../tests/test_tuning_inline_generators.py#L191)
- [`test_expression_evidence_is_checked_and_binds_the_accounting_mode`](../../../tests/test_tuning_inline_generators.py#L222)
- [`test_failed_and_interrupted_profiles_restore_local_calls`](../../../tests/test_tuning_inline_generators.py#L248)
- [`test_earlier_direct_use_cannot_authorize_a_later_escaped_generator`](../../../tests/test_tuning_inline_generators.py#L167)

### X-12

**Reduce matched, priced observations from a field host**

Bind the approved roster and common panel before reducing paired, explicitly priced local and transfer outcomes. Preserve failures, adverse results and family weighting.

Recorded values and cost assumptions still need independently trusted, authorized producers.

Related work includes T-13, T-15.

- [`__init__.py`](../../../src/librsi/exchange/field/__init__.py)
- [`comparison.py`](../../../src/librsi/exchange/field/comparison.py)
- [`test_field_comparison.py`](../../../tests/test_field_comparison.py)
- [`exchange-field.md`](../../../docs/exchange-field.md)
- [`test_each_family_contributes_once_against_the_best_measured_control`](../../../tests/test_field_comparison.py#L69)
- [`test_receipt_fixes_raw_assignments_even_when_the_net_result_is_equal`](../../../tests/test_field_comparison.py#L108)
- [`test_convert_once_over_the_measured_horizon_or_compare_costs_alone`](../../../tests/test_field_comparison.py#L132)
- [`test_failures_keep_full_charges_partial_results_and_unique_group_counts`](../../../tests/test_field_comparison.py#L149)
- [`test_different_units_missing_or_overlapping_panels_and_changed_lineage_are_rejected`](../../../tests/test_field_comparison.py#L173)
- [`test_only_exactly_matched_whole_panels_can_be_reduced`](../../../tests/test_field_comparison.py#L205)
- [`test_minimization_has_the_opposite_sign_and_unchanged_is_always_available`](../../../tests/test_field_comparison.py#L235)

### X-13

**Keep prior screen cohorts out of new recipient trials**

Check local strata and competing release observations, including after restart and concurrent screening. Refuse to reauthorize a legacy decision with incomplete exposure records.

Exact disclosed group commitments can catch reuse of the same cohort. They cannot establish the absence of private partial overlap.

Related work includes EX-5, T-08, T-09.

- [`bridge.py`](../../../src/librsi/exchange/bridge.py)
- [`workflow.py`](../../../src/librsi/exchange/recipient/workflow.py)
- [`exchange-recipient.md`](../../../docs/exchange-recipient.md)
- [`test_exchange_panel_cohorts.py`](../../../tests/test_exchange_panel_cohorts.py)
- [`test_restart_cannot_reuse_a_losing_options_subset_or_replication`](../../../tests/test_exchange_panel_cohorts.py#L53)
- [`test_relabeling_a_screened_panel_as_one_monitor_stratum_does_not_restore_freshness`](../../../tests/test_exchange_panel_cohorts.py#L83)
- [`test_earlier_screen_cannot_be_omitted_when_reserving_new_work`](../../../tests/test_exchange_panel_cohorts.py#L102)
- [`test_disclosing_a_trial_later_does_not_change_its_completed_replay`](../../../tests/test_exchange_panel_cohorts.py#L117)
- [`test_new_disclosure_during_registry_refresh_precedes_the_final_reservation`](../../../tests/test_exchange_panel_cohorts.py#L128)
- [`test_standalone_recipient_checks_current_release_subsets_and_respects_owner_scope`](../../../tests/test_exchange_panel_cohorts.py#L162)
- [`test_older_mixed_screen_preserves_audit_but_cannot_establish_freshness`](../../../tests/test_exchange_panel_cohorts.py#L190)

### X-14

**Check consistency of local stratum evidence**

Reject duplicate disjoint cohorts and impossible reconciliations between a local estimate and its protected subsets. Permit honest roundoff and partial disclosure.

Consistency does not prove the quality or independence of the underlying measurements.

Related work includes T-07, T-08, T-09.

- [`choices.py`](../../../src/librsi/exchange/recipient/choices.py)
- [`test_exchange_alternative_strata.py`](../../../tests/test_exchange_alternative_strata.py)
- [`test_repeating_a_successful_local_subset_cannot_clear_two_protections`](../../../tests/test_exchange_alternative_strata.py#L24)
- [`test_complete_local_partition_must_reproduce_weighted_signed_means`](../../../tests/test_exchange_alternative_strata.py#L36)
- [`test_unreported_groups_must_be_able_to_supply_the_missing_metric_gain`](../../../tests/test_exchange_alternative_strata.py#L67)
- [`test_failure_and_breach_counts_must_fit_inside_the_remaining_attempts`](../../../tests/test_exchange_alternative_strata.py#L80)
- [`test_separately_reduced_means_survive_cancellation_and_unequal_sizes`](../../../tests/test_exchange_alternative_strata.py#L93)

### R-25

**Check installed utility artifacts against approved digests**

Reconstruct the three pinned artifacts locally, compare full archive digests and installed record hashes and document missing rebuild inputs.

This supplies no CI result or attestation of the source checkout.

Related work includes AUD-007.

- [`utility_artifacts.py`](../../../docs/implementation/audit/utility_artifacts.py)
- [`utility-artifacts.md`](../../../docs/implementation/audit/utility-artifacts.md)
- [`test_audit_utility_artifacts.py`](../../../tests/test_audit_utility_artifacts.py)
- [`test_reconstructs_all_three_wheels_without_executing_installer`](../../../tests/test_audit_utility_artifacts.py#L61)
- [`test_incomplete_or_changed_installation_cannot_qualify`](../../../tests/test_audit_utility_artifacts.py#L85)

### X-15

**Bind prior local evidence to retained trial and monitoring records**

Reject altered estimates, labels and memberships for prior local trials and monitors. Preserve legacy records without inferring missing digests.

Hosts still attest to the truth of independent new studies.

Related work includes T-07, T-08, T-09.

- [`workflow.py`](../../../src/librsi/exchange/recipient/workflow.py)
- [`impact.py`](../../../src/librsi/exchange/recipient/impact.py)
- [`exchange-recipient.md`](../../../docs/exchange-recipient.md)
- [`test_exchange_prior_observations.py`](../../../tests/test_exchange_prior_observations.py)
- [`test_earlier_trial_stratum_cannot_be_rewritten_after_a_change_of_policy`](../../../tests/test_exchange_prior_observations.py#L47)
- [`test_retained_monitor_can_supply_truthful_evidence_without_allowing_relabeling`](../../../tests/test_exchange_prior_observations.py#L80)
- [`test_old_impact_preserves_original_record_without_certifying_missing_provenance`](../../../tests/test_exchange_prior_observations.py#L102)

### X-16

**Recover missing exposure commitments from a matching historical slate**

Use original retained host inputs to reconstruct only the missing exact cohort commitments. Verify each input and keep historical authorizations, expiries and outcomes unchanged.

Recovery needs original inputs. An unknown original cannot establish a fresh cohort.

Related work includes EX-5, T-08, T-09.

- [`bridge.py`](../../../src/librsi/exchange/bridge.py)
- [`choices.py`](../../../src/librsi/exchange/recipient/choices.py)
- [`workflow.py`](../../../src/librsi/exchange/recipient/workflow.py)
- [`_archive.py`](../../../src/librsi/exchange/recipient/_archive.py)
- [`test_exchange_cohort_archive.py`](../../../tests/test_exchange_cohort_archive.py)
- [`exchange-recipient.md`](../../../docs/exchange-recipient.md)
- [`test_archives_only_exclude_previous_panels_and_never_reactivate_the_old_study`](../../../tests/test_exchange_cohort_archive.py#L54)
- [`test_missing_revised_or_duplicated_inputs_cannot_reseal_history`](../../../tests/test_exchange_cohort_archive.py#L109)
- [`test_supplements_cannot_cross_owner_boundaries_or_renew_withdrawn_authority`](../../../tests/test_exchange_cohort_archive.py#L131)
- [`test_inconsistent_supplement_fails_closed_before_dispatch`](../../../tests/test_exchange_cohort_archive.py#L165)

### D-29

**Feed measured investigation costs back into opportunity estimates**

Include the actual host work of earlier comparable local trials when screening fresh observations. Keep cold and warm costs distinguishable, preserve original prices and require matching trial structure.

No portable guarantee about future setup time or workload. External delays and adoption remain host assumptions.

Related work includes ECO-007, ECO-008, B36, B46.

- [`timing.py`](../../../src/librsi/tuning/timing.py)
- [`collection.py`](../../../src/librsi/tuning/collection.py)
- [`study.py`](../../../src/librsi/tuning/study.py)
- [`priorities.py`](../../../src/librsi/tuning/priorities.py)
- [`__init__.py`](../../../src/librsi/tuning/__init__.py)
- [`test_tuning_timings.py`](../../../tests/test_tuning_timings.py)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`test_costed_dispatch_reverses_a_fresh_offer_without_reusing_its_result`](../../../tests/test_tuning_timings.py#L75)
- [`test_changed_structure_or_runtime_requires_a_fresh_cost_estimate`](../../../tests/test_tuning_timings.py#L124)
- [`test_a_full_held_review_counts_time_once_at_the_new_rate`](../../../tests/test_tuning_timings.py#L158)
- [`test_early_exit_cancellation_and_separate_dispatch_cannot_create_a_full_sample`](../../../tests/test_tuning_timings.py#L183)
- [`test_only_distinct_compatible_well_formed_history_can_set_a_floor`](../../../tests/test_tuning_timings.py#L212)

### H-90

**Avoid durable disk traffic for a disposable comparison**

Cut disposable journal and copy overhead while retaining the same gates, callback accounting, observations and fallback. Explicit profiles must retain durable issuance, recovery and synchronization.

One-shot local runs cannot resume after process exit. The framework must never use this mode for a persistent profile.

Related work includes AUD-009, EVA-011, EVA-012.

- [`study.py`](../../../src/librsi/tuning/study.py)
- [`client.py`](../../../src/librsi/autonomous/client.py)
- [`journal.py`](../../../src/librsi/autonomous/journal.py)
- [`test_tuning_disposable.py`](../../../tests/test_tuning_disposable.py)
- [`disposable_check.py`](../../../docs/implementation/audit/disposable_check.py)
- [`tuning.md`](../../../docs/tuning.md)
- [`disposable-results.md`](../../../docs/implementation/audit/disposable-results.md)
- [`test_compact_disposable_and_durable_keep_the_same_semantics`](../../../tests/test_tuning_disposable.py#L21)
- [`test_parallel_disposable_trials_with_equal_names_have_disjoint_transactions`](../../../tests/test_tuning_disposable.py#L92)
- [`test_reference_alias_and_cancelled_dispatch_remain_isolated`](../../../tests/test_tuning_disposable.py#L120)

### H-91

**Settle direct and recursive probe differences before display rounding**

Reproduce and reject an exactly tied selector and an apparent gain masking a loss after per-probe charges. Recheck implications for original measurements.

Protecting the comparison does not establish any incremental value from recursion.

Related work includes E2E-009, ECO-012, MAS-006, RSI-006, RSI-007, RSI-009, ADP-012, ADP-013.

- [`_strategy_evidence.py`](../../../src/librsi/_strategy_evidence.py)
- [`contextual.py`](../../../src/librsi/contextual.py)
- [`recursion.py`](../../../src/librsi/recursion.py)
- [`strategy_memory.py`](../../../src/librsi/strategy_memory.py)
- [`test_probe_settlement.py`](../../../tests/test_probe_settlement.py)
- [`contextual-recursion.md`](../../../docs/contextual-recursion.md)
- [`test_equal_net_value_stops_at_the_first_tied_gate`](../../../tests/test_probe_settlement.py#L93)
- [`test_below_integer_cutoff_still_preserves_recurring_costs`](../../../tests/test_probe_settlement.py#L110)
- [`test_exact_threshold_and_small_nonzero_reference_apply_to_both_rules`](../../../tests/test_probe_settlement.py#L131)
- [`test_exact_forecast_can_decline_before_opening_development`](../../../tests/test_probe_settlement.py#L146)

### H-92

**Invalidate stale use after a failed Exchange refresh**

Withdraw previously permitted use following a failed authority refresh, including independent registry errors and restart. Preserve unrelated lease scopes.

A failed refresh is evidence of missing authority. The host controls availability and active remote callbacks.

Related work includes EX-5, T-09.

- [`workflow.py`](../../../src/librsi/exchange/recipient/workflow.py)
- [`exchange-recipient.md`](../../../docs/exchange-recipient.md)
- [`test_exchange_lease_refresh.py`](../../../tests/test_exchange_lease_refresh.py)
- [`test_registry_failure_disables_older_leases_until_a_successful_new_bind`](../../../tests/test_exchange_lease_refresh.py#L35)
- [`test_local_refresh_failure_disables_the_lease_even_after_facts_recover`](../../../tests/test_exchange_lease_refresh.py#L77)
- [`test_rejected_authority_cannot_read_context_or_invalidate_a_lease`](../../../tests/test_exchange_lease_refresh.py#L112)
- [`test_database_failure_at_final_monitor_read_preserves_the_charged_result`](../../../tests/test_exchange_lease_refresh.py#L128)

### E-39

**Compare observed and estimated investigation costs on a shipping workflow**

Run isolated cold and warm trials with separate training and independent checks on two operations. Measure all stage costs including holds, compare callback forecasts with observed costs and a simple direct implementation.

One local Python example is not representative of all hosting conditions or applications.

Related work includes B36, B46, ECO-007, ECO-008, REV-4.

- [`run.py`](../../../examples/freight/run.py)
- [`protocol.md`](../../../docs/implementation/audit/freight/protocol.md)
- [`collect.py`](../../../docs/implementation/audit/freight/collect.py)
- [`score.py`](../../../docs/implementation/audit/freight/score.py)
- [`results.md`](../../../docs/implementation/audit/freight/results.md)
- [`observations.json.gz`](../../../docs/implementation/audit/freight/observations.json.gz)
- [`test_audit_freight.py`](../../../tests/test_audit_freight.py)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`test_preserved_workflow_prices_misses_and_direct_comparison`](../../../tests/test_audit_freight.py#L13)
- [`test_an_absent_dispatch_or_unearned_learning_record_cannot_be_replayed`](../../../tests/test_audit_freight.py#L40)
- [`test_the_sql_oracle_checks_order_corrections_ties_and_negative_charges`](../../../tests/test_audit_freight.py#L58)

### H-93

**Propagate confirmed registry changes to matching recipient leases**

Invalidate matching uses after an authenticated package or graph change, with positive controls for independent local graphs, unrelated scopes and transient source failures.

A snapshot from another source or an unverified failure is insufficient to change authority. Hosts are responsible for connecting the intended registry.

Related work includes EX-5, T-08, T-09.

- [`workflow.py`](../../../src/librsi/exchange/recipient/workflow.py)
- [`_corrections.py`](../../../src/librsi/exchange/recipient/_corrections.py)
- [`test_exchange_screen_updates.py`](../../../tests/test_exchange_screen_updates.py)
- [`exchange-recipient.md`](../../../docs/exchange-recipient.md)
- [`test_confirmed_change_stops_older_leases_without_rewriting_the_trial`](../../../tests/test_exchange_screen_updates.py#L41)
- [`test_a_missing_registered_graph_does_not_end_an_independent_local_graph_lease`](../../../tests/test_exchange_screen_updates.py#L78)
- [`test_an_ambiguous_read_does_not_cancel_separate_authority`](../../../tests/test_exchange_screen_updates.py#L106)
- [`test_correction_is_scoped_to_exact_package_and_owner`](../../../tests/test_exchange_screen_updates.py#L154)
- [`test_reply_cannot_retroactively_cancel_a_new_approval`](../../../tests/test_exchange_screen_updates.py#L181)
- [`test_older_screen_requires_exact_candidate_to_establish_registration`](../../../tests/test_exchange_screen_updates.py#L205)
- [`test_identity_and_public_lookups_do_not_reveal_earlier_local_approval`](../../../tests/test_exchange_screen_updates.py#L228)
- [`test_screen_and_invalidation_commit_together`](../../../tests/test_exchange_screen_updates.py#L255)

### H-94

**Apply confirmed changes during an exact replay of the original screen**

On an authorized replay, immediately retire affected advice even if the immutable decision prevents storing a new screen. Preserve separate audit evidence and deduplicate repeated notices. Distinguish transient failures and altered requests.

Existing records remain immutable. Local permissions can block new dispatch, but in-flight work still needs cooperative cancellation.

Related work includes EX-5, T-08, T-09.

- [`workflow.py`](../../../src/librsi/exchange/recipient/workflow.py)
- [`_corrections.py`](../../../src/librsi/exchange/recipient/_corrections.py)
- [`test_exchange_screen_replay.py`](../../../tests/test_exchange_screen_replay.py)
- [`exchange-recipient.md`](../../../docs/exchange-recipient.md)
- [`test_a_rejected_exact_replay_records_one_correction_across_restarts`](../../../tests/test_exchange_screen_replay.py#L44)
- [`test_conflicting_input_and_retired_request_have_no_refresh_authority`](../../../tests/test_exchange_screen_replay.py#L84)
- [`test_unconfirmed_changes_cannot_use_replay_to_cancel_active_advice`](../../../tests/test_exchange_screen_replay.py#L107)
- [`test_replaying_another_screen_has_no_power_over_a_separate_study`](../../../tests/test_exchange_screen_replay.py#L141)
- [`test_local_graph_remains_independent_on_exact_replay`](../../../tests/test_exchange_screen_replay.py#L153)
- [`test_an_identical_failure_after_an_actual_rebind_stops_only_the_new_lease`](../../../tests/test_exchange_screen_replay.py#L164)
- [`test_new_lease_during_read_cannot_be_cancelled_by_older_replay`](../../../tests/test_exchange_screen_replay.py#L194)
- [`test_approval_must_remain_active_throughout_the_read`](../../../tests/test_exchange_screen_replay.py#L239)

### E-40

**Check whether additional search can recover its cost on lossless release delivery**

Replay actual encode, verify and read work against direct controls. Bound the gain of perfect one-, two- and three-probe selectors under declared delivery conditions. Stop before a terminal test if even the strongest adaptive policy is uneconomic.

A development bound on measured full probes cannot establish a population effect, applicability to cheaper probes or performance under a different delivery model.

Related work includes E2E-009, ECO-007, ECO-008.

- [`README.md`](../../../docs/implementation/audit/compression/README.md)
- [`collect.py`](../../../docs/implementation/audit/compression/collect.py)
- [`verify.py`](../../../docs/implementation/audit/compression/verify.py)
- [`observations.json.gz`](../../../docs/implementation/audit/compression/observations.json.gz)
- [`test_audit_compression.py`](../../../tests/test_audit_compression.py)
- [`test_cost_bounds_control_losses_and_clock_exception`](../../../tests/test_audit_compression.py#L8)
- [`test_replay_rejects_a_substituted_trial_or_forgiven_probe`](../../../tests/test_audit_compression.py#L25)

### D-30

**Independently qualify a fixed setting for a versioned job**

Measure a qualified constant setting with no per-request policy lookup, preserve direct controls, fixed setup and later costs, fresh evidence, cancellation, project identity, historical receipt checks and fallback. Reject conditional routing or unresolved substitution.

A host must verify settings against its current deployment and explicitly install or revert them. An exported setting cannot enforce freshness after handoff.

Related work includes ECO-007, ECO-008, B36, B46.

- [`_follow_plan.py`](../../../src/librsi/tuning/_follow_plan.py)
- [`_follow_verify.py`](../../../src/librsi/tuning/_follow_verify.py)
- [`followup.py`](../../../src/librsi/tuning/followup.py)
- [`accounting.py`](../../../src/librsi/tuning/accounting.py)
- [`test_tuning_fixed_followup.py`](../../../tests/test_tuning_fixed_followup.py)
- [`tuning-followup.md`](../../../docs/tuning-followup.md)
- [`test_fixed_job_replays_the_prior_bill_and_one_unchanged_setting`](../../../tests/test_tuning_fixed_followup.py#L80)
- [`test_new_direct_winner_and_resealed_lookups_cannot_authorize_a_fixed_setting`](../../../tests/test_tuning_fixed_followup.py#L134)
- [`test_fixed_advice_rechecks_the_job_and_its_controls_after_accounting`](../../../tests/test_tuning_fixed_followup.py#L157)
- [`test_fixed_review_stops_after_a_cancelled_application_call`](../../../tests/test_tuning_fixed_followup.py#L171)
- [`test_routes_substitutes_and_per_request_reviews_do_not_supply_a_constant`](../../../tests/test_tuning_fixed_followup.py#L191)
- [`__init__.py`](../../../src/librsi/tuning/__init__.py)
- [`RedundantControl`](../../../src/librsi/tuning/_follow_plan.py#L35)

### D-31

**Find eligible functions in a trusted loaded module**

Discover supported functions in explicit already-loaded modules without importing code or resolving dynamic attributes. Recheck approved identities, expose exclusions and connect a mixed module to a budgeted trial.

Module observation is opt-in. Declaration checks cannot prove purity, consent or registration of every useful setting.

Related work includes B36, B46, DSC-016.

- [`_modules.py`](../../../src/librsi/tuning/_modules.py)
- [`scouting.py`](../../../src/librsi/tuning/scouting.py)
- [`capturing.py`](../../../src/librsi/tuning/capturing.py)
- [`test_tuning_scout_modules.py`](../../../tests/test_tuning_scout_modules.py)
- [`tuning-modules.md`](../../../docs/tuning-modules.md)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`README.md`](../../../README.md)
- [`test_mixed_module_to_bounded_trial_without_a_function_list`](../../../tests/test_tuning_scout_modules.py#L79)
- [`test_menu_and_profile_reuse_never_authorize_imports_or_aliases`](../../../tests/test_tuning_scout_modules.py#L126)
- [`test_explicit_permissions_and_menus_fail_before_execution`](../../../tests/test_tuning_scout_modules.py#L158)
- [`test_incompatible_tests_block_controls_and_no_substitutes_are_inferred`](../../../tests/test_tuning_scout_modules.py#L189)
- [`test_unsuitable_loaded_members_never_trigger_attribute_hooks`](../../../tests/test_tuning_scout_modules.py#L213)
- [`test_coroutine_marker_only_excludes_the_marked_function`](../../../tests/test_tuning_scout_modules.py#L267)
- [`test_changed_source_defaults_and_declarations_cannot_authorize_collection`](../../../tests/test_tuning_scout_modules.py#L275)
- [`test_rebinding_stops_the_next_authority_transition`](../../../tests/test_tuning_scout_modules.py#L296)
- [`test_rebinding_within_challenger_stops_further_calls_without_rescanning`](../../../tests/test_tuning_scout_modules.py#L325)
- [`test_control_limit_counts_candidates_but_ignores_untuned_helpers`](../../../tests/test_tuning_scout_modules.py#L368)
- [`test_annotation_expressions_are_never_evaluated_during_discovery`](../../../tests/test_tuning_scout_modules.py#L383)

### H-95

**Bind external operation advice to a live host revision**

Provide a host freshness check for foreign code, configuration and manifest revisions. Refuse stale or unavailable advice, including queued work and replay, without further application calls.

The host must identify all relevant inputs and enforce remote deadlines. A snapshot by itself cannot establish freshness.

Related work includes B2, B14, B36, B46, EVA-011, EVA-012.

- [`operation.py`](../../../src/librsi/tuning/operation.py)
- [`pilot.py`](../../../src/librsi/tuning/pilot.py)
- [`study.py`](../../../src/librsi/tuning/study.py)
- [`test_tuning_operation_revision.py`](../../../tests/test_tuning_operation_revision.py)
- [`tuning-operation.md`](../../../docs/tuning-operation.md)
- [`test_changed_deployment_blocks_queued_work_and_checked_advice`](../../../tests/test_tuning_operation_revision.py#L94)
- [`test_invalid_or_unavailable_local_version_never_invokes_operation`](../../../tests/test_tuning_operation_revision.py#L144)
- [`test_drift_in_flight_discards_output_before_scoring_and_stops_dispatch`](../../../tests/test_tuning_operation_revision.py#L163)
- [`test_cancellation_prevents_later_version_reads_and_dispatch`](../../../tests/test_tuning_operation_revision.py#L182)
- [`test_durable_replay_cannot_weaken_or_replace_the_guard`](../../../tests/test_tuning_operation_revision.py#L201)
- [`test_local_reads_outside_pilot_gates_ledger_locks_and_data_transactions`](../../../tests/test_tuning_operation_revision.py#L219)

### E-41

**Check the same fixed option with and without a direct comparator**

Exercise both fixed job reviews, one against the incumbent and one against a matching direct control, on fresh inputs. Verify answer correctness, measured work, pricing and refusal when extra lookup provides no value.

A controlled local application can illustrate the cost of verification. A setting needs new evaluation in a different deployment.

Related work includes ECO-007, ECO-008, B36, B46.

- [`freight_job.py`](../../../examples/freight_job.py)
- [`fixed.py`](../../../docs/implementation/audit/freight/fixed.py)
- [`fixed-plan.md`](../../../docs/implementation/audit/freight/fixed-plan.md)
- [`test_audit_freight_jobs.py`](../../../tests/test_audit_freight_jobs.py)
- [`fixed-results.md`](../../../docs/implementation/audit/freight/fixed-results.md)
- [`jobs.json.gz`](../../../docs/implementation/audit/freight/jobs.json.gz)
- [`test_all_nine_jobs_retain_their_original_costs_and_strongest_control`](../../../tests/test_audit_freight_jobs.py#L26)
- [`test_different_clock_comparator_or_proposal_cannot_explain_the_same_handoff`](../../../tests/test_audit_freight_jobs.py#L78)

### H-96

**Keep exact ties out of paid and thresholded optimizer decisions**

Exercise both selector gates, count actual callbacks, retain additive price accuracy on lifted tasks and confirm the disposition of archival no-price runs.

The priced and minimum-gain paths must be able to represent promoted child scores without losing precision. Exact arithmetic cannot establish new effectiveness.

Related work includes E2E-009, ECO-007.

- [`recursion.py`](../../../src/librsi/recursion.py)
- [`test_selector_thresholds.py`](../../../tests/test_selector_thresholds.py)
- [`test_recursive_optimization.py`](../../../tests/test_recursive_optimization.py)
- [`selector-thresholds.md`](../../../docs/selector-thresholds.md)
- [`contextual-recursion.md`](../../../docs/contextual-recursion.md)
- [`test_opposing_paid_results_cancel_before_any_held_out_calls`](../../../tests/test_selector_thresholds.py#L41)
- [`test_nonzero_reference_is_settled_before_a_strict_margin`](../../../tests/test_selector_thresholds.py#L60)
- [`test_exactly_reportable_utilities_still_need_settled_differences`](../../../tests/test_selector_thresholds.py#L84)
- [`test_lifted_gain_is_settled_and_all_calls_are_charged_once`](../../../tests/test_selector_thresholds.py#L112)
- [`test_price_in_child_alone_cannot_bypass_lossless_lifting`](../../../tests/test_selector_thresholds.py#L128)
- [`test_original_free_zero_threshold_studies_keep_native_binary_signals`](../../../tests/test_selector_thresholds.py#L140)
- [`test_real_selector_competition_separates_development_from_unseen_tasks`](../../../tests/test_recursive_optimization.py#L61)
- [`test_reserve_outer_comparison_before_lifting_and_count_only_outer_gain`](../../../tests/test_recursive_optimization.py#L123)
- [`test_stops_without_spending_protected_allowance_or_exposing_unseen_work`](../../../tests/test_recursive_optimization.py#L149)
- [`test_feasibility_comes_before_cost_adjusted_gain_and_failed_work_is_charged`](../../../tests/test_recursive_optimization.py#L173)
- [`test_invalid_downstream_problem`](../../../tests/test_recursive_optimization.py#L216)
- [`test_freeze_baseline_and_reject_incomplete_or_overlapping_splits`](../../../tests/test_recursive_optimization.py#L221)
- [`test_invalid_recursive_policy`](../../../tests/test_recursive_optimization.py#L254)

### H-97

**Count comparable uses before pricing grouped work**

Identify distinct captured groups separately from callback count. Do not price a verification use as one independent callback when several requests belong to one group. Preserve replay and serving charges.

A profile has no group keys. Treat a declared group forecast as a host assumption and withhold an unsupported horizon.

Related work includes ECO-008, DSC-016.

- [`collection.py`](../../../src/librsi/tuning/collection.py)
- [`capturing.py`](../../../src/librsi/tuning/capturing.py)
- [`test_tuning_group_prices.py`](../../../tests/test_tuning_group_prices.py)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`tuning-capture.md`](../../../docs/tuning-capture.md)
- [`test_group_horizon_does_not_spend_verification_or_repeat_calls`](../../../tests/test_tuning_group_prices.py#L15)
- [`test_quota_and_smaller_profile_can_each_limit_group_support`](../../../tests/test_tuning_group_prices.py#L61)
- [`test_unpriced_workload_still_forecasts_outer_invocations`](../../../tests/test_tuning_group_prices.py#L79)

### H-98

**Recheck cancellation after the final host revision read**

Cancel pilots, later measurements and handoffs during the last host revision check. Count actual callbacks, retained intent and applied charges. Refuse stale candidate advice.

A callback already in progress can finish. The application must check its own authority at use.

Related work includes DSC-016.

- [`pilot.py`](../../../src/librsi/tuning/pilot.py)
- [`followup.py`](../../../src/librsi/tuning/followup.py)
- [`test_tuning_owner_cancel.py`](../../../tests/test_tuning_owner_cancel.py)
- [`tuning-operation.md`](../../../docs/tuning-operation.md)
- [`test_cancel_pilot_during_final_read_preserves_only_issued_work`](../../../tests/test_tuning_owner_cancel.py#L133)
- [`test_withdraw_another_pilot_member_during_the_dispatch_check`](../../../tests/test_tuning_owner_cancel.py#L170)
- [`test_cancel_during_final_pilot_decision_retains_all_confirmed_work`](../../../tests/test_tuning_owner_cancel.py#L187)
- [`test_cancel_followup_before_second_dispatch_retains_first_invoice`](../../../tests/test_tuning_owner_cancel.py#L208)
- [`test_withdraw_followup_at_final_handoff_preserves_original_evidence`](../../../tests/test_tuning_owner_cancel.py#L239)

### H-99

**Compare recursion against direct options with different setup and per-job work**

Reconcile explicit per-job probe counts including zeros, direct acquisition, usage and total effort. Keep the original matched controls and old report roots. Demand improvement over the complete priced control set.

The host must attest acquisition and charge every decline. Declared controls do not establish independent tasks or downstream improvement.

Related work includes E2E-009, ECO-007.

- [`reuse.py`](../../../src/librsi/reuse.py)
- [`test_reuse_direct.py`](../../../tests/test_reuse_direct.py)
- [`reuse-direct.md`](../../../docs/reuse-direct.md)
- [`reuse.md`](../../../docs/reuse.md)
- [`README.md`](../../../README.md)
- [`test_zero_call_rule_can_reverse_the_decision_after_charging_acquisition_and_operations`](../../../tests/test_reuse_direct.py#L28)
- [`test_both_scenarios_are_reserved_even_with_zero_stress_and_mixed_controls`](../../../tests/test_reuse_direct.py#L49)
- [`test_decimal_stress_tie_blocks_direct_control_comparison`](../../../tests/test_reuse_direct.py#L83)
- [`test_mixed_direct_receipts_are_frozen_and_only_aggregate_results_leave_the_decision`](../../../tests/test_reuse_direct.py#L96)
- [`test_counts_must_be_explicit_exact_and_reconcile_to_the_stream_invoice`](../../../tests/test_reuse_direct.py#L123)
- [`test_setup_and_job_calls_share_one_lifetime_cap_without_borrowing_or_reclassification`](../../../tests/test_reuse_direct.py#L145)
- [`test_preflight_requires_every_new_control_and_checks_its_actual_setup_cost`](../../../tests/test_reuse_direct.py#L185)
- [`test_v2_and_v3_keep_the_original_evidence_and_stress_mean_screen`](../../../tests/test_reuse_direct.py#L208)

### D-32

**Prepare usable comparisons and retain every hold in a collection**

Return per-operation reasons when the busiest operation cannot be tested. Price supported siblings on one independent workflow. Preserve cancellation, invalid-policy and stale-source failures, and price no operations when none have evidence.

Planning makes no application calls. The host still specifies trusted operations, group meaning and acceptable evaluation policy.

Related work includes B36, B46, DSC-016, ECO-008.

- [`collection.py`](../../../src/librsi/tuning/collection.py)
- [`test_tuning_batch_plan.py`](../../../tests/test_tuning_batch_plan.py)
- [`tuning-batch.md`](../../../docs/tuning-batch.md)
- [`tuning-scout.md`](../../../docs/tuning-scout.md)
- [`README.md`](../../../README.md)
- [`test_prepare_supported_five_percent_operation_and_explain_held_leaders`](../../../tests/test_tuning_batch_plan.py#L96)
- [`test_all_held_plan_keeps_conflicts_missing_data_and_overrides`](../../../tests/test_tuning_batch_plan.py#L162)
- [`test_checked_prices_and_sparse_evidence_do_not_expand_permission`](../../../tests/test_tuning_batch_plan.py#L190)
- [`test_unavailable_plans_report_native_blockers_without_execution`](../../../tests/test_tuning_batch_plan.py#L229)
- [`test_malformed_later_comparison_releases_earlier_plans`](../../../tests/test_tuning_batch_plan.py#L240)
- [`test_change_during_final_plan_never_returns_a_partial_batch`](../../../tests/test_tuning_batch_plan.py#L259)

### D-33

**Share a checked inventory during bulk planning**

Count actual project reads for multiple operations. Reuse a checked inventory only in a bounded local phase. Detect changed applications at the end and before execution.

The host must keep the application stationary during planning. A checked phase gives no durable freshness guarantee.

Related work includes DSC-016, B36.

- [`__init__.py`](../../../src/librsi/discovery/understand/__init__.py)
- [`project.py`](../../../src/librsi/tuning/project.py)
- [`scouting.py`](../../../src/librsi/tuning/scouting.py)
- [`test_tuning_phase.py`](../../../tests/test_tuning_phase.py)
- [`collection.py`](../../../src/librsi/tuning/collection.py)
- [`tuning-batch.md`](../../../docs/tuning-batch.md)
- [`test_one_static_analysis_and_one_module_compile_per_phase`](../../../tests/test_tuning_phase.py#L63)
- [`test_opening_multiple_windows_shares_reads_but_never_across_replay`](../../../tests/test_tuning_phase.py#L90)
- [`test_read_count_through_pricing_is_independent_of_the_number_of_operations`](../../../tests/test_tuning_phase.py#L114)
- [`test_exit_drift_discards_every_prepared_trial`](../../../tests/test_tuning_phase.py#L132)
- [`test_a_copied_context_cannot_reuse_any_panel_after_exit`](../../../tests/test_tuning_phase.py#L158)
- [`test_binding_is_scoped_to_one_approved_component_and_one_project`](../../../tests/test_tuning_phase.py#L184)
- [`test_thread_inheriting_the_context_cannot_use_the_parent_phase`](../../../tests/test_tuning_phase.py#L207)
- [`test_child_task_cannot_use_the_parent_phase`](../../../tests/test_tuning_phase.py#L220)
- [`test_only_verified_maps_and_unambiguous_selected_examples_are_usable`](../../../tests/test_tuning_phase.py#L239)
- [`test_phase_rechecks_the_loaded_module_and_previously_bound_callable`](../../../tests/test_tuning_phase.py#L255)
- [`test_substitutes_share_the_phase_and_must_still_be_the_original_implementation`](../../../tests/test_tuning_phase.py#L270)

### E-42

**Bound the gains needed to recover failed recursive investment**

Count two attempts within one independent stream, price the complete historical setup bill and compute an explicit sensitivity for favorable revision frequency. Specify a veto before authorizing any new field study.

Historical generators, equal mixture and the observed invoice are a planning scenario. A new selector or new population needs its own qualification.

Related work includes E2E-009.

- [`revision_cost.py`](../../../docs/implementation/audit/revision_cost.py)
- [`test_audit_revision_cost.py`](../../../tests/test_audit_revision_cost.py)
- [`revision-cost.md`](../../../docs/implementation/audit/revision-cost.md)
- [`reuse-direct.md`](../../../docs/reuse-direct.md)
- [`test_price_each_stream_once_and_compare_both_scenarios`](../../../tests/test_audit_revision_cost.py#L13)
- [`test_one_success_or_repeated_history_invalidates_the_zero_event_claim`](../../../tests/test_audit_revision_cost.py#L51)

### H-100

**Separate accounting regressions from noisy host performance**

Preserve the two failed installed cases, reproduce both a complete and a rejected path using deterministic operation observations with real host and ledger clocks, and count all dispatches.

A deterministic clock exercises a decision boundary. Only the separately retained application experiments measured real gains.

Related work includes ECO-008, DSC-016.

- [`test_tuning_timings.py`](../../../tests/test_tuning_timings.py)
- [`test_tuning_batch_plan.py`](../../../tests/test_tuning_batch_plan.py)
- [`precheck-selection.json`](../../../docs/implementation/audit/precheck-selection.json)
- [`consumer-selection.json`](../../../docs/implementation/audit/consumer-selection.json)
- [`observations.md`](../../../docs/implementation/audit/observations.md)
- [`candidate.py`](../../../docs/implementation/audit/candidate.py)
- [`rebuild.sh`](../../../docs/implementation/audit/rebuild.sh)
- [`build-54fa99a.json`](../../../docs/implementation/audit/evidence/build-54fa99a.json)
- [`failed-54fa99a.txt`](../../../docs/implementation/audit/evidence/failed-54fa99a.txt)
- [`rejected-54fa99a.json.gz`](../../../docs/implementation/audit/evidence/rejected-54fa99a.json.gz)
- [`pilot-upgrade-54fa99a.json`](../../../docs/implementation/audit/evidence/pilot-upgrade-54fa99a.json)
- [`test_costed_dispatch_reverses_a_fresh_offer_without_reusing_its_result`](../../../tests/test_tuning_timings.py#L75)
- [`test_changed_structure_or_runtime_requires_a_fresh_cost_estimate`](../../../tests/test_tuning_timings.py#L124)
- [`test_a_full_held_review_counts_time_once_at_the_new_rate`](../../../tests/test_tuning_timings.py#L158)
- [`test_early_exit_cancellation_and_separate_dispatch_cannot_create_a_full_sample`](../../../tests/test_tuning_timings.py#L183)
- [`test_only_distinct_compatible_well_formed_history_can_set_a_floor`](../../../tests/test_tuning_timings.py#L212)
- [`test_prepare_supported_five_percent_operation_and_explain_held_leaders`](../../../tests/test_tuning_batch_plan.py#L96)
- [`test_costlier_candidate_stops_before_qualification_and_has_no_full_timing`](../../../tests/test_tuning_batch_plan.py#L144)
- [`test_all_held_plan_keeps_conflicts_missing_data_and_overrides`](../../../tests/test_tuning_batch_plan.py#L162)
- [`test_checked_prices_and_sparse_evidence_do_not_expand_permission`](../../../tests/test_tuning_batch_plan.py#L190)
- [`test_unavailable_plans_report_native_blockers_without_execution`](../../../tests/test_tuning_batch_plan.py#L229)
- [`test_malformed_later_comparison_releases_earlier_plans`](../../../tests/test_tuning_batch_plan.py#L240)
- [`test_change_during_final_plan_never_returns_a_partial_batch`](../../../tests/test_tuning_batch_plan.py#L259)

### R-26

**Recheck goal intake through maintenance on the installed consumer**

Exercise each demonstration outside the checkout, including stale support answers, a misleading proxy, disjoint stage inputs, publication after independent review, cross-target rejections, transfer, drift and interrupted replacement.

Each workflow uses its own data. One case may exercise only part of a requirement. The recursive comparison has separate outcome studies.

Related work includes E2E-001, E2E-002, E2E-003, E2E-004, E2E-005, E2E-006, E2E-007, E2E-008, E2E-010, E2E-011.

- [`lifecycle-selection.json`](../../../docs/implementation/audit/lifecycle-selection.json)
- [`lifecycle.md`](../../../docs/implementation/audit/lifecycle.md)
- [`lifecycle-2eea04e.json`](../../../docs/implementation/audit/evidence/lifecycle-2eea04e.json)
- [`test_installed_observations_resolve_to_exact_parameter_variants`](../../../tests/test_audit_plan.py#L171)
- [`test_unfamiliar_support_goal_reaches_independent_native_outcome`](../../../tests/test_grounded_intake.py#L302)
- [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58)
- [`test_direct_measurements_reject_proxy_winner_and_replay_without_calls`](../../../tests/test_calibrated_evaluation.py#L60)
- [`test_native_discovery_lab_qualifies_without_exposing_independent_cases`](../../../tests/test_discovery_lab.py#L15)
- [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)
- [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324)
- [`test_held_out_never_reaches_optimization_or_changes_success`](../../../tests/test_autonomous.py#L61)
- [`test_verified_internal_selector_is_reused_by_new_search`](../../../tests/test_autonomous.py#L427)
- [`test_transfer_excludes_its_source_evidence_even_on_another_target`](../../../tests/test_autonomous.py#L373)
- [`test_negative_transfer_is_not_recommended_again_in_the_recipient_family`](../../../tests/test_autonomous.py#L354)
- [`test_transfer_drift_replacement_and_restart`](../../../tests/test_continuous_improvement.py#L12)
- [`test_published_replacement_recovered_and_stale_adoption_guarded`](../../../tests/test_maintenance_recovery.py#L364)

### H-101

**Reduce repeated evidence reconstruction inside a synchronous decision**

Avoid decoding identical immutable action payloads repeatedly within one decision. Recheck changed payloads, metadata, authority and stale evidence. Clear transient data after error and on exit.

No result from one request can authorize work in a later request.

Related work includes AUD-009, E2E-007, E2E-011, RSI-012.

- [`_operation.py`](../../../src/librsi/_operation.py)
- [`workflow.py`](../../../src/librsi/rsi/workflow.py)
- [`workflow.py`](../../../src/librsi/improvement/workflow.py)
- [`workflow.py`](../../../src/librsi/investigation/workflow.py)
- [`workflow.py`](../../../src/librsi/application/workflow.py)
- [`test_submission_replay.py`](../../../tests/test_submission_replay.py)
- [`test_investigate_falsifies_one_branch_and_retains_supported_alternative`](../../../tests/test_block11_investigation_workflow.py#L77)
- [`test_stepped_api_retries_transient_host_failure_with_exact_action`](../../../tests/test_block15_improvement_workflow.py#L115)
- [`test_external_authority_can_submit_each_exact_pre_and_post_effect_state`](../../../tests/test_block16_application_lifecycle.py#L324)
- [`test_stale_meta_target_rejects_start_and_submission`](../../../tests/test_block17_self_change_governance.py#L298)
- [`test_failed_post_activation_verification_rolls_back_exactly`](../../../tests/test_block17_self_change_governance.py#L162)
- [`test_external_and_managed_control_planes_produce_the_same_result`](../../../tests/test_block17_self_change_governance.py#L521)
- [`test_an_interrupted_owner_cannot_leave_a_reusable_context`](../../../tests/test_submission_replay.py#L22)
- [`test_a_copied_context_in_another_thread_cannot_read_or_seed_the_owner`](../../../tests/test_submission_replay.py#L34)
- [`test_external_submission_reuses_its_own_evaluation_and_revalidates_on_retry`](../../../tests/test_submission_replay.py#L49)

### H-102

**Reduce repeated traversal of shared canonical records**

Preserve identity, metadata, exact bytes and malformed-input failures. Bound transient reuse to one operation. Compare repeated canonical work on a runtime trace.

All semantic records still require validation and exact replay.

Related work includes AUD-009, REP-006, DST-006.

- [`records.py`](../../../src/librsi/records.py)
- [`identity.py`](../../../src/librsi/identity.py)
- [`test_record_writing.py`](../../../tests/test_record_writing.py)
- [`test_projection_bytes_match_an_independent_json_encoder_without_revalidating_each_subtree`](../../../tests/test_record_writing.py#L58)
- [`test_overridden_record_and_reference_writers_receive_normal_validation`](../../../tests/test_record_writing.py#L85)
- [`test_composed_records_do_not_hide_non_text_keys_in_maps_or_metadata`](../../../tests/test_record_writing.py#L120)
- [`test_nonfinite_and_deep_custom_outputs_use_checked_encoding`](../../../tests/test_record_writing.py#L135)

### R-27

**Measure native adoption costs and check upgraded readers**

Use matched local runs, compare decisions, charges and public artifacts, and exercise a recovered application with prior evidence against an installed reader.

The paired result covers one known local workload on one Linux host. The older and newer readers each reopened four completed profiles. No general downgrade, throughput or deployment claim follows.

Related work includes AUD-009, E2E-007, E2E-011.

- [`activation-protocol.md`](../../../docs/implementation/audit/activation-protocol.md)
- [`build-b28c087.json`](../../../docs/implementation/audit/evidence/build-b28c087.json)
- [`build-activation.md`](../../../docs/implementation/audit/build-activation.md)
- [`worker`](../../../docs/implementation/audit/activation.py#L69)
- [`compare`](../../../docs/implementation/audit/activation_check.py#L47)
- [`installed-b28c087.json`](../../../docs/implementation/audit/evidence/installed-b28c087.json)
- [`lifecycle-b28c087.json`](../../../docs/implementation/audit/evidence/lifecycle-b28c087.json)
- [`adoption-b28c087.json`](../../../docs/implementation/audit/evidence/adoption-b28c087.json)
- [`consumers-b28c087.json`](../../../docs/implementation/audit/evidence/consumers-b28c087.json)
- [`test_installed_host_examples_use_the_reviewed_inputs_and_keep_the_incumbent`](../../../tests/test_audit_consumers.py#L96)
- [`test_cross_installation_readers_preserve_the_bill_and_every_measurement`](../../../tests/test_audit_activation.py#L14)
- [`test_rereading_or_reordering_a_comparison_cannot_supply_missing_pairs`](../../../tests/test_audit_activation.py#L31)
- [`test_consistent_but_wrong_clocks_charges_and_answers_are_rejected`](../../../tests/test_audit_activation.py#L50)

### H-103

**Reject ambiguous records and distinguish exact metadata during decode**

Refuse duplicate object members, extra envelope fields, non-text mapping keys and boolean or decimal version aliases, even inside a nested record. Preserve distinct Unicode values and historical defaults.

A dictionary received after another parser overwrote a duplicate cannot recover the earlier value.

Related work includes AUD-009, DST-006, API-006.

- [`records.py`](../../../src/librsi/records.py)
- [`test_record_boundaries.py`](../../../tests/test_record_boundaries.py)
- [`external-agent-protocol.md`](../../../docs/external-agent-protocol.md)
- [`test_actual_legacy_pending_and_completed_passes_keep_exact_request_shape`](../../../tests/test_learning_legacy.py#L22)
- [`test_legacy_risk_fields_preserve_exact_actions_and_semantic_roots`](../../../tests/test_historical_actions.py#L14)
- [`test_duplicate_record_members_fail_before_a_later_equal_value_can_win`](../../../tests/test_record_boundaries.py#L27)
- [`test_nested_version_is_an_integer_and_later_copies_are_rechecked`](../../../tests/test_record_boundaries.py#L38)
- [`test_unknown_envelope_members_cannot_disappear_when_reading_a_record`](../../../tests/test_record_boundaries.py#L50)
- [`test_non_string_mapping_keys_cannot_collapse_on_a_valid_root`](../../../tests/test_record_boundaries.py#L66)
- [`test_record_cache_keeps_python_metadata_distinct_even_when_ascii_escapes_match`](../../../tests/test_record_boundaries.py#L75)
- [`test_old_absent_metadata_and_data_schema_markers_remain_readable`](../../../tests/test_record_boundaries.py#L87)

### H-104

**Require unambiguous public workflow inputs**

Check exact record values before transport dispatch. Require typed managed bounds and preserve duplicate-member diagnostics without echoing inputs.

A host that first parses a wire message must reject duplicate names before supplying the resulting mapping.

Related work includes API-006, AUD-004, DST-008, RSI-012.

- [`identity.py`](../../../src/librsi/identity.py)
- [`records.py`](../../../src/librsi/records.py)
- [`codec.py`](../../../src/librsi/service/codec.py)
- [`main.py`](../../../src/librsi/cli/main.py)
- [`app.py`](../../../src/librsi/http/app.py)
- [`server.py`](../../../src/librsi/mcp/server.py)
- [`test_public_inputs.py`](../../../tests/test_public_inputs.py)
- [`service-protocol.md`](../../../docs/service-protocol.md)
- [`test_cli_rejects_malformed_unknown_noncanonical_and_duplicate_inputs`](../../../tests/test_block20_cli.py#L98)
- [`test_cli_drives_a_complete_external_run_through_json_and_restarts`](../../../tests/test_block20_cli.py#L55)
- [`test_http_drives_restartable_run_with_structured_auth_and_duplicate_safety`](../../../tests/test_block21_http.py#L18)
- [`test_http_projection_is_transport_neutral_and_managed_execution_is_bounded`](../../../tests/test_block21_http.py#L83)
- [`test_http_rejects_oversized_malformed_unauthorized_and_secret_inputs`](../../../tests/test_block21_http.py#L114)
- [`test_in_memory_mcp_projects_tools_resources_and_durable_handles`](../../../tests/test_block21_mcp.py#L45)
- [`test_mcp_expected_failures_remain_actionable_and_server_faults_remain_masked`](../../../tests/test_block21_mcp.py#L316)
- [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184)
- [`test_input_cannot_change_one_number_type_while_retaining_the_root`](../../../tests/test_public_inputs.py#L21)
- [`test_cli_requires_a_single_unambiguous_document_before_admission`](../../../tests/test_public_inputs.py#L46)
- [`test_http_json_is_checked_before_dispatch_even_if_the_final_value_would_pass`](../../../tests/test_public_inputs.py#L60)
- [`test_http_action_limits_and_permissions_do_not_coerce_json_values`](../../../tests/test_public_inputs.py#L76)
- [`test_mcp_rechecks_a_typed_count_before_looking_up_a_run`](../../../tests/test_public_inputs.py#L109)
- [`test_numbers_must_be_finite_before_a_request_reaches_the_host`](../../../tests/test_public_inputs.py#L124)

### H-105

**Limit transient work when reading repeated record data**

Reuse exact parsed documents without recursively hashing each scalar. Preserve typed metadata, revalidate changed content even under a repeated root and keep arbitrary user mappings on the checked path.

The optimization may use only parser-owned values and keys for the duration of one read. Bound work on deep hierarchies.

Related work includes AUD-009.

- [`records.py`](../../../src/librsi/records.py)
- [`test_record_reading.py`](../../../tests/test_record_reading.py)
- [`test_large_parsed_measurement_does_not_hash_each_bin`](../../../tests/test_record_reading.py#L25)
- [`test_exact_parsed_content_can_repeat_but_a_claimed_root_cannot_hide_a_changed_row`](../../../tests/test_record_reading.py#L48)
- [`test_parser_reuse_does_not_weaken_validation_for_caller_owned_mappings`](../../../tests/test_record_reading.py#L70)
- [`test_deep_record_chains_bound_repeated_json_work_and_validate_the_leaf`](../../../tests/test_record_reading.py#L86)

### H-106

**Persist a workflow update in one checked runtime transaction**

Check each new event by strict deterministic replay, re-read stored projections before commit, preserve accepted duplicates and stop at conflicting or damaged rows. Cover reopening, multi-run updates, cancellation, concurrent handles and replaceable backends. Bound prefix reads per update.

A batch may commit only already produced transitions. Never hold a database lock across callbacks or infer that a host effect completed.

Related work includes AUD-009.

- [`__init__.py`](../../../src/librsi/__init__.py)
- [`__init__.py`](../../../src/librsi/runtime/__init__.py)
- [`store.py`](../../../src/librsi/runtime/store.py)
- [`sqlite.py`](../../../src/librsi/runtime/sqlite.py)
- [`test_runtime_batch.py`](../../../tests/test_runtime_batch.py)
- [`test_one_update_replays_each_event_once_and_requires_a_fresh_read_afterwards`](../../../tests/test_runtime_batch.py#L64)
- [`test_interleaved_update_rolls_back_all_runs_on_a_late_conflict`](../../../tests/test_runtime_batch.py#L89)
- [`test_storage_error_before_the_last_projection_leaves_only_the_prior_update`](../../../tests/test_runtime_batch.py#L106)
- [`test_recheck_detects_earlier_run_damage_from_later_writes`](../../../tests/test_runtime_batch.py#L123)
- [`test_rejects_drift_outside_the_semantic_root_and_a_missing_prefix`](../../../tests/test_runtime_batch.py#L135)
- [`test_competing_handles_settle_one_result_and_converge_on_exact_retries`](../../../tests/test_runtime_batch.py#L152)
- [`test_interrupt_while_closing_a_run_leaves_the_original_reservation_live`](../../../tests/test_runtime_batch.py#L183)
- [`test_automatic_batching_does_not_bypass_an_append_override`](../../../tests/test_runtime_batch.py#L205)
- [`test_cancellation_closes_the_batch_without_spending_pending_capacity`](../../../tests/test_runtime_batch.py#L220)
- [`test_batch_cannot_import_a_legacy_rounding_exception_as_a_new_event`](../../../tests/test_runtime_batch.py#L243)

### R-28

**Track repeated installed checks across independent builds**

Preserve case variants, exact commands, changed inputs and installation identities for each wheel. Reject duplicate claims within one build, count distinct citations once and expose repeated results in the graph and CLI.

Rechecking a subset on a different wheel does not verify its entire criterion or any unseen branch.

Related work includes REV-4, DSC-090, T-08, E2E-011.

- [`combine_reports`](../../../docs/implementation/audit/plan.py#L361)
- [`installed_cases`](../../../docs/implementation/audit/plan.py#L388)
- [`installed`](../../../docs/implementation/audit/execution.py#L96)
- [`trace`](../../../docs/implementation/audit/execution.py#L217)
- [`inspect`](../../../docs/implementation/audit/verify_graph.py#L14)
- [`activation-selection.json`](../../../docs/implementation/audit/activation-selection.json)
- [`lifecycle-selection.json`](../../../docs/implementation/audit/lifecycle-selection.json)
- [`installed-b28c087.json`](../../../docs/implementation/audit/evidence/installed-b28c087.json)
- [`lifecycle-b28c087.json`](../../../docs/implementation/audit/evidence/lifecycle-b28c087.json)
- [`executions.md`](../../../docs/implementation/audit/executions.md)
- [`test_repeated_cases_must_be_from_distinct_checked_builds`](../../../tests/test_audit_plan.py#L264)
- [`test_installed_observations_resolve_to_exact_parameter_variants`](../../../tests/test_audit_plan.py#L171)
- [`test_earlier_failures_and_current_external_status_survive_the_join`](../../../tests/test_audit_execution.py#L78)
- [`test_removing_or_inventing_execution_evidence_fails`](../../../tests/test_audit_execution.py#L107)
- [`test_record_binds_sources_generated_members_and_both_wheels`](../../../tests/test_audit_candidate.py#L15)

### R-29

**Exercise typed methods and backend limits from an installed wheel**

Recheck typed substitution, authorization, replay, method pricing and dependency boundaries. Submit the public core polynomial statements to a proof kernel and ensure a changed coefficient fails.

Only the checked statements and chosen backend versions are in scope. A package metadata test cannot certify automated infrastructure.

Review [all 73 criteria](graph.html#R-29) in this group.

- [`contracts-selection.json`](../../../docs/implementation/audit/contracts-selection.json)
- [`module-protocol.md`](../../../docs/implementation/audit/module-protocol.md)
- [`contracts-b28c087.json`](../../../docs/implementation/audit/evidence/contracts-b28c087.json)
- [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19)
- [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54)
- [`test_lean_kernel_checks_export_and_independent_integer_specializations`](../../../tests/test_audit_symbolic_lean.py#L95)
- [`test_lean_rejects_a_changed_coefficient_in_the_proof_itself`](../../../tests/test_audit_symbolic_lean.py#L126)
- [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35)
- [`test_registered_expression_competes_with_host_code_and_survives_adoption`](../../../tests/test_procedures.py#L151)
- [`test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry`](../../../tests/test_dspy.py#L105)
- [`test_dspy_uses_existing_typed_backend_and_preserves_native_lineage`](../../../tests/test_dspy.py#L34)
- [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51)
- [`test_closed_command_language_and_dspy_generation`](../../../tests/test_jaz.py#L111)
- [`test_jaz_procedures_proposals_and_generated_strategy`](../../../tests/test_jaz.py#L179)
- [`test_interrupted_call_requires_explicit_reconciliation_and_preserves_cost`](../../../tests/test_jaz.py#L134)
- [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236)
- [`test_mcp_entrypoint_avoids_the_sdk_resource_warning`](../../../tests/test_audit_core.py#L26)
- [`test_search_output_remains_proposal_only`](../../../tests/test_search_bridges.py#L27)
- [`test_conditionals_structures_and_portable_identity`](../../../tests/test_search_engine.py#L43)
- [`test_unlisted_dimensions_require_authorization_and_survive_restart`](../../../tests/test_search_engine.py#L251)
- [`test_shared_nested_ledger_and_proposal_only_context`](../../../tests/test_search_engine.py#L189)
- [`test_scipy_z3_and_optuna_receive_bounded_structured_assessments`](../../../tests/test_search_engine.py#L279)
- [`test_reserve_outer_comparison_before_lifting_and_count_only_outer_gain`](../../../tests/test_recursive_optimization.py#L123)
- [`test_stops_without_spending_protected_allowance_or_exposing_unseen_work`](../../../tests/test_recursive_optimization.py#L149)
- [`test_project_audit_rejects_base_dependency_extra_and_version_drift`](../../../tests/test_block26_release_gate.py#L80)
- [`test_release_gate_rejects_unpinned_builder_and_incomplete_lock`](../../../tests/test_block26_release_gate.py#L116)
- [`test_release_gate_rejects_interpreter_and_dependency_range_drift`](../../../tests/test_block26_release_gate.py#L164)
- [`test_optional_entrypoint_help_imports_without_optional_stacks`](../../../tests/test_block26_release_gate.py#L229)
- [`module-results.md`](../../../docs/implementation/audit/module-results.md)

### R-30

**Follow installed experimental evidence through recovery and change**

Track exact continuation, scope, drift, experiment validity and withdrawal across the affected original criteria. Inspect failure assertions and missing cases.

A local stress case cannot demonstrate distributed production qualification or independent transfer.

Review [all 63 criteria](graph.html#R-30) in this group.

- [`operations-selection.json`](../../../docs/implementation/audit/operations-selection.json)
- [`module-protocol.md`](../../../docs/implementation/audit/module-protocol.md)
- [`operations-b28c087.json`](../../../docs/implementation/audit/evidence/operations-b28c087.json)
- [`test_claim_restart_stale_generation_and_exact_receipts`](../../../tests/test_distributed.py#L61)
- [`test_parallel_coordinators_claim_same_identity_once`](../../../tests/test_distributed.py#L207)
- [`test_serving_continues_during_remote_evaluation_and_cancellation`](../../../tests/test_audit_runtime.py#L246)
- [`test_remote_assignment_is_checked_against_capacity_and_authorized_scope`](../../../tests/test_audit_runtime.py#L51)
- [`test_complete_component_study_preserves_interactions_and_measures_cost_separately`](../../../tests/test_managed_lifecycle.py#L225)
- [`test_drift_retires_without_fallback_and_only_new_confirmations_restore_it`](../../../tests/test_managed_lifecycle.py#L125)
- [`test_recommendation_budget_freeze_and_exact_replay`](../../../tests/test_autonomous.py#L31)
- [`test_native_publication_recovery_monitoring_and_requalification`](../../../tests/test_autonomous.py#L260)
- [`test_broad_goal_becomes_measured_native_request_and_survives_restart`](../../../tests/test_goal_intake.py#L106)
- [`test_rechecking_intake_ignores_volatile_facts_and_unselected_metric_changes`](../../../tests/test_goal_intake.py#L329)
- [`test_relevance_structure_and_revision_filters`](../../../tests/test_discovery.py#L72)
- [`test_transitive_invalidation_and_independent_requalification`](../../../tests/test_discovery.py#L104)
- [`test_matched_transfer_charges_each_case_and_suppresses_negative_transfer`](../../../tests/test_discovery.py#L180)
- [`test_external_import_and_invalidation_follow_typed_evidence`](../../../tests/test_discovery_library_reads.py#L33)
- [`test_replicated_counterfactuals_pair_seeds_cluster_repeats_and_detect_environment_drift`](../../../tests/test_experimental.py#L218)
- [`test_bayesian_information_cost_chooses_fidelities_and_reallocates`](../../../tests/test_experimental.py#L174)
- [`test_sequential_interim_spending_checkpoint_and_terminal_stop`](../../../tests/test_experimental.py#L139)
- [`test_signed_differences_power_and_smallest_sample`](../../../tests/test_experimental.py#L96)
- [`test_sample_shift_and_missing_strata`](../../../tests/test_experimental.py#L272)
- [`test_split_families_binding_and_exposures_survive_restart_without_payloads`](../../../tests/test_experimental.py#L33)
- [`test_tolerance_cannot_override_inadmissibility_or_unpaired_substitution`](../../../tests/test_components.py#L68)
- [`test_telemetry_changes_only_metadata_and_legacy_is_preserved`](../../../tests/test_learning_reliability.py#L62)
- [`test_preflight_counts_before_truncation_and_group_protection`](../../../tests/test_learning_reliability.py#L18)
- [`test_failed_profile_sync_must_be_repaired_before_feedback_is_returned`](../../../tests/test_concurrent_learning_durability.py#L60)
- [`module-results.md`](../../../docs/implementation/audit/module-results.md)

### R-31

**Distinguish one observed citation from all recorded checks**

Report remaining unobserved citations by requirement and differentiate candidate, prior installed and archived-only observations, especially for the 196 module-reference criteria.

A function is counted once per criterion. The exact variants, builds and earlier results remain distinct. For 116 original module-reference criteria, at least one citation has no recorded execution.

Related work includes DSC-090, REV-4.

- [`module-protocol.md`](../../../docs/implementation/audit/module-protocol.md)
- [`executions.md`](../../../docs/implementation/audit/executions.md)
- [`module-results.md`](../../../docs/implementation/audit/module-results.md)
- [`citation_counts`](../../../docs/implementation/audit/plan.py#L412)
- [`reconcile`](../../../docs/implementation/audit/execution.py#L149)
- [`graph.in.html`](../../../docs/implementation/audit/graph.in.html)
- [`inspect`](../../../docs/implementation/audit/verify_graph.py#L14)
- [`test_grouped_citations_prefer_the_candidate_once_per_function`](../../../tests/test_audit_plan.py#L243)
- [`test_every_criterion_resolves_to_a_report_with_exact_executions`](../../../tests/test_audit_execution.py#L16)
- [`test_removing_or_inventing_execution_evidence_fails`](../../../tests/test_audit_execution.py#L107)

### R-32

**Exercise both getting-started guides on three base installations**

Run the reviewed module and explicit objective examples in isolation. Check call budgets, repeated resolution, independent answers and unchanged application defaults.

Tiny timing panels can decline a useful change. Example checks are separate from research costs and field qualification.

Related work includes DSC-012, DSC-016, REV-4.

- [`onboarding.md`](../../../docs/implementation/audit/onboarding.md)
- [`onboarding.py`](../../../docs/implementation/audit/onboarding.py)
- [`guides-b28c087.json`](../../../docs/implementation/audit/evidence/guides-b28c087.json)
- [`tuning-modules.md`](../../../docs/tuning-modules.md)
- [`tuning.md`](../../../docs/tuning.md)
- [`test_guide_change_stops_before_application_code_is_materialized`](../../../tests/test_audit_onboarding.py#L13)
- [`test_three_base_installations_keep_workloads_and_recommendations_separate`](../../../tests/test_audit_onboarding.py#L27)
- [`test_guide_check_rejects_new_work_hidden_spend_and_wrong_choice`](../../../tests/test_audit_onboarding.py#L65)
