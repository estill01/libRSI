# Consumer build and upgrade evidence

Use the [reviewed source](https://github.com/estill01/libRSI/tree/2eea04e3e46f42a4838828dcdbeb04268aa2ac4e)
and verify the hash before installing. Earlier development builds used the
same package name and version. This candidate has no publication or
deployment approval.

Artifact | SHA-256
---|---
Git archive, uncompressed | `6a9ab24c23874fba339a599c2d9c9524976b1a450861fd432f52f0470cbf23f5`
`librsi-0.3.0-py3-none-any.whl` | `883411582e42204ff36ab85fd1976ff52bddda740146912fae4eca21e4ed7084`
`librsi-0.3.0.tar.gz` | `14714c13a825f754a36a84eebbfd88ad8bb854993cc14e3e3a13fb35535d999c`
[Build](evidence/build-2eea04e.json) | `6ad9ea6f8bef1deb21b81d811f571bbd771629b70389889236b7d7b82218175f`
[Installed selection](evidence/installed-2eea04e.json) | `eae3ec074b284cd5e49b9a4aedbc843f3f5767a633e882dea8662a6a8b54ee40`
[Upgrade](evidence/pilot-upgrade-2eea04e.json) | `b059b9a88ce2dbdd51ba5e1fcd1cfe8dea289c5cba02d6da2f5c5632bd9f2ff2`
[Installed examples](evidence/consumers-2eea04e.json) | `98c6b574facf2d7eeaf752fe3622e81ec4b501a400ef74941a506b13c081917d`

Two clean build directories yielded identical direct wheels. Rebuilding
from each normalized archive gave those same bytes. Both normalized
archives agreed, and a second offline rebuild repeated the checks.
The build record covers 393 installed members, 943 source files, eight
generated files and two additional build inputs. The license remains MIT.

## What ran

- **38 named cases passed** outside the checkout on CPython 3.12.14,
  Linux x86-64. The [selection](consumer-selection.json) covers 37 test
  functions, including loaded modules, mixed workloads, invoice and
  termination boundaries, version changes, corrected Exchange advice,
  protected history and direct alternatives to recursion. The observer
  checked 437 inputs, 310 loaded package modules and 124 distributions.
  [Two failed cases](observations.md#two-incomplete-comparisons-on-54fa99a)
  from the earlier attempt remain inspectable. There were no runtime or
  packaged input changes between attempts.
- The [previous wheel](build-pilot.md) wrote a 16-call, two-option pilot.
  On upgrade, the journal retained its digest, all 16 confirmed calls and
  no unresolved entries. The reader rebuilt all four archived decisions,
  including a preflight hold. The legacy record required review. Attempts
  to resume or directly run either trial started **zero** new callbacks.
  This checks one upgrade path with identical callable bytes, location and
  interpreter. Always keep the original profile and a recoverable backup.
- Each fresh base installation passed dependency checks for 100 packages,
  imported ten backends and verified all 393 installed members. The
  [scheduling screen](scheduling/README.md) returned the same decline with
  zero extra probes. The [JavaScript example](../../../examples/operation_tuning.py)
  ran eight calls under Node.js 24.22.3 and saved 84 encoded bytes per
  generated log while preserving the decoded values.
- The two-function [shipping example](../../../examples/freight/run.py)
  collected 12 cases per function, selected the item summary and used
  132 measurements on each interpreter. Its advisory result was to check
  the index in use. The active method remained a scan. Each
  [fixed job](../../../examples/freight_job.py) used 144 later calls
  against sorting, zero for an identical option and 216 when a separate
  direct implementation was available. Only comparison with sorting alone
  supported the one-pass setting. No example deployed a result.

Python | Shipping elapsed s | Projected first use count covering the bill
---|---:|---:
3.12.14 | 0.7382 | 7,548
3.13.5 | 0.6691 | 5,602
3.14.10 | 0.7526 | 7,241

These are compatibility exercises with repeated synthetic inputs on
one host. Clocks include preparation inside the example and exclude
process launch, imports, serving, installation and monitoring. Use the
[broader study](freight/results.md) for a comparison including direct
serving costs. The [receipt checks](../../../tests/test_audit_consumers.py)
retain the installation results and the two rejected cases. No complete
suite, coverage gate, CI or production load test ran for this candidate.

## Reproduce the checks

Use an empty output directory, a trusted checkout with both revisions and
the [locked offline cache](build.md). Set `PYTHON312`, `PYTHON313` and
`PYTHON314` to the corresponding interpreters if needed. Use the same
Python patch for both development installations.

~~~sh
set -eu
a=docs/implementation/audit
work=$(mktemp -d)
for rev in 61d6206 2eea04e; do
    tree="$work/$rev"
    sh "$a/rebuild.sh" "$tree" "$rev"
    (
        cd "$tree/src"
        export UV_PROJECT_ENVIRONMENT="$tree/dev"
        uv sync --offline --frozen --no-install-project --no-build --extra dev --python 3.12.14
        uv pip install --offline --python "$tree/dev/bin/python" --no-deps "$tree"/dist/*.whl
        uv pip check --python "$tree/dev/bin/python"
    )
done
old="$work/61d6206"
tree="$work/2eea04e"
"$tree/dev/bin/python" -IB "$a/wheel_checks.py" "$tree" "$a/consumer-selection.json" "$work/installed.json"
"$old/dev/bin/python" -IB "$a/pilot_upgrade.py" "$old" "$work/handover" --begin
"$tree/dev/bin/python" -IB "$a/pilot_upgrade.py" "$tree" "$work/handover" > "$work/upgrade.json"
sh "$a/install-bases.sh" "$tree"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 LITELLM_LOCAL_MODEL_COST_MAP=True
cd "$tree/src"
for v in 312 313 314; do
    p="$tree/routing/venv$v/bin/python"
    "$p" -IB examples/operation_tuning.py > "$work/operation$v.json"
    "$p" -IB examples/freight/run.py > "$work/freight$v.json"
    for option in baseline setting function; do
        "$p" -IB examples/freight_job.py --control "$option" > "$work/$option$v.json"
    done
done
~~~

The examples file groups those JSON outputs by interpreter with the
corresponding `check_*.json` and `pair_*.json` outputs of the installation
script. Treat a rerun as a new observation. Times, decisions, temporary
paths, random identifiers and receipt hashes may differ.
