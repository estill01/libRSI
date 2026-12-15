"""Collect and check focused consumer observations from a trusted local build.

Assembly is separate from validation. Include only the testcase name, timestamp
and duration for the extra transport reports, dropping host metadata.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / "evidence"
PYTHONS = {"312": "3.12.14", "313": "3.13.5", "314": "3.14.10"}
SEPARATE = ("discovery-runtime", "ranges", "exchange-runtime", "exchange-times")
REPORTS = (*SEPARATE, "examples")
type Row = dict[str, Any]
PINS: dict[str, str] = {
    "discovery-runtime": "5375be6bc0669559a2bafc621139421eb9c1611e18eaf66d12aa87f42684c1b2",
    "examples": "745d98f7375a5efe614d6eb853713afbb3bed8736112da932d42f45768994f03",
    "exchange-runtime": "0f0348fd7d08084e34fa9092325a4256ba870e3bb611cc7207c55c3ad3b2631e",
    "exchange-times": "226511d61bce2ffb676e438f976eca625263351af94c936f19e4157ff4b7717e",
    "ranges": "a35290c434392de78a6610a5afdc4d6a05c9e0a3f21ee04e9ef7120743a60210",
}
TRANSPORT = {
    "transport": ["test_installed_offline_example_crosses_cli_http_and_mcp"],
    "provider": [
        *(
            f"test_consumer_programs_run_and_replay_on_every_transport[{name}]"
            for name in ("cli", "http", "mcp")
        ),
        "test_bound_authority_and_rates_are_not_client_options",
        "test_ambiguous_goals_and_invalid_declarations_fail_at_registration",
        "test_worker_may_only_select_a_fixed_policy_index",
        "test_exact_planning_refuses_insufficient_rates_before_provider_or_storage",
        "test_transferred_policy_is_retested_and_loses_on_fresh_contamination",
    ],
}


def require(valid: object, reason: str) -> None:
    if not valid:
        raise ValueError(reason)


def helper(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(path: Path) -> Any:
    return json.loads(path.read_bytes())


def junit(path: Path, group: str) -> Row:
    original = path.read_bytes()
    (suite,) = ET.fromstring(original).findall("testsuite")
    require(
        all(suite.get(key) == "0" for key in ("errors", "failures", "skipped")), "nonpassing suite"
    )
    tests = suite.findall("testcase")
    require(
        [r.get("name") for r in tests] == TRANSPORT[group]
        and all(len(r) == 0 for r in tests)
        and suite.get("tests") == str(len(tests)),
        "different installed tests",
    )
    return dict(
        started=suite.attrib["timestamp"],
        raw_sha256=hashlib.sha256(original).hexdigest(),
        passed={r.attrib["name"]: float(r.attrib["time"]) for r in tests},
    )


def assemble(directory: Path, build: Any) -> Row:
    require((directory / "head").read_text().strip() == build.REVISION, "different candidate")
    build.artifacts(directory / "dist")
    examples: Row = dict(
        revision=build.REVISION,
        wheel=build.DIGESTS[build.WHEEL],
        matrix={
            py: {
                k: read(directory / f"{k}_{key}.json")
                for k in ("base", "check", "digits", "stockroom")
            }
            for key, py in PYTHONS.items()
        },
        suites={group: junit(directory / f"{group}.xml", group) for group in TRANSPORT},
        test_inputs={
            f: build.sha(directory / "src" / f)
            for f in ("tests/test_audit_runtime.py", "tests/test_audit_provider.py")
        },
        **{
            key: read(directory / f"{key}.json")
            for key in ("transfer", "sessions", "stopping", "reuse", "reused")
        },
    )
    require(
        (directory / "reuse.json").read_bytes() == (directory / "reused.json").read_bytes(),
        "nonrepeatable advice",
    )
    return {**{name: read(directory / f"{name}.json") for name in SEPARATE}, "examples": examples}


def compare(trial: Row, *, calls: int, active: str, choice: str) -> None:
    """Recompute measured differences, sign counts and the predeclared interval."""
    metric = trial["verification"]
    values = metric["deltas"]
    require(
        metric["method"] == "student"
        and metric["alpha"] == 0.05
        and len(values) == metric["n"] == 8,
        "missing validation group",
    )
    mean = statistics.fmean(values)
    radius = 2.3646242515927844 * statistics.stdev(values) / math.sqrt(len(values))
    require(
        all(
            math.isclose(a, b, rel_tol=1e-8, abs_tol=1e-7)
            for a, b in (
                (mean, metric["baseline"] - metric["candidate"]),
                (mean, metric["mean"]),
                (mean - radius, metric["lower"]),
                (mean + radius, metric["upper"]),
            )
        ),
        "validation statistic",
    )
    require(
        metric["wins"] == sum(x > 0 for x in values)
        and metric["losses"] == sum(x < 0 for x in values)
        and metric["ties"] == values.count(0),
        "sign count",
    )
    require(
        trial["calls"] == trial["maximum_calls"] == calls and trial["active"] == {"method": active},
        "exposure or activation",
    )
    # These are observations of this build. A different result requires a new review.
    require(
        trial["decision"] == "qualified"
        and trial["suggested"] == {"method": choice}
        and trial["net_positive"] is True
        and metric["lower"] > metric["threshold"],
        "unsupported recommendation",
    )


def examples(record: Row, wheel: str, members: int) -> None:
    require(
        record["wheel"] == wheel and record["matrix"].keys() == set(PYTHONS.values()),
        "incomplete base matrix",
    )
    for py, observed in record["matrix"].items():
        env = observed["base"]
        check = observed["check"]
        versions = {k.lower(): v for k, v in env["packages"].items()}
        require(
            env["python"] == py
            and env["wheel"] == wheel
            and env["members"] == members == check["verified_members"]
            and versions["librsi"] == "0.3.0"
            and len(check["backend_versions"]) == 10
            and all(versions.get(k.lower()) == v for k, v in check["backend_versions"].items())
            and check["recommendation"] == "qualified",
            "incomplete installed base",
        )
        compare(observed["stockroom"], calls=120, active="scan", choice="index")
        compare(observed["digits"], calls=132, active="current", choice="lookup:vectorized")
    require(record["suites"].keys() == TRANSPORT.keys(), "missing transport reports")
    for group, selection in TRANSPORT.items():
        got = record["suites"][group]["passed"]
        require(
            set(got) == set(selection) and all(math.isfinite(v) and v >= 0 for v in got.values()),
            "transport evidence",
        )
    x = record["transfer"]
    require(
        x["sha256"] == wheel
        and x["trial"] == "eligible"
        and x["monitor"] == "withdraw"
        and x["advice"] == ["code", "default"]
        and x["validation"][-3:]
        == ["32 queries clear", "1 query violated", "16 queries inapplicable"],
        "transfer controls",
    )
    s = record["sessions"]
    require(
        all(s[k]["audit_supported"] is True for k in ("quadratic", "support"))
        and all(s[k]["audit_supported"] is False for k in ("overfit", "slow_tail"))
        and s["missing_survey"]["status"] == "needs-information"
        and s["accuracy"]["after_decision"]["spent"] == {"dollars": 96}
        and s["combined"]["after_decision"]["spent"] == {"dollars": 83}
        and s["combined"]["after_decision"]["status"] == "cancelled",
        "offline session controls",
    )
    delayed, found, flat, exhausted = record["stopping"]
    require(
        found["audit_supported"]
        and not delayed["audit_supported"]
        and len(found["probes"]) <= 2
        and exhausted["spent"]["dollars"] - flat["spent"]["dollars"] == 16
        and not exhausted["audit_supported"]
        and all(row["active"] == delayed["active"] for row in [found, flat, exhausted]),
        "stopping controls",
    )
    reuse = record["reuse"]
    long = reuse["long_horizon"]
    require(
        reuse == record["reused"]
        and reuse["historical_evaluations_per_profile"] == 48
        and reuse["short_horizon"]["selector_evaluations"] == 0
        and long["first_method"] == "grid"
        and long["selector_evaluations"] == 54
        and long["audit"] == "qualified"
        and long["recommended"] == {"wait": 0}
        and long["active"] == {"wait": 63},
        "replay or reuse cost",
    )


def validate(records: Row, build: Any) -> None:
    checked = build.reviewed()
    wheel = checked["artifacts"][build.WHEEL]
    members = checked["members"]
    results = helper("installed_results")
    discovery = records["discovery-runtime"]
    require(discovery["sha256"]["artifacts"] == checked["artifacts"], "different source package")
    results.check_discovery(discovery, wheel_hash=wheel, members=members)
    results.check_ranges(records["ranges"], wheel_hash=wheel, members=members)
    service = records["exchange-runtime"]
    require(
        checked["artifacts"].items() <= service["sha256"].items()
        and service["installed"]["installed_files"] == members
        and service["guides"]["private_restored"] is True
        and service["guides"]["anonymous_private_denied"] is True
        and not service["browser"]["errors"]
        and service["browser"]["initial"] == service["browser"]["final"] == 10,
        "missing service or restore",
    )
    kit = service["temporary_kit"]["measurements"]
    require(
        [m["python"] for m in kit] == list(PYTHONS.values())
        and all(
            m["assets"] == 3 and m["restored"] and m["readers"] == 4 and m["releases"] == 10
            for m in kit
        ),
        "incomplete restored kit",
    )
    timing = records["exchange-times"]
    require(
        timing["candidate"]["wheel_sha256"] == wheel
        and timing["candidate"]["commit"] == checked["revision"] == records["examples"]["revision"],
        "different measurements",
    )
    helper("compare_exchange").check(timing)
    examples(records["examples"], wheel, members)


def path(directory: Path, name: str, build: Any) -> Path:
    return directory / f"{name}-{build.REVISION[:7]}.json"


def verify() -> Row:
    build = helper("candidate")
    require(set(PINS) == set(REPORTS), "receipt set changed")
    values = {}
    for name, pin in PINS.items():
        target = path(EVIDENCE, name, build)
        require(build.sha(target) == pin, f"unreviewed {name} receipt")
        values[name] = read(target)
    validate(values, build)
    return values


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assemble", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.assemble:
        if not args.output:
            parser.error("Use an unused output directory")
        source = helper("candidate")
        records = assemble(args.assemble, source)
        validate(records, source)
        args.output.mkdir()
        fingerprints = {}
        for name, report in records.items():
            target = path(args.output, name, source)
            if name == "examples":
                data = (
                    json.dumps(report, sort_keys=True, allow_nan=False, indent=2).encode() + b"\n"
                )
            else:
                data = (args.assemble / f"{name}.json").read_bytes()
                require(json.loads(data) == report, "report changed during assembly")
            target.write_bytes(data)
            fingerprints[name] = source.sha(target)
        print(json.dumps(fingerprints, sort_keys=True))
    else:
        verify()
        print("Verified installed applications, services, timings, versions and packages.")
