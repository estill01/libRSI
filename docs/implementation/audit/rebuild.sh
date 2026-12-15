#!/bin/sh
# From a trusted checkout with the documented Python/uv build environment.
# Keep both raw archives. A replay compares normalized bytes and all four wheels.
set -eu
umask 022
root=$(git rev-parse --show-toplevel)
cd "$root"
build=${2:-b28c087}
case "$build" in
  b28c087) pin=b28c087355bfdea63191ea71e8339bf346f10fd7
    archive=91001f5897f85f5ffa1c764a9e35a8ff48b8db042ba729d7f17668173a9fbb65 ;;
  2eea04e) pin=2eea04e3e46f42a4838828dcdbeb04268aa2ac4e
    archive=6a9ab24c23874fba339a599c2d9c9524976b1a450861fd432f52f0470cbf23f5 ;;
  54fa99a) pin=54fa99a7fd239ea3c279640fcfbd6226973ec822
    archive=3beedc174db6ae1a287f19899edcc2aa51011e908ba63893681ffa5702be0fd5 ;;
  61d6206) pin=61d620666ed77c308a66e9cdc9d18ee8f746b415
    archive=ed78aaa14ba9eb398b8c8c8f47bffc774a1c71e48b752070a2d06fd1b2db60e4 ;;
  eabcdef) pin=eabcdef439f733fcb7e424c4932bfd2c517e53c9
    archive=7030d587df5f1714387fd161c23f206cac2e107334b2ad9d44a991e432248edc ;;
  3239f26) pin=3239f2614018182f8032aa145992b4bcbf6b7982
    archive=aedd414bf0fcf81f329ececf9028fdcb399fd0232fd5f9997917b6b8c81d299b ;;
  bab6fae) pin=bab6faedf4b6448391ebf2ae77cec086270d63a3
    archive=530ada1944c32c9b3d5716879659251f37934b7ecde81e654c29ca2c53fe49d5 ;;
  deea5f9) pin=deea5f98106de96dcb836ead30ddfb41552be548
    archive=a39ac7785a66de9c7f613c29eee6af03a836b356da38a0e04683d206e541c183 ;;
  c5d2660) pin=c5d26605f8cd8fe6e29583e8fcfc829fe052d2c6
    archive=eda39dd6cefbe8c98d97ed619254a8cc20924e969a78e6de77dfa4cf66bc4597 ;;
  267148e) pin=267148e610e7f9244bcbe1c519ed44dd69e2e427
    archive=dcd349a26759023abb94557b774d9b036335776fad32b67f5285a232ba0458b8 ;;
  *) echo "unknown build" >&2; exit 1 ;;
esac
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
echo "$archive  $tree/source.tar" | sha256sum --check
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
python -IB docs/implementation/audit/candidate.py --build "$build" --assemble "$tree" > "$tree/build.json"
python -IB docs/implementation/audit/candidate.py --build "$build" --dist "$tree/dist" --receipt-only
