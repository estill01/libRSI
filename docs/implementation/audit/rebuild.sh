#!/bin/sh
# From a trusted checkout with the documented Python/uv build environment.
# Keep both raw archives. A replay compares normalized bytes and all four wheels.
set -eu
umask 022
root=$(git rev-parse --show-toplevel)
cd "$root"
pin=22ee97920a222a16f22cd59336da5c565dc84d2d
tree=${1:?pass an unused absolute directory}
case "$tree" in /*) ;; *) echo "use an absolute output path" >&2; exit 1 ;; esac
mkdir -m 700 "$tree"
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PIP_NO_INDEX=1
unset PYTHONPATH
SOURCE_DATE_EPOCH=$(git show -s --format=%ct "$pin")
export SOURCE_DATE_EPOCH
echo "$SOURCE_DATE_EPOCH" > "$tree/epoch"
echo "$pin" > "$tree/head"
date -u +%FT%TZ > "$tree/started"
git archive --format=tar "$pin" > "$tree/source.tar"
echo "594606b529221d6b5244087ab62f6c52ff5ee6720a7fb76217c60c720adc6200  $tree/source.tar" | sha256sum --check
mkdir "$tree/src"
tar -xf "$tree/source.tar" -C "$tree/src"
for pass in first second; do
    target="$tree/$pass"
    mkdir -p "$target/pkg"
    tar -xf "$tree/source.tar" -C "$target/pkg"
    python -IB -m build --installer uv --sdist --wheel --outdir "$target/raw" "$target/pkg"
    python -IB "$tree/src/tools/reproducible_sdist.py" "$target/raw"/*.tar.gz \
        --out-dir "$target/dist" > "$target/normalized.json"
    python -IB -m build --installer uv --wheel --outdir "$target/dist" "$target/dist"/*.tar.gz
    cmp "$target/raw"/*.whl "$target/dist"/*.whl
    python -IB "$tree/src/tests/block26_release_audit.py" "$target/dist" \
        --license MIT > "$target/audit.json"
done
cmp "$tree/first/dist"/*.whl "$tree/second/dist"/*.whl
cmp "$tree/first/dist"/*.tar.gz "$tree/second/dist"/*.tar.gz
cp -R "$tree/first/dist" "$tree/dist"
date -u +%FT%TZ > "$tree/ended"
python -IB docs/implementation/audit/candidate.py --assemble "$tree" > "$tree/build.json"
python -IB docs/implementation/audit/candidate.py --dist "$tree/dist"
