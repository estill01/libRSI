# Verification record

The [implementation graph](program.md) covers 197 items from the supplied
specification, 12 audit follow-ups and 11 integrated scenarios. All 197 task
identifiers and descriptions match the supplied text. The program reconciles
the main checkout at `993129b2a8d4` with the changes through `cf8dbc39ed53`.
Where applicable, [the register](program.json) lists the existing commits from
that branch. The additional implementation is in the working tree.

## What the evidence supports

- The [offline study](../benchmarks/qualification/report.md) covers 14
  synthetic families, 12 arms and eight matched seeds. It measures retained
  quality on a separate final sample, after validation and verification.
  Recursive search gained 0.31073 using 54.10 effort units on average.
  Adaptive search gained 0.31200 using 37.37. The simultaneous interval for
  their difference was [−0.00635, 0.00381]. No proposed selector revision
  qualified. E2E-009 remains **inconclusive** for general recursive benefit.
- On a [controlled two-probe family](../../examples/verified_selector.py),
  a selector revision passed the native gates under a cap of 12 evaluations
  and 180 compute units. A different search used those settings after restart.
  The [24-task comparison](../benchmarks/recursive-selector.json) rejected a
  proposed revision. These are separate experiments with different objectives.
- The [two-kitchen demonstration](kitchen-report.json) measured savings of 8,
  8 and 2 simulated units per service day. A fresh target tested a transferred
  setting. A later surplus violation suspended the setting. A smaller
  replacement qualified, and the reopened profile produced 64 and 61 meals
  for two otherwise identical orders of 60. Each decision has a native root.
- The [procedure demonstration](../../examples/discovery_lab.py) used real
  JAZ, DSPy and GEPA integrations with deterministic local model callbacks.
  It verified a +4 calibration on separate cases. The [symbolic
  example](../../examples/symbolic_rewrite.py) checked an exact rewrite and
  independent numerical samples. Lean export was not compiled.
- The local [storage measurements](../storage.md) and
  [worker comparison](../distributed.md) describe this machine and workload.
  No hosted cluster, live model quota or external deployment was used.

## Validation performed

| Area | Check and result |
| --- | --- |
| Audit | Changing elapsed time left support at 1.0. Both local stores restored the previous strategy after a single verifier timeout. Unbound verification was rejected. |
| Compatibility | Archived normal, interrupted and vector learning examples reopened. The pinned v1 outcomes, serialized projections and system action roots remain unchanged. |
| Development | The Python 3.12 fast run passed 1,095 tests. The 24 warnings were from deprecated compatibility APIs. Targeted computational backend checks also ran on Python 3.13 and 3.14. |
| Shared runtime | The two-worker Python 3.14.10 run covered 1,442 tests. It passed 1,439 on the first run and reached 91.24% with branches, above the unchanged 90% requirement. All three failures passed on targeted rerun after correction. |
| Corrections | The external verification schema now requires binding version 2. Two historical fixtures reconstruct their original aggregation and request versions. The rerun also checked closing SQLite connections in the queue tampering fixture. |
| Later changes | Focused checks covered selector publication, exposure inherited across targets, bounded development history, stale monitoring contexts, split ownership and recovery. The maintenance run passed 19 cases, including recovery after publication. |
| Static checks | Ruff lint and formatting, mypy over source, examples and benchmarks, lock resolution, installed dependency consistency, domain audit over 157 generic modules and register validation passed. Changed files were checked separately after the main gate. |
| Packaging | The MIT distribution audit passed. A fresh Python 3.12 environment installed the locked dependencies with hashes and the wheel without additional dependencies. All ten computational backend imports, recommendation, active baseline and restart checks passed. All 226 Python modules matched the checkout byte for byte. |
| Installed workflows | From outside the source tree the README and [operator guide](../autonomous.md) examples, three-stage kitchen simulation and monitoring all ran against the isolated wheel. |

The coverage percentage belongs to the broad regression checkpoint. The later
corrections and integration changes were checked directly. The full suite was
not repeated for those changes. The three failing test IDs were

```text
tests/test_block19_outcome_projections.py::test_projection_roots_and_canonical_bytes_match_the_golden_v1_contract
tests/test_block20_external_controller.py::test_rsi_schema_conforms_through_apply_verify_and_rollback
tests/test_block24_system_dogfoods.py::test_external_and_managed_system_improvement_have_exact_roots_and_outcomes
```

## Identifying the inputs

| Input or artifact | SHA-256 |
| --- | --- |
| Broad regression inputs at launch | `18894527276595bf3fe68c2c6623b42d114818b0b4fb96d7c27d5b232b8138b4` |
| Final code and test inputs | `411d0d4ee6e7b20b3632e09dd0edfeb157e26f0b1096f6ed820faf0dd6ee3eaf` |
| libRSI 0.3.0 wheel | `f5c88741eda3297be5b5f7f81474bb5eaa6f7017cec4ed145e6ae35eb56bb2fc` |
| libRSI 0.3.0 source distribution | `7d55020098127afae27115f4f1bc6316a5cd7a18e3a5865753486c435194b3cf` |

Compute the input digest in the repository root with GNU tools.

```bash
git ls-files -co --exclude-standard -z -- src examples tests benchmarks tools pyproject.toml uv.lock |
    LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum
```

The installation and release commands are in [dependencies](../dependencies.md)
and [testing](../testing.md). For a narrow follow-up, consult the specific
`verify` field in the register and select the affected cases. The
[qualification protocol](../qualification.md) explains how to check existing
evidence without rerunning the search.
