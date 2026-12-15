"""Exercise a locally built Exchange wheel, source distribution and temporary server kit.

Run from a trusted checkout on Linux with an offline uv cache, Playwright, Chromium and
systemd-analyze. Use an isolated driver with assertions enabled. For example,

    python3 -IB docs/implementation/audit/verify_exchange_runtime.py dist \
        /path/to/python3.12 /path/to/python3.13 /path/to/python3.14 \
        --cache-dir .venv/.cache/uv --chromium /usr/bin/chromium

The first interpreter gets a fresh wheel install with the full server extra. Each
interpreter also gets an independent environment with just the 14 locked web packages.
The temporary zip application is built from this wheel. The earlier sealed bundle and
its evidence are never modified. No daemon starts via systemd. Browsing, service backup
and recovery are confined to disposable loopback registries. stdout is a JSON receipt.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import runpy
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import zipfile
from collections.abc import Iterator
from contextlib import chdir, contextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
EXCHANGE = ROOT / "docs/implementation/exchange"
BROWSER = ROOT / "tests/exchange_browser.py"
USER = "docs/exchange.md"
OPERATOR = "docs/exchange-operations.md"
UNIT = "deploy/exchange/librsi-exchange.service"
EXAMPLE = "examples/recipient_study.py"
LOOPBACK = "127.0.0.1"
VERSIONS = ("3.12", "3.13", "3.14")


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args: str | Path, timeout: int = 30) -> str:
    """Bound each command and its child processes, including the browser and test servers."""
    with subprocess.Popen(
        args, stdout=subprocess.PIPE, text=True, start_new_session=True
    ) as process:
        try:
            output, _ = process.communicate(timeout=timeout)
        except BaseException:
            os.killpg(process.pid, signal.SIGKILL)
            raise
        if process.returncode:
            raise RuntimeError(f"{args[0]} exited with {process.returncode}")
        return output.strip()


def prepare(wheel: Path, sdist: Path, kit: Path) -> dict[str, str]:
    """Pair the wheel with its source payload and the reviewed documentation."""
    host = runpy.run_path(str(EXCHANGE / "host.py"))
    inputs = ("uv.lock", "pyproject.toml", USER, OPERATOR, UNIT, EXAMPLE, "LICENSE")
    prefix = sdist.name.removesuffix(".tar.gz") + "/"
    with zipfile.ZipFile(wheel) as archive, tarfile.open(sdist) as source:
        assert len(archive.namelist()) == len(set(archive.namelist()))
        members = {n: archive.read(n) for n in archive.namelist() if n.startswith("librsi/")}
        (license_file,) = [
            n for n in archive.namelist() if n.endswith(".dist-info/licenses/LICENSE")
        ]
        assert archive.read(license_file) == (ROOT / "LICENSE").read_bytes()
        expected = {"src/" + k: v for k, v in members.items()}
        exchange = {
            name: body for name, body in expected.items() if name.startswith("src/librsi/exchange/")
        }
        assert exchange == {
            p.relative_to(ROOT).as_posix(): p.read_bytes()
            for p in (ROOT / "src/librsi/exchange").rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        }, "Installed Exchange sources differ from the checkout"
        expected.update({name: (ROOT / name).read_bytes() for name in inputs})
        for item in source:
            name = item.name.removeprefix(prefix)
            if item.isdir() or not (name.startswith("src/librsi/") or name in inputs):
                continue
            assert item.isfile() and item.name.startswith(prefix) and name in expected, name
            stream = source.extractfile(item)
            assert stream is not None
            with stream:
                assert stream.read() == expected.pop(name), name
        assert not expected, tuple(expected)

    # Reuse the reviewed launcher and dependency export, without substituting a new
    # wheel hash into the historical host.package() verifier.
    kit.mkdir()
    requirements = host["dependencies"]()
    (kit / "requirements.txt").write_bytes(requirements)
    members.update({"__main__.py": host["MAIN"], "LICENSE": (ROOT / "LICENSE").read_bytes()})
    application = kit / "librsi-exchange.pyz"
    with zipfile.ZipFile(application, "w") as target:
        for name, body in sorted(members.items()):
            member = zipfile.ZipInfo(name, (2026, 12, 13, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            target.writestr(member, body, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(application) as built:
        assert {name: built.read(name) for name in built.namelist()} == members
    return dict(
        line.split()[0].split("==", 1)
        for line in requirements.decode().splitlines()
        if line and not line.startswith(" ")
    )


def environment(
    python: Path, destination: Path, pins: dict[str, str], wheel: Path | None = None
) -> Path:
    """Install from the project lock using only copies of cached wheels."""
    os.environ["UV_PROJECT_ENVIRONMENT"] = str(destination)
    options = ("--quiet", "--offline", "--no-python-downloads", "--no-build", "--link-mode", "copy")
    excluded = []
    if wheel is None:
        locked = tomllib.loads(Path("uv.lock").read_text())["package"]
        excluded = sorted({p["name"] for p in locked} - pins.keys())
    run(
        "uv",
        "sync",
        *options,
        "--frozen",
        "--no-install-project",
        "--no-dev",
        "--extra",
        "server",
        "--python",
        python,
        *("--no-install-package=" + name for name in excluded),
        timeout=120,
    )
    runtime = destination / "bin/python"
    if wheel:
        run("uv", "pip", "install", *options, "--python", runtime, "--no-deps", wheel)
    run("uv", "pip", "check", "--quiet", "--offline", "--python", runtime)
    return runtime


_INSPECT = """
import json, platform, sys, zipfile
from importlib import metadata
from pathlib import Path
import librsi
root = Path(librsi.__file__).resolve().parent.parent
assert root.is_relative_to(Path(sys.prefix).resolve())
with zipfile.ZipFile(sys.argv[1]) as wheel:
    members = [n for n in wheel.namelist() if n.startswith("librsi/")]
    assert all((root / n).read_bytes() == wheel.read(n) for n in members)
