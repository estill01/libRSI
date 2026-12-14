"""Offline comparison job with explicit zero authority for remote calls."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--check", action="store_true", help="verify scores without retraining or calling providers"
    )
    mode.add_argument(
        "--freeze", action="store_true", help="record hashes and permissions before execution"
    )
    mode.add_argument(
        "--run", action="store_true", help="measure local workflows on the registered inputs"
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--compare", type=Path, help="flag regressions against the specified archive"
    )
    parser.add_argument("--seed", type=int)
    parser.add_argument("--wheel", type=Path, help="pinned prior release wheel")
    parser.add_argument(
        "--model-calls", choices=(0,), type=int, help="remote model call cap, only 0 is supported"
    )
    args = parser.parse_args()
    if not args.check and (args.output is None or args.model_calls != 0):
        parser.error("specify --output DIRECTORY and --model-calls 0 for a local job")
    for variable in (
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OMP_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[variable] = "1"
    from .archive import check, compare, prepare, run
    from .protocol import ARCHIVE, REFERENCE
    from .research import DEFAULT_WHEEL

    output = args.output.resolve() if args.output else ARCHIVE
    if args.check:
        summary = check(output)
    else:
        result = prepare if args.freeze else run
        summary = result(
            output,
            seed=REFERENCE if args.seed is None else args.seed,
            wheel=args.wheel or DEFAULT_WHEEL,
        )
        if args.freeze:
            print(summary["root"])
            return int(bool(summary["unavailable"]))
    if args.compare:
        report = compare(check(args.compare), summary)
        print(json.dumps(report, indent=2))
        return int(bool(report["regressions"]))
    print(
        json.dumps(
            dict(
                protocol=summary["protocol"],
                release=summary["release"],
                scope=summary["scope"],
                complete=summary["complete"],
                attempts=sum(v["attempts"] for v in summary["domains"].values()),
            )
        )
    )
    return int(not summary["complete"])


if __name__ == "__main__":
    raise SystemExit(main())
