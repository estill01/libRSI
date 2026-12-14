# Bounded sessions qualification

The [program](program.md) adds EXT-001 through EXT-032 in B17–B24.
Its [original qualification](verification.md) remains unchanged. The
[session guide](../sessions.md) describes the contracts, spending rules
and the limits of the simulations.

## Inputs

* The checkout starts at `993129b2a8d4509939cfa59d1d2c75cb25275ce8` and
  includes the previous reconciliation through
  `cf8dbc39ed5357da5a6d63a6efbf27300df05a38`. Extension work is uncommitted.
* The supplied addendum has SHA-256
  `8f23db50dac2f0585b0afdb91b177351f56092003b3946562c6c5cb9468b3f97`.
  The register fragment has SHA-256
  `14d15acaf737f23a4fd8e91dd42a0ef35c38bc153efbc51cb95905ae333da6c4`.
* The original 220 task records have canonical digest
  `6fdb92b720bff5492ef038746e73af05dc2f531824e52825ebc4ed9485db9c46`.
  The compatibility check compares this digest, both archived application
  request versions, the existing 1,344-trial archive and the original summary.
* The code and test manifest at launch of the integrated coverage run has SHA-256
  `eeeb8157cc5c3e8bf2105724f03372cd5f2fbe7349d713906ac3ce2e0211e13c`.
  The manifest covers source, examples, benchmarks, tests, tools, project
  metadata and the lock. Use this command to identify the current inputs.

```bash
git ls-files -co --exclude-standard -z -- src examples tests benchmarks tools pyproject.toml uv.lock |
    LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum
```

* The [session follow-up](session-post.sha256) has SHA-256
  `3f8576083ed56e057573683d271808fcdb7381be0cb8d2eeacecd6e5782355a1`.
* The [final manifest](session-final.sha256) has SHA-256
  `1c512312b5e3cbf235adef9e15151d7f57ff4e838483dfacfbef9944a65bc8ec`.
  It lists 460 files. Compare it to the [release checkpoint](session-release.sha256)
  to see which inputs changed. The manifests cover executable inputs and
  fixtures. The register, generated views and documentation are checked separately.

## Release checks

The integrated run used CPython 3.14.10 with the internal utility wheels
described in [testing](../testing.md). The single full invocation included
fast and slow cases. It passed 1,598 of 1,599 cases with 24 warnings and
93.25% coverage including branches. The failure was
`tests/test_block24_system_dogfoods.py::test_exact_qualified_shared_package_set_and_descriptive_manifest_are_consumed`.
The external application schema now requires receipt binding version 2.
The descriptive schema and manifest fingerprints still described the older
source. After reviewing the schema diff and the existing missing-version and
version-1 rejection test, we updated those two pins and the corresponding
[documentation](../system-dogfoods.md). The adapter and behavior roots
remain unchanged.

The follow-up run passed **158 of 158** including the corrected assertion
and the generic domain check. It covered all session tests, including the
new cases for inclusive invoices, recovery, authorization during publication
and monitoring, inherited uncertainty, failed attempts, proxy forecasts and
compute-only approval. The interrupted adoption and rollback ran again
against the real local lifecycle. The session package and service binding
reached **97.72%** with branches. The 768 retained policy runs also
passed deterministic replay.

Reviewing the installed CLI output prompted a final change to the service
summary. It now reports unconfirmed targets separately from the reason for
stopping and shows the full cost of unfunded options without asking the
reader to authorize them. The only runtime change after the 158-test
checkpoint was `src/librsi/service/sessions.py`. The new and existing
interface cases and domain check passed **7 of 7** with 95.49% coverage
of that binding. The generic module fingerprint was recomputed after both
follow-ups.

The baseline and follow-up counts overlap. We used the [repository's
evidence reuse rule](../../AGENTS.md) for the unaffected tests. The broad
suite was run once. For the final coverage calculation the eight changed
library modules use only their new measurements. The service binding was
replaced again with measurements from the final seven checks. The other 238 source
files matched byte for byte and retain their original measurements. The
combined report reached **93.32%** against the unchanged 90% gate.
The delivery archive contains the three logs, coverage databases, combination script and
report in its `evidence` directory. To replay the calculation in the
final checkout, point `evidence` at the extracted folder and use a fresh
output file.

