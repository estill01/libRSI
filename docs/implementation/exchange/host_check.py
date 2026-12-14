"""Exercise the extra server kit in isolated Python environments on Linux."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.error import URLError

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_INSPECT = """
import json, sys, platform, re
from importlib import metadata
seen = {}
total = 0
for dist in metadata.distributions():
    name = re.sub(r"[-_.]+", "-", dist.name.lower())
    if name == 'pip':
        continue
    assert name not in seen, name
    seen[name] = dist.version
    for file in dist.files:
        if file.suffix not in {".pyc", ".pyo"} and file.locate().is_file():
            total += file.locate().stat().st_size
print(json.dumps(dict(python=platform.python_version(),packages=seen,installed_bytes=total)))
"""


def fetch(url: str) -> bytes:
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=5) as r:
        if r.status != 200 or r.geturl() != url:
            raise ValueError("Unexpected response")
        return r.read()


class Kit:
    def __init__(self, path: Path):
        self.application = path / "librsi-exchange.pyz"
        self.requirements = dict(
            line.split()[0].split("==", 1)
            for line in (path / "requirements.txt").read_text().splitlines()
            if line and not line.startswith(" ")
        )

    def control(self, python: Path, *argv: object) -> Any:
        command = [str(python), "-IB", str(self.application), *map(str, argv)]
        return json.loads(subprocess.check_output(command, timeout=25))

    @contextmanager
    def server(self, python: Path, store: Path):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = str(listener.getsockname()[1])
        origin = "http://127.0.0.1:" + port
        cmd = [str(python), "-IB", str(self.application), "serve", str(store), "--port", port]
        with subprocess.Popen(cmd) as process:
            try:
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    try:
                        status = json.loads(fetch(origin + "/ready"))
                    except URLError:
                        try:
                            process.wait(timeout=0.05)
                        except subprocess.TimeoutExpired:
                            continue
                        raise RuntimeError("Server exited before readiness") from None
                    if status != {"ok": True} or process.poll() is not None:
                        raise RuntimeError("Unexpected readiness")
                    break
                else:
                    raise TimeoutError("Server startup")
                yield origin
            finally:
                process.terminate()
                process.wait(timeout=15)

    def run(self, python: Path, path: Path) -> dict[str, Any]:
        info: dict[str, Any] = json.loads(
            subprocess.check_output([str(python), "-IB", "-c", _INSPECT])
        )
        if info["packages"] != self.requirements:
            raise ValueError("Use a fresh environment with just the server requirements")
        store = path / "fixture.sqlite"
        backup = path / "restore.sqlite"
        created = self.control(python, "demo", store)
        if not created["sample"]:
            raise ValueError("Expected an isolated example")
        with self.server(python, store) as origin:
            if json.loads(fetch(origin + "/health")) != {"ok": True}:
                raise ValueError("Liveness")
            for member in ("index.html", "app.js", "app.css"):
                url = origin + "/" + (member if member != "index.html" else "")
                if fetch(url) != (ROOT / "src/librsi/exchange/static" / member).read_bytes():
                    raise ValueError(f"Different browser file {member}")
            menu = json.loads(fetch(origin + "/v1/packages"))
            if menu["total"] != 10:
                raise ValueError("Registry count")
            urls = [origin + "/v1/packages/" + row["root"] for row in menu["items"]]
            if len(set(urls)) != 10:
                raise ValueError("Missing releases")
            with ThreadPoolExecutor(max_workers=4) as readers:
                rows = list(readers.map(fetch, urls))
            if any(
                json.loads(row)["root"] != url.split("/")[-1]
                for row, url in zip(rows, urls, strict=True)
            ):
                raise ValueError("Unexpected release")
            self.control(python, "backup", store, backup)
            head = self.control(python, "verify-log", store)["head"]
        if self.control(python, "info", backup) != created:
            raise ValueError("Backup registry identity")
        if self.control(python, "verify-log", backup, "--expected", head) != {"head": head}:
            raise ValueError("Unexpected restored history")
        with self.server(python, backup) as restored:
            if json.loads(fetch(restored + "/v1/packages")) != menu:
                raise ValueError("Restored menu differs")
        return dict(**info, releases=len(rows), readers=4, assets=3, restored=True)

    def browser(self, python: Path, chromium: Path) -> dict[str, Any]:
        """Keep all existing browser assertions and use the actual kit commands."""
        spec = importlib.util.spec_from_file_location(
            "kit_browser", ROOT / "tests/exchange_browser.py"
        )
        if not spec or not spec.loader:
            raise ValueError("Missing browser checks")
        test: Any = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(test)
        test.control, test.server = self.control, self.server
        args = argparse.Namespace(runtime=python, chromium=str(chromium), screens=None)
        with tempfile.TemporaryDirectory() as folder:
            return test.verify(args, Path(folder))


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable assertions for checks")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("interpreters", type=Path, nargs="+")
    parser.add_argument("--chromium", type=Path, help="Also repeat browser checks on first Python")
    args = parser.parse_args()
    kit = Kit(args.kit)
    measurements = []
    for runtime in args.interpreters:
        with tempfile.TemporaryDirectory() as root:
            measurements.append(kit.run(runtime, Path(root)))
    output = dict(
        measurements=measurements,
        archive_bytes=kit.application.stat().st_size,
        archive=hashlib.sha256(kit.application.read_bytes()).hexdigest(),
        requirements=hashlib.sha256((args.kit / "requirements.txt").read_bytes()).hexdigest(),
        browser=kit.browser(args.interpreters[0], args.chromium) if args.chromium else None,
    )
    print(json.dumps(output, sort_keys=True, indent=2))
