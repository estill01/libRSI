# Rechecking the adaptive search handoff

The [adaptive report](../adaptive-verification.md) and the later
[session recheck](../session-recheck.md) both call their packages
`librsi-0.3.0-py3-none-any.whl` and `librsi-0.3.0.tar.gz`. The public ZIP
contains the **later** pair. Keep the releases in separate directories and
compare hashes. [These measurements](evidence/adaptive-history.json) apply
only to those historical snapshots. The checks below leave the original
registers alone and make no claim about current release coverage, the
original 260-test run, new scientific trials or live performance.

## What reproduced

| Evidence | Direct check | Limit |
| --- | --- | --- |
| Registers | The first 252 tasks and 25 blocks survive in the 272-task JSON. Those 272 tasks and all 34 blocks survive in the subsequent register. The original graph has 94 edges and 18 waves. | Both HTML files embed the same data. Only the later HTML could be regenerated with the bundled renderer. |
| Studies | All 15 files matched in the checkout, ZIP and two historical source trees. Counts from the archives were 1,344 qualification trials, 768 session runs, 5,440 exploration runs, 12,480 contextual runs and 2,048 follow-up runs. | These are retained observations. The historical inconclusive results remain open. |
| Adaptive release | All 478 source manifest entries matched. Three clean builds reproduced the exact wheel. The installed package matched all 256 files and the two example transcripts matched the ZIP byte for byte. | **The earlier compressed source archive was unavailable.** Its recorded SHA-256 did not match any rebuild. |
| Session integration | Both supplied packages matched the later report and their contents matched the historical source. The bundled dashboard generator reproduced the supplied HTML exactly. | Verification of supplied archives only. |

The original adaptive tarball hash starts `ad26b3ec`. The first two rebuilds
started `b250a144` and `c778cca3`. Their gzip headers and per-file PAX
timestamps differed despite the same `SOURCE_DATE_EPOCH`. Repeating the
recipe below in a fresh directory changed only the rebuilt archive hash
in the receipt, this time to one starting `d60949ff`. All 421 regular files
matched across rebuilds after decompression. Of these, 413 matched source
files directly and eight were generated. The member digest in the receipt is a
**new measurement** over sorted `SHA256(file bytes)  relative/path` lines
with two spaces, LF endings and the archive prefix removed. There is no
equivalent historical inventory to establish full member equality with
the missing original.

## Check the retained evidence

Run the [stdlib helper](recheck_adaptive.py) at the repository root with
Python 3.12 or later. This first command needs no Git history, network,
build tools or installed libRSI.

```bash
python3 docs/implementation/audit/recheck_adaptive.py
```

For full recovery, supply a copy of
[libRSI-implementation.zip](https://raw.githubusercontent.com/estill01/libRSI/7b6dee85b6c37bc834fa2b037eb58ffc3bb08bdd/handoffs/libRSI-implementation.zip)
from the [archive branch](https://github.com/estill01/libRSI/tree/7b6dee85b6c37bc834fa2b037eb58ffc3bb08bdd/handoffs).
The helper checks SHA-256
`e32d6e0bc1732cada680233e98d7f7267351a8a876e086eff11c7e0c837b1923`
before reading any ZIP entries, then all 135 internal checksums.
The local Git history must contain both commits below. All steps after
acquiring the inputs work offline.

* The clean base is `993129b2a8d4509939cfa59d1d2c75cb25275ce8`.
  Its timestamp supplies the build epoch. The 323 changes in
  `evidence/previous-272.patch` include the reconciled development history.
* `8d0c0ab87867e1f2ef6771af6d8874c66f26814d` contains the later integration.
  The helper uses matching final blobs from this revision, including the
  binaries. For other files it applies the original text hunks in memory,
  checking context and old and new Git blob IDs. It then checks the
  620-file inventory and all 478 original source hashes. Independently
  reversing the archive branch's `libRSI-session-update.patch` against
  this integration in scratch space gave the same 620 files.

Full recovery runs the historical register check and the bundled Python
renderer in separate directories. Review those files first or use
an isolated machine if needed. Hashes establish identity with the
referenced files. They do not establish authorship. The helper
does not download, install, modify Git state or apply patches to the
checkout. Use a **new** scratch directory for each attempt.

```bash
set -eu
repo="$PWD"
audit="$repo/docs/implementation/audit/recheck_adaptive.py"
archive=/absolute/path/to/libRSI-implementation.zip
py="$repo/.venv/bin/python"
work="$(mktemp -d)"
umask 077
"$py" -IB "$audit" --handoff "$archive" --restore "$work/adaptive"
```

## Rebuild and check the adaptive release

The run used Linux x86-64, CPython 3.12.14, uv 0.13.9, a prepared test
environment at `$py` and a warm uv cache with the runtime wheels from
the restored `uv.lock`. Point `builder` at a separate CPython 3.12.14
environment prepared with `build==1.6.1 packaging==26.4 pyproject-hooks==1.3.3 setuptools==84.2.1 wheel==0.48.0`.
The commands build the wheel from the sdist, run four regressions and
create a fresh consumer environment offline.

```bash
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
export SOURCE_DATE_EPOCH=1794458522 LITELLM_LOCAL_MODEL_COST_MAP=True
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cd "$work/adaptive"
builder=/absolute/path/to/buildenv/bin/python
"$builder" -IB -m build --no-isolation --outdir "$work/dist"
PYTHONPATH=src "$py" -B -m tests.block26_release_audit "$work/dist" --license MIT
PYTHONPATH=src "$py" -B -m pytest -q --tb=short \
    tests/test_adaptive_program.py::test_frozen_designs \
    tests/test_adaptive_program.py::test_preserved_program \
    tests/test_adaptive_program.py::test_adaptive_evidence \
    tests/test_autonomy_acceptance.py::test_ext_032_compatibility
UV_PROJECT_ENVIRONMENT="$work/consumer" uv sync --frozen --no-install-project \
    --no-dev --no-build --python "$py"
cd "$work"
consumer="$work/consumer/bin/python"
uv pip install --python "$consumer" --no-deps --only-binary :all: dist/*.whl
uv pip check --python "$consumer"
mkdir sample
tar -xf dist/*.tar.gz -C sample --strip-components=1
cd sample
"$consumer" -IB tools/check_install.py
"$consumer" -IB examples/adaptive_stopping.py --directory "$work/fresh-buffer" \
    > "$work/consumer/buffer.json"
"$consumer" -IB examples/strategy_reuse.py --directory "$work/fresh-reuse" \
    > "$work/consumer/reuse.json"
cd "$work"
"$py" -IB "$audit" --handoff "$archive" --dist dist --consumer consumer > result.json
cat result.json
```

The historical release audit and four tests passed. The installed check
found a consistent 100-package environment, imported ten backends and
returned a qualified recommendation. The final command independently
checks installed bytes and captured outputs. It requires the exact
adaptive wheel and checks the source archive against the original hash
or the separate rebuilt member inventory. Expect the rebuilt `sdist`
value to vary. Inspect `sdist_identical`, or add `--strict-sdist` to make
a compressed archive mismatch fail the command. That stricter check
exited with status 1 on the retained rebuild.
