# Reproducible source distributions

Setuptools can record the wall clock, file permissions and local owners in
a source distribution even with `SOURCE_DATE_EPOCH` set. The optional
[checkout utility](https://github.com/estill01/libRSI/blob/main/tools/reproducible_sdist.py)
writes a separate PEP 625 archive and reports its SHA-256, the input hash,
the file count and a digest of sorted file hashes and relative paths.
Use it on a **trusted build you control** before signing or publishing.
It leaves the build backend and existing releases unchanged.

## Check a clean revision offline

Use Linux, the development environment with `packaging` and `build`,
and a warm uv cache for the pinned build dependencies. From the checkout
root, build the committed revision in a temporary directory. The two
builds use the same epoch and umask. The final two commands compare a
wheel built directly from source against one built from the normalized
sdist, then run the package audit.

```bash
set -eu
umask 022
py="$PWD/.venv/bin/python"
work="$(mktemp -d)"
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
mkdir "$work/source"
git archive --format=tar -o "$work/source.tar" HEAD
tar -xf "$work/source.tar" -C "$work/source"
"$py" -IB -m build --installer uv --sdist --wheel --outdir "$work/raw" "$work/source"
"$py" -IB tools/reproducible_sdist.py "$work/raw"/*.tar.gz --out-dir "$work/release"
"$py" -IB -m build --installer uv --wheel --outdir "$work/release" "$work/release"/*.tar.gz
cmp "$work/raw"/*.whl "$work/release"/*.whl
(cd "$work/source" && PYTHONPATH=src "$py" -B -m tests.block26_release_audit "$work/release" --license MIT)
```

Repeat with a fresh directory to compare `output_sha256`. Keep the same
source, executable bits, Python, zlib and build tools. A restrictive umask
such as `077` can change ZIP permissions on generated wheel metadata even
when every file matches. Use `--epoch SECONDS` for the helper alone if
the environment variable is unset. Supply unsigned 32-bit seconds and
use dates from 1980 onward for wheels.

## Accepted inputs and limits

The tool reads the archive in memory without extracting it. It expects
static setuptools project metadata, a matching normalized filename,
`PKG-INFO` (metadata 2.2–2.5), explicit directories and regular files.
It rejects links, special modes, ambiguous or duplicate paths, unsupported
PAX fields and mismatched identities. Paths use ASCII letters, digits and
`_ . ! + -` with `/` separators. Limits are 1,024 characters per path,
10,000 entries and 128 MiB each for compressed and uncompressed input.

The output has sorted entries, fixed gzip and tar times, zero owner IDs,
no owner names and no inherited PAX timestamps. Directories and files
executable by their owner use `0755`, other files use `0644`. Publication
uses a hard link in the separate output directory and refuses to replace
an existing file. Changed source bytes, generated metadata content or
dependency selection still change the build. An archive hash alone
cannot authenticate a publisher or recover missing historical bytes.
