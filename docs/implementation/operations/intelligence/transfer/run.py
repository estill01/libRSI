"""Run the synthetic transfer. No network or long-lived accounts are involved."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PHASES = ("investigate", "reopen", "withdraw", "revoke")
type Row = dict[str, object]

# Inspect from *inside* each installation. No evaluator-only or version-only match.
INSPECT = """
import hashlib, importlib.metadata, json, sys
from dataclasses import asdict
from pathlib import Path
from librsi.conformance.build import verify_installation
pins = json.load(sys.stdin)
build = verify_installation(Path(sys.argv[1]), **pins)
versions = sorted((d.name, d.version) for d in importlib.metadata.distributions())
print(json.dumps([str(Path(sys.prefix).resolve()), {
    **asdict(build), "python": sys.version.split()[0],
    "distributions": hashlib.sha256(json.dumps(versions, separators=(',', ':')).encode()).hexdigest()
}]))
"""


def installed(producer: Path, recipient: Path, wheel: Path) -> Row:
    pins = json.loads((HERE / "build-v1.json").read_bytes())
    builds = {}
    roots = set()
    for role, python in (("producer", producer), ("recipient", recipient)):
        prefix, info = json.loads(
            subprocess.check_output(
                [python, "-IB", "-c", INSPECT, wheel],
                input=json.dumps(pins["verification"]).encode(),
                timeout=30,
            )
        )
        if prefix in roots:
            raise ValueError("Use two independent installations")
        roots.add(prefix)
        if info != pins["installed"]:
            raise ValueError(f"Unexpected {role} runtime inventory")
        builds[role] = info
    return builds


def run(
    producer: Path,
    recipient: Path,
    work: Path,
    *,
    phases: tuple[str, ...] = PHASES,
    writer: tuple[Path | str, ...] = (HERE / "producer.py",),
    reader: tuple[Path | str, ...] = (HERE / "recipient.py",),
) -> Row:
    """A fresh process on both sides for each phase. No shared database."""
    for role in ("producer", "recipient"):
        (work / role).mkdir()
    results = {}
    for phase in phases:
        with subprocess.Popen(
            [producer, "-IB", *writer, phase],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            cwd=work / "producer",
        ) as source:
            try:
                if source.stdin is None or source.stdout is None:
                    raise RuntimeError("Missing producer pipes")
                subprocess.run(
                    [recipient, "-IB", *reader, phase],
                    stdin=source.stdout,
                    stdout=source.stdin,
                    cwd=work / "recipient",
                    check=True,
                    timeout=90,
                )
                source.stdin.close()
                if source.wait(timeout=10):
                    raise ValueError("Producer failed")
            finally:
                if source.poll() is None:
                    source.kill()
        results[phase] = json.loads((work / "recipient" / f"{phase}.json").read_bytes())
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("producer", "recipient", "wheel"):
        parser.add_argument("--" + option, type=Path)
    args = parser.parse_args()
    builds = {}
    if any(vars(args).values()):
        if not all(vars(args).values()):
            parser.error("Supply both interpreters and the reviewed wheel together")
        builds = installed(args.producer, args.recipient, args.wheel)
    with tempfile.TemporaryDirectory() as tmp:
        results = run(
            Path(args.producer or sys.executable).absolute(),
            Path(args.recipient or sys.executable).absolute(),
            Path(tmp),
        )
    expected = json.loads((HERE / "installed-v1.json").read_bytes())
    if results != expected["phases"] or (builds and builds != expected["installed"]):
        raise ValueError("The installed evidence changed")
    print(
        json.dumps(
            dict(
                schema="librsi.transfer/v1",
                installed=builds,
                phases=results,
                basis="generated",
                field_effect="unmeasured",
            ),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
