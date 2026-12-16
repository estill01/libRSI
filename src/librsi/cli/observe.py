"""Local dashboard and command-line demonstrations, with optional HTTP support."""

from __future__ import annotations

import argparse
import errno
import importlib.util
import json
import os
import signal
import socket
import sqlite3
import sys
import threading
from collections.abc import Mapping
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..observatory.native import Native
    from ..observatory.service import Service
    from ..observatory.supervisor import Observatory


def parsers(commands: Any) -> None:
    launch = commands.add_parser("observe", help="Launch the local libRSI Observatory")
    demo = commands.add_parser("demo", help="Run an isolated demonstration and save its report")
    check = commands.add_parser(
        "verify-export", help="Check a saved Observatory JSON file without dispatching work"
    )
    check.add_argument("file", type=Path, help="Local UTF-8 JSON snapshot")
    check.add_argument("--sha256", help="Exact file SHA-256 from the export window")
    check.add_argument(
        "--viewer",
        type=Path,
        metavar="FILE.html",
        help="Save an interactive application copy after matching --watch or --workspace",
    )
    source = check.add_mutually_exclusive_group()
    source.add_argument(
        "--watch", type=Path, help="Match an original native profile at the same revision"
    )
    source.add_argument(
        "--workspace", type=Path, help="Match an original live or demonstration journal"
    )
    check.add_argument(
        "--labels", type=Path, help="Use the same approved captions as the native view"
    )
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
    host = launch.add_argument_group("optional host integrations")
    host.add_argument(
        "--watch",
        type=Path,
        metavar="DIRECTORY",
        help="Read existing journals in one scope (default: .librsi when present)",
    )
    host.add_argument(
        "--labels",
        type=Path,
        metavar="FILE",
        help="Explicitly publish reviewed display captions for watched handles or record roots",
    )
    host.add_argument(
        "--project",
        type=Path,
        metavar="DIRECTORY",
        help="Register the authorized Python selector comparison for preview and execution",
    )
    host.add_argument(
        "--map-project",
        type=Path,
        metavar="DIRECTORY",
        help="Inspect once for read-only application leads, without registering a runnable target",
    )
    host.add_argument(
        "--map-labels",
        type=Path,
        metavar="FILE",
        help="Publish reviewed captions for IDs from the --map-project directory",
    )
    host.add_argument(
        "--factory", metavar="MODULE:CALLABLE", help="Load trusted application targets at startup"
    )
    host.add_argument(
        "--connection-file",
        type=Path,
        metavar="FILE",
        help="Operator-owned compatible provider registry",
    )
    host.add_argument(
        "--provider-factory",
        metavar="MODULE:CALLABLE",
        help="Register trusted custom intelligence adapters",
    )
    host.add_argument(
        "--network-factory",
        metavar="MODULE:CALLABLE",
        help="Load a trusted Exchange configuration, initially disconnected",
    )
    host.add_argument(
        "--no-models",
        action="store_true",
        help="Leave model integrations disabled for this process",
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
                limit = d["limits"].get("evaluations")
                if limit is not None:
                    needs = "server extra" if d["requires"] else "base installation"
                    print(f"             Up to {limit:,} evaluations · {needs}")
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
    if args.json:
        print(json.dumps(run, allow_nan=False))
    else:
        print(report(run), end="")
    return 0 if args.report or run["state"] == "completed" else 1


def _bind(listener: socket.socket, port: int) -> int:
    # A recently closed HTTP connection can still own the local port in
    # TIME_WAIT. On POSIX a previous Observatory listener may be restarted
    # immediately. Windows gives SO_REUSEADDR different ownership semantics.
    if os.name == "posix":
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind(("127.0.0.1", port))
    except OSError as exc:
        if not port or exc.errno != errno.EADDRINUSE:
            raise
        print(f"Port {port} is busy. Choosing a free local port.", file=sys.stderr)
        listener.bind(("127.0.0.1", 0))
    # Reserve the port for this server before loading any trusted factories.
    listener.listen()
    return int(listener.getsockname()[1])


class _Configuration(ValueError):
    pass


def _factory(key: str, flag: str) -> Any:
    module, _, member = key.partition(":")
    if not member.isidentifier() or not all(p.isidentifier() for p in module.split(".")):
        raise _Configuration(f"Use an importable module:callable for {flag}.")
    try:
        return getattr(importlib.import_module(module), member)()
    except Exception:
        raise _Configuration(f"Check the import and startup configuration for {flag}.") from None


def _watch(args: argparse.Namespace) -> Native | None:
    from ..observatory.native import Native

    watch = args.watch or Path(args.data_dir)
    if args.watch is not None and not watch.is_dir():
        raise _Configuration("Select an existing directory for --watch.")
    captions = getattr(args, "labels", None)
    native = None
    if captions is not None:
        if not watch.is_dir():
            raise _Configuration("Choose an existing --watch directory to use --labels.")
        try:
            if not captions.is_file() or captions.is_symlink():
                raise ValueError
            with captions.open("rb") as stream:
                content = stream.read(1024**2 + 1)
            if len(content) > 1024**2:
                raise ValueError
            entries = json.loads(content)
            if not isinstance(entries, dict):
                raise ValueError
            native = Native(watch.expanduser(), labels=entries)
        except (OSError, ValueError, TypeError, RecursionError):
            raise _Configuration(
                "Use a reviewed JSON object mapping native handles or record roots to short labels."
            ) from None
    elif watch.is_dir():
        native = Native(watch.expanduser())
    return native


def _verify_export(args: argparse.Namespace) -> int:
    from ..observatory import Observatory, verify_export
    from ..observatory.verification import MAX_EXPORT_BYTES

    if args.labels is not None and args.watch is None:
        raise _Configuration("Use --labels with the original --watch directory.")
    if args.file.is_symlink() or not args.file.is_file():
        raise _Configuration("Choose a local JSON snapshot file.")
    with args.file.open("rb") as stream:
        raw = stream.read(MAX_EXPORT_BYTES + 1)
    with ExitStack() as stack:
        source: Native | Observatory | None = None
        if args.workspace is not None:
            source = stack.enter_context(Observatory(args.workspace, readonly=True))
        elif args.watch is not None:
            source = _watch(args)
            if source is None:
                raise _Configuration("Cannot read the specified journal.")
        try:
            receipt = verify_export(raw, expected_sha256=args.sha256, source=source)
        except ValueError as exc:
            raise _Configuration(str(exc)) from exc
    if args.viewer is not None:
        import hashlib

        from ..observatory.contracts import canonical
        from ..observatory.portable import _application

        if receipt["matched_source"] not in ("native", "workspace") or receipt["mode"] not in (
            "live",
            "native",
        ):
            raise _Configuration(
                "Use the original application --workspace or --watch with --viewer."
            )
        if args.viewer.suffix.lower() != ".html":
            raise _Configuration("Choose a new .html file.")
        # Build from exactly the bytes compared above. Never read an advancing
        # journal twice or accept an arbitrary file based on a hash alone.
        snapshot = json.loads(raw)
        if canonical(snapshot) != raw:
            raise _Configuration(
                "Use the original JSON download without reformatting for --viewer."
            )
        try:
            html = _application(snapshot)
        except ValueError as exc:
            raise _Configuration(str(exc)) from exc
        try:
            with open(
                args.viewer, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)
            ) as output:
                output.write(html)
        except OSError:
            raise _Configuration(
                "Cannot save the copy. Choose a new .html file in a writable directory."
            ) from None
        receipt["viewer"] = dict(bytes=len(html), sha256=hashlib.sha256(html).hexdigest())
    print(json.dumps(receipt, sort_keys=True))
    return 0


