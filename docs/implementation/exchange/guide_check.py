"""Run the published snippets against the requested distribution without repository imports."""

from __future__ import annotations

import json
import os
import re
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

py = sys.executable
project = Path(__file__).resolve().parents[3]


def blocks(root: Path, file: str, lang: str) -> list[str]:
    document = (project / file).read_bytes()
    if (root / file).read_bytes() != document:
        raise ValueError("Only run the reviewed examples shipped with this checkout")
    return re.findall("```" + lang + r"\n(.*?)```", document.decode(), re.S)


def run(code):
    return subprocess.run(
        [py, "-I", "-c", code], capture_output=True, text=True, timeout=30, check=True
    ).stdout.strip()


def cli(line):
    args = shlex.split(line.split(" > ")[0])
    assert args[:3] == ["python", "-m", "librsi.exchange"]
    result = subprocess.check_output([py, "-IB", *args[1:]])
    if " > " in line:
        Path(line.split(" > ")[1]).write_bytes(result)
    return json.loads(result)


def server(cmd, snippet):
    args = cmd.split()
    assert args[:4] == ["python", "-m", "librsi.exchange", "serve"]
    with socket.socket() as guard:
        guard.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        guard.bind(("127.0.0.1", 8700))
    with subprocess.Popen([py, "-IB", *args[1:]]) as proc:
        try:
            for _ in range(200):
                if proc.poll() is not None:
                    raise ValueError("server stopped")
                try:
                    with urllib.request.urlopen("http://127.0.0.1:8700/ready", timeout=0.2) as r:
                        if json.load(r) == {"ok": True}:
                            break
                except OSError:
                    time.sleep(0.05)
            else:
                raise TimeoutError
            return run(snippet)
        finally:
            proc.terminate()
            proc.wait(timeout=15)


def check(root: Path) -> None:
    usr = "docs/exchange.md"
    init, serve = blocks(root, usr, "bash")[1].strip().splitlines()
    assert cli(init)["sample"]
    print("Demo", server(serve, blocks(root, usr, "python")[0]))
    op = "docs/exchange-operations.md"
    startup, public, service, backup = blocks(root, op, "bash")
    *prepare, serve = startup.strip().splitlines()
    for line in prepare[2:]:
        cli(line)
    print("Private", server(serve, blocks(root, op, "python")[0]))
    keys, events, live, _, copy = [cli(line) for line in backup.splitlines()]
    assert len(keys) == 3 and len(events) == 4 and live == copy
    print("Restore checks", len(keys), len(events), live == copy)
    assert cli(public.splitlines()[0])["visibility"] == "public"
    print("Separate public origin prepared")


if __name__ == "__main__":
    if not sys.flags.isolated or not __debug__:
        raise ValueError("Use isolated Python with assertions enabled")
    target = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as directory:
        os.chdir(directory)
        check(target)