```bash
python "$evidence/reuse-coverage.py" "$evidence" /tmp/librsi-final.coverage
python -m coverage report --data-file=/tmp/librsi-final.coverage --precision=2
```

For an independent check, run the full command once on the final tree.

### Reproduce from the checkout

Use the two-worker command once for a release. During iteration select the
individual test commands in [program.json](program.json). The shorter commands
record the exact follow-up scopes.

```bash
COVERAGE_FILE=/tmp/librsi-ext-release.coverage python -m pytest -n 2 --dist=loadfile --cov=librsi --cov-branch --cov-report=term-missing --durations=25
COVERAGE_FILE=/tmp/librsi-ext-post.coverage python -m pytest -q -n 2 --dist=loadfile --tb=short \
  --cov=librsi.sessions --cov=librsi.service.sessions --cov-branch --cov-report=term-missing --durations=8 \
  tests/test_{goal_contracts,delegated_inputs,objective_vectors,session_metrics,improvement_rounds,session_store,session_schedule,session_routes,return_forecasts,spending_policies,improvement_sessions,autonomy_acceptance,session_invoices,session_publication,session_uncertainty}.py \
  tests/test_block24_system_dogfoods.py::test_exact_qualified_shared_package_set_and_descriptive_manifest_are_consumed \
  tests/test_block25_cross_domain_agnosticism.py::test_generic_semantic_tree_has_no_software_types_or_adapter_dependencies
COVERAGE_FILE=/tmp/librsi-ext-service.coverage python -m pytest -q --tb=short \
  --cov=librsi.service.sessions --cov-branch --cov-report=term-missing \
  tests/test_improvement_sessions.py \
  tests/test_block25_cross_domain_agnosticism.py::test_generic_semantic_tree_has_no_software_types_or_adapter_dependencies
python -m benchmarks.session_policies --check
```

The following checks passed on the final register and code. The first
220 records, including the original limitations and evidence, were also
compared directly with the prior handoff. There are 25 groups, 70 dependency
edges and 13 integration waves. All 32 extensions have verified software
checks. The prior assessment of E2E-009 remains inconclusive.

```bash
sha256sum -c --quiet docs/implementation/session-final.sha256
python docs/implementation/render.py --check
python -m pytest -q --tb=short tests/test_autonomy_acceptance.py::test_ext_032_compatibility
python -m tests.block25_domain_audit
python -m ruff check src tests examples tools benchmarks docs/implementation/render.py
python -m ruff format --check src tests examples tools benchmarks docs/implementation/render.py
python -m mypy src examples benchmarks
uv lock --check
python -m pip check
git diff --check
```

The domain audit covered 174 generic modules. Ruff checked 450 files
and mypy checked 278 source files. No dependency conflicts were reported.

### Isolated installation

The MIT artifact audit passed on CPython 3.12. A clean environment
installed the hash-locked runtime dependencies and the wheel, then passed
the dependency, ten backend import, recommendation and restart checks.
An initial CLI rerun selected a previous same-version wheel. The
wording check detected the mismatch. We installed the final artifact
from a separate build directory into another clean environment. All 246
Python files in the wheel and installed package matched the checkout
byte for byte. The installed [CLI examples](../session-interfaces.md)
passed with the updated price display.
The session examples ran from the extracted source archive outside the
repository with isolated imports. The [scale](../sessions.md) and
[delegated parity](../session-inputs.md) examples passed too. Reopening
the accuracy example returned a byte-identical summary. The approval
snippet in [session examples](../session-examples.md) was executed
including its check for a repeated approval.

