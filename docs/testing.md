# Testing libRSI

Use CPython 3.12–3.14 in a fresh virtual environment. For ordinary development
install with `python -m pip install -e '.[dev]'`. For the exact
[locked public dependencies](dependencies.md) used by CI, run the following
from the repository root with the virtual environment active.

```bash
python -m pip install uv==0.13.9
uv export --locked --extra dev --no-emit-project > "$VIRTUAL_ENV/dev.txt"
python -m pip install --require-hashes -r "$VIRTUAL_ENV/dev.txt"
python -m pip install --no-deps -e .
python -m pip check
```

For the internal provider and consumer tests, use the same verification command
as CI, `python tools/install_ci_utilities.py`. This builds the three utility
wheels at the accepted source revision with Hatchling 1.32.0 and checks the
entire set against the reviewed SHA-256 digests before installing anything.
The public distribution excludes these internal packages.

For routine edits, run the fast regression lane, then tests directly affected by
the change (including slow tests when the workflow itself changes):

```bash
python -m pytest -m "not slow" --durations=15
python -m pytest tests/test_block7_runtime_store.py --durations=15
```

The second command is an example for changes to runtime storage, not an extra
step for every edit. Aim for one to two minutes for the fast lane on a small
development machine. Inspect the reported slowest tests if it grows. The `slow`
marker is assigned to measured expensive modules in `tests/conftest.py` and to
individual expensive scenarios in otherwise cheap modules. Newly added tests run
in the fast lane unless deliberately classified. Check indirect fixture callers:
a warm full-suite timing can hide an expensive setup that a smaller run must repeat.

Bare `python -m pytest` still runs **every test**. Run the full coverage check for
broad runtime changes and before release, or use the CI workflow's manual trigger:

```bash
python -m pytest -n 2 --dist=loadfile --cov=librsi --cov-branch --cov-report=term-missing --durations=25
```

The full suite retains the 90% global coverage gate, with branch measurement
enabled. A passing fast lane
does not establish full-suite success or coverage. Reuse completed validation for
unchanged code instead of rerunning it at each documentation or commit checkpoint.
The full command uses two `pytest-xdist` workers within one run. Each test executes
once, module-scoped fixtures stay together, and `pytest-cov` combines both workers'
data before checking the global threshold. This uses two available CPU cores
without creating additional CI coverage jobs. Omit `-n 2 --dist=loadfile` on a
single-core machine or when debugging a test in one process.

## CI cadence

| Trigger | Python 3.12 | Python 3.13 and 3.14 |
| --- | --- | --- |
| Pull request | Fast regression | Fast regression |
| Push to main | Full regression with coverage | Fast regression |
| Weekly or manual | Full regression with coverage | Full regression without coverage |

Lint, formatting, and type checks remain enabled. The Python 3.12 job continues to
build, audit, and smoke-test the installed release artifacts. Expensive workflow
regressions can therefore be discovered after merge unless the relevant tests or
manual full CI run were completed on the branch; use those checks for changes to
adoption, recovery, rollback, persistence, or shared workflow behavior.

## Timing and profiling

Use a single representative test before optimizing the runtime. For example:

```bash
python -m cProfile -o /path/to/profile.prof -m pytest -q \
  tests/test_adaptive_loop.py::test_failed_verification_rolls_back_actual_strategy
python -c 'import pstats; pstats.Stats("/path/to/profile.prof").strip_dirs().sort_stats("cumulative").print_stats(25)'
```

Profiling and coverage add overhead; compare equivalent commands and distinguish
test fixture reuse from improvements to actual application runtime. Preserve
independent runs for determinism, restart, and isolation checks. Assertions on the
same immutable result can share a fixture.

## Avoiding repeated work across workflows

Governance, facade, controller, service, and projection tests use the same prepared
improvement in `tests/block17_support.py`. That helper caches immutable serialized
prerequisites by their complete serialized context and governance requirement
(including metadata), with a maximum of 16 entries. Each caller decodes a fresh
result. Tests still execute their own workflow and effects; independent
determinism checks still run independently. A preparation-isolation test checks
that changing one caller's result cannot contaminate another.

The runtime also avoids rebuilding shared record subtrees during one encode or
decode. Decoding checks the complete input, including metadata, and caches only
successfully validated records; claimed roots alone never establish equality.
The decoder retains at most 256 records and 512 small scalar fingerprints.
Canonical JSON uses the native encoder after strict input validation, retaining
the stack-safe fallback for deeply nested values and the existing wire format.

One SQLite store operation shares those codecs across its rows and reuses a
replayed history prefix only when the complete run and event bytes are unchanged.
An append extends that verified prefix instead of replaying it three times.
Schema, row, chain, and post-write integrity checks remain active. The next store
operation uses fresh caches and revalidates stored history, including external
changes. There is no process-wide cache of application decisions or evaluations.

Local Python 3.13 observations on 2026-09-06/07, without profiling or coverage:

| Check | Before | After |
| --- | ---: | ---: |
| Routine fast suite | 158.50 s (557 tests) | 36.72 s (576 tests) |
| Persisted adaptive rollback | 135.96 s | 53.35 s |
| External-controller restart | 0.92 s | 0.39 s |

These are sample timings on a shared GCP host, not performance guarantees.
Coverage-instrumented full-suite results must be measured separately. The fast
suite alone measured 69.28% coverage, so it does not replace the full 90% gate.

