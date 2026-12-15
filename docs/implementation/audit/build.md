# Reproduce the candidate pair

The integrated [source revision](https://github.com/estill01/libRSI/commit/22ee97920a222a16f22cd59336da5c565dc84d2d) is
`22ee97920a222a16f22cd59336da5c565dc84d2d`. Later review commits attach observations to that revision.
The version field is still `0.3.0`. Several earlier development builds used the same name.
Use the hashes to identify these local files.

File | SHA-256
--- | ---
`librsi-0.3.0-py3-none-any.whl` | `c7b1290fcb90817d876c6ce9d2f0f1c9f7ca42450fdab7156c6c280a0d731fbc`
`librsi-0.3.0.tar.gz` | `2811202da1f11e976b54216e8a3b1ae19b9bf0a43a9d7f13598a384872758328`
Git archive, uncompressed | `594606b529221d6b5244087ab62f6c52ff5ee6720a7fb76217c60c720adc6200`

[Build receipt](evidence/build-22ee979.json) · [Rebuild](rebuild.sh) · [Payload checker](candidate.py) · [Packaging checks](../../../tests/block26_release_audit.py)

## What was checked

Two independent exports of the same commit produced two direct wheels and two upstream
source archives. The upstream archives **differed** in container metadata. All 910 files matched,
including the eight build-generated files. The [normalizer](../../../tools/reproducible_sdist.py)
preserved the bytes and executable status of every payload, removed varying archive metadata
and wrote a second copy. These normalized archives matched. Building a wheel from each
normalized archive yielded another two wheels identical to the direct ones.
The packaging audit checked the lock, public file list, classifiers, MIT text, runtime bounds,
metadata, wheel RECORD and payloads. The independent binder also reconciles every runtime file
against the Git archive, including schemas and assets. The package has 365 such members.

The archived receipt names 902 distributed input files, the audit and the normalizer.
A successful source fingerprint comparison covers those paths. For additions and omissions,
run the public file list audit during the rebuild. Local results do not establish third-party
attestation, behavior of new releases, support for untested platforms or authority to deploy.

## Repeat locally

From a full trusted checkout containing the review and its candidate commit, use a clean Linux
environment. The original builder used CPython 3.12.14, zlib 1.3.2, Git 2.56.1 with default tar
attributes, build 1.6.1 and uv 0.13.9. The isolated backend versions in `pyproject.toml` are
setuptools 84.2.1 and wheel 0.48.0. Prepopulate the uv cache with the build dependencies.
The script uses `umask 022` for package file modes inside its own private directory and
`SOURCE_DATE_EPOCH=1797315944` from the candidate commit. It leaves both upstream products in place.

~~~sh
candidate=$(mktemp -d)/export
sh docs/implementation/audit/rebuild.sh "$candidate"
python -IB docs/implementation/audit/candidate.py --dist "$candidate/dist"
~~~

The replay uses two separate extractions of the checked Git archive and retains new
measurements in `$candidate/build.json`. Creation times and upstream archive hashes can differ.
The two output hashes must match the table. Repeating this procedure in a third directory
also passed. For a quick check without rebuilding, run
`python -IB docs/implementation/audit/candidate.py`. It checks the reviewed receipt and the
current input bytes only. The source archive intentionally omits audit reports and the
repository test suite. Use the complete checkout for the independent checks.
