# A reproducible wheel for the pilot comparison

The [reviewed tree](https://github.com/estill01/libRSI/tree/61d620666ed77c308a66e9cdc9d18ee8f746b415)
uses Python distribution version `0.3.0`. Compare the hashes before using
it. The [preceding build](build-readiness.md) has the same version number.

Artifact | SHA-256
---|---
Git archive | `ed78aaa14ba9eb398b8c8c8f47bffc774a1c71e48b752070a2d06fd1b2db60e4`
`librsi-0.3.0-py3-none-any.whl` | `83c65ae2b985f05c28a99cdc1a6340d2fc6017cdfdee8f423d16cd1105092de8`
`librsi-0.3.0.tar.gz` | `c3013273e45650cddee44043be96e67f83277fecaba3305685729d7219b57e32`
[Build record](evidence/build-61d6206.json) | `ef60795717dedd30852b269931d0fa49b49089f5e329986d4ba691b8100dc3d6`
[Installed record](evidence/installed-61d6206.json) | `25f336583c8d12ab08f2853b0531d164b2b61fefce082cc659e4e85de76fd13e`

Both clean build directories produced identical wheels directly and
through a source archive. The two **normalized** source archives agreed.
A separate offline rebuild repeated the distribution hashes. The audit
checked 384 installed files, 928 source files, eight generated files
and the two build checks. The distribution retained its MIT license.

The [20 selected tests](pilot-selection.json) passed outside the
checkout on Linux x86-64 CPython 3.12.14. Three base installations on
CPython 3.12.14, 3.13.5 and 3.14.10 also passed their dependency and
installation checks. The separate [registered comparison](pilot-protocol.md)
uses only the first of those base installations.

## What the selected cases missed

The [isolated record](observations.md#pilot-checks-on-61d6206) covers
separate qualification, failed experiments and process exits. Independent
review subsequently found important gaps in this revision. A moved profile
could fund duplicate work. Uneven group sizes could turn a per-request
loss into a forecast gain. Shared implementations with different defaults
could leak pilot cases into qualification. Treat this wheel as a measurement
reference. Its comparison uses in-memory trials, one request per group
and a binary option on one callable. Deployment remains unqualified.

## Reproduce the checks

Use the locked local cache and the tools in the [build guide](build.md).
Set the three `PYTHON312`, `PYTHON313` and `PYTHON314` variables to the
interpreter paths if the specified versions are not already discoverable.

~~~sh
set -eu
a=docs/implementation/audit
scratch=$(mktemp -d)
tree="$scratch/pilot"
sh "$a/rebuild.sh" "$tree" 61d6206
(
    cd "$tree/src"
    export UV_PROJECT_ENVIRONMENT="$tree/dev"
    uv sync --offline --frozen --no-install-project --no-build --extra dev --python 3.12.14
    uv pip install --offline --python "$tree/dev/bin/python" --no-deps "$tree"/dist/*.whl
    uv pip check --python "$tree/dev/bin/python"
)
"$tree/dev/bin/python" -IB "$a/wheel_checks.py" "$tree" "$a/pilot-selection.json" "$scratch/installed.json"
sh "$a/install-bases.sh" "$tree"
~~~

Use an empty output directory per attempt. Preserve failed observations
alongside any corrections. Timings, installation paths and new run
identities can change. The [pilot collector](pilot_observe.py) checks
the frozen example, original protocol, driver and installed code before
measurement.