The complete coverage validation passed all 869 tests in two disjoint groups
(492 and 377), taking 87.64 minutes for the longer group versus 140.59 minutes
for the previous two-group run. Combined coverage was 90.87%, passing the
unchanged 90% gate. All 849 prior tests remain, with 20 additional reuse,
integrity, and isolation checks. The standard two-worker runner and its coverage
merge were also checked on 35 runtime and packaging tests. The full suite is
still a substantial integration check; routine feedback uses the fast command.

## Archived scheduling studies

Run these commands from a checkout with the development dependencies to
verify the published hashes, score matrices, adoption choices, receipts and
CSV rows, then redraw the five figures in a separate directory. The commands
read the existing observations. They make no model calls and do not load
the historical provider scripts or native stores.

```bash
python -m pytest -q tests/test_sequence_evidence.py tests/test_setup_sequence_benchmark.py
data=docs/benchmarks
plots="$(mktemp -d)"
python examples/plot_setup_sequence.py --report "$data/setup-sequence/report.json.gz" --output "$plots/setup-sequence-improvement"
python examples/plot_setup_sequence_overview.py --report "$data/setup-sequence/report.json.gz" --output "$plots/setup-sequence-overview"
python examples/plot_native_sequence.py --report "$data/native-sequence/confirmed-report.json.gz" --receipts "$data/native-sequence/receipts.json" --output "$plots"
```

The [candidate study](setup-sequence-benchmark.md) measures proposals.
The [native study](native-sequence-benchmark.md) measures retained systems.
Both used synthetic workloads. The [investigation of exact ties](meta-diagnosis.md)
describes the historical gate. To check the current gate and frozen legacy
replay, run `python -m pytest -q tests/test_learning_evidence.py`.

## Discovery qualification

Run the focused acceptance checks during development in a checkout with
the locked development requirements. On Linux, project evaluation also
requires `libseccomp.so.2`. The examples use local simulations and a generated
selector project. No network, project credentials or serving authority
are needed to exercise them.

```bash
python -m pytest -q tests/test_dsc_*.py
python -m tests.block25_domain_audit
python docs/implementation/discovery_evidence.py history
python docs/implementation/render.py --check
python -m benchmarks.discovery --check
```

The last command validates the archived protocol, attempts, costs and
effects. A rerun on exposed data is a regression check. A scientific claim
about a new population requires an independent panel.

When the integrated run is due, capture the source before running the
two-worker command above. Retain both the test cases and coverage counts
by using these output options on that same run.

```bash
evidence="$(mktemp -d)"
python docs/implementation/discovery_evidence.py snapshot "$evidence/inputs.sha256"
COVERAGE_FILE="$evidence/.coverage" python -m pytest -n 2 --dist=loadfile \
  --cov=librsi --cov-branch --cov-report=term-missing --durations=25 \
  --cov-report="json:$evidence/coverage.json" --junitxml="$evidence/full.xml"
```

Record the Python version, command, exit status and log for each check.
Keep the tested inputs and measured outputs together. The snapshot excludes
the mutable work register, generated views and measurement outputs. It
includes the requirements, checker, runtime, tests, examples, lock and
retained study records. `python docs/implementation/discovery_evidence.py check`
compares the archived qualification with the current checkout and reports
changed inputs. Retain the previous record and explicitly requalify affected
changes. The [release gate](release-gate.md) covers built and installed files.

## Exchange and review follow-up

The discovery inventory above describes the earlier candidate. Its original
source can be reconstructed from the checkout and the stored differences
without rerunning the experiments. Use the following checks in a development
checkout. Choose the relevant commands for a change.

```bash
python -IB docs/implementation/verify_predecessor.py --outcomes
python -m pytest -q tests/test_exchange_{contracts,bridge,eligibility,registry,http,operator,example}.py
python -m pytest -q tests/test_exchange_{catalog,lineage,scope,sessions}.py tests/test_discovery_paths.py
python -m pytest -q tests/test_exchange_{lifecycle,journal,session_codec,release}.py tests/test_discovery_library_reads.py
python -m pytest -q tests/test_exchange_{selector,workers}.py tests/test_search_engine.py
python -m tests.exchange_performance --packages 24 240 --samples 5
```

The last command compares local ranking and loopback reads against separate
listing and detail calls. It asserts identical rankings. Request counts,
response body bytes and untimed SQL read counts are separate from timings.
The first sample includes the remote client identity check. Subsequent samples
reuse the client. OS caches may be warm throughout. Use the data to diagnose
overhead on that machine, without treating the generated data as evidence of
usefulness in production.

For the browser path, run `python tests/exchange_browser.py --runtime
/path/to/env/bin/python --chromium /path/to/chromium --screens /tmp/exchange-inspection`
with Playwright installed in the driving environment and `libRSI[server]` in the
target environment. This optional Linux check uses ephemeral registry files,
two loopback servers and local Chromium. It covers public and private roles,
phone and desktop views, manual entry, conflicting evidence and removal.
It requires neither external traffic nor published assets.

To compare host costs, install the previous and current wheels under separate
interpreters with the same locked dependencies. From the same checkout run
`"$py" -I tests/exchange_baseline.py --samples 3` with each interpreter.
Repeat in reverse order on the same idle core. This script uses synthetic,
local workflows and records the Python source tree digest, operator checks,
first sample, repeated process CPU time and wall time. Use `--cases catalog`,
`--cases library`, `--cases sessions discovery` or `--cases improvement`
to narrow a run. Assertions must be enabled. Keep physical callback counts,
metered spend and result checks alongside the timing data.

In a full checkout, `python -IB docs/implementation/exchange/verify.py`
checks the separate follow-up inventory and execution receipts. The original
discovery receipt continues to describe its own historical inputs.
