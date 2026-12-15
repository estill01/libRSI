# Isolated application checks

The [dependency receipt](evidence/ranges-15e7674.json) and
[Discovery receipt](evidence/discovery-runtime-15e7674.json) are for
[15e7674](https://github.com/estill01/libRSI/tree/15e7674f9c568c58b8e59ec32125b73157c8b732).
They refer to the same exact wheel, before subsequent project binding and
recipient changes. They cannot qualify newer revisions by themselves.

Artifact | SHA-256
--- | ---
`librsi-0.3.0-py3-none-any.whl` | `7eaa171c4c71c2ae9f4ccaef7c2d91df315780eb95667184d3cae1d4be3731c3`
`librsi-0.3.0.tar.gz` | `9606a981002b2dcacd40ac271de9d78167e354e0e7127b0fe20347e7d139b4ea`

## What was checked

* An isolated archive build and the MIT artifact audit preceded the runs.
  All five [dependency configurations](ranges/README.md) passed package
  consistency, a byte comparison for 356 installed members, imports of
  ten computational backends, embedded Exchange, a recommendation with
  no deployment and two small independent computation checks. The matrix
  covers Linux x86-64 CPython 3.12.14, 3.13.5 and 3.14.10 at the declared
  direct minima, plus two alternate resolutions for 3.12. It cannot
  establish compatibility with arbitrary version combinations or extras.
* A separate 3.12.14 installation with the frozen service dependencies
  compared packaged schemas and checked 231 loaded module origins. It ran
  the documented example and generated a new local selector project with
  16 cases, compared against 44 distributed examples. Both registration
  paths reported the same verified mean change from 54.25 to 17 integer
  comparisons on four cases. Each used ten evaluations. Separate consumers
  checked all four groups, verified the patch and restored the inventory.
  The request authorized recommendations only. The original remained active.
* The guided path used three setup steps, zero custom host lines and no
  callbacks. The chosen manual path used five steps, 45 nonblank host
  lines, eight required fields and two callbacks. Both resolved the
  request without a question. Missing-test and unsupported projects
  produced questions. Through audit the guided path took 1.596 s and
  the manual one 0.145 s in this observation. The guided adapter runs
  isolated code. The manual host implements the selectors directly.
  These single observations omit development time and do not establish
  that either approach is generally faster or easier.
* The separate legacy, packaged, CLI, HTTP and MCP scenarios include
  replay without remeasurement, refusal of a stale approval, a rejected
  regression and a paused 83-unit scenario resumed with 13 more units.
  The amounts refer to the local example budget. Its 96-unit total
  is separate from the ten-evaluation project comparison.
* Source and archive checks establish agreement for the shipped
  inventory. The pattern scan and manifest checks have bounded scope.
  They cannot certify the absence of every sensitive string or validate
  the provenance of every future input. No deployment was performed.

## Repeat with an exact archive

Use a Linux machine with Git, CPython 3.12, `uv`, the build frontend
and the dependencies for the locked service in the local cache. Set
`PYTHON312` to the absolute interpreter path and `CACHE` to the uv
cache path. Run from the repository root. The verifier itself belongs
to the successor audit. It stages only the selected build's inputs.

```sh
umask 077
D=$(mktemp -d)
mkdir "$D/src"
git archive 15e7674f9c568c58b8e59ec32125b73157c8b732 | tar -x -C "$D/src"
export UV_CACHE_DIR="$CACHE" UV_OFFLINE=1 PIP_NO_INDEX=1 SOURCE_DATE_EPOCH=1797292800
python -IB -m build --installer uv --outdir "$D/dist" "$D/src"
python -IB "$D/src/tests/block26_release_audit.py" "$D/dist" --license MIT
python -IB docs/implementation/audit/verify_discovery_runtime.py "$D/dist" \
  --source "$D/src" --python "$PYTHON312" --cache-dir "$CACHE" \
  --seed 8e8a5f587634fef9 > "$D/discovery.json"
```

Use [the range instructions](ranges/README.md) in a disposable directory
for the five additional installs. Omit `--seed` for another input draw.
The pilot and its repeat with the recorded seed agreed on application
behavior. Timings are observations, never replay targets. To check the
retained comparisons directly, run
`python -m pytest -q tests/test_audit_installed_results.py`.
