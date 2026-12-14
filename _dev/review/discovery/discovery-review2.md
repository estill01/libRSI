# Discovery pre-exposure and implementation review, round 2

I read the supplied plan, earlier review, frozen registration metadata, and the comparison, invention and routing implementations. I opened no qualification or replication examples and ran no study workload. The code review found no remaining pre-exposure matching defect that should hold up the measurement after the corrections below. I have no empirical conclusions about any of the seven workload comparisons. The study owner must verify the locked snapshots and execute the separate evidence replay after measurement.

## B35, B47 and B49

- Protocol root 3f2ca9992514aa9f3b76b42bef794beabb09b90fdf83ea3a0d1052d4ecd582a6 pins the design, power, panel commitments, arms, costs, margins and analysis. The runner regenerates the study, records the exact source snapshot and environment, checks the release before execution, reserves whole registered cases in a shared per-domain registry, seals every selected method and bill before panel observation, and uses the same assignment across arms. Registration and release are distinct commitments. Explicitly keep a separate trusted copy of their digests. A changed checkout between preparation and execution invalidates the release. Public regression runs have no freshness claim and should follow the registered run.
- I traced the common retained-target endpoint from `results._success` through missed and newly met targets. All eligible failures remain in denominators. Self streams additionally require both independent per-generation checks and correct downstream answers at the same fraction. The outer proposal audit and fallback are separate from this outcome. The masked policy now uses identity on missing evidence through the same outer gate, and the contrast is still charged for matched training. Both panels derive independent random streams from their frozen replicate identifiers. Repeated seeds are averaged per entity for paired inference, with the primary and secondary contrast families declared separately.
- A probe must repair a failure without introducing a break. Therefore the shuffled pairing control can change the chosen branch. Cold software calls and the two index costs are separate. The fixed compute caps and measured invoices support matched-cap comparisons. Different arms can spend different amounts. Interpret the reported conditional net and crossover estimates given observed setup cost, assumptions and scope. The self study measures fixed learned decisions on new streams. Its recovery endpoint describes behavior after a shift, with no post-exposure learning.
- The invoice checker now binds the preparation and development decision digests, reconciles per-round access, gates and charges, checks panel order, verifies retained methods and recomputes the scorecard. I identified cleanup failures that could escape the original exception handler and prevent an interrupted domain being retained. The study author updated the runner while I reviewed it. I checked the latest archive operations for per-attempt deadlines, residual failure receipts, independent worker teardown, blocked outcomes and partial record preservation. The old and new self arms use the same isolated worker interface. The field adapter rechecks consent and observed outcomes, marks unsettled charges, and separates simulation and shadow from controlled evidence.
- The main remaining qualifications concern inference scope. Function-link retrieval is a within-corpus unseen query study. The local completion model predicts masked API names and compilation checks syntax. Numerical vectors and hot-cache timings have narrow domains. Digit images do not establish independent writers. Authoritative external data provenance, truthful historical charges and host grant enforcement remain host responsibilities. These checks exercise no customer deployments or field studies.

## B39, B41 and DSC-079

I inspected the typed search spaces and consent journal, synthesis, graph and artifact validation, reversible reductions, learned routing, accounting, qualification, monitor and the binomial example. After reproducing issues on in-memory fixtures, I was asked to implement their corrections.

1. A computed checker reference was bound only by its edge name. Replacing the independent reference calculation with a new calculation under the same name could yield a different answer that still passed the comparison. Graph edits and artifacts now preserve all upstream reference stages, prevent answers from sourcing independent reference-only data, preserve checker metadata and reject added effect permissions. Simplification keeps independent producers separate.
2. Host-bound operators differing by name could be discarded as identical even if the host dispatched different algorithms by name. Fingerprints preserve the stage name and parent for host-bound implementations. Built-ins still eliminate incidental names. Explicit alias rewrites remain covered.
3. A zero human effort key was accepted for automated dispatch and then failed at runtime. The router rejects unsupported dispatch keys up front. Qualification reconciles complete nonnegative usage meters, ordered retries and fallback, check cost and terminal receipts. Monitor requalification pins the original census or sampling assumption, goal, incumbent, controls, and look allocations.
4. The binomial example evaluates direct and complementary-product formulations, rejects a cheaper incorrect solver using the original exact arithmetic checker, learns its decision rule from development costs, runs independent gates and bills the additional two audit controls. The test verified 10 audit wins for each fixed solver, one fallback, a measured 1.15 work-unit gap to the per-case better of those two experts, and replayed charges. The comparison measures work under the declared unit definition. Wall-time speed and global optimality remain unestablished.

