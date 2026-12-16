"""Disposable, ordinary application for the operational browser check.

Run by browser.py in the installed consumer's interpreter. Fixture work stays
below a temporary test directory. It must never appear in a user's workspace.
"""

from __future__ import annotations

import json
import sys
import threading
from dataclasses import replace
from pathlib import Path

from librsi.observatory import Context, Investigation, Observatory, Outcome
from librsi.observatory.catalog import demo
from librsi.observatory.opportunities import submit_opportunity


def populated(folder: Path) -> None:
    # Only expose the consumer source directory to this isolated interpreter.
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "examples"))
    from application_opportunities import choose

    with Observatory(folder) as host:
        old = host.submit(demo("archive"), submission="example", mode="demo")
        assert host.wait(old, timeout=30)["outcome"]
        print(json.dumps({"demo": old}), flush=True)
        assert input() == "attach"

        calls: list[str] = []
        ready = threading.Event()
        resume = threading.Event()

        def measure(ctx: Context) -> Outcome:
            calls.append(ctx.run_id)
            ctx.emit("experiment", "Measuring item totals", usage={"evaluations": 1})
            ready.set()
            if not resume.wait(timeout=90):
                raise TimeoutError
            return Outcome(
                "Keep the current counter",
                "Both counters agreed.",
                "hold",
                "One batch.",
                "Obtain a fresh batch.",
                usage={"evaluations": 1},
            )

        def failed(ctx: Context) -> Outcome:
            raise ValueError("Private callback details")

        job = Investigation(
            "counter",
            "Count items",
            "One batch",
            "Comparison",
            "Check totals",
            "Compare two counters",
            (),
            {"evaluations": 1},
            "Fixture",
            measure,
        )
        failure = host.submit(replace(job, run=failed), submission="failed")
        assert host.wait(failure, timeout=10)["state"] == "failed"
        amounts = []
        for i, (target, denied) in enumerate(((None, False), ("uploads", False), (None, True))):
            proposed = choose(target=target, deny=denied, start=(i + 1) * 1000)
            rid = submit_opportunity(host, proposed, submission=f"review-{i}")
            decision = host.wait(rid, timeout=30)["outcome"]["evidence"]["decision"]
            assert decision == {"workflow": "opportunity", **proposed.summary().to_dict()}
            amounts.append([rid, decision])
        active = host.submit(job, submission="busy")
        try:
            assert ready.wait(timeout=10)
            print(json.dumps({"id": active, "failure": failure, "trials": amounts}), flush=True)
            assert input() == "finish"
        finally:
            resume.set()
        assert host.wait(active, timeout=10)["state"] == "completed"
        assert calls == [active]
        print(json.dumps({"calls": len(calls)}), flush=True)
        assert input() == "history"

        # Cheap, immutable decisions test the API's 100-row cursor boundary.
        def recorded(ctx: Context) -> Outcome:
            return Outcome("Retain policy", "Already checked.", "hold", "No fresh checks.", "Wait.")

        for i in range(98):
            key = host.submit(replace(job, run=recorded), submission=f"saved-{i}")
            assert host.wait(key, timeout=10)["outcome"]
        sys.path.insert(
            0, str(Path(__file__).resolve().parents[3] / "docs/implementation/observatory")
        )
        from replay import _frame, render

        archive = render([_frame(host, host.read(old))])
        (folder.parent / "offline.html").write_text(archive, encoding="utf-8")
        print(
            json.dumps({"ids": [r["id"] for r in host.history(mode="live", limit=200)]}), flush=True
        )


def counters(home: Path) -> None:
    """Host-supplied aggregates on an isolated server, using only the installed reader."""
    from librsi.observatory.application_map import ProjectMap
    from librsi.observatory.service import Service
    from librsi.tuning import Activity

    window = Activity(limit=4)
    window.record_total("orders:first", calls=5, recursive_calls=2, elapsed_ns=5, work=60)
    window.record_total("orders:match", calls=6, elapsed_ns=60, work=20)
    window.record_total("orders:run", calls=2, elapsed_ns=5, work=10)
    window.record_total("unknown", calls=3, elapsed_ns=30, work=10)
    assert not window.record_total("outside", calls=9, elapsed_ns=10)
    approved = json.loads((home / "captions.json").read_bytes())
    mapped = ProjectMap(home / "inventory", labels=approved, activity=window)
    with Observatory(home / "store", readonly=True) as station:
        serve(Service(station, application_map=mapped))


def controls(home: Path) -> None:
    """Hold an application callback across an actual cooperative control request."""
    from librsi.observatory.service import Service

    def run(ctx: Context) -> Outcome:
        ctx.emit("plan", "Check three work items")
        for i in range(1, 4):
            ctx.checkpoint()
            ctx.emit("stage", f"Reading item {i}", "Finish this read before changing state.")
            command = input()
            if command != "finish":
                raise ValueError("Unexpected command")
            print(json.dumps({"read": i}), flush=True)
            ctx.emit("experiment", f"Read item {i}", usage={"evaluations": i})
        return Outcome(
            "All items checked",
            "Finished",
            "hold",
            "Local test.",
            "None.",
            usage={"evaluations": 3},
        )

    with Observatory(home / "operations") as owner:
        job = Investigation(
            "reader",
            "Read three items",
            "Local test",
            "Measurement",
            "Check three items",
            "Independent reads",
            (),
            {"evaluations": 3},
            "Held callbacks",
            run,
        )
        key = owner.submit(job, submission="reader")
        serve(Service(owner), id=key)


def serve(service, **meta) -> None:
    import socket

    import uvicorn

    from librsi.observatory.server import create_app

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        site = create_app(service, port=port)
        server = uvicorn.Server(uvicorn.Config(site, access_log=False, log_level="warning"))
        print(json.dumps({"url": f"http://127.0.0.1:{port}/", **meta}), flush=True)
        try:
            server.run(sockets=[listener])
        except KeyboardInterrupt:
            # Uvicorn re-raises SIGINT on exit after graceful shutdown.
            if not server.started or not server.should_exit:
                raise


if __name__ == "__main__":
    if sys.argv[1] == "counters":
        counters(Path.cwd())
    elif sys.argv[1] == "controls":
        controls(Path.cwd())
    else:
        populated(Path(sys.argv[1]))
