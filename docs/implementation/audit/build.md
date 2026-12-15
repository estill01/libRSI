# Reproduce the earlier 267148e pair

The [new candidate](build-current.md) includes later ranking, request mix
and capped control changes. The commands below select the earlier build.

The integrated [source revision](https://github.com/estill01/libRSI/commit/267148e610e7f9244bcbe1c519ed44dd69e2e427) is
`267148e610e7f9244bcbe1c519ed44dd69e2e427`. Later review commits attach observations to that revision.
The version field is still `0.3.0`. Several earlier development builds used the same name.
Use the hashes to identify these local files. The [first candidate](evidence/build-22ee979.json)
used a different wheel and archive. Its comparison remains [available separately](installed-22ee979.md).

File | SHA-256
--- | ---
`librsi-0.3.0-py3-none-any.whl` | `6b29aebde438052bf0491a630ffb2346b729459987664f127316e24234da188e`
`librsi-0.3.0.tar.gz` | `4bbd6dafbfea408a22bfec29c39551c889dd585eae29379aa78d190b7abab0b2`
Git archive, uncompressed | `dcd349a26759023abb94557b774d9b036335776fad32b67f5285a232ba0458b8`

[Build receipt](evidence/build-267148e.json) · [Rebuild](rebuild.sh) · [Payload checker](candidate.py) · [Packaging checks](../../../tests/block26_release_audit.py)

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
`SOURCE_DATE_EPOCH=1797317336` from the candidate commit. It leaves both upstream products in place.

~~~sh
candidate=$(mktemp -d)/export
sh docs/implementation/audit/rebuild.sh "$candidate" 267148e
python -IB docs/implementation/audit/candidate.py --build 267148e --receipt-only --dist "$candidate/dist"
~~~

The replay uses two separate extractions of the checked Git archive and retains new
measurements in `$candidate/build.json`. Creation times and upstream archive hashes can differ.
The two output hashes must match the table. Repeating this procedure in a third directory
also passed. For a quick check without rebuilding, run
`python -IB docs/implementation/audit/candidate.py --build 267148e --receipt-only`.
It checks the earlier receipt and reports changed inputs separately. The source archive intentionally omits audit reports and the
repository test suite. Use the complete checkout for the independent checks.
