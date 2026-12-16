"""Compare direct audit citations with a source snapshot, or rerun a focused selection.

The comparison reads historical records. It never executes source from the selected
revision. Only --run executes tests, and only from the fixed reviewed snapshot.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AUDIT = HERE.parent / "audit"
BASE = "91a1f44e6906d1cfed60d0f7c879b2180fa4ccad"
CHECKED = "7239c3597fcf3160ccda9140d069887c50f53dbe"
MANIFEST = "1297bcfe836255891a8c8262dfdc367a64f42fa09b3b9fc4d5961123dc43c3e9"
VERIFIER = "a8fc97b4450461daa5397b8e2b97027b04338e91af61e44307f836a08563cab9"
CHECKED_INPUTS = "aad4a6744d1a0d950b3b74e31a047f1ecd02fa28949ddac5628abe42e98e068b"
CHECKED_RECEIPT = "91f3561223b15ebaa46e81a6045eebfbbc32aba1966007e229a5bf8831f38a26"
RECEIPT = HERE / "evidence-cases.json"
type Row = dict[str, Any]

# Exact node IDs, including separately chosen parameters. Keep additions outside
# the old citations visible without silently giving a criterion credit for them.
SELECTION = (
    "tests/test_block26_release_gate.py::test_source_tree_metadata_exports_and_license_gate_are_exact",
    "tests/test_block26_release_gate.py::test_release_gate_rejects_unpinned_builder_and_incomplete_lock",
    "tests/test_dsc_release.py::test_installed_record_detects_changed_or_extra_modules",
    "tests/test_audit_computation.py::test_host_and_two_program_backends_return_the_same_native_proposal",
    "tests/test_audit_computation.py::test_information_gain_matches_scipy_entropy_with_dependent_probes",
    "tests/test_audit_invoices.py::test_concurrent_retries_do_not_reopen_a_late_invoice",
    "tests/test_resources.py::test_runtime_bridge_accepts_exact_native_usage_once_and_rejects_unknown_items",
    "tests/test_runtime_amounts.py::test_integer_native_bill_import_keeps_the_last_token_and_its_action_identity",
    "tests/test_runtime_amounts.py::test_exact_meter_appears_on_a_persisted_large_aggregate",
    "tests/test_runtime_batch.py::test_recheck_detects_earlier_run_damage_from_later_writes",
    "tests/test_public_inputs.py::test_cli_requires_a_single_unambiguous_document_before_admission",
    "tests/test_audit_discovery_boundaries.py::test_foreign_profile_and_unauthorized_path_on_all_transports",
    "tests/test_audit_live.py::test_public_python_report_matches_registered_read_without_operator_evidence",
    "tests/test_grounded_intake.py::test_a_changed_baseline_or_failed_scorer_stops_without_consuming_fresh_cases",
    "tests/test_observe_goals_intake.py::test_percentage_constraints_preserve_registered_floor_and_direction",
    "tests/test_audit_discovery.py::test_same_policy_routes_support_and_numeric_work",
    "tests/test_dsc_routing.py::test_dsc_040_runtime",
    "tests/test_observe_model_accounting.py::test_native_admission_interruption_releases_invoice_and_preserves_exception",
    "tests/test_observe_model_accounting.py::test_native_admission_denial_cannot_trigger_second_expert",
    "tests/test_exchange_example.py::test_packing_uses_exact_scores_and_honors_the_counterexample",
    "tests/test_exchange_http.py::test_client_pins_private_audience_for_review_and_version_changes",
    "tests/test_exchange_portable_registry.py::test_client_rejects_inconsistent_responses_before_evaluation",
    "tests/test_observe_network.py::test_no_publication_after_loss_of_grant_during_identity_check[revoke]",
    "tests/test_observe_network.py::test_revoke_during_pause_stops_even_the_first_prepaid_callback",
    "tests/test_exchange_live_revocation.py::test_committed_revocation_stops_remaining_callbacks_across_handles[False]",
    "tests/test_exchange_live_revocation.py::test_committed_revocation_stops_remaining_callbacks_across_handles[True]",
    "tests/test_exchange_live_revocation.py::test_stop_in_second_arm_never_calls_reducer_or_commits_incomplete_data[True]",
    "tests/test_field_dispatch.py::test_first_loss_and_every_remaining_assignment_survive_a_stop[revocation]",
    "tests/test_field_dispatch.py::test_each_uses_the_batch_report_and_checks_each_held_or_selected_family",
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


@contextlib.contextmanager
def snapshot(revision: str) -> Iterator[Path]:
    """Use committed bytes without switching branches or reading staged edits."""
    require(re.fullmatch("[0-9a-f]{40}", revision), "Expected a full commit ID")
    command = ["git", "--no-replace-objects", "archive", "--format=tar", revision]
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1")
    with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryFile() as stream:
        subprocess.run(command, cwd=ROOT, env=env, stdout=stream, check=True)
        stream.seek(0)
        with tarfile.open(fileobj=stream) as archive:
            require(archive.pax_headers.get("comment") == revision, "Different archive revision")
            archive.extractall(directory, filter="data")
        yield Path(directory)


def run_selection(tree: Path, revision: str, nodes: tuple[str, ...]) -> Row:
    """CLI only. Isolate imports and reject selection drift and repeated observations."""
    require(nodes and len(set(nodes)) == len(nodes), "Empty or repeated test selection")
    sys.path[:0] = [str(tree / "src"), str(tree)]
    os.environ.update(
        PYTHONPATH=os.pathsep.join(sys.path[:2]),
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        PYTEST_ADDOPTS="",
        HF_HUB_OFFLINE="1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
    )
    import pytest

    import librsi

    require(Path(librsi.__file__).resolve() == tree / "src/librsi/__init__.py", "Wrong import")
    observations: dict[str, dict[str, str]] = defaultdict(dict)

    class Record:
        def pytest_collection_finish(self, session: Any) -> None:
            require([item.nodeid for item in session.items] == list(nodes), "Changed selection")

        def pytest_runtest_logreport(self, report: Any) -> None:
            phases = observations[report.nodeid]
            require(report.when not in phases, "Repeated phase")
            phases[report.when] = report.outcome

    with contextlib.redirect_stdout(sys.stderr):
        status = pytest.main(["-q", "-p", "no:cacheprovider", *nodes], plugins=[Record()])
    require(status == 0, f"Focused pytest exited {status}")
    return dict(
        revision=revision,
        python=sys.version.split()[0],
        pytest=pytest.__version__,
        tests={ref.split("::")[0]: sha((tree / ref.split("::")[0]).read_bytes()) for ref in nodes},
        observations=observations,
    )


def run(tree: Path) -> Row:
    """Reproduce the original A4 selection without changing its revision."""
    return run_selection(tree, CHECKED, SELECTION)


def check_receipt(tree: Path, receipt: Row) -> None:
    require(receipt["revision"] == CHECKED, "Wrong test revision")
    names = {ref.split("::")[0] for ref in SELECTION}
    require(
        receipt["tests"] == {p: sha((tree / p).read_bytes()) for p in names}, "Changed test input"
    )
    phases = dict.fromkeys(("setup", "call", "teardown"), "passed")
    require(receipt["observations"] == dict.fromkeys(SELECTION, phases), "Missing or failed phase")


def frozen() -> tuple[Row, dict[str, str]]:
    """Use the exact published graph, never rerender the frozen ledger against newer inputs."""
    manifest = (AUDIT / "qualification.sha256").read_bytes()
    require(sha(manifest) == MANIFEST, "Different qualification manifest")
    hashes = {line[66:]: line[:64] for line in manifest.decode("ascii").splitlines()}
    # The frozen verifier is itself excluded from the manifest. DSC-090 cites it.
    hashes["docs/implementation/audit/verify_release.py"] = VERIFIER
    graph = (AUDIT / "graph.html").read_bytes()
    require(sha(graph) == hashes["docs/implementation/audit/graph.html"], "Different audit graph")
    payload = graph.partition(b'<script id="payload" type="application/json">')[2]
    return json.loads(payload.partition(b"</script>")[0]), hashes


def planner() -> Any:
    spec = importlib.util.spec_from_file_location("audit_plan", AUDIT / "plan.py")
    if spec is None or spec.loader is None:
        raise ImportError("Missing audit planner")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inspect_file(tree: Path, path: str, refs: set[str], plan: Any) -> tuple[str | None, Row]:
    """Read once, count missing files or declarations explicitly, never import the target."""
    file = tree / path
    if not file.is_file() or not file.is_relative_to(tree) or file != file.resolve():
        return None, dict.fromkeys(refs)
    raw = file.read_bytes()
    try:
        sites = plan.declarations(path, raw) if path.endswith(".py") else {}
    except (SyntaxError, ValueError):
        return sha(raw), dict.fromkeys(refs)
    lines: Row = {}
    for ref in sorted(refs):
        name = ref.partition("::")[2].replace("::", ".")
        node = sites.get(name)
        if (
            path.startswith("tests/")
            and name.rpartition(".")[2].startswith("test_")
            and not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        ):
            node = None
        lines[ref] = getattr(node, "lineno", None) if name else 0
    return sha(raw), lines


def compare(tree: Path, revision: str) -> Row:
    graph, hashes = frozen()
    plan = planner()
    rows = graph["items"]
    require(
        plan.citation_counts(rows, graph["installed"], graph["historical"]) == graph["records"],
        "Archive counts differ",
    )
    files: dict[str, set[str]] = defaultdict(set)
    owners: dict[str, list[str]] = defaultdict(list)
    for key, row in rows.items():
        refs = row["source"] + row["tests"]
        for ref in refs:
            files[ref.partition("::")[0]].add(ref)
        for path in {r.partition("::")[0] for r in refs}:
            owners[path].append(key)

    inputs: Row = {}
    changes: Row = {}
    lines: Row = {}
    for name, citations in sorted(files.items()):
        current, sites = inspect_file(tree, name, citations, plan)
        inputs[name] = current
        if hashes[name] != current:
            changes[name] = dict(
                before_sha256=hashes[name], after_sha256=current, criteria=sorted(owners[name])
            )
        lines.update(sites)

    digest = sha(json.dumps(inputs, sort_keys=True).encode())
    cases = {}
    if revision == CHECKED:
        require(digest == CHECKED_INPUTS, "Different inputs for the measured revision")
        raw = RECEIPT.read_bytes()
        require(sha(raw) == CHECKED_RECEIPT, "Different focused receipt")
        receipt = json.loads(raw)
        check_receipt(tree, receipt)
        cases = receipt["observations"]

    items = {}
    for key, row in rows.items():
        tests = row["tests"]
        refs = row["source"] + tests
        selected = [node for node in cases if node.partition("[")[0] in tests]
        items[key] = dict(
            acceptance=row["acceptance"],
            original_module=row["evidence"] == "S",
            archived_verdict=row["verdict"],
            archived_counts=graph["records"][key],
            changed=sorted({r.partition("::")[0] for r in refs} & changes.keys()),
            unresolved=[r for r in refs if lines[r] is None],
            source={ref: lines[ref] for ref in row["source"]},
            tests={ref: lines[ref] for ref in tests},
            focused_nodes=selected,
            unselected_functions=sorted(set(tests) - {node.partition("[")[0] for node in selected}),
        )

    def summarize(group: list[Row]) -> Row:
        citations = {ref for item in group for ref in item["tests"]}
        return dict(
            criteria=len(group),
            changed=sum(bool(r["changed"]) for r in group),
            unresolved=sum(bool(r["unresolved"]) for r in group),
            cited_functions=len(citations),
            archived_functions=len(
                citations
                & (graph["historical"]["tests"].keys() | graph["installed"]["tests"].keys())
            ),
            with_focused_nodes=sum(bool(r["focused_nodes"]) for r in group),
            changed_with_focused_nodes=sum(
                bool(r["changed"] and r["focused_nodes"]) for r in group
            ),
        )

    return dict(
        baseline=BASE,
        revision=revision,
        archived_candidate=graph["installed"]["candidate"],
        summary=summarize(list(items.values())),
        original_module=summarize([v for v in items.values() if v["original_module"]]),
        files=len(files),
        cited_inputs_sha256=digest,
        changes=changes,
        focused_cases=len(cases),
        focused_outside_citations=sorted(
            set(cases) - {node for r in items.values() for node in r["focused_nodes"]}
        ),
        items=items,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--revision", default=CHECKED, help="Full Git commit ID for static comparison"
    )
    source.add_argument(
        "--worktree", action="store_true", help="Local edits included, no execution credit"
    )
    source.add_argument("--run", action="store_true", help="Run the fixed checks on " + CHECKED)
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--all", action="store_true", help="Include all 394 traces")
    display.add_argument("--id", help="Include this criterion's trace")
    args = parser.parse_args()
    if args.run and (args.all or args.id):
        parser.error("--run only prints a fresh execution receipt")
    with contextlib.nullcontext(ROOT) if args.worktree else snapshot(args.revision) as tree:
        if args.run:
            with contextlib.chdir(tree):
                data = run(tree)
                check_receipt(tree, data)
        else:
            data = compare(tree, "worktree" if args.worktree else args.revision)
            if not args.all:
                items = data.pop("items")
                if args.id:
                    if args.id not in items:
                        parser.error(f"Unknown criterion {args.id!r}")
                    data["items"] = {args.id: items[args.id]}
    print(json.dumps(data, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