print(json.dumps(dict(
    python=platform.python_version(), version=metadata.version('librsi'),
    packages=len(list(metadata.distributions())), installed_files=len(members),
    server={name: metadata.version(name) for name in sys.argv[2:]},
)))
"""

# Supply the host context required by the FollowUp excerpt from the shipped example.
# Only two tiny, generated eight-group cohorts are scored. No trial is authorized.
_SETUP = """
import runpy
from dataclasses import replace
from pathlib import Path
from librsi.exchange.recipient import Agent, Alternative, Candidate, Policy
ex = runpy.run_path('examples/recipient_study.py')
project = ex['PROJECTS'][0]
path = Path('recipient.sqlite')
source, root = ex['publish'](Path('.'), False, ex['Design'](8, 16, 'guide-'))
host = ex['register'](path, project)
agent = Agent(path, profile=project.name, clock=lambda: ex['NOW'])
profile = replace(ex['PROFILE'], min_groups=8)
policy = Policy(destination=source.identity().registry.destination,
                expires_at=ex['NOW']+300, max_cost_usd=60, max_screens=4)
rows = ex['pairs'](ex['tickets']('guide-local', 0.95, 8), 'keyword')
alternative = Alternative(method='keyword', workload=profile.workload, evidence=ex['evidence'](rows))
def current(refine=False):
    k = ex['rule'](root, context=refine)
    facts = {'format': ex['Fact'](value=2, unit='version', definition='intake-v1',
                                  revision='v1', status='observed')}
    return Candidate(knowledge=k, expected_root=k.root, facts=facts, success_probability=0.75)
refined_root = current(True).expected_root
"""
_FOLLOW = """
second = agent.screen(source, host, profile, study_id=hold.study_id,
                      candidates=[current(True)], **slate)
