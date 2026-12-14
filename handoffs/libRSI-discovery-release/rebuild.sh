#!/usr/bin/env bash
# Reproduce just this discovery candidate, without editing the source.
# Use the complete implementation root as $1 and a new output directory as $2.
set -euo pipefail
if [ "$#" -ne 2 ]; then
    echo 'Usage: bash rebuild.sh /path/to/libRSI /path/to/new-build' >&2
    exit 2
fi
umask 022
src="$(cd "$1" && pwd -P)"
kit="$(cd "$(dirname "$0")" && pwd -P)"
mkdir -- "$2"
out="$(cd "$2" && pwd -P)"
export SOURCE_DATE_EPOCH=1797144790
export PYTHONNOUSERSITE=1
unset PYTHONPATH
python -I -c 'import sys, zlib; print(sys.version, "zlib", zlib.ZLIB_RUNTIME_VERSION)'
python -m build --version
tar --version
gzip --version
mkdir "$out/work" "$out/raw" "$out/unpack" "$out/wheel-source" "$out/dist"
python -I - "$kit/inputs.sha256" "$src" "$out/work" <<'PY'
import hashlib, shutil, sys
from pathlib import Path
manifest, src, stage = map(Path, sys.argv[1:])
def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
if sha(manifest) != "8a6a875035d10caa6d843878be575da0084b736933d5fcf0221c652493fc2c65":
    raise SystemExit("Different source revision")
for line in manifest.read_text(encoding="utf-8").splitlines():
    digest, name = line.split("  ",1)
    base = src / name
    if not base.resolve().is_relative_to(src) or base.is_symlink() or sha(base) != digest:
        raise SystemExit(f"Different input {name}")
    dest = stage / name
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(base,dest)
    dest.chmod(0o644)
    if sha(dest)!=digest:
        raise SystemExit(f"Staged input changed {name}")
PY
cd "$out/work"
python -m build --outdir "$out/raw"
python -B -m tests.block26_release_audit "$out/raw" --license MIT
tar -xzf "$out/raw/librsi-0.3.0.tar.gz" -C "$out/unpack"
archive="$out/dist/librsi-0.3.0.tar.gz"
tar --sort=name --format=posix \
    --pax-option=delete=atime,delete=ctime,exthdr.name=%d/PaxHeaders/%f \
    --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 --numeric-owner \
    --mode='u+rwX,go+rX,go-w' -C "$out/unpack" -cf - librsi-0.3.0 \
    | gzip -n -9 > "$archive"
tar -xzf "$archive" -C "$out/wheel-source"
python -m build --wheel --outdir "$out/dist" "$out/wheel-source/librsi-0.3.0"
python -B -m tests.block26_release_audit "$out/dist" --license MIT
cd "$out/dist"
sha256sum --check "$kit/distributions.sha256"
