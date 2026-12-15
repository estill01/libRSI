"""Qualify selected changes in an isolated installation, keeping raw per-case observations.

Supply a trusted Git archive of the candidate and the separately built wheel.
The freshly created test directory has no src tree. No pytest discovery
outside the explicit list, automatic plugins, CI jobs or project installs.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as meta
import json
import os
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zipfile import ZipFile

type Row = dict[str, Any]

# Require the reviewed concrete variants, including both storage implementations.
PARAMETERS: dict[str, tuple[str, ...]] = {
    "tests/test_tuning_scout.py::test_rank_collect_then_qualify_a_fresh_workflow": (),
    "tests/test_tuning_scout.py::test_permission_to_observe_never_approves_replay_or_expands_the_budget": (),
    "tests/test_tuning_operation.py::test_fixed_javascript_encoder_qualifies_after_independent_round_trip": (),
    "tests/test_impact_precision.py::test_true_group_difference_controls_the_net_decision_at_large_offsets": (),
    "tests/test_impact_precision.py::test_reopened_review_keeps_sub_ulp_charges_and_the_interrupted_call": (),
    "tests/test_exchange_live_revocation.py::test_committed_revocation_stops_remaining_callbacks_across_handles": (
        "False",
        "True",
    ),
    "tests/test_exchange_live_revocation.py::test_replay_does_not_recreate_missing_trial_authority": (),
    "tests/test_dsc_transfer_authority.py::test_permission_refusal_is_terminal_but_an_ordinary_failure_is_local": (),
    "tests/test_discovery_support.py::test_transfer_checks_and_publishes_under_one_scoped_owner": (
        "False",
        "True",
    ),
    "tests/test_discovery_support.py::test_consolidation_counts_support_once_including_the_rest_of_an_overlapping_row": (),
    "tests/test_search_branch_completion.py::test_manual_tell_after_parent_cancellation_does_not_update_portfolio": (),
    "tests/test_reuse_decision.py::test_decimal_ties_cannot_clear_the_nominal_or_stress_margin": (
        "0.4-0-0-0-insufficient-net-gain/original",
        "0.5-0-0.1-0.1-insufficient-net-gain/original",
        "0.5-0.2-0-0.1-cost-risk/original",
        "0.6-0.2-0.1-0.2-cost-risk/original",
    ),
    "tests/test_compact_checkpoints.py::test_compact_is_explicit_and_reduces_logical_bytes": (),
    "tests/test_fitter_and_replication.py::test_versioned_fitted_proxy_guides_development_only": (),
    "tests/test_measurement_issuance.py::test_hard_exit_requires_exact_receipt_and_new_paid_attempt": (),
    "tests/test_callback_issuance.py::test_hard_exit_blocks_unpaid_retries_across_native_callbacks": (
        "monitor-2-UnresolvedMonitoring",
        "selector-4-UnresolvedMeasurement",
        "context-9-UnresolvedEvaluation",
    ),
    "tests/test_audit_joint.py::test_measured_joint_failure_ties_rollback_and_recovery_to_two_verified_passes": (),
    "tests/test_audit_sessions.py::test_expired_publication_reconciles_without_new_review": tuple(
        f"{phase}-{recovered}"
        for phase in ("reserved", "dispatched", "settled")
        for recovered in (True, False)
    ),
    "tests/test_tuning_substitutes.py::test_matching_assertions_shortlist_without_running_a_substitute": (),
    "tests/test_contextual_controls.py::test_direct_veto_and_committed_invoice_survive_profile_reopen": (),
}

# Keep exact membership of the first build separate from subsequent additions.
FIRST_RECEIPT = "b87b72ac810bf4adfca173ff27224235fda4d622a106e6e896dd1fc760b1a33d"
FIRST_SELECTION = tuple(PARAMETERS)
PARAMETERS.update(
    {
        "tests/test_session_retry.py::test_second_handle_can_cancel_between_validation_and_the_fresh_report": (),
        "tests/test_session_retry.py::test_stopped_retry_detaches_one_report_and_keeps_the_original_bill": (
            "False",
            "True",
        ),
        "tests/test_journal_wal.py::test_process_exit_preserves_issued_and_committed_work_under_wal": (
            "False",
            "True",
        ),
        "tests/test_journal_wal.py::test_offline_profile_copy_recovers_outstanding_wal_receipt": (),
        "tests/test_journal_wal.py::test_wal_snapshot_stays_consistent_during_an_independent_commit": (),
    }
)
CASES = {ref: len(ids) or 1 for ref, ids in PARAMETERS.items()}
EXPECTED = [
    ref + suffix for ref, ids in PARAMETERS.items() for suffix in ([f"[{i}]" for i in ids] or [""])
]
HELPERS = [
    "tests/__init__.py",
    "tests/conftest.py",
    "tests/learning_store_support.py",
    "tests/exchange_fixtures.py",
    "tests/test_exchange_bridge.py",
    "tests/test_exchange_recipient.py",
    "tests/test_session_publication.py",
    "tests/test_session_routes.py",
    "tests/test_goal_contracts.py",
    "tests/test_dsc_knowledge.py",
    "tests/test_contextual_recursion.py",
    "tests/test_calibrated_evaluation.py",
    "tests/test_delegated_inputs.py",
    "tests/test_audit_computation.py",
    "tests/test_block9_reasoning_dispatch.py",
    "tests/test_adaptive_loop.py",
    "tests/test_autonomous.py",
    "benchmarks/__init__.py",
    "benchmarks/journal.py",
    "examples/strategy_reuse.py",
    "examples/operation_tuning.py",
    "docs/tuning-operation.md",
]
COPIES = sorted({ref.partition("::")[0] for ref in CASES}.union(HELPERS, ["pyproject.toml"]))
RUNNER = "docs/implementation/audit/observe.py"
BASE_ARGS = ["-q", "-p", "no:cacheprovider", "--tb=short"]
ARGS = [*BASE_ARGS, *CASES]
FLAGS = {
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "HF_HUB_OFFLINE": "1",
    "LITELLM_LOCAL_MODEL_COST_MAP": "True",
    "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
}
SCHEMA = "librsi.focused-observation/v1"


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def require(valid: object, note: str) -> None:
    if not valid:
        raise ValueError(note)


def package(name: str) -> bool:
    return name.startswith("src/librsi/") and "__pycache__" not in Path(name).parts


def inputs(root: Path) -> dict[str, str]:
    names = set(COPIES + ["uv.lock", RUNNER, "README.md", "LICENSE", "MANIFEST.in"])
    names.update(
        str(p.relative_to(root))
        for p in (root / "src/librsi").rglob("*")
        if p.is_file() and package(str(p.relative_to(root)))
    )
    return {key: digest((root / key).read_bytes()) for key in sorted(names)}


def archive_check(archive: Path, root: Path, revision: str, files: dict[str, str]) -> None:
    require(re.fullmatch("[a-f0-9]{40}", revision), "full Git commit required")
    observed = {}
    with tarfile.open(archive, "r:") as stream:
        require(stream.pax_headers.get("comment") == revision, "check Git archive revision")
        for member in stream:
            if member.isdir() or not (package(member.name) or member.name in files):
                continue
            require(member.isfile() and member.name not in observed, "ambiguous archive member")
            reader = stream.extractfile(member)
            if reader is None:
                raise ValueError("missing archive member")
            with reader:
                observed[member.name] = digest(reader.read())
    require(
        files == observed and root / RUNNER == Path(__file__).resolve(),
        "runner, harness or source differs from archive",
    )


def installed(wheel: Path, files: dict[str, str]) -> Path:
    """Compare source, wheel bytes and installed contents, including data files."""
    expected = {k.removeprefix("src/"): h for k, h in files.items() if package(k)}
    with ZipFile(wheel) as dist:
        names = [i for i in dist.namelist() if i.startswith("librsi/")]
        require(len(names) == len(expected) and set(names) == expected.keys(), "wheel manifest")
        for name in names:
            require(digest(dist.read(name)) == expected[name], "wheel differs from source")
    base = Path(str(meta.distribution("librsi").locate_file("librsi"))).resolve()
    require(
        base.is_relative_to(Path(sys.prefix).resolve()), "installation outside isolated environment"
    )
    actual = {
        str(p.relative_to(base.parent)): digest(p.read_bytes())
        for p in base.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    require(actual == expected and actual, "installed code differs from wheel")
    return base


def origins(base: Path) -> int:
    modules = {
        k: getattr(v, "__file__", None)
        for k, v in sys.modules.items()
        if k == "librsi" or k.startswith("librsi.")
    }
    require(
        "librsi" in modules
        and all(v and Path(v).resolve().is_relative_to(base) for v in modules.values()),
        "unexpected package import",
    )
    return len(modules)


def unique(pairs: list[tuple[str, Any]]) -> Row:
    fields = dict(pairs)
    require(len(fields) == len(pairs), "duplicate receipt field")
    return fields


def function(node: str) -> str:
    return node.partition("[")[0]


def check_nodes(nodes: list[str], *, first_build: bool = False) -> None:
    actual = set(nodes)
    expected = {n for n in EXPECTED if not first_build or function(n) in FIRST_SELECTION}
    require(
        len(nodes) == len(actual) == len(expected) and actual == expected,
        f"unreviewed test selection (missing {sorted(expected - actual)}, extra {sorted(actual - expected)}, duplicates {len(nodes) - len(actual)})",
    )


class Capture:
    def __init__(self) -> None:
        self.nodes: list[str] = []
        self.phases: dict[str, list[Row]] = {}

    def pytest_collection_finish(self, session: Any) -> None:
        self.nodes = [item.nodeid for item in session.items]
        try:
            check_nodes(self.nodes)
        except ValueError as exc:
            import pytest

            raise pytest.UsageError(str(exc)) from exc
        self.phases = {node: [] for node in self.nodes}

    def pytest_runtest_logreport(self, report: Any) -> None:
        self.phases[report.nodeid].append(
            dict(
                phase=report.when,
                outcome=report.outcome,
                nanoseconds=round(report.duration * 1e9),
                expected_failure=hasattr(report, "wasxfail"),
            )
        )


def verify_phases(record: Row, *, first_build: bool = False) -> None:
    require(
        record["schema"] == SCHEMA and type(record["exit"]) is int and record["exit"] == 0,
        "unverified observation",
    )
    require(
        record["command"] == ([*BASE_ARGS, *FIRST_SELECTION] if first_build else ARGS)
        and record["environment"] == FLAGS,
        "different test selection",
    )
    nodes = record["collected"]
    check_nodes(nodes, first_build=first_build)
    require(set(nodes) == record["tests"].keys(), "unknown test records")
    for node in nodes:
        rows = record["tests"][node]
        require([r["phase"] for r in rows] == ["setup", "call", "teardown"], "incomplete phases")
        for row in rows:
            require(
                set(row) == {"phase", "outcome", "nanoseconds", "expected_failure"}
                and row["outcome"] == "passed"
                and row["expected_failure"] is False
                and type(row["nanoseconds"]) is int
                and row["nanoseconds"] >= 0,
                "not a measured pass",
            )


def read_report(root: Path, path: Path, *, pin: str, revision: str, wheel: str) -> Row:
    """Fail on unreviewed replacements. Report differences separately for future edits."""
    content = path.read_bytes()
    require(digest(content) == pin, "unreviewed observation")
    record = json.loads(content, object_pairs_hook=unique)
    verify_phases(record, first_build=pin == FIRST_RECEIPT)
    require(record["revision"] == revision and record["wheel"] == wheel, "different candidate")
    require(record["modules"] > 0 and record["dependencies"]["pytest"], "runtime omitted")
    current = inputs(root)
    saved = record["inputs"]
    differences = [k for k in sorted(set(current) | set(saved)) if current.get(k) != saved.get(k)]
    return dict(
        revision=revision,
        wheel=wheel,
        receipt=str(path.relative_to(root)),
        sha256=pin,
        changes=differences,
        cases=record["collected"],
        python=record["python"],
        tests={
            ref: CASES[ref] for ref in (FIRST_SELECTION if pin == FIRST_RECEIPT else tuple(CASES))
        },
        started=record["started"],
    )


def run(root: Path, base: Path, files: dict[str, str]) -> tuple[Capture, int]:
    import pytest

    obs = Capture()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder).resolve()
        for name in COPIES:
            data = (root / name).read_bytes()
            require(digest(data) == files[name], "changed test input")
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            (target / name).write_bytes(data)
        orig = Path.cwd()
        saved = sys.path.copy()
        os.chdir(target)
        sys.path.insert(0, str(target))
        try:
            require(
                not any(Path(entry).resolve().is_relative_to(root) for entry in sys.path),
                "checkout on import path",
            )
            result = int(pytest.main(ARGS.copy(), plugins=[obs]))
            origins(base)
        finally:
            sys.path[:] = saved
            os.chdir(orig)
    return obs, result


def now() -> str:
    return datetime.now(UTC).isoformat()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Git archive tar")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(
        sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.optimize == 0,
        "use python -IB with assertions enabled",
    )
    require(not args.output.exists(), "preserve the previous receipt")
    require(sys.base_prefix != sys.prefix, "use an isolated virtual environment")
    for name in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONPATH"):
        os.environ.pop(name, None)
    os.environ.update(FLAGS)
    root = Path(__file__).resolve().parents[3]
    files = inputs(root)
    archive_check(args.source, root, args.revision, files)
    base = installed(args.wheel, files)
    dependencies = {d.metadata["Name"]: d.version for d in meta.distributions()}
    node = subprocess.check_output(["node", "--version"], text=True).strip()
    record = dict(
        schema=SCHEMA,
        revision=args.revision,
        source=digest(args.source.read_bytes()),
        wheel=digest(args.wheel.read_bytes()),
        inputs=files,
        dependencies=dependencies,
        environment=FLAGS,
        command=ARGS,
        node=node,
        python=platform.python_version(),
        system=platform.system(),
        architecture=platform.machine(),
        started=now(),
    )
    obs, result = run(root, base, files)
    require(
        inputs(root) == files
        and installed(args.wheel, files) == base
        and record["wheel"] == digest(args.wheel.read_bytes()),
        "inputs changed during observation",
    )
    record.update(
        collected=obs.nodes, tests=obs.phases, exit=result, finished=now(), modules=origins(base)
    )
    with args.output.open("x") as writer:
        json.dump(record, writer, sort_keys=True, indent=2)
        writer.write("\n")
    print(digest(args.output.read_bytes()), flush=True)
    verify_phases(record)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
