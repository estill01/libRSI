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


if __name__ == "__main__":
    populated(Path(sys.argv[1]))
