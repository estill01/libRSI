"""Qualify Discovery from a trusted local build without importing its source tree.

Use Linux, libseccomp, a driver with packaging and a populated offline uv cache.

    python3 -IB docs/implementation/audit/verify_discovery_runtime.py DIST \
        --source EXPORTED_SOURCE --python /path/to/python3.12 --cache-dir .venv/.cache/uv

The driver audits both archives against the chosen source snapshot. A disposable,
frozen service installation runs the packaged qualification scenario and a project
created after the build. Each handoff command gets its own isolated interpreter.
Use --seed with the hexadecimal seed from a prior receipt to repeat a project.

Elapsed times include setup through the audit, excluding installation and handoff.
The manual host implements the same two selectors on trusted, generated cases.
Code counts measure this particular binding. Timing and counts do not estimate
developer effort, population effects, field readiness or speed improvements.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import runpy
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from contextlib import chdir
from pathlib import Path
from typing import Any

GUIDE = "docs/discovery-guide.md"
AUDITOR = "tests/block26_release_audit.py"
QUALIFY = "tools/qualify_discovery.py"
CHECK = "tools/check_install.py"
EXAMPLE = "examples/discovery_project.py"
STAGE = ("uv.lock", "pyproject.toml", GUIDE, QUALIFY, CHECK, EXAMPLE, "examples/session_support.py")
SPEND = {"evaluations": 10, "dollars": 0}
type Record = dict[str, Any]


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args: str | Path, factory: bool = False, timeout: int = 45) -> str:
    env = os.environ.copy()
    if factory:
        # The installed CLI needs only the operator's own trusted factory.
        env["PYTHONPATH"] = str(Path("operator").resolve())
    with subprocess.Popen(
        args, env=env, stdout=subprocess.PIPE, text=True, start_new_session=True
    ) as process:
        try:
            output, _ = process.communicate(timeout=timeout)
        except BaseException:
            os.killpg(process.pid, signal.SIGKILL)
            raise
        if process.returncode:
            raise RuntimeError(f"{args[0]} exited with {process.returncode}")
        return output.strip()


def blocks(language: str) -> list[str]:
    fence = "```"
    return re.findall(fence + language + r"\n(.*?)\n" + fence, Path(GUIDE).read_text(), re.S)


def scan(wheel: Path, sdist: Path) -> Record:
    """Reject conspicuous private keys, literal bearer credentials and URL passwords."""
    pattern = re.compile(
        rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|"
        rb"(?i:authorization[\]\"':\s=]{1,12}bearer [\w.-]{24,}|https?://[^/@:\s]{1,128}:[^/@\s]{8,128}@)"
    )
    text = (
        ".py",
        ".md",
        ".json",
        ".txt",
        ".toml",
        ".lock",
        ".csv",
        ".css",
        ".js",
        ".html",
        "PKG-INFO",
    )
    count = 0
    with tarfile.open(sdist) as archive:
        for item in archive:
            if item.isfile() and item.name.endswith(text) and item.size < 8 << 20:
                stream = archive.extractfile(item)
                assert stream is not None
                with stream:
                    assert not pattern.search(stream.read()), (
                        f"Review sensitive text in {item.name}"
                    )
                count += 1
    with zipfile.ZipFile(wheel) as contents:
        for name in contents.namelist():
            assert not pattern.search(contents.read(name)), f"Review sensitive text in {name}"
        return dict(wheel_members=len(contents.namelist()), sdist_text_under_8_mib=count)


def stage(source: Path, dist: Path) -> tuple[Path, Record]:
    """Run the project's original MIT license, payload, RECORD and study-input checks."""
    audit = source / AUDITOR
    hashes = json.loads(run(sys.executable, "-IB", audit, "--license", "MIT", dist))
    (wheel,) = dist.glob("*.whl")
    (sdist,) = dist.glob("*.tar.gz")
    assert hashes == {wheel.name: sha(wheel), sdist.name: sha(sdist)}
    prefix = sdist.name.removesuffix(".tar.gz") + "/"
    with tarfile.open(sdist) as archive:
        for name in STAGE:
            stream = archive.extractfile(prefix + name)
            assert stream is not None
            with stream:
                content = stream.read()
            assert content == (source / name).read_bytes()
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            Path(name).write_bytes(content)
    return wheel, {
        "artifacts": hashes,
        "license": sha(source / "LICENSE"),
        "benchmark_license": sha(source / "docs/benchmarks/discovery/inputs/LICENSE.md"),
        "auditor": sha(audit),
        "helper": sha(Path(__file__)),
        "staged": {name: sha(Path(name)) for name in STAGE},
    }