assert agent.history() == {'routing-v1': first, 'routing-v2': second}
print(first.action, second.action)
"""


def blocks(file: str, lang: str) -> list[str]:
    fence = "```"
    return re.findall(fence + lang + r"\n(.*?)\n" + fence, (ROOT / file).read_text(), re.S)


def arguments(line: str) -> list[str]:
    command = shlex.split(line)
    assert command[:3] == ["python", "-m", "librsi.exchange"]
    return command[3:]


def fetch(port: int, path: str, expected: int = 200) -> Any:
    connection = http.client.HTTPConnection(LOOPBACK, port, timeout=3)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        assert response.status == expected, (path, response.status)
        return json.load(response)
    finally:
        connection.close()


@contextmanager
def serving(python: Path, line: str) -> Iterator[int]:
    args = arguments(line)
    assert args[0] == "serve" and args[2:] in ([], ["--port", "8701"])
    with socket.socket() as guard:
        guard.bind((LOOPBACK, 0))
        port = guard.getsockname()[1]
    cmd = [
        str(python),
        "-IB",
        "-m",
        "librsi.exchange",
        *args[:2],
        "--host",
        LOOPBACK,
        "--port",
        str(port),
    ]
    with subprocess.Popen(cmd) as process:
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    assert fetch(port, "/ready") == {"ok": True}
                    break
                except ConnectionRefusedError:
                    time.sleep(0.05)
            else:
                raise RuntimeError("Exchange did not become ready")
            assert fetch(port, "/health") == {"ok": True}
            yield port
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                raise


def guides(python: Path) -> dict[str, Any]:
    """Use the reviewed snippets with temporary ports and local-only operator commands."""

    def cli(line: str) -> Any:
        operation, _, output = line.partition(" > ")
        result = run(python, "-IB", "-m", "librsi.exchange", *arguments(operation))
        if output:
            assert output == "team/identity.json"
            Path(output).write_text(result)
        return json.loads(result)

    def client(port: int, code: str) -> str:
        assert code.count("127.0.0.1:8700") == 1
        return run(python, "-IB", "-c", code.replace("127.0.0.1:8700", f"{LOOPBACK}:{port}"))

    demo, serve = blocks(USER, "bash")[1].splitlines()
    scripts = blocks(USER, "python")
    (shortlist,) = [s for s in scripts if s.startswith("from librsi.exchange import Client,")]
    (reserve,) = [
        s for s in scripts if s.startswith("from librsi.exchange.recipient import FollowUp")
    ]
    assert cli(demo)["sample"]
    with serving(python, serve) as port:
        selection = client(port, shortlist)
        assert selection.startswith("rerank ")
    Path("examples").mkdir()
    shutil.copyfile(ROOT / EXAMPLE, EXAMPLE)
    reservations = run(python, "-IB", "-c", _SETUP + reserve + "\n" + _FOLLOW)

    startup, public, unit, backup = blocks(OPERATOR, "bash")
    (who,) = blocks(OPERATOR, "python")
    mask, mkdir, *prepare, launch = startup.splitlines()
    assert (mask, mkdir) == ("umask 077", "mkdir -p team")
    Path("team").mkdir(mode=0o700)
    created, identity, *grants = map(cli, prepare)
    assert created == identity and identity["visibility"] == "private"
    assert len(grants) == 3 and all(Path(g["file"]).stat().st_mode & 0o777 == 0o600 for g in grants)
    with serving(python, launch) as port:
        fetch(port, "/v1/packages", 401)
        private = client(port, who)
        assert private == "Application research 0"
        keys, events, live, saved, copy = map(cli, backup.splitlines())
        assert len(keys) == 3 and len(events) == 4 and live == copy == {"head": events[-1]["root"]}
    snapshot = saved["backup"]
    assert cli("python -m librsi.exchange info " + snapshot) == identity
    with serving(python, "python -m librsi.exchange serve " + snapshot) as port:
        fetch(port, "/v1/packages", 401)
        assert client(port, who) == private
    create, launch = public.splitlines()
    separate = cli(create)
    assert separate["visibility"] == "public" and separate["id"] != identity["id"]
    with serving(python, launch) as port:
        assert fetch(port, "/v1/packages")["total"] == 0
    assert unit.splitlines()[0] == "systemd-analyze verify " + UNIT
    run(
        "systemd-analyze",
        "--user",
        "--man=no",
        "--generators=no",
        "--recursive-errors=no",
        "verify",
        ROOT / UNIT,
    )
    return dict(
        shortlist=selection,
        followup=reservations,
        private=private,
        keys=len(keys),
        events=len(events),
        private_restored=True,
        anonymous_private_denied=True,
        public_empty=True,
        unit="systemd-analyze verify in user mode, syntax only",
    )


def browser(runtime: Path, chromium: Path) -> dict[str, Any]:
    """Run the repository's unmodified browser flow, restricted to IPv4 loopback."""
    launcher = Path.cwd() / "local-chromium"
    launcher.write_text(
        "#!/bin/sh\nexec "
        + shlex.quote(str(chromium))
        + " --disable-background-networking --disable-component-update --disable-sync"
        ' --no-first-run --host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"'
        ' --proxy-server=http://127.0.0.1:9 --proxy-bypass-list=127.0.0.1 "$@"\n'
    )
    launcher.chmod(0o700)
    result = json.loads(
        run(
            sys.executable,
            "-IB",
            BROWSER,
            "--runtime",
            runtime,
            "--chromium",
            launcher,
            "--screens",
            "screens",
            timeout=120,
        )
    )
    assert result["engine"] == "Chromium" and result["errors"] == []
    screens = sorted(Path("screens").glob("*.png"))
    expected = {
        "01-registry": 1440,
        "02-fit": 1440,
        "03-contrary": 1440,
        "04-phone": 390,
        "05-review": 1360,
    }
    assert {s.stem for s in screens} == set(expected)
    result["screens"] = {}
    for screen in screens:
        with screen.open("rb") as image:
            header = image.read(24)
        assert header.startswith(b"\x89PNG\r\n\x1a\n") and header[12:16] == b"IHDR"
        width, height = struct.unpack(">II", header[16:])
        assert width == expected[screen.stem] and height >= 844
        result["screens"][screen.stem] = [width, height]
    result["version"] = run(chromium, "--version")
    result["playwright"] = run(
        sys.executable,
        "-IB",
        "-c",
        "from importlib.metadata import version; print(version('playwright'))",
    )
    return result


