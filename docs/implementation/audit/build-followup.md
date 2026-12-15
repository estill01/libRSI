# Installed candidate for cost and evidence checks

The [source revision](https://github.com/estill01/libRSI/tree/bab6faedf4b6448391ebf2ae77cec086270d63a3)
is `bab6faedf4b6448391ebf2ae77cec086270d63a3`. The package version remains
`0.3.0` throughout this development work. Use the following digests to
distinguish it from the [earlier routing build](build-routing.md).

File | SHA-256
--- | ---
`librsi-0.3.0-py3-none-any.whl` | `8231a43ef45c29c1840ad98ba4fcee77c2479e262a4374418b04a3c137381d03`
`librsi-0.3.0.tar.gz` | `9ed5edd72f92a5e6042192b59ce13368d7517c60ce8085bbd6ac05606e98ebb1`
Git tar | `530ada1944c32c9b3d5716879659251f37934b7ecde81e654c29ca2c53fe49d5`
[Build receipt](evidence/build-bab6fae.json) | `e1513978a387230535a9272e8e2b9aaac54febde3ac74d7443f74df9ec78372a`
[Installed checks](evidence/installed-bab6fae.json) | `a45d94afe488e0ad469615dfd96d079dcd25723195ed0159aac87b7bcc27ea02`

The build used two independent extractions. Each produced a direct
wheel and a wheel rebuilt from its normalized source package. All four
were byte-identical. The upstream source archives differed in metadata.
Their 925 file contents matched. The two normalized archives were
byte-identical. The MIT and file inventory checks verified metadata,
classifiers, payloads, packaging constraints and all 376 runtime files.
The build record covers 917 distributed inputs, the packaging check
and the normalization script. A second execution of the procedure from
a new directory reproduced both distribution digests.

## Reproduce the build

Use the [offline build prerequisites](build.md#repeat-locally) from a
trusted full checkout containing this revision and its review. Use a
new directory for each checkout. The script sets
`SOURCE_DATE_EPOCH=1797328223`. No publication is involved.

~~~sh
candidate=$(mktemp -d)/export
audit=docs/implementation/audit
sh "$audit/rebuild.sh" "$candidate" bab6fae
python -IB "$audit/candidate.py" --build bab6fae --dist "$candidate/dist"
~~~

The last command also compares the current inputs with those on the
receipt. Use `--receipt-only` when reviewing a historical pair without
requiring the checkout to have the same inputs. For a quick local check
of a supplied pair use `--dist` with a directory containing both files.

## Observe the selected behavior

The review checkout contains the candidate registry, test selection and
collector. Use its tools from the repository root. Set `UV_CACHE_DIR` if
the populated cache is elsewhere. The dev environment is independent of
the base application environments.

~~~sh
(
    cd "$candidate/src"
    export UV_PROJECT_ENVIRONMENT="$candidate/dev"
    uv sync --offline --frozen --no-install-project --no-build --extra dev --python 3.12.14
    uv pip install --offline --python "$candidate/dev/bin/python" --no-deps "$candidate"/dist/*.whl
    uv pip check --python "$candidate/dev/bin/python"
)
"$candidate/dev/bin/python" -IB "$audit/wheel_checks.py" "$candidate" \
    "$audit/followup-selection.json" "$candidate/installed.json"
~~~

The [selection](followup-selection.json) was committed before building.
All 30 cases from 23 functions passed on CPython 3.12.14. Every phase
ran outside the checkout, with automatic plugins disabled. The observer
checked 390 inputs and the origins of 238 imported package modules.
All 124 distributions are listed. Times vary, so a repeat observation
will have a new digest. These checks do not cover the entire package.

## Compare two installed versions

With the three interpreters and locked dependencies available locally,
prepare a second clean export of [the old wheel](build-routing.md).
The [base installer](install-bases.sh) accepts `PYTHON312`, `PYTHON313` and
`PYTHON314` as optional paths. Use the commands below for **new local
measurements**. Keep all resulting files outside the checkout. The
original run used the existing verified base installations for the older
wheel. Both versions inspect the same single-file stockroom project.

~~~sh
before=$(mktemp -d)/export
sh "$audit/rebuild.sh" "$before" deea5f9
sh "$audit/install-bases.sh" "$before"
sh "$audit/install-bases.sh" "$candidate"
python -IB "$candidate/src/$audit/routing/overhead.py" "$before" "$candidate" \
    "$candidate/serving.ndjson"
~~~

See the [frozen procedure](routing/overhead.md) for matching, evidence
and stopping rules. The installation checks include a
[separate scheduling screen](scheduling/pair_consumer.py) on the eight
source jobs. It replays no target application and never opens the
terminal scheduling archive. None of these checks establishes performance
on another system or authorizes deployment.