def install(python: Path, wheel: Path) -> Path:
    """Use the source lock and a clean copy of the service dependencies."""
    prefix = Path.cwd() / "consumer"
    os.environ["UV_PROJECT_ENVIRONMENT"] = str(prefix)
    options = ("--quiet", "--offline", "--no-python-downloads", "--no-build", "--link-mode", "copy")
    run(
        "uv",
        "sync",
        *options,
        "--no-dev",
        "--frozen",
        "--no-install-project",
        "--extra",
        "service",
        "--python",
        python,
        timeout=120,
    )
    runtime = prefix / "bin/python"
    run("uv", "pip", "install", *options, "--no-deps", "--python", runtime, wheel)
    run("uv", "pip", "check", "--quiet", "--offline", "--python", runtime)
    return runtime


def project(source: Path, seed: str) -> Record:
    """Give the two workflows the same owner references, cases and finite objective."""
    name = "sluice_" + seed
    function = "lowest_" + seed
    module = f"def {function}(gauges):\n    return sorted(gauges)[0]\n"
    tests = [f"from {name} import {function}", "", "def test_readings():"]
    cases = []
    rng = random.Random(int(seed, 16))
    for index in range(16):
        # Include negative values and tied minima in each shuffled integer-list case.
        floor = -10000 - index
        values = [floor, floor, *rng.sample(range(-8000, 8001), 16)]
        rng.shuffle(values)
        tests.append(f"    assert {function}({values}) == {floor}")
        cases.append([values, floor])
    (folder := Path("original")).mkdir()
    (folder / f"{name}.py").write_text(module)
    (folder / "test_gauges.py").write_text("\n".join(tests) + "\n")
    # This inert, synthetic private file must stay out of all inventories and handoffs.
    (folder / "private_notes.py").write_text("raise AssertionError('PRIVATE_GAUGE_MARKER')\n")
    Path("owner.json").write_text(json.dumps(cases))
    examples = list((source / "examples").rglob("*.py"))
    assert examples
    for path in examples:
        sample = path.read_bytes()
        assert function.encode() not in sample
        assert all(str(values).encode() not in sample for values, _ in cases)
    return dict(
        seed=seed,
        entry=f"{name}:{function}",
        examples_checked=len(examples),
        cases=len(cases),
        cases_sha256=sha(Path("owner.json")),
    )


# The owner supplies this registration explicitly in the comparison workflow.
# It operates only on known, generated data. No project module is imported.
_HOST = """from pathlib import Path
import json
from librsi.discovery import DiscoverySpec
from librsi.identity import digest
from librsi.sessions import Batch, Case, Cohort, Cohorts, Criterion, Goal, Host, Metric, Scope

def registration():
    data = json.loads(Path("owner.json").read_text())
    answers = {digest(values): answer for values, answer in data}
    rows = sorted([Case(digest(v), v) for v, _ in data], key=lambda c: c.case_id)
    phases = ("development", "confirmation", "verification", "audit")
    panels = [Cohort(name, rows[i::4]) for i, name in enumerate(phases)]
    cohorts = Cohorts(panels[0], [panels[1]], [panels[2]], [panels[3]])
    work = Metric("comparisons", "integer comparisons", "minimize",
                  "mean ordering comparisons per call", "gauge readings", "counter-v1", "sort")
    behavior = Metric("behavior", "fraction", "maximize", "matches literal assertion",
                      "gauge readings", "equality-v1", "owner checks", aggregation="rate")
    goal = Goal((Criterion(work), Criterion(behavior, role="constraint", scope="case")))
    initial = {"selector": "sorted"}

    def evaluate(config, cohort, *, ledger):
        ledger.charge(evaluations=1)
        class Reading(int):
            comparisons = 0
            def __lt__(self, other):
                Reading.comparisons += 1
                return int.__lt__(self, other)
        observed = []
        for case in cohort.cases:
            values = list(map(Reading, case.payload))
            Reading.comparisons = 0
            result = min(values) if config["selector"] == "min" else sorted(values)[0]
            observed.append(dict(comparisons=Reading.comparisons,
                                 behavior=int(result == answers[case.case_id])))
        return Batch(observed, actual={"evaluations": 1, "dollars": 0})

    def prepare(*, ledger):
        runs = [evaluate(initial, cohorts.development, ledger=ledger).rows for _ in range(2)]
        assert runs[0] == runs[1] and all(row["behavior"] for row in runs[0])
        return {}

    return Host(
        target_id="gauges", initial=initial, scope=Scope({"selector": ["sorted", "min"]}),
        cohorts=cohorts, evaluate=evaluate, metrics={m.key: m for m in goal.metrics},
        caps={"evaluations": 10, "dollars": 0},
        costs={s: {"evaluations": 2, "dollars": 0} for s in ("preparation", "search", *phases[1:])},
        prepare=prepare, goal=goal, candidates=[{"selector": "min"}], census=True, max_rounds=1,
        discovery=DiscoverySpec("gauges-v1", "owner"),
    )
"""

