"""Check an installed package against an independent wheel and exercise real consumers.

Run with the installed Python in isolated mode. Scripts are copied to a fresh
directory. No test framework, hosted service, network or provider is required.
The optional service and browser checks are described in installed.md.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = (
    "docs/implementation/operations/agent_consumer.py",
    "examples/adaptive_strategy.py",
    "examples/application_opportunities.py",
    "examples/observatory_payloads.py",
)
type Record = dict[str, Any]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): sha(p.read_bytes())
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def compare_package(wheel: Path) -> Record:
    import librsi

    dist = importlib.metadata.distribution("librsi")
    package = Path(librsi.__file__).resolve().parent
    assert package == Path(str(dist.locate_file("librsi"))).resolve()
    assert package.is_relative_to(Path(sys.prefix).resolve()), (
        "Use a clean non-editable installation"
    )
    assert dist.metadata.get("License-Expression") == "MIT" and librsi.__version__ == dist.version
    actual = fingerprint(package)
    with zipfile.ZipFile(wheel) as archive:
        names = [n for n in archive.namelist() if n.startswith("librsi/") and not n.endswith("/")]
        assert names and len(names) == len(set(names))
        expected = {name.removeprefix("librsi/"): sha(archive.read(name)) for name in names}
    assert actual == expected, "Installed package content differs from the reference wheel"
    return dict(
        package=dist.version,
        python=sys.version.split()[0],
        mit=True,
        files=len(actual),
        payload_sha256=sha(json.dumps(actual, sort_keys=True).encode()),
        wheel_sha256=sha(wheel.read_bytes()),
        server_available=importlib.util.find_spec("fastapi") is not None,
    )


def selection(data: Record, expected: int | None) -> Record:
    """Check the recommendation against work measured and forecast uses."""
    assert data["selected"] == expected and data["deployment_authorized"] is False
    rows = data["candidates"]
    if expected is None:
        assert data["state"] == "held" and data["result"] is None
        assert len(rows) == 2 and all(row["decision"] == "not-permitted" for row in rows)
        return dict(selected=None, withheld=len(rows))
    assert data["state"] == "completed"
    assert data["mode"] == ("autonomous" if expected == 1 else "explicit")
    assert data["target"] == (None if expected == 1 else expected)
    (chosen,) = [row for row in rows if row["decision"] == "selected"]
    assert chosen["ordinal"] == expected
    result = data["result"]
    assert result["scope"] == "recommendation-only" and result["realized_impact"] is None
    measured = result["qualification"]
    assert measured["accepted"] and measured["n"] == measured["wins"] == 6
    assert (measured["baseline"], measured["candidate"]) == (73, 6)
    usage = result["usage"]
    assert (usage["compute_units"], usage["evaluations"], usage["model_calls"]) == (54, 8, 0)
    current, rival = result["impact"]["comparisons"]
    assert [row["control"] for row in (current, rival)] == [0, 1]
    assert all(row["wins"] == row["n"] == 8 and row["candidate"] == 6 for row in (current, rival))
    uses = 600 if expected == 1 else 250
    # Independently reconstruct the comparison with the less expensive control.
    work = (19 - 6) * uses - (40 + 73 * 54)
    assert [row["baseline"] for row in (current, rival)] == [73, 19]
    assert rival["uses"] == uses and rival["net"] == work
    assert current["clears_net"] and result["impact"]["accepted"] == (work > 0)
    assert (result["recommended"], rival["clears_net"]) == (work > 0, work > 0)
    return dict(
        selected=expected,
        qualifying_pairs=6,
        verification_pairs=8,
        uses=uses,
        projected_vs_simple=work,
        recommended=result["recommended"],
        deployment=False,
    )


def exercise(folder: Path, distribution: Record) -> Record:
    from librsi.observatory import Observatory
    from librsi.observatory.contracts import canonical
    from librsi.observatory.native import Native
    from librsi.observatory.service import Service

    folder.mkdir(mode=0o700)
    for name in EXAMPLES:
        shutil.copyfile(ROOT / name, folder / Path(name).name)
    scripts = fingerprint(folder)
    python = Path(sys.executable)
    env = dict(
        HOME=str(folder),
        PATH=str(python.parent) + os.pathsep + os.defpath,
        LC_ALL="C.UTF-8",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        HF_HUB_OFFLINE="1",
    )

    def run(*args: str) -> Any:
        raw = subprocess.check_output([str(python), "-IB", *args], cwd=folder, env=env, timeout=90)
        return json.loads(raw)

    catalog = [d["key"] for d in run("-m", "librsi", "demo", "--list", "--json")]
    assert len(set(catalog)) == len(catalog) and {"archive", "adaptive", "recursion"} <= set(
        catalog
    )
    agent = run("agent_consumer.py", "--data-dir", "agent")
    assert agent["managed"] == "authority-gate" and agent["actions"] == 4
    assert agent["bytes"] == {"default": 90, "compact": 81, "indented": 130}
    assert (agent["supported"], agent["rejected"]) == (1, 1)
    program = "application_opportunities.py"
    choices = dict(
        automatic=selection(run(program), 1),
        explicit=selection(run(program, "--target", "uploads"), 2),
        denied=selection(run(program, "--deny"), None),
    )
    active = run(
        "adaptive_strategy.py", "--data-dir", "learning", "--labels", "labels.json", "--compress"
    )
    assert active["resumed_saved_pass"] and active["native_disposition"] == "verified"
    assert active["next_task_strategy_root"] == active["active_root"] != active["baseline_root"]
    assert active["configuration"] == {"offsets": [3, 4]} and active["next_task_error"] == 0
    profile = folder / "learning"
    labels = json.loads((folder / "labels.json").read_bytes())
    host = ("observatory_payloads.py", "--workspace", "application")
    app = run(*host)
    workspace = folder / "application"
    before = fingerprint(profile), fingerprint(workspace)
    repeat = run(*host, "--verify")
    assert repeat["verified"] and not app["verified"]
    assert repeat == dict(app, verified=True) and app["outcome"]["decision"] == "hold"
    watcher = Native(profile, labels=labels)
    (learn,) = [r for r in watcher.view()["journals"] if r["kind"] == "learning"]
    exports = {}
    with Observatory(workspace, readonly=True) as owner:
        source = Service(owner, native=watcher)
        for title, key, origin in (
            ("adaptive", learn["id"], ("--watch", "learning", "--labels", "labels.json")),
            ("application", app["id"], ("--workspace", "application")),
        ):
            view = source.read(key)
            if title == "adaptive":
                assert (
                    view["outcome"]["evidence"]["decision"]["result_root"]
                    == active["native_result_root"]
                )
                assert view["usage"]["adapter_calls"] == 18
                result = view["outcome"]["evidence"]["decision"]
                assert result["model_receipts"] == 0 and result["repeated_cases"] == 2
                (measurement,) = [
                    e["evidence"]
                    for e in view["events"]
                    if e["evidence"].get("stage") == "verification"
                ]
                assert measurement["candidate_root"] == active["active_root"]
                assert (
                    measurement["baseline"],
                    measurement["candidate"],
                    measurement["units"],
                ) == (4.5, 1.5, 2)
            else:
                assert view["revision"] == app["revision"]
                assert (
                    view["usage"]["round_trips"] == 72
                    and view["outcome"]["active"] == "Compact JSON"
                )
            data = canonical(view)
            (folder / (title + ".json")).write_bytes(data)
            receipt = run(
                "-m",
                "librsi",
                "verify-export",
                title + ".json",
                "--sha256",
                sha(data),
                *origin,
                "--viewer",
                title + ".html",
            )
            assert receipt["matched_sha256"] and receipt["through"] == view["seq"]
            assert receipt["matched_source"] == ("native" if title == "adaptive" else "workspace")
            html = (folder / (title + ".html")).read_bytes()
            assert html == source.viewer(key, through=view["seq"], revision=view["revision"])
            assert receipt["viewer"] == {"sha256": sha(html), "bytes": len(html)}
            exports[title] = receipt
    assert before == (fingerprint(profile), fingerprint(workspace))
    if not distribution["server_available"]:
        missing = subprocess.run(
            [str(python), "-IB", "-m", "librsi", "observe", "--read-only", "--watch", "learning"],
            cwd=folder,
            env=env,
            timeout=15,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        assert missing.returncode != 0 and b"server extra" in missing.stdout
    return dict(
        checker_sha256=sha(Path(__file__).read_bytes()),
        distribution=distribution,
        scripts=scripts,
        demonstrations=catalog,
        agent=agent,
        choices=choices,
        learning=active,
        exports=exports,
    )


def main() -> None:
    if not __debug__ or not sys.flags.isolated:
        raise SystemExit("Run the installed Python with -IB and no -O.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--wheel", required=True, type=Path, help="Previously audited reference wheel"
    )
    parser.add_argument(
        "--output", required=True, type=Path, help="New directory for generated studies and receipt"
    )
    args = parser.parse_args()
    output = args.output.absolute()
    # Use the same path rule as the native watcher before paying for any work.
    if ".." in output.parts:
        parser.error("Choose a new output directory without '..' so its journals can be watched.")
    result = exercise(output, compare_package(args.wheel))
    (output / "result.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
