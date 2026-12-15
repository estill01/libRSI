#!/bin/sh
# Fresh base installations for paired local consumers. Run before overhead.py.
set -eu
umask 077
tree=${1:?pass an absolute path to an unused build from rebuild.sh}
case "$tree" in /*) ;; *) echo "use an absolute export path" >&2; exit 1 ;; esac
audit=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
revision=$(cut -c1-7 "$tree/head")
python -IB "$audit/candidate.py" --build "$revision" --receipt-only --dist "$tree/dist"
python -IB - "$tree" "$audit/evidence/build-$revision.json" <<'PY'
import hashlib, json, sys
from pathlib import Path

tree = Path(sys.argv[1])
receipt = json.loads(Path(sys.argv[2]).read_bytes())
with (tree / "source.tar").open("rb") as stream:
    archive = hashlib.file_digest(stream, "sha256").hexdigest()
if archive != receipt["archive"] or (tree / "head").read_text().strip() != receipt["revision"]:
    raise ValueError("different export")
PY
work="$tree/routing"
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
    "$p" -IB tools/check_install.py > "$work/check_$version.json"
    case "$revision" in
        deea5f9) ;;
        *) "$p" -IB docs/implementation/audit/scheduling/pair_consumer.py > "$work/pair_$version.json" ;;
    esac
done
