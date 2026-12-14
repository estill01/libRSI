#!/usr/bin/env bash
# Run in the project root in a development environment with GNU tar and gzip.
# Supply a new absolute output directory, optionally followed by an input manifest.
set -euo pipefail
umask 022
root=$(pwd)
out=${1:?supply an absolute build directory}
case "$out" in
  /*) ;;
  *) echo "Expected an absolute build directory" >&2; exit 2 ;;
esac
inputs=${2:-docs/implementation/exchange/evidence/inputs.sha256}
export SOURCE_DATE_EPOCH=1797144790
name=librsi-0.3.0
mkdir "$out"
python -IB docs/implementation/exchange/inventory.py > "$out/inputs.sha256"
cmp "$inputs" "$out/inputs.sha256"
cut -c67- "$out/inputs.sha256" | tr '\n' '\0' > "$out/input.z"
sha256sum "$out/inputs.sha256"
python -m build --version
for round in first second
do
    part="$out/$round"
    mkdir -p "$part"/{stage,source,sdist,dist,extracted}
    tar --null --no-recursion --mtime="@$SOURCE_DATE_EPOCH" --mode='u+rwX,go+rX,go-w' \
        --files-from="$out/input.z" -cf - | tar -xf - -C "$part/stage"
    (
        cd "$part/stage"
        sha256sum --quiet --check "$out/inputs.sha256"
        python -m build --sdist --outdir "$part/sdist"
    )
    tar -xzf "$part/sdist/$name.tar.gz" -C "$part/source"
    # Canonicalize container metadata. Package contents must be unchanged.
    tar --sort=name --format=posix \
        --pax-option=delete=atime,delete=ctime,exthdr.name=%d/PaxHeaders/%f \
        --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 --numeric-owner \
        --mode='u+rwX,go+rX,go-w' -C "$part/source" -cf - "$name" |
        gzip -n -9 > "$part/dist/$name.tar.gz"
    tar -xzf "$part/dist/$name.tar.gz" -C "$part/extracted"
    diff -qr "$part/source" "$part/extracted"
    python -m build --wheel --outdir "$part/dist" "$part/extracted/$name"
    python -m tests.block26_release_audit "$part/dist" --license MIT
    sha256sum "$part"/dist/*
done
cmp "$out"/first/dist/*.whl "$out"/second/dist/*.whl
cmp "$out"/first/dist/*.tar.gz "$out"/second/dist/*.tar.gz
cd "$root"
python -IB docs/implementation/exchange/inventory.py | cmp "$out/inputs.sha256" -
echo 'Matched source inventories, canonical sdists and wheels.'
