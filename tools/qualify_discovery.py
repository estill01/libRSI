"""Exercise a wheel from its unpacked source archive, entirely offline.

Use python -I tools/qualify_discovery.py --clients --output <new-file>.
The executable project fixture requires Linux and libseccomp. The optional
in-process HTTP and MCP checks need the service extra plus httpx.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import runpy
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import librsi
from librsi.discovery import DiscoveryClient
from librsi.discovery.contracts import Action, Development, DiscoverySpec, Proposal
from librsi.service import LibRSIService, ServiceLimits
from librsi.sessions import Host, Request, Route

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
# Separate the installation cases from the documented fixture's default sample.
PROJECT_SEED = 4223219
type Payload = dict[str, Any]


def check(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def routing() -> tuple[Host, Request]:
    """Present one depth at a time. Every decision uses only earlier development work."""
    support = runpy.run_path(str(EXAMPLES / "session_support.py"))
    host: Host = support["registration"](accuracy=True)
    choices = host.candidates

    def propose(view: Development) -> tuple[Proposal, ...]:
        if not view.history or len(view.history) >= len(choices):
            return ()
        return (Proposal(choices[len(view.history)], Route()),)

    spec = DiscoverySpec(
        "simulated-tickets", "local-operator", actions={"search": Action("search")}, propose=propose
    )
    return (
        replace(host, candidates=choices[:1], routes=(Route(),), discovery=spec),
        Request(support["ACCURACY"]),
    )


def service_factory(*, data_directory: str, limits: ServiceLimits) -> LibRSIService:
    return LibRSIService.local(
        data_directory, limits=limits, discovery_targets={"routing": routing()[0]}
    )


def cli(profile: Path, operation: str, payload: Payload) -> Payload:
    # Only this trusted factory module needs to be importable by the installed executable.
    executable = Path(sys.executable).parent / "librsi"
    command = [
        str(executable),
        "--data-dir",
        str(profile),
        "discovery",
        operation,
        "routing",
        "--factory",
        "qualify_discovery:service_factory",
        "--input",
        "-",
    ]
    call = subprocess.run(
        command,
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=profile.parent,
        env={
            **os.environ,
            "PYTHONPATH": str(Path(__file__).resolve().parent),
            "PYTHONNOUSERSITE": "1",
        },
        check=True,
        timeout=60,
    )
    return json.loads(call.stdout)["data"]


def clients(service: LibRSIService, request: Payload, expected: str) -> Payload:
    from fastapi.testclient import TestClient
    from mcp import Client

    from librsi.http import create_http_app
    from librsi.mcp import create_mcp_server

    with TestClient(create_http_app(service, close_service=False)) as http:
        response = http.post("/v1/discovery/routing/report", json=request)
        response.raise_for_status()
        public = response.json()["data"]
        check(public["outcome_root"] == expected and "checkpoint" not in public, "HTTP report")
        denied = http.post("/v1/discovery/routing/pause", json=request)
        check(denied.status_code == 403, "HTTP authority")

    async def read() -> None:
        async with Client(create_mcp_server(service, discovery_role="read")) as client:
            result = await client.call_tool(
                "librsi_discovery",
                {
                    "name": "routing",
                    "operation": "report",
                    "payload": request,
                },
            )
            check(
                not result.is_error
                and result.structured_content
                and result.structured_content["data"] == public,
                "MCP report",
            )

    asyncio.run(read())
    return {"http": response.status_code, "read_only": denied.status_code, "mcp": "matched"}


def reject_regression(directory: Path) -> Payload:
    """A plausible gain cannot buy its way past the registered p95 constraint."""
    support = runpy.run_path(str(EXAMPLES / "session_support.py"))
    host = replace(
        support["registration"](slow_tail=True),
        discovery=DiscoverySpec("simulated-service", "local-operator"),
    )
    client = DiscoveryClient(directory, {"support": host})
    goal = support["SUPPORT"]
    plan = client.preview("support", goal)
    result = client.run("support", goal, request_id="tail", plan_root=plan["root"])
    observed = result["rounds"][0]["search"]["metrics"]
    latency = observed["latency"]
    check(
        observed["satisfaction"]["gain"] > 0
        and not latency["feasible"]
        and result["recommended"] is None
        and result["active"] == result["baseline"]
        and result["publication"] is None
        and not result["target_met"],
        "unqualified candidate crossed the activation boundary",
    )
    return {
        "before_ms": latency["baseline"],
        "rejected_ms": latency["candidate"],
        "root": result["outcome_root"],
        "spent": result["spent"],
    }


def exercise(profile: Path, *, with_clients: bool) -> Payload:
    """Reuse the exact preview, one grant, one recorded review and one invoice."""
    host, request = routing()
    client = DiscoveryClient(profile, {"routing": host})
    plan = client.preview("routing", request)
    check(plan["ready"] and not profile.exists(), "preview effect")
    try:
        client.run("routing", request, request_id="denied", plan_root="0" * 64)
    except ValueError as error:
        check("stale" in str(error) and not profile.exists(), "rejection effect")
    else:
        raise ValueError("unapproved run")
    args = {"request": request.to_dict()}
    check(cli(profile, "preview", args)["root"] == plan["root"], "CLI approval drift")
    record = {"request_id": "review"}
    report = cli(profile, "run", {**args, **record, "plan_root": plan["root"]})
    check(report["status"] == "paused" and report["spent"] == {"dollars": 83}, "review boundary")
    check(report["audit_supported"] and not report["publication"], "unexpected adoption")
    reopened = DiscoveryClient(profile, {"routing": routing()[0]})
    before = reopened.report("routing", "review")
    check(before["checkpoint"] == report["checkpoint"], "restart changed checkpoint")
    decision = dict(checkpoint=before["checkpoint"], approval_id="review-1", amount=13)
    after = reopened.resume("routing", "review", **decision)
    check(after["status"] == "completed" and after["spent"] == {"dollars": 96}, "approval cost")
    check(after["active"] == after["baseline"] and not after["publication"], "changed serving head")
    check(after["audit_supported"] and after["target_met"], "unsupported recommendation")
    check(reopened.resume("routing", "review", **decision) == after, "approval replay")
    invoice = reopened.replay("routing", "review")["invoice"]
    check(invoice["complete"] and invoice["spent"] == after["spent"], "invoice replay")
    with service_factory(data_directory=str(profile), limits=ServiceLimits()) as service:
        read = service.discovery("report", "routing", record, role="read")["data"]
        check(
            read["outcome_root"] == after["outcome_root"] and "checkpoint" not in read,
            "shared service report",
        )
        extra = clients(service, record, after["outcome_root"]) if with_clients else {}
    return {
        "planned": plan["root"],
        "rejected": "stale approval before effects",
        "cli": {
            "status": report["status"],
            "spent": report["spent"],
            "root": report["outcome_root"],
        },
        "resumed": {"amount": 13, "spent": after["spent"], "invoice_root": invoice["root"]},
        "completed": after["outcome_root"],
        "service": {"read": "matched", **extra},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clients", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    check(
        sys.flags.isolated
        and Path(librsi.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()),
        "run with python -I and an installed wheel",
    )
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        result = exercise(base / "profile", with_clients=args.clients)
        result["regression"] = reject_regression(base / "stress")
        project = subprocess.run(
            [
                sys.executable,
                "-I",
                str(EXAMPLES / "discovery_project.py"),
                str(base / "sample"),
                "--seed",
                str(PROJECT_SEED),
            ],
            cwd=base,
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
        demo = json.loads(project.stdout)
        demo["seed"] = PROJECT_SEED
        check(
            demo["qualification"]
            and demo["source_root"] == demo["rollback"]["source_root"]
            and demo["recommended"] < demo["baseline"],
            "project handoff",
        )
    result.update(
        isolated=True,
        version=librsi.__version__,
        python=sys.version.split()[0],
        project=demo,
        scope="Offline finite examples. No remote operations, serving changes or field claims.",
    )
    text = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
