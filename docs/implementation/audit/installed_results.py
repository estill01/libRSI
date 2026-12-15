"""Compare installed application and dependency reports for the same exact wheel."""

from __future__ import annotations

import hashlib
import math
import tomllib
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement
from packaging.version import Version

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
type Row = dict[str, Any]


def _require(truth: object, message: str) -> None:
    if not truth:
        raise ValueError(message)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_ranges(record: Row, *, wheel_hash: str, members: int) -> None:
    """Reconcile every direct range with the frozen external resolutions."""
    directory = HERE / "ranges"
    _require(record["wheel_sha256"] == wheel_hash, "different candidate")
    _require(record["helper_sha256"] == _sha(directory / "check_ranges.py"), "changed helper")
    _require(record["checker_sha256"] == _sha(ROOT / "tools/check_install.py"), "changed checker")
    pins = {}
    for name in ("common", "minimum", "middle", "alternate"):
        path = directory / "pins" / f"{name}.txt"
        _require(record["pins_sha256"][name] == _sha(path), "changed resolution")
        pins[name] = dict(line.split()[0].split("==", 1) for line in path.read_text().splitlines())
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    direct = {r.name: r for r in map(Requirement, project["dependencies"])}
    _require(len(direct) == 10, "unreviewed dependency set")
    expected = {("minimum", n) for n in (12, 13, 14)} | {("middle", 12), ("alternate", 12)}
    for row in record["results"]:
        version = Version(row["python"])
        key = (row["resolution"], version.minor)
        _require(
            key in expected and version.major == 3 and row["platform"] == "linux-x86_64",
            "unexpected or duplicate interpreter and resolution",
        )
        expected.remove(key)
        resolution = pins["common"] | pins[row["resolution"]]
        _require(
            row["dependency_check"] == "passed"
            and row["checked_packages"] == len(resolution) + 1
            and row["verified_members"] == members
            and row["exchange"] == "private, 3 web assets, embedded"
            and row["recommendation"] == "qualified",
            "inconsistent installed package checks",
        )
        actual = row["backend_versions"]
        _require(actual.keys() == direct.keys(), "incomplete backend inventory")
        for name, req in direct.items():
            parsed = Version(actual[name])
            _require(
                parsed in req.specifier and parsed == Version(resolution[name]),
                "unexpected backend version",
            )
            if key[0] == "minimum":
                _require(
                    [Version(s.version) for s in req.specifier if s.operator == ">="] == [parsed],
                    "untested minimum",
                )
        _require(
            row["topological_order"] == [1, 2, 3] and row["quadratic_trials"] == [5, 10, 0, 3],
            "inconsistent backend computations",
        )
    _require(not expected, "missing interpreter and resolution")


def check_discovery(record: Row, *, wheel_hash: str, members: int) -> None:
    """Reconcile the two host bindings, separate verification and installed clients."""
    installed = record["installed"]
    artifacts = record["sha256"]["artifacts"]
    _require(
        [v for k, v in artifacts.items() if k.endswith(".whl")] == [wheel_hash]
        and sum(k.endswith(".tar.gz") for k in artifacts) == 1
        and installed["members"] == members
        and installed["modules_checked"] > 200
        and installed["origin"].endswith("/site-packages/librsi")
        and record["binding_conforms"] is True,
        "unverified installation",
    )
    project = record["project"]
    _require(
        project["examples_checked"] >= 44 and project["cases"] == 16, "missing freshness check"
    )
    guided, manual = record["guided"], record["manual"]
    _require(guided["tampering_rejected"] and guided["adoption_denied"], "missing negative result")
    _require(
        guided["callbacks"] == guided["host_fields"] == []
        and guided["custom_host_lines"] == 0
        and manual["callbacks"] == ["prepare", "evaluate"]
        and len(manual["host_fields"]) == 8
        and manual["custom_host_lines"] == 45,
        "missing implementation costs",
    )
    _require(
        guided["comparisons"] == manual["comparisons"]
        and guided["spent"] == manual["spent"] == {"dollars": 0, "evaluations": 10},
        "host comparison differs",
    )
    for r in [guided, manual]:
        elapsed = r["seconds_through_audit"]
        _require(
            r["active"] == {"selector": "sorted"}
            and r["behavior"] == 1
            and math.isfinite(elapsed)
            and elapsed > 0,
            "missing comparison",
        )
    example = record["documented_example"]
    _require(
        example["qualification"]
        and example["status"] == "completed"
        and example["recommended"] < example["baseline"]
        and example["rollback"]["checks"]
        and record["legacy"]["replayed_without_evaluation"]
        and all(record["missing"].values()),
        "incomplete guide or legacy result",
    )
    client = record["consumer"]
    checks = client["verify"]["checks"]
    _require(
        client["cli_completed"]
        and client["extra_local_evaluations"] == 16
        and client["undo"]["checks"] == checks
        and [x["group"] for x in checks] == ["development", "confirmation", "verification", "audit"]
        and all(x["cases"] == 4 and x["saved"] > 0 for x in checks)
        and client["verify"]["status"] == "verified"
        and client["verify"]["root"] == guided["candidate"]
        and client["undo"]["status"] == "restored"
        and client["undo"]["source_root"] == guided["source"],
        "incomplete independent check",
    )
    stats = guided["comparisons"]
    _require(
        stats["unit"] == "integer comparisons"
        and stats["count"] == 4
        and stats["baseline"] - stats["candidate"] == checks[2]["saved"] / 4,
        "verification effect differs",
    )
    q = record["qualification"]
    _require(
        q["isolated"]
        and q["planned"] != q["completed"]
        and q["rejected"] == "stale approval before effects"
        and q["cli"]["status"] == "paused"
        and q["cli"]["spent"]["dollars"] + q["resumed"]["amount"]
        == q["resumed"]["spent"]["dollars"]
        and q["service"] == dict(http=200, mcp="matched", read="matched", read_only=403)
        and q["regression"]["rejected_ms"] > q["regression"]["before_ms"],
        "incomplete consumer paths or invoice",
    )
