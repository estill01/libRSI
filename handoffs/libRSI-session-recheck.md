# B17–B24 integration and independent qualification

**All 32 supplied requirements have passing acceptance evidence.** The
[addendum](libRSI-implementation-addendum.md) and [register fragment](libRSI-extension.json)
matched the extension already integrated into this working tree. The
[272-item register](program.json) is byte-identical to the earlier handoff.
The [new results by task](session-integrated.json) retain each verification
command, resolved pytest case and measurement revision. The [offline
outcomes](session-outcomes.json) come from the installed wheel.

## Results a caller can reproduce

All support data, prices, workloads and responses below are simulated. Each
reported interval for a measured change covers an explicitly enumerated
finite population. Its endpoints equal the observed change. These are
separate sessions with separate case sets. No serving change was authorized.

| Request or control | Independent result | Decision and invoice |
| --- | --- | --- |
| Improve satisfaction under a $100 limit while protecting p95 | Positive surveys rose from 7/20 to 16/20. p95 fell from 204 to 169 ms. | Recommend dictionary depth 1. Spend $13 and leave $87. |
| Missing survey source | The planner asks which registered measurement defines satisfaction. | No session created, no invoice. |
| Higher satisfaction with a slow tail | p95 rose to 289 ms. | Reject during development after $4. |
| Increase accuracy by at least 10% relative | 40/50 became 44/50 at the first verified milestone, then 45/50. The independent audit confirmed 90%. | Reach the floor at $10. Pause with depth 2 at $83 of $100. |
| Continue that investigation | A separate $13 approval buys one $10 round and a $3 audit. The result stays at 90%. | Spend $96 in total. Replaying the approval leaves 29 settled receipts and $4 unspent. |
| Combine the two goals and decline further work | Survey responses rose from 36/50 to 41/50. Accuracy rose from 40/50 to 45/50. p95 fell from 204 to 169 ms. | Decline at $83. Keep depth 2 as a recommendation. The same 25 receipts remain. |
| Reduce the arithmetic cost of a quadratic | Z3 proves equality over all exact reals. All 64 new integers match. | Return `(x + 1)**2` and a procedure reference, reducing four operations to two for 1,642 compute units. |
| Fit only the nine original integers | The added polynomial vanishes on −4 through 4. At 5 it gives 362,916 instead of 36. | Reject with a counterexample after 353 compute units. |

The accuracy floor is a 10% relative gain from 80%, which is 88%. The
audited improvement is 10 percentage points or 12.5% relative. Two successive
forecasts for another $10 had upper gains of 0.216 and 0.136 percentage
points, below this host's 0.3-point threshold. The final short-horizon
interval was 0–0.136 points. **No reliable ceiling estimate** was available.
The $25 option with a $3 audit exceeded the $17 remainder. Each nonzero
option requires a separate decision, including when the funds are available.

The math controller recovered a quadratic from nine evaluations of
`x*x + 2*x + 1`. The independent check asked Z3 to find a real counterexample
and obtained unsatisfiable, then checked integers 11–74 and the training-only
control. The executable pair was also evaluated on each audit case. The
near-cancellation probe demonstrated a binary64 difference. Overflow and
nonfinite inputs were rejected. Neither floating-point equivalence nor a
runtime speedup follows from the exact operation count.

See the [example commands](../session-examples.md) and the [independent
checker](../../tools/qualify_sessions.py). The checker uses the installed
public API with fresh registrations, without importing test fixtures. It
binds the preview, restarts the profile, checks audit separation, recomputes
balances from individual receipts and checks both approval and refusal.
It compares observations against known counts independently of the human
summaries. This is offline engineering qualification. Live effects need
permission, representative data, independent observations and drift checks.

## Integration order and ownership

The [full graph](program.md) has 34 blocks, 94 prerequisite edges and
18 integration waves. The integration path for this review was as follows.

```mermaid
flowchart LR
    B17[Goals and authority] --> B18[Cases and study design]
    B17 --> B19[Objectives and constraints]
    B18 --> B20[Evidence and invoices]
    B19 --> B20
    B20 --> B21[Returns and forecasts]
    B21 --> B22[Economic policies]
    B22 --> B23[User decisions]
    B23 --> B24[Installed qualification]
```

The existing intake, independent evidence, search, ledger, statistical
estimators, journal, lifecycle, scheduling and symbolic services remain
the execution paths. Measurement and study work proceeded independently.
Forecasts, interfaces and example controls used frozen inputs before
integration with the controller. Separate reviewers checked other teams'
boundaries and found defects in period funding, baseline pricing, unquoted
time, secondary survey requirements and route pricing. Each has a focused
regression check. The per-block evidence below supplements the preserved
[original session qualification](session-verification.md).

