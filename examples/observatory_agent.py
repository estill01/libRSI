"""Let a local agent run one bounded classifier example with its own standing policy.

Start `librsi observe` first. Only use the port printed by your own process.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from contextlib import closing
from http.client import HTTPConnection
from typing import Any
from urllib.parse import urlencode

GOAL = "Reduce the cost of my classification workflow while maintaining at least 98% accuracy."
LIMITS = dict(evaluations=18, compute_units=18, cost_usd=0, model_calls=0, tokens=0)


def investigate(port: int, submission: str) -> str:
    """Preview the example, request the authorized comparison and pin its text report."""
    key = ""

    def request(path: str, data: dict[str, Any] | None = None) -> bytes:
        # Direct loopback only. Never follow redirects or forward the action key.
        with closing(HTTPConnection("127.0.0.1", port, timeout=10)) as client:
            if data is None:
                client.request("GET", "/api/" + path)
            else:
                headers = {"Content-Type": "application/json", "X-Observatory": key}
                client.request("POST", "/api/" + path, json.dumps(data), headers)
            response = client.getresponse()
            if response.status != 200:
                raise RuntimeError(f"HTTP {response.status}. Check the workspace and current plan.")
            return response.read()

    status = json.loads(request("status"))
    if status["readonly"] or not status["features"]["goals"] or not status["action_key"]:
        raise PermissionError("This server does not accept goals.")
    key = status["action_key"]
    goal = dict(target="classifier", goal=GOAL, max_units=18, reflect=False)
    plan = json.loads(request("goals/preview", goal))
    if not plan["ready"]:
        raise ValueError(" ".join(plan["questions"]))
    if (
        plan["target"] != "classifier"
        or plan["goal"] != GOAL
        or plan["mode"] != "demo"
        or plan["limits"] != LIMITS
        or plan["reflect"]
    ):
        raise PermissionError("Outside this agent's example-only grant.")
    approved = dict(submission=submission, goal={**goal, "root": plan["root"]})
    run_id = json.loads(request("runs", approved))["id"]
    if not re.fullmatch(r"demo-[a-f0-9]+", run_id):
        raise ValueError("Unexpected study ID.")
    path = "runs/" + run_id
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        view = json.loads(request(path))
        if view["state"] in {"completed", "interrupted", "failed", "cancelled"}:
            query = urlencode(dict(through=view["seq"], revision=view["revision"], style="text"))
            return request(f"{path}/report?{query}").decode("utf-8")
        time.sleep(0.25)
    raise TimeoutError(f"Stopped polling. Check {run_id} before starting another study.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=7331)
    parser.add_argument("--submission", default="first-local-classifier")
    args = parser.parse_args()
    print(investigate(args.port, args.submission), end="")