def _configured(station: Observatory, args: argparse.Namespace, stack: ExitStack) -> Service:
    from ..observatory.goals import Goals
    from ..observatory.network import Network
    from ..observatory.service import Service
    from ..providers.connections import Connections, Provider, load_providers

    native = _watch(args)
    if args.read_only and any(
        (
            args.project,
            args.factory,
            args.network_factory,
            args.connection_file,
            args.provider_factory,
        )
    ):
        raise _Configuration(
            "Read-only mode supports saved history, --watch and --map-project. "
            "Run trusted integrations on the owning supervisor."
        )
    project_map = None
    mapped = getattr(args, "map_project", None)
    labels = getattr(args, "map_labels", None)
    if labels is not None and mapped is None:
        raise _Configuration("Supply --map-project to use --map-labels.")
    if mapped is not None:
        from ..observatory.application_map import ProjectMap, _captions

        try:
            project_map = ProjectMap(
                mapped.expanduser(), labels=_captions(labels.expanduser()) if labels else None
            )
        except (OSError, ValueError, TypeError, AttributeError, RuntimeError, OverflowError):
            raise _Configuration(
                "Check --map-project access and --map-labels captions. Use a readable, "
                "unlinked local directory and reviewed component IDs."
            ) from None
    if args.read_only:
        return Service(station, native=native, application_map=project_map)

    book = None
    if args.no_models and (args.connection_file or args.provider_factory):
        raise _Configuration("Remove model registrations when using --no-models.")
    if not args.no_models:
        providers: dict[str, Provider] = {}
        if args.connection_file:
            try:
                providers.update(load_providers(args.connection_file))
            except (OSError, ValueError, TypeError):
                raise _Configuration(
                    "Check --connection-file schema, destinations and ownership."
                ) from None
        if args.provider_factory:
            more = _factory(args.provider_factory, "--provider-factory")
            if isinstance(more, Provider):
                more = {more.id: more}
            if not isinstance(more, Mapping) or providers.keys() & more.keys():
                raise _Configuration(
                    "Return a Provider or a mapping of distinct IDs to Provider instances."
                )
            providers.update(more)
        book = Connections(station.root / "connections.sqlite3", providers=providers)

    if args.project and (
        not args.project.is_dir() or station.root.resolve().is_relative_to(args.project.resolve())
    ):
        raise _Configuration(
            "Choose an existing --project and a separate --workspace outside the application."
        )
    try:
        goals = Goals(station.root, project=args.project, factory=args.factory, connections=book)
    except Exception:
        raise _Configuration(
            "Check the target factory and project permissions. Use an importable module:callable returning registered targets."
        ) from None
    network = None
    if args.network_factory:
        network = _factory(args.network_factory, "--network-factory")
        if not isinstance(network, Network):
            raise _Configuration("Return a configured Network from --network-factory.")
        stack.callback(network.close)
    return Service(
        station,
        goals=goals,
        connections=book,
        native=native,
        network=network,
        application_map=project_map,
    )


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
    from ..observatory.supervisor import Observatory

    with socket.socket() as listener, ExitStack() as stack:
        port = _bind(listener, args.port)
        if args.project and path.resolve().is_relative_to(args.project.resolve()):
            raise _Configuration("Choose a --workspace outside the project before starting.")
        mapped = getattr(args, "map_project", None)
        if mapped:
            try:
                overlap = path.resolve().is_relative_to(mapped.expanduser().resolve())
            except (OSError, RuntimeError):
                raise _Configuration("Use a direct --map-project and --workspace path.") from None
            if overlap:
                raise _Configuration("Choose a --workspace outside --map-project before starting.")
        station = stack.enter_context(Observatory(path, readonly=args.read_only))
        service = _configured(station, args, stack)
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

    try:
        if args.command == "verify-export":
            return _verify_export(args)
        path = (args.workspace or workspace()).expanduser().absolute()
        return _launch(path, args) if args.command == "observe" else _demonstrate(path, args)
    except KeyboardInterrupt:
        return 130
    except (Conflict, CorruptHistory, _Configuration) as exc:
        print(str(exc), file=sys.stderr)
    except (
        PermissionError,
        KeyError,
        OSError,
        ValueError,
        TypeError,
        OverflowError,
        ImportError,
        sqlite3.Error,
    ):
        print(
            "Check the selected workspace, command options, dependencies and permissions.",
            file=sys.stderr,
        )
    return 2