def verify(dist: Path, interpreters: list[Path], chromium: Path) -> dict[str, Any]:
    (wheel,) = dist.glob("librsi-*-py3-none-any.whl")
    (sdist,) = dist.glob("librsi-*.tar.gz")
    check = EXCHANGE / "host_check.py"
    inputs = (
        ROOT / UNIT,
        ROOT / USER,
        ROOT / OPERATOR,
        ROOT / EXAMPLE,
        ROOT / "uv.lock",
        ROOT / "pyproject.toml",
        EXCHANGE / "host.py",
        check,
        BROWSER,
        Path(__file__).resolve(),
    )
    digests = {p: sha(p) for p in (*inputs, wheel, sdist)}
    work = Path.cwd()
    kit = work / "kit"
    pins = prepare(wheel, sdist, kit)
    assert len(pins) == 14
    for name in ("uv.lock", "pyproject.toml"):
        shutil.copyfile(ROOT / name, name)
    installed = environment(interpreters[0], work / "installed", pins, wheel)
    info = json.loads(run(installed, "-IB", "-c", _INSPECT, wheel, *pins))
    assert info["python"].startswith(VERSIONS[0] + ".") and info["server"] == pins
    guide = guides(installed)
    web = browser(installed, chromium)
    runtimes = [
        environment(python, work / version, pins)
        for python, version in zip(interpreters, VERSIONS, strict=True)
    ]
    server = json.loads(run(sys.executable, "-IB", check, kit, *runtimes, timeout=150))
    for row, version in zip(server["measurements"], VERSIONS, strict=True):
        assert row["python"].startswith(version + ".") and row["packages"] == pins
        assert row["restored"] and (row["releases"], row["readers"], row["assets"]) == (10, 4, 3)
    assert server["archive"] == sha(kit / "librsi-exchange.pyz")
    assert server["requirements"] == sha(kit / "requirements.txt")
    assert all(sha(p) == digest for p, digest in digests.items()), "Inputs changed during the run"
    return dict(
        sha256={
            wheel.name: digests[wheel],
            sdist.name: digests[sdist],
            **{str(p.relative_to(ROOT)): digests[p] for p in inputs},
        },
        uv=run("uv", "--version"),
        systemd=run("systemd-analyze", "--version").splitlines()[0],
        installed=info,
        guides=guide,
        browser=web,
        temporary_kit=server,
        scope="Synthetic loopback checks only. No daemon installation or public deployment.",
    )


def main() -> None:
    if not sys.flags.isolated or not __debug__:
        sys.exit("Use python3 -IB with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    parser.add_argument("interpreters", type=Path, nargs=3, metavar="PYTHON")
    parser.add_argument("--chromium", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    args = parser.parse_args()
    dist = args.dist.resolve(strict=True)
    chromium = args.chromium.absolute()
    interpreters = [p.absolute() for p in args.interpreters]
    cache = args.cache_dir.resolve(strict=True)
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="librsi-exchange-") as tmp, chdir(tmp):
        path = os.environ["PATH"]
        os.environ.clear()
        os.environ.update(
            PATH=path,
            HOME=tmp,
            XDG_RUNTIME_DIR=tmp,
            TMPDIR=tmp,
            TZ="UTC",
            LANG="C.UTF-8",
            UV_CACHE_DIR=str(cache),
            UV_OFFLINE="1",
            UV_PYTHON_DOWNLOADS="never",
            LITELLM_LOCAL_MODEL_COST_MAP="True",
        )
        print(json.dumps(verify(dist, interpreters, chromium), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
