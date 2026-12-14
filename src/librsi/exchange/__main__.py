"""Operate a single libRSI exchange. No public administrative HTTP endpoints."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from ..identity import canonical_json
from ._database import ROLES, ExchangeError, _key
from .contracts import integer
from .registry import Registry


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m librsi.exchange", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("database", type=Path, help="path to the local exchange SQLite file")
        return sub

    initialize = command("init", "Create an empty registry with a permanent audience")
    initialize.add_argument("--name", required=True)
    initialize.add_argument(
        "--public-read", action="store_true", help="Allow anonymous reads of published packages"
    )
    command("demo", "Create a new public-read sandbox populated with simulated observations")
    grant = command("grant", "Create a scoped key and store it in a new mode 0600 file")
    grant.add_argument("actor")
    grant.add_argument("--organization", required=True)
    grant.add_argument("--role", choices=ROLES, required=True)
    grant.add_argument("--days", type=int, default=30)
    grant.add_argument("--output", type=Path, required=True)
    command("keys", "List issued key fingerprints and expiry")
    revoke = command("revoke", "Immediately invalidate all keys for an actor or a single key")
    revoke.add_argument("actor")
    revoke.add_argument("--key-id")
    command("info", "Show the registry identity and catalog sharing destination")
    events = command("events", "Show a page of administrative events")
    events.add_argument("--after", type=int, default=0)
    events.add_argument("--limit", type=int, default=100)
    verify = command("verify-log", "Check the activity chain against an optional saved head")
    verify.add_argument("--expected")
    backup = command("backup", "Create a consistent snapshot including key grants")
    backup.add_argument("destination", type=Path)
    serve = command("serve", "Run the web UI and HTTP API with the server extra")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8700)
    serve.add_argument(
        "--behind-tls-proxy",
        action="store_true",
        help="Allow non-loopback binding on a private network behind a TLS reverse proxy",
    )
    return parser


def _save_key(db: Registry, args: argparse.Namespace) -> dict[str, Any]:
    path: Path = args.output
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    token = None
    try:
        with os.fdopen(fd, "w", encoding="ascii") as output:
            token = db.grant(
                args.actor, organization=args.organization, role=args.role, days=args.days
            )
            output.write(token + "\n")
            output.flush()
            os.fsync(output.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        if token:
            db.revoke(args.actor, key_id=_key(token))
        raise
    return {"actor": args.actor, "key_id": _key(token), "file": str(path)}


def _run(args: argparse.Namespace) -> Any:
    action = args.command
    if action == "demo":
        from .demo import create_demo

        db = create_demo(args.database)
    elif action == "init":
        db = Registry.create(args.database, name=args.name, public_read=args.public_read)
    else:
        db = Registry(args.database)
    if action == "serve":
        if args.host not in ("127.0.0.1", "::1") and not args.behind_tls_proxy:
            raise ValueError("keep the service on loopback or confirm a private TLS reverse proxy")
        integer(args.port, 1, 65535)
        try:
            import uvicorn

            from .api import create_app
        except ImportError as exc:
            raise ValueError("install libRSI[server] to run the exchange web service") from exc
        uvicorn.run(
            create_app(db),
            host=args.host,
            port=args.port,
            server_header=False,
            access_log=False,
            proxy_headers=False,
            limit_concurrency=128,
            ws="none",
        )
        return None
    if action == "grant":
        return _save_key(db, args)
    if action == "keys":
        return db.grants()
    if action == "revoke":
        return {"revoked": db.revoke(args.actor, key_id=args.key_id)}
    if action == "events":
        return db.events(after=args.after, limit=args.limit)
    if action == "verify-log":
        return {"head": db.verify_log(expected=args.expected)}
    if action == "backup":
        db.backup(args.destination)
        return {"backup": str(args.destination)}
    return {**db.info.to_dict(), "destination": db.info.destination}


def main(argv: list[str] | None = None) -> int:
    try:
        data = _run(_parser().parse_args(argv))
        if data is not None:
            print(canonical_json(data))
    except (ValueError, ExchangeError, OSError) as exc:
        print(f"Exchange operation failed. {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