| Block and tasks | Changes and decisions | Key modules and evidence |
| --- | --- | --- |
| B17 · 001–004 | Preserve mixed text and typed constraints. Test all 32 delegation combinations. Check complete routes, period and time limits before paid preparation. | [Planning](../../src/librsi/sessions/planning.py) and [contracts](../../tests/test_goal_contracts.py) |
| B18 · 005–008 | Bind paid dimension discovery and scorer preparation to the session. Carry earlier exposure through transfers. Require independent labels, scheduled power and appropriate survey designs even for secondary objectives. | [Study design](../session-inputs.md) and [delegation](../../tests/test_delegated_inputs.py) |
| B19 · 009–012 | Keep editable axes, measurements and resource limits independent. Preserve exact census contrasts and utility ties. Gate before ranking. Track weighted gains on their normalized scale. | [Metrics](../session-metrics.md), [vectors](../../tests/test_objective_vectors.py) and [integration](../../tests/test_session_integration.py) |
| B20 · 013–016 | Preserve unconfirmed charges and known minima across interruption. Prevent older refunds from enlarging new approvals. Audit replacements against baseline and incumbent. Reclaim the last paid monitoring slot. | [Accounting](../session-accounting.md), [invoices](../../tests/test_session_invoices.py) and [recovery](../../tests/test_session_schedule.py) |
| B21 · 017–020 | Keep failed attempts, operating prices and uncertainty visible. Check out-of-time prediction errors and agreement across models and validation windows. Abstain on stale or weak evidence. | [Returns](../session-policies.md) and [forecast tests](../../tests/test_return_forecasts.py) |
| B22 · 021–026 | Compose caps, target floor, minimum cost, economic value, schedule and plateau review. Price whole trial designs including confirmation. Keep verification and audit standards fixed. | [Rules](../../tests/test_spending_policies.py) and [route designs](../../tests/test_session_routes.py) |
| B23 · 027–028 | Align the four interfaces, version identifiers, user decisions, fresh audits and repeat approvals. Report unused funds separately from authority. | [Interfaces](../session-interfaces.md) and [cross-client tests](../../tests/test_improvement_sessions.py) |
| B24 · 029–032 | Add paired controls, proof and execution checks, simulations, independent reconciliation, drift detection and an installed-package release check. | [Scenarios](../../tests/test_session_examples.py) and [acceptance](../../tests/test_autonomy_acceptance.py) |

### Operational limits

* Natural language resolves against registered meanings. Missing references,
  authority, case counts or conversion rates require more information.
  Trusted hosts are responsible for truthful lineage, fees, data collection
  and enforcement of external resource limits. Reconcile uncertain provider
  bills before retrying. Local cancellation cannot retract an external call.
* Minimum-cost search compares registered alternatives using estimated
  probability of verified success and the all-in incremental price. An
  inexpensive panel can lose. The 60-group example spent $12 with full
  80-group verification and audit. A two-group attempt failed despite a
  perfect point estimate, raising total cost through success and audit to
  $32. Study-specific power and stratum constraints apply before dispatch.
  Representative group ordering is a host responsibility. Delegated scorers
  bound to complete panels require those panels. Exact census confirmation
  cannot be reduced. A sampled primary p95 needs its own justified design.
* The [768-run policy study](../benchmark-policies.md) and [5,440-run
  exploration study](../exploration-study.md) replayed successfully. The
  original plateau policy missed all 16 late gains. Bounded exploration
  recovered 14 in that setting. On 224 unseen delayed problems, independent
  successes rose from 27 to 94. Extra simulated spend after exhaustion on
  matched exhausted problems averaged $4.66. These findings support an
  optional reserve and explicit review. The estimator can abstain and the
  trade-off depends on the workload. See [adaptive verification](adaptive-verification.md).
* E2E-009 remains inconclusive about general recursive benefit. The register
  retains 271 verified items and this one inconclusive result. The package
  is an unpublished 0.3.0 release candidate.

## Revisions and verification

The working tree starts at `993129b2a8d4509939cfa59d1d2c75cb25275ce8`
with earlier reconciliation through `cf8dbc39ed5357da5a6d63a6efbf27300df05a38`.
The [register](program.json) has SHA-256
`18b306a09acea59683e609f4007d18d48d60623c9839c048cc174b276ac695e0`.
The renderer pins both original inputs and checks every supplied block,
requirement, proposed integration reference, test name and qualification
limit. Test locations follow the final package layout. Existing manifests,
results, benchmark archives, test identities and historical records remain
available for their own revisions.

| Evidence | Result |
| --- | --- |
| [First focused input set](session-screen.sha256) | 261 tests passed on CPython 3.14.10, including affected slow and compatibility checks. |
| [Final input set](session-integrated.sha256) | 179 tests passed against changes in five session modules. All modified test files reran. The two runs have 268 distinct tests. A separate import and exact-replay check passed. |
| Final measured coverage including branches | 97.46% across sessions and service integration. 93.63% across 252 modules against the unchanged 90% gate. |
| Generic dependencies | 179 modules, root `651c9c4ed968245983c76f6fe394577676de85219a8453bf1160676d42479e2a`. |
| Source checks | Ruff and formatting on 471 files. Mypy passed on the library, examples, benchmarks, checker and focused tests. The lock, environment dependencies and tracked whitespace checks passed. |
| Installed CPython 3.12.14 | Release audit, installation check, all 252 module byte comparisons, 91 source material comparisons, seven command-line runs, two independent runs of the report checker and eight executable guide blocks passed. |