```bash
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
root="$PWD"
release="$(mktemp -d)"
python -m venv "$release/venv"
uv export --locked --no-emit-project > "$release/runtime.txt"
py="$release/venv/bin/python"
"$py" -m pip install --require-hashes -r "$release/runtime.txt"
python -m build --outdir "$release/dist"
python -m tests.block26_release_audit "$release/dist" --license MIT
"$py" -m pip install --no-deps "$release"/dist/*.whl
"$py" -m pip check
cd "$release"
"$py" -I "$root/tools/check_install.py"
mkdir sample
tar xf dist/*.tar.gz --strip-components=1 -C sample
cd sample
"$py" -I examples/session_support.py --directory support-study --summary
"$py" -I examples/session_support.py --accuracy --directory accuracy-study --summary > ../accuracy.json
"$py" -I examples/session_math.py --directory math-study --summary
"$py" -I examples/session_support.py --accuracy --directory accuracy-study --summary > ../reopen.json
cmp ../accuracy.json ../reopen.json
```

| Local 0.3.0 candidate | SHA-256 |
| --- | --- |
| `librsi-0.3.0-py3-none-any.whl` | `e9eba7c973e50ae3a75c1463c8899b4d4836a8cc0abe71fe12c92feb80dc93ec` |
| `librsi-0.3.0.tar.gz` | `52787b2b14abff4959e421430cb86be553fd7c98c1b0df6aee6cb9e1f30c5fc1` |

A final rebuild removed one trailing blank line in the delegated input
guide. The MIT audit passed again. All other archive contents matched
and the wheel remained byte-identical to the tested build. No version was tagged, published or
deployed. The public artifacts exclude the private utility wheels and
internal task register.

## Acceptance evidence

| Group | What was exercised |
| --- | --- |
| B17 | Bound measurements, typed and text intent, all 32 delegation combinations, a zero-I/O preview, paid preparation, drift and rejection of unfunded plans. |
| B18 | Authorized parameters and compatible components, group and ancestry isolation, bounded generators, calibration and direct refutation of a proxy win, study selection and source permissions. |
| B19 | Up to twelve mixed metrics in the fixtures, protected subgroups, p95, 10% relative versus ten points, explicit preferences and unresolved alternatives. |
| B20 | Frozen baseline and independent cohorts, lifetime error allocation, a prespecified null simulation, persisted bills, disputed charges, authorization, replay and retention after a failed challenger. |
| B21 | Failures and censoring, saturation and trend checks at held-back times, unknown ceilings, alternative methods, quotes at $0, $10 and $25. |
| B22 | Fixed, target, least-cost, economic, continuous and diminishing-return policies. Tests cover concurrent leases, renewal, cancellation, remaining noncash limits, first success and later review. |
| B23 | Identical contract and outcome identities through Python, CLI, HTTP and MCP. Review, stale checkpoints, role denial and repeated approvals. |
| B24 | [Three offline scenarios](../session-examples.md), including interrupted publication and rollback. [Matched comparisons](../benchmark-policies.md) include every failed and censored run. |

## Interpretation

The simulations test the workflow with known measurements. They cannot
establish live customer satisfaction or deployment savings. On the simulated
support panels the new dictionary earned 16 positive surveys out of 20,
up from 7. The p95 fell from 204 ms to 169 ms. In the accuracy session
the 10% relative milestone was met at 88% accuracy. The final independent
audit yielded 90%, and the session paused after $83. One approved $13
continuation paid for a new round and audit. Recommendation mode kept the
original version active.

Z3 verified the reduction from four operations to two over the reals.
The independent final panel matched at 64 integers. The binary64 check
near cancellation produced different results.
The proof covers exact real arithmetic. Runtime improvement is unmeasured.

On the six synthetic families, the least-cost policy spent $48.75 on
average and passed 49 of 96 independent audits. The adaptive control spent
$98 and passed 44. These are conditional results under particular prices,
orders, simulations and priors. The plateau policy stopped prematurely
on all 16 delayed-jump runs. Forecast intervals are empirical. Observed
coverage on purchased attempts cannot validate a decision to stop.
The original E2E-009 assessment remains inconclusive for general
recursive advantage.
