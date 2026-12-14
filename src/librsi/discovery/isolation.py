"""Opt-in Linux host for disposable, filesystem-free, single-process Python calls."""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..identity import FrozenMap, canonical_json, freeze, thaw

_WORKER = Path(__file__).with_name("_worker.py")


class IsolationUnavailable(RuntimeError):
    """Execution requires a working kernel-enforced host boundary."""


class CandidateFailure(RuntimeError):
    """A candidate produced no valid, bounded JSON observation."""


def _runtime() -> FrozenMap:
    with open(sys.executable, "rb") as executable:
        runtime = hashlib.file_digest(executable, "sha256").hexdigest()
    return FrozenMap(
        {
            "python": sys.version,
            "executable": runtime,
            "bootstrap": hashlib.sha256(_WORKER.read_bytes()).hexdigest(),
            "boundary": "linux-seccomp-allowlist-v1",
        }
    )


@dataclass(frozen=True)
class IsolatedPython:
    """No-network, no-filesystem runner. Inputs and returned data remain untrusted.

    Only the interpreter, its pinned bootstrap and already-loaded stdlib modules
    are available. No project import paths or dynamic package installation.
    """

    timeout: float = 2
    memory_mb: int = 128
    output_bytes: int = 65536
    dependencies: FrozenMap | None = None

    def __post_init__(self) -> None:
        if type(self.timeout) not in (int, float) or not 0 < self.timeout <= 300:
            raise ValueError("supply a bounded deadline in seconds")
        if type(self.memory_mb) is not int or not 32 <= self.memory_mb <= 2048:
            raise ValueError("supply 32 to 2048 MiB of address space")
        if type(self.output_bytes) is not int or not 1 <= self.output_bytes <= 1048576:
            raise ValueError("limit output to at most 1 MiB")
        object.__setattr__(
            self,
            "dependencies",
            _runtime() if self.dependencies is None else FrozenMap(self.dependencies),
        )

    def available(self) -> bool:
        """Probe enforcement in a disposable worker, never during preview."""
        try:
            return self.run("def main(value): return value", 1) == 1
        except (IsolationUnavailable, CandidateFailure, TimeoutError):
            return False

    def run(
        self,
        source: str,
        payload: Any,
        *,
        entry: str = "main",
        cancel: threading.Event | None = None,
    ) -> Any:
        if sys.platform != "linux" or self.dependencies != _runtime():
            raise IsolationUnavailable("unavailable or changed isolated runtime")
        if not isinstance(source, str) or not isinstance(entry, str) or not entry.isidentifier():
            raise ValueError("supply Python source and a function name")
        encoded = canonical_json({"entry": entry, "source": source, "payload": payload}).encode()
        if len(encoded) > 1048576:
            raise ValueError("request exceeds 1 MiB")
        if cancel is not None and cancel.is_set():
            raise CandidateFailure("cancelled before execution")
        command = [
            sys.executable,
            "-I",
            "-S",
            "-B",
            str(_WORKER),
            str(self.memory_mb * 1024 * 1024),
            str(math.ceil(self.timeout) + 1),
            str(self.output_bytes),
        ]
        with (
            tempfile.TemporaryDirectory(prefix="librsi-isolated-") as work,
            tempfile.TemporaryFile(dir=work) as output,
        ):
            deadline = time.monotonic() + self.timeout
            try:
                job = subprocess.Popen(
                    command,
                    stdin=subprocess.PIPE,
                    stdout=output,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                    close_fds=True,
                    cwd=work,
                    env={},
                )
            except OSError as exc:
                raise IsolationUnavailable("cannot start isolated interpreter") from exc
            try:
                data: bytes | None = encoded
                while True:
                    if cancel is not None and cancel.is_set():
                        raise CandidateFailure("isolated execution cancelled")
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise TimeoutError("isolated execution deadline reached")
                    try:
                        job.communicate(
                            data, timeout=min(left, 0.05) if cancel is not None else left
                        )
                        break
                    except subprocess.TimeoutExpired:
                        data = None
            finally:
                if job.poll() is None:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(job.pid, signal.SIGKILL)
                job.wait()
                if job.stdin is not None:
                    job.stdin.close()
            if job.returncode == 77:
                raise IsolationUnavailable("kernel-enforced isolation unavailable")
            if job.returncode != 0:
                raise CandidateFailure("execution failed or exceeded resource bounds")
            output.seek(0)
            try:
                return thaw(freeze(json.loads(output.read(self.output_bytes))))
            except (ValueError, RecursionError) as exc:
                raise CandidateFailure("invalid JSON result") from exc