_FACTORY = """
def service_factory(*, data_directory, limits):
    from librsi.service import LibRSIService
    import librsi, sys
    assert Path(librsi.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    return LibRSIService.local(data_directory, limits=limits, discovery_targets={"app": registration()})
"""


def _observation(plan: Record, report: Record, seconds: float) -> Record:
    assert plan["ready"] and not plan["questions"]
    assert plan["projected_cost"]["minimum"] == SPEND
    assert report["status"] == "completed" and report["target_met"] and report["audit_supported"]
    assert report["active"] == report["baseline"] == {"selector": "sorted"}
    assert report["recommended"] == {"selector": "min"} and not report["publication"]
    assert report["spent"] == SPEND
    measured = report["review"]["measured"]
    assert measured["behavior"]["failed_cases"] == 0 and measured["behavior"]["candidate"] == 1
    work = measured["comparisons"]
    assert work["baseline"] > work["candidate"] == 17 and work["count"] == 4
    return dict(
        plan=plan["root"],
        outcome=report["outcome_root"],
        spent=report["spent"],
        questions=len(plan["questions"]),
        seconds_through_audit=seconds,
        active=report["active"],
        comparisons={k: work[k] for k in ("baseline", "candidate", "unit", "count")},
        behavior=measured["behavior"]["candidate"],
    )


def _legacy() -> Record:
    from librsi.autonomous import RSI, Budget, Objective, Target

    target = Target("weight", {"bias": 0}, {"bias": [0, 1, 2]})
    arguments: Record = dict(
        target=target,
        objective=Objective(minimize="loss"),
        search="grid",
        development_cases=[1, 2],
        qualification_cases=[3, 4],
        budget=Budget(evaluations=5, model_calls=0),
    )
    result = RSI.open("legacy").improve(
        **arguments, evaluator=lambda config, x: abs(config["bias"] - 1) + x
    )
    assert result.disposition == "qualified" and result.best_candidate == {"bias": 1}
    assert not result.adopted
    reopened = RSI.open("legacy")

    def forbidden(*args: Any) -> float:
        raise AssertionError("A replay must never call the evaluator")

    assert reopened.improve(**arguments, evaluator=forbidden) == result
    assert reopened.history() == (result.to_dict(),) and reopened.active(target) == target.initial
    return dict(
        disposition=result.disposition,
        active=dict(target.initial),
        replayed_without_evaluation=True,
    )


def _missing(request: str) -> Record:
    from librsi.discovery.client import Discovery

    questions = {}
    for occasion, module in (
        ("no_tests", "def minimum(values):\n    return sorted(values)[0]\n"),
        ("unsupported", "raise AssertionError('never execute this module')\n"),
    ):
        folder = Path(occasion)
        folder.mkdir()
        path = folder / "measure.py"
        path.write_text(module)
        journal = Path(occasion + "_state")
        client = Discovery.project(journal, folder)
        plan = client.preview("project", request)
        assert not plan["ready"] and plan["status"] == "needs-information"
        assert 1 <= len(plan["questions"]) <= 2
        assert any("trusted tests" in q for q in plan["questions"])
        assert (
            client.run("project", request, request_id="unsupported", plan_root=plan["root"]) == plan
        )
        assert (
            not journal.exists() and list(folder.iterdir()) == [path] and path.read_text() == module
        )
        questions[occasion] = plan["questions"]
    return questions


