"""Local dashboard and command-line demonstrations, with optional HTTP support."""

from __future__ import annotations

import argparse
import errno
import importlib.util
import json
import os
import signal
import socket
import sys
import threading
from pathlib import Path
from typing import Any


def parsers(commands: Any) -> None:
    launch = commands.add_parser("observe", help="Launch the local libRSI Observatory")
    demo = commands.add_parser("demo", help="Run an isolated demonstration and save its report")
    for parser in (launch, demo):
        parser.add_argument(
            "--workspace",
            type=Path,
            help="Dedicated history directory (default: XDG data/librsi/observatory)",
        )
    launch.add_argument(
        "--port",
        default=7331,
        type=int,
        help="Loopback port (default: 7331, 0 selects a free port)",
    )
    launch.add_argument("--open", action="store_true", help="Open the local URL in a browser")
    launch.add_argument(
        "--read-only",
        action="store_true",
        help="Observe an existing history without a writer or controls",
    )
    actions = demo.add_mutually_exclusive_group()
    actions.add_argument("key", nargs="?", help="Demo name from --list (default: archive)")
    actions.add_argument("--list", action="store_true", help="List demos without running one")
    actions.add_argument(
        "--report", metavar="ID", help="Reopen an existing report without running any work"
    )
    demo.add_argument("--json", action="store_true", help="Emit a structured snapshot")
    demo.add_argument("--request-id", help="Stable ID for safe retries in this workspace")


def workspace() -> Path:
    data = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not data.is_absolute():
        data = Path.home() / ".local" / "share"
    return data / "librsi" / "observatory"


def _demonstrate(path: Path, args: argparse.Namespace) -> int:
    import uuid

    from ..observatory.catalog import demo, demos
    from ..observatory.reports import report
    from ..observatory.service import Service
    from ..observatory.supervisor import Observatory

    if args.list:
        catalog = [d.describe() for d in demos()]
        if args.json:
            print(json.dumps(catalog, allow_nan=False))
        else:
            for d in catalog:
                print(f"{d['key']:12} {d['title']}\n             {d['summary']}")
                if not d["available"]:
                    print("             " + d["setup"])
        return 0
    if args.report:
        with Observatory(path, readonly=True) as station:
            run = Service(station).read(args.report)
    else:
        try:
            job = demo(args.key or "archive")
        except KeyError:
            print("Unknown demonstration. See librsi demo --list.", file=sys.stderr)
            return 2
        plan = job.describe()
        if not plan["available"]:
            print(plan["setup"], file=sys.stderr)
            return 2
        with Observatory(path) as station:
            rid = station.submit(
                job,
                mode="demo",
                submission=args.request_id if args.request_id is not None else uuid.uuid4().hex,
            )
            if not args.json:
                print(f"{job.title} · {rid}\n{job.method}", file=sys.stderr, flush=True)
            run = station.wait(rid)
    print(json.dumps(run, allow_nan=False) if args.json else report(run))
    return 0 if args.report or run["state"] == "completed" else 1


def _bind(listener: socket.socket, port: int) -> int:
    try:
        listener.bind(("127.0.0.1", port))
    except OSError as exc:
        if not port or exc.errno != errno.EADDRINUSE:
            raise
        print(f"Port {port} is busy. Choosing a free local port.", file=sys.stderr)
        listener.bind(("127.0.0.1", 0))
    return int(listener.getsockname()[1])


def _launch(path: Path, args: argparse.Namespace) -> int:
    if not 0 <= args.port <= 65535:
        print("Use a port from 0 to 65535.", file=sys.stderr)
        return 2
    if not all(importlib.util.find_spec(mod) for mod in ("fastapi", "uvicorn")):
        print(
            "Observatory needs the server extra. From a checkout, run python -m pip install '.[server]'. The basic librsi demo works offline.",
            file=sys.stderr,
        )
        return 2

    import uvicorn

    from ..observatory.server import create_app
    from ..observatory.service import Service
    from ..observatory.supervisor import Observatory

    with socket.socket() as listener, Observatory(path, readonly=args.read_only) as station:
        port = _bind(listener, args.port)
        service = Service(station)
        site = create_app(service, port=port)
        address = f"http://127.0.0.1:{port}/"
        config = uvicorn.Config(
            site,
            host="127.0.0.1",
            port=port,
            proxy_headers=False,
            log_level="warning",
            access_log=False,
            ws="none",
            server_header=False,
        )

        class Server(uvicorn.Server):
            async def startup(self, sockets: list[socket.socket] | None = None) -> None:
                await super().startup(sockets=sockets)
                if self.should_exit:
                    return
                print(f"libRSI Observatory · {address}", flush=True)
                print(
                    f"History · {station.root}" + (" (read-only)" if args.read_only else ""),
                    flush=True,
                )
                print(
                    "Press Ctrl+C to close. Active work stops at its next safe boundary.",
                    flush=True,
                )
                if args.open:
                    import webbrowser

                    threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()

        server = Server(config)
        # Uvicorn restores the incoming handler and re-raises termination
        # signals. Let the outer context drain the supervisor in either case.
        main = threading.current_thread() is threading.main_thread()
        if main:
            original = signal.signal(signal.SIGTERM, signal.default_int_handler)
        try:
            server.run(sockets=[listener])
        except KeyboardInterrupt:
            pass
        finally:
            if main:
                signal.signal(signal.SIGTERM, original)
        return 0 if server.started else 1


def execute(args: argparse.Namespace) -> int:
    from ..observatory.journal import Conflict, CorruptHistory

    path = (args.workspace or workspace()).expanduser().absolute()
    try:
        return _launch(path, args) if args.command == "observe" else _demonstrate(path, args)
    except KeyboardInterrupt:
        return 130
    except (Conflict, CorruptHistory) as exc:
        print(str(exc), file=sys.stderr)
    except (PermissionError, KeyError, OSError, ValueError, OverflowError, ImportError):
        print(
            "Check the selected workspace, command options, dependencies and permissions.",
            file=sys.stderr,
        )
    return 2
