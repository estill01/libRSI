"""Single-use CPython worker invoked with -I -S. No libRSI or project imports."""

from __future__ import annotations

import ctypes
import errno
import json
import math
import os
import resource
import socket
import sys
from typing import Any

# Only anonymous memory, signal return/handling, time, entropy, synchronization,
# exit and output to the inherited descriptors survive. No process creation,
# executable replacement, filesystem access, descriptor creation or networking.
_ALLOW = (
    "brk",
    "close",
    "clock_gettime",
    "exit",
    "exit_group",
    "futex",
    "getrandom",
    "madvise",
    "mmap",
    "mremap",
    "munmap",
    "rt_sigaction",
    "rt_sigprocmask",
    "rt_sigreturn",
    "sigaltstack",
    "write",
)


def _restrict(memory: int, seconds: int, output: int) -> None:
    lib = ctypes.CDLL("libseccomp.so.2", use_errno=True)
    for limit, ceiling in (
        (resource.RLIMIT_AS, memory),
        (resource.RLIMIT_CPU, seconds),
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_FSIZE, output),
        (resource.RLIMIT_NOFILE, 3),
        (resource.RLIMIT_NPROC, 0),
    ):
        resource.setrlimit(limit, (ceiling, ceiling))
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    # SCMP_ACT_ERRNO(EPERM). libseccomp sets no_new_privs before loading.
    context = lib.seccomp_init(0x00050000 | errno.EPERM)
    if not context:
        raise RuntimeError("cannot initialize process confinement")
    for name in _ALLOW:
        number = lib.seccomp_syscall_resolve_name(name.encode("ascii"))
        if number < 0 or lib.seccomp_rule_add(context, 0x7FFF0000, number, 0):
            raise RuntimeError("unsupported syscall policy")
    if lib.seccomp_load(context):
        raise RuntimeError("cannot load syscall policy")
    for probe in (lambda: os.open("/", os.O_RDONLY), socket.socket):
        try:
            probe()
        except PermissionError:
            continue
        raise RuntimeError("process confinement unavailable")


def main() -> None:
    try:
        _restrict(*(int(n) for n in sys.argv[1:]))
    except BaseException:
        os._exit(77)
    try:
        request = json.loads(_INPUT)
        namespace: dict[str, Any] = {"__name__": "__candidate__", "math": math}
        exec(compile(request["source"], "<candidate>", "exec"), namespace)
        result = namespace[request["entry"]](request["payload"])
        sys.stdout.write(json.dumps(result, allow_nan=False, ensure_ascii=True))
        sys.stdout.flush()
    except BaseException:
        os._exit(65)
    os._exit(0)


if __name__ == "__main__":
    # The outer process caps this envelope and provides no labels or secrets.
    _INPUT = sys.stdin.buffer.read(1_048_577)
    main()
