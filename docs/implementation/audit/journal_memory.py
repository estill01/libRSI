"""Linux process high-water readings in fresh interpreters for native journal writers."""

from __future__ import annotations

import argparse
import json
import platform
import resource
import subprocess
import sys
from pathlib import Path
from typing import Any


def sample(source: Path, size: int, writer: str) -> dict[str, Any]:
    """Use a trusted source archive with the public journal benchmark."""
    sys.path[:0] = [str(source / "src"), str(source)]
    from benchmarks.journal import _sample
    from librsi import __file__ as installed

    if not Path(installed).is_relative_to(source / "src"):
        raise RuntimeError("the library did not come from the selected source")
    _sample(2, "current")
    start = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    row = _sample(size, writer)
    end = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(
        size=size,
        writer=writer,
        warmup_peak_kib=start,
        peak_kib=end,
        callbacks=row["callbacks"],
        checkpoints=row["checkpoints"],
        root=row["evidence_root"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--single", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("ru_maxrss units in this comparison assume Linux")
    source = args.source.resolve(strict=True)
    if args.single:
        print(json.dumps(sample(source, int(args.single[0]), args.single[1])))
        return
    rows = []
    for size in (32, 300):
        for writer in ("current", "compact", "compact", "current"):
            proc = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(Path(__file__).resolve()),
                    str(source),
                    "--single",
                    str(size),
                    writer,
                ],
                check=True,
                capture_output=True,
            )
            rows.append(json.loads(proc.stdout))
        if len({(r["callbacks"], r["checkpoints"], r["root"]) for r in rows[-4:]}) != 1:
            raise ValueError("comparison changed the work or the evidence")
    print(
        json.dumps(
            dict(python=platform.python_version(), system=sys.platform, samples=rows), indent=2
        )
    )


if __name__ == "__main__":
    main()