The registered scenario wrapper was still being assembled. I ran the actual scenario node in `tests/dsc_math.py`. Bind that test in `tests/test_dsc_scenarios.py` before collecting the registered checks.

## Verification

From /workspace/libRSI using .venv, Ruff format and check and mypy on the five changed sources and two tests succeeded. The following focused synthetic and component test run exited 0, with 12 passed in 4.42 seconds and 94.93% branch-inclusive coverage across the five edited Python modules.

```bash
COVERAGE_FILE=/tmp/librsi-review2.coverage python -m pytest -q -p no:cacheprovider tests/test_dsc_{invention,routing}.py tests/dsc_math.py::test_dsc_079_math --cov=librsi.discovery.{_architecture,invention,_routing_policy,_routing_evidence,routing} --cov-branch --cov-report=term-missing --tb=short
```

## Snapshots at the end of review

    4900e9f17eb9d96543abc9b562ae69e8f9a21605de6414a6cfb97b7aa3087f93  benchmarks/discovery/protocol.py
    f27e706d64a86be94b9af69c1b2720fa70f8c67920fda2e18028e601f8f766aa  benchmarks/discovery/archive.py
    253d29f49ddd5f760ba1062a6fb7fc08e45a06d8bd0ac25e667fbff02a4c07a8  benchmarks/discovery/evidence.py
    e9b3951d161ce33b3b192b7ccf09311f914cefced5d45f364603efd3a3a439e5  benchmarks/discovery/controls.py
    43a2661b88f47aafab2db62b3ef6157f494700dc9b90b5f62e79d450c527a5bb  benchmarks/discovery/investigate.py
    50c55858589e50d88cdaafbda624ec9c37d5e1ccbe66622733d3d84c5d2b4bdf  benchmarks/discovery/research.py
    82b799e703bd0b04894728cff99b5f4bc4e6c00eb4e2b71fa25c6a26cde5b4a4  benchmarks/discovery/digits.py
    a33b33b65ca94bffcee626cde68f981f5b9f6f1dd83582057d8579e8ab0a6a9d  benchmarks/discovery/field.py
    3ffe9e4a4f33fe28aa7e2aea6a3229ae003e705bbbaf6cba175f362291add559  benchmarks/discovery/applications.py
    32bb8db127a3573e52f12cb1e7119ea345a8a331d3372d1c5e572312b36125d7  benchmarks/discovery/computation.py
    57a0ff14019f5fb8debd1b7d054bb2042388d589204527c4da1274a46c374270  benchmarks/discovery/scheduling.py
    675f24794902e3ae13a9b209e2f209db19d49b2f279fe8a1a1c5dd1928828dda  benchmarks/discovery/sources.py
    95eba268357584139d7959ad9c21b194454fbeb83ee917f90a201a77e9f1194a  benchmarks/discovery/measurements.py
    320f122d32da1532a7d20dd817f4ae052fc33ee7d623306b53d7d37e57e1391e  benchmarks/discovery/results.py
    bc6adc30b97ee1a661f6ef9a3d946f4ce49ef646a4417f8fa40a5eeda94b1ba8  src/librsi/discovery/field.py
    71246d2f7da4829dcaf873795b0daf56a3d65aca6a7dd17ec05ce6f669c6fbfd  src/librsi/discovery/_architecture.py
    228c7e23a7f8ad7a491401ddfb02897fc9a4e331ad9d025c86aae2f4130fef01  src/librsi/discovery/invention.py
    5ff3a253c826a1a53348fac088a76564d624aeae64afcf23373ceb7a4375e142  src/librsi/discovery/_routing_policy.py
    2a6a37153aa1f2fb75cadc7a8b9462f010324d8120e47eedcee4b99311e4391f  src/librsi/discovery/_routing_evidence.py
    524297949c9bc22303d90af46a061d35f6061f7ede10059a64305ec72114cf09  src/librsi/discovery/routing.py
    7deb056aab43ca58ee8f676610f1a1ee93da6700d22f4a46cfe180876f6560db  tests/test_dsc_routing.py
    31844fc3a2f3ef55ec3d6c3d1ae9610a0df0b724684c760c0d2aff892ecfb626  tests/test_dsc_invention.py
    338ff113af59267ad7956ffbbd2bec6b987e8a81ba4d76fcfbb61d783d8f890b  docs/discovery-invention.md
    ab303f3c9c4e42a045e63ee9d7bc3a02b6a1fc8f2ddeb4ae00653813e0a10eeb  docs/discovery-routing.md
    39cbdb77066e25a3f99983d568eb3c3850e8201d4bcde53ef765826f90f1d2d0  examples/discovery_math.py
    0b97a10256dd16270f65899b36544a0a7deb5c7f08f1aeb1c656fc74b5298c68  tests/dsc_math.py
