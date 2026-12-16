"""Controlled restart exercise with three independent local installations."""

from __future__ import annotations

import argparse
import json
import runpy
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ACTOR = HERE / "actor.py"
ROLES = ("source", "one", "two")
# The two readers can change their local requirements without any new publication.
# reader, stage, authorization, local width, applicability, head, changes, distinct items
PLAN = (
    ("one", "empty", "first", 6, "empty", 0, 0, 0),
    ("two", "empty", "first", 12, "empty", 0, 0, 0),
    ("one", "drop", "first", 6, "deferred", 0, None, 0),
    ("one", "new", "first", 6, "supported", 1, 1, 1),
    ("two", "new", "first", 12, "refuted", 1, 1, 1),
    ("two", "new", "first", 4, "supported", 1, 0, 1),
    ("one", "new", "first", 6, "supported", 1, 0, 1),
    ("one", "interrupt", "first", 6, "deferred", 1, None, 1),
    ("one", "denied", "first", 6, "deferred", 1, None, 1),
    ("two", "change", "first", 12, "supported", 2, 1, 2),
    ("one", "change", "renewed", 6, "supported", 1, 1, 2),
    ("one", "change", "renewed", 6, "supported", 1, 0, 2),
    ("two", "removed", "first", 12, "empty", 3, 1, 2),
    ("one", "removed", "renewed", 6, "empty", 2, 1, 2),
)


def expected() -> list[dict[str, object]]:
    rows = []
    for alias, stage, _, _, status, head, events, observations in PLAN:
        row = dict(
            reader=alias,
            stage=stage,
            choice="reuse" if status == "supported" else "measure",
            status=status,
            position=head,
            observations=observations,
        )
        if events is not None:
            row.update(events=events, visible=int(status != "empty"))
        rows.append(row)
    return rows


def environment(directory: Path) -> dict[str, str]:
    return {"HOME": str(directory), "PATH": "/usr/bin:/bin", "LITELLM_LOCAL_MODEL_COST_MAP": "True"}


def inspect_installations(bins: dict[str, Path], wheel: Path, work: Path, version: int = 1) -> dict:
    inspect = runpy.run_path(str(HERE.parent / "transfer/run.py"))["INSPECT"]
    pins = json.loads((HERE / f"build-v{version}.json").read_bytes())
    roots = set()
    for role in ROLES:
        home = work / role
        prefix, info = json.loads(
            subprocess.check_output(
                [bins[role], "-IB", "-c", inspect, wheel],
                input=json.dumps(pins["verification"]).encode(),
                cwd=home,
                env=environment(home),
                timeout=30,
            )
        )
        if prefix in roots:
            raise ValueError("Use three separate installations")
        roots.add(prefix)
        if info != pins["installed"]:
            raise ValueError(f"Unexpected {role} runtime inventory")
    return pins


def run(bins: dict[str, Path], wheel: Path, work: Path, version: int = 1) -> dict:
    for role in ROLES:
        (work / role).mkdir(mode=0o700)
    pins = inspect_installations(bins, wheel, work, version)
    publisher = work / "source"
    pin = subprocess.check_output(
        [bins["source"], "-IB", ACTOR, "enroll"],
        cwd=publisher,
        env=environment(publisher),
        timeout=30,
        text=True,
    ).strip()
    rows = []
    for alias, stage, grant, width, *_ in PLAN:
        home = work / alias
        local = dict(alias=alias, grant=grant, pin=pin, private=width)
        (home / "local.json").write_text(json.dumps(local))
        result = home / "result.json"
        result.unlink(missing_ok=True)
        with subprocess.Popen(
            [bins["source"], "-IB", ACTOR, "source", alias, stage, grant],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            cwd=publisher,
            env=environment(publisher),
        ) as source:
            try:
                if source.stdin is None or source.stdout is None:
                    raise RuntimeError("Missing publisher pipes")
                subprocess.run(
                    [bins[alias], "-IB", ACTOR, "recipient"],
                    stdin=source.stdout,
                    stdout=source.stdin,
                    cwd=home,
                    env=environment(home),
                    check=True,
                    timeout=90,
                )
                source.stdin.close()
                if source.wait(timeout=10):
                    raise ValueError("Publisher failed")
            finally:
                if source.poll() is None:
                    source.kill()
        rows.append(dict(reader=alias, stage=stage, **json.loads(result.read_bytes())))
    if rows != expected():
        raise ValueError("Unexpected cross-recipient decisions or restart behavior")
    return dict(
        schema="librsi.recipients/v1",
        wheel=pins["verification"]["wheel_sha256"],
        installations=len(ROLES),
        operators=1,
        basis="generated",
        field_effect="unmeasured",
        rows=rows,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for option in (*ROLES, "wheel"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--version", type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    bins = {role: getattr(args, role).absolute() for role in ROLES}
    with tempfile.TemporaryDirectory() as tmp:
        receipt = run(bins, args.wheel.absolute(), Path(tmp), args.version)
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