def _probe() -> Record:
    """Executed from a temporary copy by the installed interpreter only."""
    import inspect
    from importlib import metadata

    import librsi
    from librsi.discovery.client import Discovery
    from librsi.discovery.handoff import open_handoff
    from librsi.identity import digest
    from librsi.sessions import Host

    prefix = Path(sys.prefix).resolve()
    assert sys.flags.isolated and prefix == Path("consumer").resolve()
    assert Path(librsi.__file__).resolve().is_relative_to(prefix)
    forbidden = [Path(name) for name in json.loads(Path("exclude-imports.json").read_bytes())]
    assert not any(Path(p).resolve() == Path.cwd() for p in sys.path)
    assert not any(Path(p).resolve().is_relative_to(base) for p in sys.path for base in forbidden)
    package = Path(librsi.__file__).resolve().parent
    verified_files = runpy.run_path(CHECK)["installed_files"]()
    schemas = {
        p: sha(package / p)
        for p in ("providers/compatibility.json", "conformance/shared-utilities.json")
    }
    owner, binding = blocks("python")
    exec(compile(binding, GUIDE, "exec"), {})
    before_export, export = owner.rsplit("\nbundle = ", 1)
    profile, source = Path("profile"), Path("original")
    scope: Record = dict(profile=profile, source=source)
    started = time.perf_counter()
    exec(compile(before_export, GUIDE, "exec"), scope)
    guided = _observation(scope["plan"], scope["report"], time.perf_counter() - started)
    exec(compile("bundle = " + export, GUIDE, "exec"), scope)
    bundle, request, report = scope["bundle"], scope["request"], scope["report"]
    assert bundle["status"] == "qualified" and not bundle["applied"] and bundle["kind"] == "code"
    assert bundle["source_root"] == scope["plan"]["inventory_root"]
    assert bundle["receipts_root"] == digest(report["receipts"])
    assert bundle["patch"] and bundle["inverse_patch"]
    assert "PRIVATE_GAUGE_MARKER" not in json.dumps([bundle, scope["plan"], report])
    (entry,) = scope["plan"]["inventory"]["entry_points"]
    module = entry.split(":")[0]
    assert module not in sys.modules and "test_gauges" not in sys.modules
    assert "min(gauges)" in bundle["artifact"]["candidate"][module + ".py"]
    root = bundle["root"]
    open_handoff(bundle, expected_root=root)
    try:
        open_handoff({**bundle, "patch": "altered"}, expected_root=root)
    except ValueError as exc:
        assert "patch" in str(exc)
    else:
        raise AssertionError("A changed patch passed the handoff check")
    Path("bundle.json").write_text(json.dumps(bundle))
    reopened = Discovery.project(profile, source)
    assert reopened.report("project", "first")["outcome_root"] == guided["outcome"]
    assert reopened.export("project", "first") == bundle
    replay = reopened.replay("project", "first")
    invoice = replay["invoice"]
    assert invoice["complete"] and invoice["spent"] == SPEND and len(replay["decisions"]) == 1
    try:
        reopened.apply(
            "project",
            "first",
            artifact_root=bundle["artifact_root"],
            target_root=bundle["target_root"],
            approval_id="no-grant",
        )
    except PermissionError as exc:
        assert "outside this grant" in str(exc)
    else:
        raise AssertionError("The project host permitted adoption")
    guided.update(
        setup=[
            "Point Discovery.project at state and source",
            "Preview the goal",
            "Run the approved plan",
        ],
        custom_host_lines=0,
        host_fields=[],
        callbacks=[],
        entry=entry,
        invoice=invoice["root"],
        bundle=root,
        receipts=bundle["receipts_root"],
        source=bundle["source_root"],
        candidate=bundle["candidate_root"],
        tampering_rejected=True,
        adoption_denied=True,
    )

    # Same goal, owner answers, panel split, candidate and evaluation allowances.
    started = time.perf_counter()
    host = runpy.run_path("operator/integration.py")["registration"]()
    manual_client = Discovery("state", {"app": host})
    plan = manual_client.preview("app", request)
    manual_report = manual_client.run("app", request, request_id="manual", plan_root=plan["root"])
    manual = _observation(plan, manual_report, time.perf_counter() - started)
    assert manual["comparisons"] == guided["comparisons"]
    fields = [
        k
        for k, v in inspect.signature(Host).parameters.items()
        if v.default is inspect.Parameter.empty
    ]
    assert len(fields) == 8 and all(getattr(host, k) is not None for k in fields)
    callbacks = [k for k in ("prepare", "evaluate") if callable(getattr(host, k))]
    manual.update(
        setup=[
            "Prepare owner cases and panels",
            "Register evaluator, baseline checks, metrics and caps",
            "Bind the host to Discovery",
            "Preview the goal",
            "Run the approved plan",
        ],
        custom_host_lines=sum(bool(line.strip()) for line in _HOST.splitlines()),
        host_fields=fields,
        callbacks=callbacks,
    )
    Path("preview.json").write_text(json.dumps({"request": {"objective": request}}))
    Path("approved.json").write_text(
        json.dumps(
            {"request": {"objective": request}, "request_id": "manual", "plan_root": plan["root"]}
        )
    )
    legacy = _legacy()
    missing = _missing(request)
    loaded = {
        name: Path(origin).resolve()
        for name, m in sys.modules.items()
        if (name == "librsi" or name.startswith("librsi."))
        and (origin := getattr(m, "__file__", None))
    }
    assert all(p.is_relative_to(package) for p in loaded.values())
    return dict(
        installed=dict(
            python=sys.version.split()[0],
            version=metadata.version("librsi"),
            origin=str(package.relative_to(prefix)),
            modules_checked=len(loaded),
            members=verified_files,
            schemas=schemas,
        ),
        guided=guided,
        manual=manual,
        legacy=legacy,
        missing=missing,
        binding_conforms=True,
    )


