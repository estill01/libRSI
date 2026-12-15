"""Verify the frozen audit snapshot, then reconcile the published evidence offline."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).absolute().parents[3]
AUDIT = "docs/implementation/audit"
MANIFEST = f"{AUDIT}/qualification.sha256"
EXCLUDED = {MANIFEST, f"{AUDIT}/verify_release.py"}
PIN = "1297bcfe836255891a8c8262dfdc367a64f42fa09b3b9fc4d5961123dc43c3e9"
type Row = dict[str, Any]


def require(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def safe(name: str) -> None:
    for part in name.split("/"):
        require(
            re.fullmatch(r"[a-zA-Z0-9_.-]+", part)
            and not part.endswith(".")
            and part.lower() != ".git"
            and not re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", part),
            f"unsafe path {name!r}",
        )


def regular(root: Path, name: str) -> Path:
    """Inspect every component before opening a file, including the manifest itself."""
    safe(name)
    path = root
    try:
        for part in name.split("/"):
            require(stat.S_ISDIR(path.lstat().st_mode), f"unsafe parent of {name}")
            path /= part
        require(stat.S_ISREG(path.lstat().st_mode), f"not a regular file {name}")
    except FileNotFoundError as exc:
        raise ValueError(f"missing file {name}") from exc
    return path


def parse_index(raw: bytes) -> dict[str, str]:
    """Read NUL-delimited stage-zero regular files from git ls-files --stage."""
    require(raw.endswith(b"\0"), "empty or incomplete Git inventory")
    result = {}
    for entry in raw[:-1].decode("ascii").split("\0"):
        mode, _, name = entry.partition("\t")
        info = re.fullmatch(r"100(?:644|755) ([a-f0-9]{40}|[a-f0-9]{64}) 0", mode)
        if not info:
            raise ValueError(f"unmerged or unsupported Git entry {name!r}")
        safe(name)
        require(name not in result, f"duplicate index path {name}")
        result[name] = info[1]
    return {name: oid for name, oid in result.items() if name not in EXCLUDED}


def git_index(root: Path) -> dict[str, str] | None:
    try:
        mode = (root / ".git").lstat().st_mode
    except FileNotFoundError:
        return None
    require(stat.S_ISDIR(mode) or stat.S_ISREG(mode), "unsafe Git marker")
    raw = subprocess.check_output(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "ls-files", "--stage", "-z"],
        cwd=root,
        stdin=subprocess.DEVNULL,
        env={
            **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ALLOW_PROTOCOL": "",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_TERMINAL_PROMPT": "0",
        },
    )
    return parse_index(raw)


def digest(root: Path, name: str, oid: str | None) -> str:
    data = regular(root, name).read_bytes()
    if oid is not None:
        # Bind the bytes actually read to the staged Git blob as well as SHA-256.
        blob = hashlib.new("sha1" if len(oid) == 40 else "sha256", usedforsecurity=False)
        blob.update(f"blob {len(data)}\0".encode("ascii"))
        blob.update(data)
        require(blob.hexdigest() == oid, f"working file differs from index {name}")
    return hashlib.sha256(data).hexdigest()


def parse_manifest(raw: bytes) -> dict[str, str]:
    require(raw.endswith(b"\n"), "empty or incomplete manifest")
    entries: dict[str, str] = {}
    seen = set()
    for line in raw[:-1].decode("ascii").split("\n"):
        value, _, name = line.partition("  ")
        require(re.fullmatch("[0-9a-f]{64}", value), "malformed manifest digest")
        safe(name)
        require(name not in EXCLUDED, f"reserved path {name}")
        require(name.lower() not in seen, f"duplicate manifest path {name}")
        entries[name] = value
        seen.add(name.lower())
    require(list(entries) == sorted(entries), "unsorted manifest")
    return entries


def generate(root: Path) -> bytes:
    """Produce a proposal from the staged inventory only on explicit request."""
    index = git_index(root)
    if not index:
        raise ValueError("manifest generation requires a populated Git index")
    raw = "".join(f"{digest(root, name, index[name])}  {name}\n" for name in sorted(index)).encode(
        "ascii"
    )
    parse_manifest(raw)
    return raw


def verify_hashes(root: Path) -> Row:
    require(re.fullmatch("[0-9a-f]{64}", PIN), "this snapshot has no reviewed manifest pin")
    raw = regular(root, MANIFEST).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PIN, "unreviewed qualification manifest")
    entries = parse_manifest(raw)
    index = git_index(root)
    if index is not None:
        changed = entries.keys() ^ index.keys()
        require(not changed, f"Git inventory differs at {sorted(changed)[:5]}")
    for name, expected in entries.items():
        actual = digest(root, name, index[name] if index is not None else None)
        require(actual == expected, f"changed file {name}")
    return dict(manifest_sha256=PIN, files=len(entries), checked_git_index=index is not None)


def helper(root: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, root / AUDIT / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify(root: Path, key: str | None = None) -> Row:
    """Import audit code only after checking the complete inventory."""
    result = verify_hashes(root)
    plan = helper(root, "plan")
    data = plan.compile_plan(complete=True)
    for name, rendered in plan.render(data).items():
        path = regular(root, f"{AUDIT}/{name}")
        require(path.read_bytes() == rendered.encode("utf-8"), f"stale audit view {name}")
    execution = helper(root, "execution")
    index = execution.reconcile(data)
    candidate = helper(root, "candidate")
    build = candidate.reviewed(candidate.LATEST)
    require(build["revision"] == data["installed"]["candidate"], "different candidate revision")
    # The build must still describe the source and all distributed input
    # bytes at the later review. Historical builds need not match this one.
    entries = parse_manifest(regular(root, MANIFEST).read_bytes())
    published = build["inputs"]
    require(
        all(entries.get(name) == value for name, value in published.items()), "changed build input"
    )
    require(
        {name for name in entries if name.startswith("src/librsi/")}
        == {name for name in published if name.startswith("src/librsi/")},
        "different runtime inventory",
    )
    current = [row for row in data["installed"]["reports"] if row["revision"] == build["revision"]]
    require(current and all(not row["changes"] for row in current), "changed installed checks")
    result.update(
        matching_build_inputs=len(published),
        execution=index["summary"],
        verdicts=data["counts"],
        candidate=build["revision"],
        artifacts=build["artifacts"],
    )
    if key is not None:
        require(key in data["items"], f"unknown criterion {key!r}")
        result["trace"] = execution.trace(data, index, key)
    return result


def main() -> None:
    if not sys.flags.isolated or not sys.dont_write_bytecode or not __debug__:
        sys.exit("use python -IB with assertions enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--id", help="include the execution trace for one criterion")
    group.add_argument("--print-manifest", action="store_true", help="print a proposal for review")
    args = cli.parse_args()
    try:
        if args.print_manifest:
            sys.stdout.buffer.write(generate(ROOT))
        else:
            print(json.dumps(verify(ROOT, args.id), sort_keys=True, indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"snapshot check failed: {exc}")


if __name__ == "__main__":
    main()
