#!/bin/sh
# Trusted export and development wheel verified by candidate.py.
set -eu
umask 077
tree=${1:?supply absolute output of rebuild.sh}
case "$tree" in /*) ;; *) echo "use an absolute export path" >&2; exit 1 ;; esac
work="$tree/applications"
mkdir "$work"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export UV_OFFLINE=1 UV_NO_PROGRESS=1 UV_PYTHON_DOWNLOADS=never LITELLM_LOCAL_MODEL_COST_MAP=True
unset PYTHONPATH VIRTUAL_ENV
cd "$tree/src"
for version in 312 313 314; do
    case "$version" in
        312) interp=${PYTHON312:-3.12.14} ;;
        313) interp=${PYTHON313:-3.13.5} ;;
        314) interp=${PYTHON314:-3.14.10} ;;
    esac
    export UV_PROJECT_ENVIRONMENT="$work/venv$version"
    uv sync --frozen --no-build --no-install-project --python "$interp"
    p="$UV_PROJECT_ENVIRONMENT/bin/python"
    uv pip install --python "$p" --no-deps "$tree"/dist/*.whl
    uv pip check --python "$p"
    "$p" -IB - "$tree"/dist/*.whl > "$work/base_$version.json" <<'PY'
from importlib import metadata
from pathlib import Path
import hashlib, json, platform, sys, zipfile
import librsi
root = Path(librsi.__file__).resolve().parent
if not root.is_relative_to(Path(sys.prefix).resolve()) or sys.prefix == sys.base_prefix:
    raise ValueError("unexpected installation")
wheel = Path(sys.argv[1])
with zipfile.ZipFile(wheel) as dist:
    names = [k for k in dist.namelist() if k.startswith("librsi/")]
    if any((root.parent / k).read_bytes() != dist.read(k) for k in names):
        raise ValueError("different installed bytes")
print(json.dumps(dict(
    wheel=hashlib.sha256(wheel.read_bytes()).hexdigest(), members=len(names),
    python=platform.python_version(), system=platform.system(), machine=platform.machine(),
    packages={p.metadata["Name"]: p.version for p in metadata.distributions()},
), sort_keys=True))
PY
    "$p" -IB tools/check_install.py > "$work/check_$version.json"
    date -u +%FT%TZ
    "$p" -IB examples/stockroom/run.py > "$work/stockroom_$version.json"
    "$p" -IB examples/stockroom/run.py --include-small > "$work/shift_$version.json"
    "$p" -IB examples/digit_search/lookup.py > "$work/digits_$version.json"
    date -u +%FT%TZ
done
