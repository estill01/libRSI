"""Structured command-line projection over :mod:`librsi.protocol`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import NoReturn

from ..identity import _read_json
from ..protocol import ExternalAgentController, TargetAdmission, error_document, serialize_response
from ..records import SemanticRecord, TargetSnapshot
from ..runtime import ActionResult
from ..service import canonical_record_from_dict


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ValueError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="librsi", description="Structured external-agent projection")
    parser.add_argument("--data-dir", default=".librsi", help="durable local state directory")
    commands = parser.add_subparsers(dest="command", required=True)

    from .observe import parsers

    parsers(commands)
    inspect = commands.add_parser("inspect", help="Map a local application without running it")
    inspect.add_argument("directory", help="An authorized local project directory")
    inspect.add_argument("--exclude", action="append", default=[], help="Exclude a relative glob")
    inspect.add_argument("--human", action="store_true", help="Show a short measurement plan")
    inspect.add_argument(
        "--workspace", action="store_true", help="Include Node, Cargo and Go project declarations"
    )
    inspect.add_argument(
        "--manifests-only",
        action="store_true",
        help="Look for Node, Cargo and Go declarations without reading Python files",
    )

    autonomous = commands.add_parser(
        "autonomous", help="Investigate a registered target or run the bundled offline example"
    )
    autonomous.add_argument("operation", choices=("plan", "improve", "history", "maintain"))
    autonomous.add_argument("name", nargs="?", default="offline")
    autonomous.add_argument("--run-id", help="Durable identifier required for improve")
    autonomous.add_argument("--adopt", action="store_true", help="Request authorized application")
    autonomous.add_argument("--factory", help="Trusted startup service factory as module:callable")

    session = commands.add_parser(
        "session",
        aliases=["discovery"],
        help="Manage registered improvement sessions or discovery investigations",
    )
    session.add_argument("operation", help="Session or discovery operation, e.g. plan or preview")
    session.add_argument("name", help="Registered session host")
    session.add_argument(
        "--factory", required=True, help="Trusted startup factory as module:callable"
    )
    session.add_argument("--input", required=True, help="JSON operation payload, or - for stdin")
    session.add_argument("--apply", action="store_true", help="Permit verified application")
    session.add_argument(
        "--human", action="store_true", help="Print the decision in plain language"
    )

    target = commands.add_parser("target")
    target_commands = target.add_subparsers(dest="target_command", required=True)
    target_submit = target_commands.add_parser("submit")
    target_submit.add_argument("--input", required=True)

    for name in ("validate", "investigate", "improve", "rsi"):
        start = commands.add_parser(name)
        start.add_argument("--request", required=True)
        start.add_argument("--admission", required=True)

    for name in ("status", "next", "resume", "outcome"):
        operation = commands.add_parser(name)
        operation.add_argument("run_id")

    submit = commands.add_parser("submit")
    submit.add_argument("run_id")
    submit.add_argument("--input", required=True)
    submit.add_argument(
        "--authority",
        required=True,
        choices=("automatic", "external", "human-reserved"),
    )
    submit.add_argument("--current-snapshot")
    return parser


def _record(path: str) -> SemanticRecord:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    try:
        payload = _read_json(text)
    except json.JSONDecodeError as error:
        raise ValueError("input must contain valid JSON") from error
    if not isinstance(payload, dict):
        raise ValueError("input must contain one JSON object")
    return canonical_record_from_dict(payload, label="input")


def _run(args: argparse.Namespace) -> dict[str, object]:
    if args.command == "inspect":
        if args.workspace or args.manifests_only:
            from ..tuning import workspace

            projects = workspace(
                args.directory, exclude=args.exclude, python=not args.manifests_only
            )
            return {"root": projects.root, "map": projects.to_dict()}
        from ..discovery.understand import understand

        application = understand(args.directory, exclude=args.exclude)
        return {"root": application.root, "map": application.to_dict()}
    if args.command == "autonomous":
        from .autonomous import registered

        return registered(args)
    if args.command in ("session", "discovery"):
        from ..service import ServiceLimits
        from ..service.factory import load_service_factory

        text = (
            sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        )
        payload = _read_json(text)
        with load_service_factory(
            args.factory, data_directory=args.data_dir, limits=ServiceLimits()
        ) as service:
            dispatch = service.discovery if args.command == "discovery" else service.session
            return dispatch(
                args.operation, args.name, payload, role="apply" if args.apply else "mutate"
            )
    controller = ExternalAgentController.local(args.data_dir)
    try:
        if args.command == "target":
            admission = _record(args.input)
            if type(admission) is not TargetAdmission:
                raise TypeError("target submit requires a TargetAdmission record")
            return controller.submit_target(admission)
        if args.command in {"validate", "investigate", "improve", "rsi"}:
            request = _record(args.request)
            expected_type = {
                "validate": "validation_request",
                "investigate": "investigation_request",
                "improve": "improvement_request",
                "rsi": "rsi_request",
            }[args.command]
            if request.record_type != expected_type:
                raise TypeError(f"{args.command} requires a {expected_type} record")
            return controller.start(request, admission_id=args.admission)  # type: ignore[arg-type]
        if args.command == "status":
            return controller.status(args.run_id)
        if args.command == "next":
            return controller.next(args.run_id)
        if args.command == "resume":
            return controller.resume(args.run_id)
        if args.command == "outcome":
            return controller.outcome(args.run_id)
        if args.command == "submit":
            result = _record(args.input)
            if type(result) is not ActionResult:
                raise TypeError("submit requires an ActionResult record")
            snapshot = None
            if args.current_snapshot is not None:
                supplied = _record(args.current_snapshot)
                if type(supplied) is not TargetSnapshot:
                    raise TypeError("current snapshot must be a TargetSnapshot record")
                snapshot = supplied
            return controller.submit(
                args.run_id,
                result,
                authority=args.authority,
                current_snapshot=snapshot,
            )
        raise ValueError("unsupported command")
    finally:
        controller.close()


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
        if args.command in ("demo", "observe", "verify-export"):
            from .observe import execute

            return execute(args)
        document = _run(args)
    except Exception as error:
        sys.stderr.write(serialize_response(error_document(error)) + "\n")
        return 2
    if args.command == "inspect" and args.human:
        view = document["map"]
        assert isinstance(view, dict)
        print(f"Project {document['root']}")
        if "projects" in view:
            print(
                f"{len(view['projects'])} project manifests, {len(view['targets'])} declared targets"
            )
            for target in view["targets"][:10]:
                print(f"  {target['id']} ({target['path']})")
        application = view.get("application", view)
        if application is not None:
            print(
                f"{len(application['components'])} components, {len(application['tests'])} tests, "
                f"{len(application['benchmarks'])} benchmarks"
            )
            if application["entry_points"]:
                print("Entry points", ", ".join(application["entry_points"][:10]))
        for rank, lead in enumerate(view["opportunities"][:10], 1):
            location = f" line {lead['line']}" if "line" in lead else ""
            print(f"{rank}. {lead['component']} ({lead['path']}{location})")
            print(f"   {lead['reason']} Measure {lead['unit']}.")
        if not view["opportunities"]:
            print("No supported measurement leads. Supply representative cases or observations.")
        for question in view["questions"][:5]:
            print(question)
        for limitation in view["limits"][:5]:
            print(limitation)
        print("Static analysis only. No application code was run and no effect was measured.")
    elif args.command in ("session", "discovery") and args.human:
        data = document["data"]
        assert isinstance(data, dict)
        sys.stdout.write(data["summary"] + "\n")
    else:
        sys.stdout.write(serialize_response(document) + "\n")
    return 0


def entrypoint() -> NoReturn:
    raise SystemExit(main())


if __name__ == "__main__":  # pragma: no cover - installed entrypoint exercises this
    entrypoint()
