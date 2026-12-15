# Reopening work across two installed versions

The [development build](https://github.com/estill01/libRSI/tree/eabcdef439f733fcb7e424c4932bfd2c517e53c9)
has Python package version `0.3.0`, like the [previous build](build-accounting.md).
Use exact distribution hashes. This review concerns reproducibility and a
specific set of public interfaces on Linux x86-64. It leaves publication,
the full regression and coverage gates, CI and deployment open.

Artifact | SHA-256
---|---
Git archive | `7030d587df5f1714387fd161c23f206cac2e107334b2ad9d44a991e432248edc`
`librsi-0.3.0-py3-none-any.whl` | `c76ce1e9beea731ee3ceb6cabebfdce03c27a152cd6b7cb38edd4ebb95c374ab`
`librsi-0.3.0.tar.gz` | `7c5d6a50c7796a5ea263360ddd8ad6b11093beb88e2c20e7e5dd7eebcc381146`
[Build receipt](evidence/build-eabcdef.json) | `ac429e19cf8466d166c2d7b8662cfaf2c50925badd96069a84efba5e626bba8d`
[Installed selection](evidence/installed-eabcdef.json) | `cc0d2597f06fd6783b96cc0d821a22becbce9c2f4ac7130f625fccbfde8a8256`

The two direct wheels and both wheels rebuilt from source distributions
were identical. The two **normalized** source archives agreed on all 931
members and on the compressed digest. A new offline build repeated both
digests. The reviewed inventory includes 923 source files and two build
checks. All 380 installed members matched. The license audit found MIT.

## A saved application decision

The [consumer](upgrade_consumer.py) used the [earlier wheel](build-accounting.md)
to start a local learning pass in each of two fresh profiles. It interrupted
each after the verifier wrote a receipt, while the proposed change was
active. The new wheel opened the old files with external evaluation,
proposal and review callbacks replaced by functions that raise. It had
to keep the original allocation version, request, improvement identity
and verification receipt. A further reopen had to return the same result
and serve the same configuration.

Case | Old wheel observations | Applications | Rollbacks | Final revision
---|---|---:|---:|---
Verification succeeded | Two cases on two configurations | 1 | 0 | Applied
First observation timed out | One attempted case | 1 | 1 | Original

The [paired record](evidence/upgrade-eabcdef.json) includes the two original
and applied identities and each final receipt. A timeout stayed unavailable.
This checks an actual version transition at this interruption point. It
does not imply arbitrary backward compatibility or exactly-once external
effects for an uncooperative application.

## Independent installations

- [38 cases](authority-selection.json) passed on CPython 3.12.14.
  [Observation notes](observations.md#budget-and-recovery-checks-on-eabcdef)
  include the earlier collection failure.
- [Five offline dependency installations](evidence/ranges-eabcdef.json)
  exercised all ten declared lower bounds on CPython 3.12.14, 3.13.5
  and 3.14.10 and two alternate resolutions on 3.12.14. Each checked
  100 packages, the installed bytes, a four-evaluation search with a
  known optimum and a directed graph ordering.
- A separate [project run](evidence/discovery-runtime-eabcdef.json) checked
  238 imported module origins. On a freshly generated 16-case project
  compared with 50 shipped examples, both guided registration and a manual
  host went from 53.75 to 17 mean integer comparisons in four verification
  cases for ten evaluations each. Both kept the original active. A separate
  consumer checked 16 results and undid the change. CLI, HTTP and MCP
  checks included stale approval, read-only access and budgeted resume.
  This remains within the narrow reference adapter's domain.
- [Exchange](evidence/exchange-runtime-eabcdef.json) ran on loopback.
  A browser exercised submission, review, retrieval, reporting, retraction
  and withdrawal, including a phone layout. Private access and backup
  restoration were checked. Each of the three temporary installations
  restored ten releases with four readers. System service validation
  checked syntax only. No service was installed for users.
- The three base installs each [replayed](evidence/price-eabcdef.json)
  the three saved stockroom cost panels and the scheduling consumer.
  Every hold and price survived. These repetitions test compatibility.
  They add no new application samples.

The [reader](review_upgrade.py) checks the pins, fixture correction,
distribution identities, saved observations and version transition.
From a checkout with `packaging` installed run

~~~sh
python -IB docs/implementation/audit/review_upgrade.py
~~~

## Repeat from a trusted checkout

Follow the [offline prerequisites](build.md#repeat-locally). Use the
review checkout's scripts and selection, including the previously
omitted fixture. Each output path must be new. The build needs the
two Git revisions and the locked downloads already in the local cache.

~~~sh
a=docs/implementation/audit
scratch=$(mktemp -d)
for version in 3239f26 eabcdef; do
    tree="$scratch/$version"
    sh "$a/rebuild.sh" "$tree" "$version"
    (
        cd "$tree/src"
        export UV_PROJECT_ENVIRONMENT="$tree/dev"
        uv sync --offline --frozen --no-install-project --no-build --extra dev --python 3.12.14
        uv pip install --offline --python "$tree/dev/bin/python" --no-deps "$tree"/dist/*.whl
        uv pip check --python "$tree/dev/bin/python"
    )
done
old="$scratch/3239f26"
new="$scratch/eabcdef"
"$old/dev/bin/python" -IB "$a/upgrade_consumer.py" "$old" "$scratch/state" --begin
"$new/dev/bin/python" -IB "$a/upgrade_consumer.py" "$new" "$scratch/state"
"$new/dev/bin/python" -IB "$a/wheel_checks.py" "$new" "$a/authority-selection.json" "$scratch/installed.json"
~~~

Use the [range procedure](ranges/README.md) with the wheel above and the
[three-interpreter procedure](build-accounting.md#run-the-same-consumer-on-three-interpreters)
with `candidate="$new"`. For the two fresh service checks use CPython
3.12 with `uv`, a populated cache and the additional tools described in
[the Exchange verifier](verify_exchange_runtime.py). Set `CACHE` and
`PYTHON312`, `PYTHON313`, `PYTHON314` to absolute paths.

~~~sh
python -IB "$a/verify_discovery_runtime.py" "$new/dist" --source "$new/src" \
    --python "$PYTHON312" --cache-dir "$CACHE" --seed 3e79494dab55900b
python -IB "$a/verify_exchange_runtime.py" "$new/dist" \
    "$PYTHON312" "$PYTHON313" "$PYTHON314" --cache-dir "$CACHE" --chromium /usr/bin/chromium
~~~

The [project check](verify_discovery_runtime.py) also accepts a fresh
draw by omitting the seed. Input-dependent effects, timestamps, ports,
durations and generated identities can change. Retain each run separately.