The final manifest covers 483 files. SHA-256 is
`a63ebd2c6d48a07a25ba56dcdc47b838db4359e77d0f9efe2a895601356e8d5d`.
The coverage calculation reuses 219 module measurements from the previous
session release and 10 from the adaptive release. The new runs contribute
17 unchanged session modules, five remeasured modules and one import file.
The [combiner](combine_session_evidence.py) compares byte hashes before
selecting exactly one measurement per module. Empty measurements retain zero
coverage. No unrelated full regression was run again.

### Reproduce

Use the [development environment](../dependencies.md) and [testing guide](../testing.md).
The runs below used two workers and kept each file together. The two original
JUnit records and their manifests are in the handoff. The first command
describes the earlier focused revision. Run the named checks in the register
on the final tree for ongoing changes.

```bash
python docs/implementation/render.py
python docs/implementation/render.py --check
python -m benchmarks.session_policies --check
python -m benchmarks.exploration --check --replay

export COVERAGE_FILE=/tmp/librsi-ext2.coverage
python -m pytest -q --tb=short -n 2 --dist=loadfile \
  --cov=librsi.sessions --cov=librsi.service.sessions --cov-branch \
  --cov-report=term-missing --durations=10 --junitxml=/tmp/librsi-ext2.xml \
  tests/test_session_*.py tests/test_{goal_contracts,improvement_rounds,improvement_sessions,objective_vectors,delegated_inputs,return_forecasts,spending_policies,autonomy_acceptance,exploration_policy,exploration_sessions,exploration_study}.py \
  tests/test_adaptive_program.py::test_preserved_program \
  tests/test_adaptive_program.py::test_packaged_examples \
  tests/test_block24_system_dogfoods.py::test_exact_qualified_shared_package_set_and_descriptive_manifest_are_consumed \
  tests/test_block25_cross_domain_agnosticism.py::test_generic_semantic_tree_has_no_software_types_or_adapter_dependencies \
  tests/test_block26_release_gate.py::test_source_tree_metadata_exports_and_license_gate_are_exact

export COVERAGE_FILE=/tmp/librsi-ext2-import.coverage
python -m coverage run --branch --source=librsi.autonomous -m pytest -q tests/test_autonomous.py::test_recommendation_budget_freeze_and_exact_replay

export COVERAGE_FILE=/tmp/librsi-design.coverage
python -m pytest -q --tb=short -n 2 --dist=loadfile \
  --cov=librsi.sessions.host --cov=librsi.sessions.execution --cov=librsi.sessions.planning \
  --cov=librsi.sessions.rounds --cov=librsi.sessions.studies \
  --cov-branch --cov-report=term-missing --durations=8 --junitxml=/tmp/librsi-design.xml \
  tests/test_{goal_contracts,delegated_inputs,improvement_rounds,improvement_sessions,exploration_sessions}.py \
  tests/test_session_{integration,routes,publication,schedule,uncertainty,invoices,examples}.py \
  tests/test_autonomy_acceptance.py::test_ext_029_support_agent \
  tests/test_autonomy_acceptance.py::test_accuracy_target_is_a_milestone_before_review \
  tests/test_autonomy_acceptance.py::test_ext_030_math \
  tests/test_autonomy_acceptance.py::test_ext_032_compatibility \
  tests/test_block25_cross_domain_agnosticism.py::test_generic_semantic_tree_has_no_software_types_or_adapter_dependencies
```

To reproduce the recorded calculation without running the experiments, use
the extracted bundle's evidence directory as `$evidence` and a new output path.
The test map checks the exact JUnit files, including each parameterized case.
A fresh run has new timestamps and should be preserved as a separate record.

```bash
sha256sum --check --quiet docs/implementation/session-integrated.sha256
python docs/implementation/session_evidence.py "$evidence" --check
python docs/implementation/combine_session_evidence.py "$evidence" /tmp/rechecked.coverage
python -m coverage report --data-file=/tmp/rechecked.coverage --precision=2
```

### Distribution identity

| Distribution | SHA-256 |
| --- | --- |
| `librsi-0.3.0-py3-none-any.whl` | `7f6b8738886fdd7fdd4640c3708d2e82456b5c9d4b7370766f723ef0f1da7bd9` |
| `librsi-0.3.0.tar.gz` | `b4e8a4b54a3574164540592d84ece1863940f1f37449f8170a7f3d7f334027f3` |

The wheel was built from the source archive with the locked build tools and
installed into an isolated dependency environment. Exact commands are in
`evidence/librsi-design-build.sh`. Run the following from the source checkout
with a fresh virtual environment to perform the equivalent checks locally.

```bash
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
python -m build --outdir dist
python -m tests.block26_release_audit dist --license MIT
python -m pip install --force-reinstall dist/*.whl
python -m pip check
python -I tools/check_install.py
python -I tools/qualify_sessions.py --check docs/implementation/session-outcomes.json
```

The internal tracker and tests are excluded from the public source archive.
Users of the unpacked source distribution can run the checker with
`--output outcomes.json` or point `--check` to the delivered
[reference outcomes](session-outcomes.json). Use the documented dependency
versions to compare proof and contract identities.