def tree(folder: str) -> Record:
    root = Path(folder)
    return {p.relative_to(root).as_posix(): sha(p) for p in root.rglob("*") if p.is_file()}


def consume(runtime: Path, guided: Record) -> Record:
    """Replay both handoff commands independently, with the separately retained pin."""
    _, handoff, cli = blocks("bash")
    results = {}
    for line, operation in zip(handoff.splitlines(), ("verify", "undo"), strict=True):
        command = shlex.split(line)
        assert command[:4] == ["python", "-m", "librsi.discovery.consumer", operation]
        assert command[-2:] == ["--root", "ROOT"]
        outcome = json.loads(run(runtime, "-IB", *command[1:-1], guided["bundle"]))
        assert {row["group"] for row in outcome["checks"]} == {
            "development",
            "confirmation",
            "verification",
            "audit",
        }
        assert all(row["cases"] == 4 and row["saved"] > 0 for row in outcome["checks"])
        results[operation] = outcome
    assert (
        results["verify"]["status"] == "verified"
        and results["verify"]["root"] == guided["candidate"]
    )
    assert (
        results["undo"]["status"] == "restored"
        and results["undo"]["source_root"] == guided["source"]
    )
    assert results["verify"]["checks"] == results["undo"]["checks"]
    admitted = tree("original")
    admitted.pop("private_notes.py")
    assert tree("restored-copy") == admitted
    changed = tree("verified-copy")
    assert (
        changed.keys() == admitted.keys()
        and changed["test_gauges.py"] == admitted["test_gauges.py"]
    )
    assert changed != admitted

    preview, approved = [shlex.split(line) for line in cli.splitlines()]
    assert preview[0] == approved[0] == "librsi"
    executable = runtime.parent / "librsi"
    plan = json.loads(run(executable, *preview[1:], factory=True))["data"]
    assert (
        plan["ready"]
        and plan["root"] == json.loads(Path("approved.json").read_bytes())["plan_root"]
    )
    output = run(executable, *approved[1:], factory=True)
    assert "Session status is completed." in output and "Spent $0, 10 evaluations" in output
    return dict(
        **results, extra_local_evaluations=16, operator_cli_plan=plan["root"], cli_completed=True
    )


