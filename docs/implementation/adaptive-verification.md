# Adaptive search verification

The [register](program.md) adds ADP-001 through ADP-020 in B25–B33.
The [operating guide](../adaptive-search.md) covers how to opt in, set
limits and handle disputed charges. This phase covers controlled offline
behavior. Live performance validation remains deferred.

## Findings and operational decisions

| Question | Measured outcome | Decision |
| --- | --- | --- |
| Can we recover the earlier late gains? | The original plateau rule stopped prematurely on all 16. The revised rule passed 14 independent audits at 98 simulated dollars per run. Both remaining candidates failed. | Keep the historical replay separate from new evidence. |
| Does it work on unseen delayed gains? | Audited hits rose from 27 to 94 of 224. The paired improvement was 29.91 percentage points with a conservative 97.5% interval of 18.77 to 39.68. Premature stops fell from 165 to 73. | Offer bounded exploration. A full-budget rule had 84 hits. Evidence of an advantage over that rule was inconclusive. |
| What does an unnecessary probe cost? | On 224 matched exhausted problems the mean additional wasted spend was 4.66 simulated dollars with a 97.5% interval of 3.52 to 5.80. | Keep existing defaults. Limit both lifetime spend and attempts. Require explicit continuation when automatic authority ends. |
| Did the numerical predictor anticipate a breakthrough? | It abstained on all 383 new delayed probes because the histories lacked enough comparable gaps. | Attribute recovery to bounded alternatives and coverage. Prediction under sparse data remains unverified. |
| Does changing the optimizer pay? | The primary study found no demonstrated net advantage for checked recursion over adaptive search through 128 uses. | Keep the original scientific conclusion open. Price all setup work and model prospective reuse explicitly. |
| What happens with longer reuse? | At 512 uses the checked arm gained 0.90 units per use under stable ordering and lost 0.81 under reversal with equal lifetime caps. Simultaneous intervals were [0.43, 1.38] and [−1.08, −0.54]. | Treat the separate follow-up as exploratory. Only 59 of 128 stable revisions qualified. The lower bound did not reach the one-unit practical threshold. |

The [stopping study](../exploration-study.md) reports all four policies,
including null cases, noise, failures and missed single jumps. The
[reuse study](../contextual-study.md) compares four arms under equal caps
and equal depth. The positive 512-use result uses a deliberately optimistic
prior to study the independent checks. The historical economic screen's
stable advantage remained inconclusive. Cheaper unchecked transfer did
better on stable problems and worse after reversal. No single horizon
guarantees a return. These studies exercise the policy and selector APIs.
Separate session, profile and installed examples test their integration.

## Dependencies and evidence

The 34-block graph has 94 prerequisite edges and 18 integration waves.
B25 froze the two initial designs. B26 and B27 separated the stopping
policy from historical learning. B28 integrated the former with scheduling,
invoices and approvals. B29 added cost screening and independent tests
for the latter. B30 connected these decisions to persistent profiles.
B31 and B32 evaluated the two approaches on separate protocols. B33
covers compatibility, recovery, installed use and reproducible artifacts.

* The checkout starts at `993129b2a8d4509939cfa59d1d2c75cb25275ce8`
  with historical development through `cf8dbc39ed5357da5a6d63a6efbf27300df05a38`.
  The implementation is in the working tree. No publication or deployment
  was performed.
* The 252 previous records and B0–B24 remain unchanged. Their canonical
  digests are `65bbfe7a4033ad80da11500c9f37fdccb87807c52cbc4399c36057a9e13b29cd`
  and `44af5df4728786411bf07cd21685b1e2abd54784cf043ffae1e98978ecdf2b99`.
  Compatibility checks preserve the 1,344-trial and 768-run archives and
  summaries. Earlier qualification reports refer to their own revisions.
* The [current manifest](adaptive-final.sha256) covers 478 inputs in source,
  examples, benchmarks, tests, tools, project metadata and the lock.
  Its SHA-256 is `7dbb86551dc4b81db7065b26a136f84c38866fd97f8c572b36fd29f1102f5ff8`.
  The register, generated views, archived outcomes and prose are checked
  separately. The generic dependency audit covers 179 modules with root
  `633bb1f51dbb0f551fb04676913f5d5fabd63db90efc0de6477fd0f4abc4f83c`.

## Reproduce the experiments

| Design | Blocks | Arm runs | SHA-256 of the design file |
| --- | ---: | ---: | --- |
| [Stopping](../benchmarks/exploration/design.json) | 1,360 | 5,440 | `7c0b126c62efdc187f53f2f76ce36c64503b291674356cf8046f0e027f563eab` |
| [Reuse](../benchmarks/contextual/protocol.json) | 520 | 12,480 | `437c1e8495cb2f86e07cd629cfb24bd699bdf2a82b8b11f6f9a5afd0407441d3` |
| [Follow-up](../benchmarks/contextual/followup/protocol.json) | 256 | 2,048 | `05156dbe9cbf8b8335d381324def1dbcddb3aa1bdc3f7f775a794583dacd47e1` |

All three simulations replayed exactly. The designs predate their respective
measurements. The primary findings motivated a separate 512-use design with
fresh seeds. Its outcomes never entered the primary analysis. In the primary
reuse study, planned power was 91.2% at the assumed paired standard deviation
of two. Variability exceeded that assumption on 22 of 150 comparisons at
short horizons. The 128- and 512-use comparisons stayed within their
respective planning assumptions.

