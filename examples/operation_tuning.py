"""Choose a JavaScript run-length encoding using a Python round-trip check."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from librsi.autonomous import Objective
from librsi.tuning import Case, prepare_operation

# Fixed trusted code. No project scripts, package installs or user commands.
_PROGRAM = """
const raw = require("node:fs").readFileSync(0);
const {schema, operation, version, input, config} = JSON.parse(raw.toString("utf8"));
if (schema !== "librsi.operation/v1" || operation !== "telemetry.pack" ||
    version !== "rle-v1" || typeof config.merge !== "boolean" ||
    !Array.isArray(input) || input.length > 64 || !input.every(Number.isSafeInteger)) {
  throw new Error("unexpected telemetry request");
}
const output = [];
for (const value of input) {
  const last = output[output.length - 1];
  if (config.merge && last && last[0] === value) last[1]++;
  else output.push([value, 1]);
}
const request_sha256 = require("node:crypto").createHash("sha256").update(raw).digest("hex");
process.stdout.write(JSON.stringify({schema: "librsi.operation.result/v1", request_sha256, output}));
"""


def invoke(request: bytes) -> bytes:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("install Node.js to run this example")
    return subprocess.run(
        [node, "--eval", _PROGRAM],
        input=request,
        stdout=subprocess.PIPE,
        check=True,
        timeout=3,
        env={},
    ).stdout


def measure(blocks: list[list[int]], case: Case) -> dict[str, int]:
    restored: list[int] = []
    for value, count in blocks:
        if type(value) is not int or type(count) is not int or not 1 <= count <= 64 - len(restored):
            raise ValueError("invalid run")
        restored.extend([value] * count)
    payload = json.dumps(blocks, separators=(",", ":")).encode()
    return {"bytes": len(payload), "errors": int(restored != case.value)}


def run() -> dict[str, Any]:
    logs = [Case([i] * 8 + [i + 1] * 8, group=f"device-{i}") for i in range(4)]
    trial = prepare_operation(
        "telemetry.pack",
        logs[:2],
        qualification=logs[2:],
        version="rle-v1",
        invoke=invoke,
        initial={"merge": False},
        space={"merge": [False, True]},
        objective=Objective(minimize="bytes", constraints=("errors <= 0",)),
        measure=measure,
        trials=1,
    )
    result = trial.run()
    return {
        "decision": result.result.disposition,
        "choice": trial.choice().to_dict(),
        "calls": result.result.resource_usage["compute_units"],
        "bytes_saved_per_log": result.result.improvements["qualification"]["metrics"]["bytes"][
            "mean"
        ],
    }


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