def verify(source: Path, dist: Path, python: Path, seed: str) -> Record:
    wheel, hashes = stage(source, dist)
    (sdist,) = dist.glob("*.tar.gz")
    scan_counts = scan(wheel, sdist)
    started = time.perf_counter()
    runtime = install(python, wheel)
    installation = time.perf_counter() - started
    scenario = project(source, seed)
    original = tree("original")
    Path("operator").mkdir()
    Path("operator/integration.py").write_text(_HOST + _FACTORY)
    Path("exclude-imports.json").write_text(
        json.dumps([str(source), str(Path(__file__).resolve().parents[3])])
    )
    shutil.copyfile(Path(__file__), "probe.py")
    assert sha(Path("probe.py")) == hashes["helper"]
    study = json.loads(run(runtime, "-IB", "probe.py", "--installed-probe"))
    assert study["guided"]["entry"] == scenario["entry"]
    package = runtime.parent.parent / study["installed"]["origin"]
    with zipfile.ZipFile(wheel) as archive:
        expected = {name for name in archive.namelist() if name.startswith("librsi/")}
        assert len(expected) == study["installed"]["members"]
        assert all((package.parent / name).read_bytes() == archive.read(name) for name in expected)
    for name, checksum in study["installed"]["schemas"].items():
        assert checksum == sha(source / "src/librsi" / name)
    consumer = consume(runtime, study["guided"])
    assert tree("original") == original

    trial, _, _ = blocks("bash")
    argv = shlex.split(trial)
    assert argv == ["python", EXAMPLE, "./selector-study"]
    example = json.loads(run(runtime, "-IB", *argv[1:]))
    assert (
        example["status"] == "completed" and example["qualification"] and example["spent"] == SPEND
    )
    assert example["behavior"] == 1 and example["recommended"] < example["baseline"]
    assert example["active"] == {"selector": "sorted"} and example["change"] == {"selector": "max"}
    assert example["source_root"] == example["rollback"]["source_root"]
    assert tree("selector-study/original") == tree("selector-study/restored")

    installed = json.loads(run(runtime, "-IB", QUALIFY, "--clients", timeout=120))
    assert installed["isolated"] and installed["rejected"] == "stale approval before effects"
    assert installed["cli"]["status"] == "paused" and installed["resumed"]["spent"] == {
        "dollars": 96
    }
    assert installed["service"] == dict(http=200, mcp="matched", read="matched", read_only=403)
    assert installed["regression"]["rejected_ms"] > installed["regression"]["before_ms"]
    assert all(sha(dist / name) == digest for name, digest in hashes["artifacts"].items())
    assert all(sha(Path(name)) == digest for name, digest in hashes["staged"].items())
    assert sha(Path(__file__)) == hashes["helper"] and sha(source / AUDITOR) == hashes["auditor"]
    return dict(
        sha256=hashes,
        sensitive_text_scan=scan_counts,
        uv=run("uv", "--version"),
        installation_seconds=installation,
        stages=[
            "Audit wheel, source distribution, MIT and benchmark inventory",
            "Install frozen service extra and wheel offline",
            "Construct owner project",
            "Run guide, adapter and manual registration",
            "Verify and undo in fresh processes",
            "Replay operator CLI and packaged scenarios",
        ],
        project=scenario,
        **study,
        consumer=consumer,
        documented_example=example,
        qualification=installed,
        limits=[
            "The generated entry and case set were checked against bundled examples only.",
            "The manual host directly implements the selectors. The guided path also isolates execution.",
            "Times cover one local run. Code counts describe the chosen registration. Authoring effort was not timed.",
            "The audit checks the approved payload and license pins. The text scan covers private key envelopes, bearer literals and URL passwords only.",
            "HTTP and MCP are in-process. Costs are simulated. No serving version was changed.",
        ],
    )


def main() -> None:
    if not sys.flags.isolated or not __debug__:
        sys.exit("Use an isolated Python with assertions enabled")
    if (
        sys.argv[1:] == ["--installed-probe"]
        and Path(__file__).resolve() == Path("probe.py").resolve()
    ):
        print(json.dumps(_probe(), allow_nan=False))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--python", required=True, type=Path)
    parser.add_argument("--cache-dir", required=True, type=Path)
    parser.add_argument("--seed", help="16 lower-case hexadecimal digits to repeat a fixture")
    args = parser.parse_args()
    seed = args.seed if args.seed is not None else secrets.token_hex(8)
    if not re.fullmatch("[0-9a-f]{16}", seed):
        parser.error("Use exactly 16 lower-case hexadecimal digits")
    source = args.source.resolve(strict=True)
    dist = args.dist.resolve(strict=True)
    python = args.python.absolute()
    cache = args.cache_dir.resolve(strict=True)
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="librsi-discovery-") as tmp, chdir(tmp):
        assert not Path(tmp).is_relative_to(source) and not Path(tmp).is_relative_to(
            Path(__file__).resolve().parents[3]
        )
        path = os.environ["PATH"]
        os.environ.clear()
        os.environ.update(
            HOME=tmp,
            TMPDIR=tmp,
            PATH=path,
            UV_CACHE_DIR=str(cache),
            UV_OFFLINE="1",
            UV_PYTHON_DOWNLOADS="never",
            PYTHONNOUSERSITE="1",
            LITELLM_LOCAL_MODEL_COST_MAP="True",
            OPENBLAS_NUM_THREADS="1",
            OMP_NUM_THREADS="1",
            LANG="C.UTF-8",
            TZ="UTC",
        )
        print(
            json.dumps(
                verify(source, dist, python, seed), sort_keys=True, indent=2, allow_nan=False
            )
        )


if __name__ == "__main__":
    main()