To verify retained data, use the checkout and [test environment](../testing.md).
The following commands inspect the archives and recompute their analyses.
For a new full replay, add `--replay` to a benchmark command. The contextual
benchmark also accepts `--workers 3`.

```bash
sha256sum --quiet --check docs/implementation/adaptive-final.sha256
python docs/implementation/render.py --check
python -m benchmarks.exploration --check
python -m benchmarks.contextual --check
python -m benchmarks.contextual --followup --check
```

## Targeted qualification

On Python 3.14.10, **260 tests passed** in 132.65 seconds. The 23 selected
runtime modules reached **95.36% coverage including branches**, above the
90% threshold. The selection concentrates on the new work and the affected
profile, service, continuation and scheduling paths. It includes native
adoption, drift, recovery and replacement to check that a learned selector
cannot bypass existing authority. The full repository suite was not rerun.

The following Bash command reproduces this selection. Use a separate
coverage data file to preserve prior measurements.

```bash
export COVERAGE_FILE=/tmp/librsi-adp.coverage
python -m pytest -q --tb=short -n 2 --dist=loadfile --cov-branch --cov-report=term-missing --durations=10 \
  --cov=librsi.{contextual,strategy_memory,_strategy_evidence,recursion} \
  --cov=librsi.autonomous.{adaptation,engine,contracts,journal,client} \
  --cov=librsi.service.{autonomous,sessions} \
  --cov=librsi.sessions.{_account,_schedule,controller,execution,exploration,forecast,host,opportunities,planning,policies,rounds,store} \
  tests/test_{adaptive_program,contextual_profile,contextual_recursion,contextual_study,strategy_memory,exploration_policy,exploration_sessions,exploration_study}.py \
  tests/test_{autonomous,autonomous_transports,recursive_optimization,continuous_improvement,improvement_rounds,return_forecasts,spending_policies,improvement_sessions}.py \
  tests/test_session_{store,schedule,routes,invoices,publication,uncertainty}.py \
  tests/test_autonomy_acceptance.py::test_accuracy_target_is_a_milestone_before_review \
  tests/test_autonomy_acceptance.py::test_ext_031_benchmark\[True\] \
  tests/test_autonomy_acceptance.py::test_ext_032_compatibility \
  tests/test_block26_release_gate.py::test_source_tree_metadata_exports_and_license_gate_are_exact \
  tests/test_block25_cross_domain_agnosticism.py::test_generic_semantic_tree_has_no_software_types_or_adapter_dependencies
```

The recovery cases include interruption before and after a durable
measurement, in-flight probe reconciliation, replayed approvals, preserved
non-dollar limits, renewal, non-reusable task identities and callbacks
attempting extra evaluations. On a 40-unit cap the profile declined an
unaffordable selector comparison and completed three direct trials plus
qualification. At 78 units it could pay for the 54-evaluation comparison,
one direct trial and the independent assessment. The measured limits cover
declared, cooperative meters. The host remains responsible for enforcing
external timeouts and resolving unknown provider effects.

Ruff checks and formatting passed on 468 files. Mypy passed on 288 source
files. Lock consistency, package dependency checks, the generic source audit
and whitespace checks passed. Eight additional checks passed on Python 3.12, including two repeat
compatibility checks against the final register and six admission, scope,
authority and evidence checks.

## Distribution checks

Python 3.12.14 built the two local 0.3.0 artifacts. The wheel was built
from the source distribution. Both passed the release audit. A separate
environment used the locked runtime dependencies and the installed wheel.
The 252 Python modules in the wheel and installation matched checkout
contents exactly. Checks compared 93 example, benchmark, retained data
and public documentation files to the source archive. Following a guide
and changelog edit, the wheel rebuilt byte for byte. The final audit also
checked 406 members of the updated source archive against the checkout.

| Artifact | SHA-256 |
| --- | --- |
| `librsi-0.3.0-py3-none-any.whl` | `828da9284b5e63cdce42fb158fc19f6ce469723f17a223561901729386d26708` |
| `librsi-0.3.0.tar.gz` | `ad26b3ec22208eec2a32bde1b55f2f163d2555648e05b944b57d5a45d310682c` |

```bash
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
python -m build --outdir /tmp/librsi-adp-release/dist
python -m tests.block26_release_audit /tmp/librsi-adp-release/dist --license MIT
```

Run the examples from an unpacked source distribution after installing
the wheel into a fresh environment. The install smoke test and sample code
in the exploration, strategy memory, contextual recursion and adaptive
search guides passed. The buffer example found the delayed target and
spent extra on a flat tail. The dispatch example used the same eight
source runs per profile. It skipped recursion at low reuse and chose grid
at high reuse. The candidate qualified without changing the active target.

```bash
python -m pip check
python -I tools/check_install.py
python -I examples/adaptive_stopping.py --directory ./fresh-buffer
python -I examples/strategy_reuse.py --directory ./fresh-reuse
```

## Handoff integrity

The offline bundle includes the combined patch, both distributions,
implementation register, dashboard generator, retained outcomes, test logs,
coverage database and installed example reports. Verify `SHA256SUMS` from
the extracted bundle. On a separate clean checkout of the stated baseline,
apply the combined patch once, run the input and register checks above, then
regenerate the dashboard with the bundled `evidence/dashboard.py --output`
option. Compare the result byte for byte with `libRSI-implementation.html`.
The earlier 252-item patch is included only for reproducing historical
checks in its own checkout.
