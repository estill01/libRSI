"""Check a local qualification record without changing historical evidence.

There is no suite runner. Each optional replay executes a single pinned
selection in a temporary archive. Static checks use only the standard library.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__:
    from . import evidence
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import evidence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = "5f900229e91d60076b87a700293f32b1db55aae3"
CITED = "a26b937012dae760616499f5edfc7f92228b3fd5310d3bff184e55e75e153db2"
CHECKS = {
    "learning": (
        "tests/test_learning_measurement_stage.py::test_same_case_cannot_authorize_a_cached_measurement_from_another_stage",
        "tests/test_historical_actions.py::test_legacy_timeout_reconciliation_survives_interruptions_and_conflicts",
        "tests/test_learning_ledger_scope.py::test_repeated_request_costs_only_its_own_postings_and_retains_prior_caps",
        "tests/test_learning_quote_recovery.py::test_resume_after_receipt_requires_the_original_improvement_request[2-1]",
    ),
    "sessions": (
        "tests/test_session_round_links.py::test_correctly_rehashed_checkpoint_still_cannot_claim_a_different_paid_round[verification]",
        "tests/test_dsc_contracts.py::test_dsc_005_events",
        "tests/test_dsc_parallel.py::test_stale_lease_keeps_charges_but_cannot_commit",
        "tests/test_session_round_links.py::test_discovery_choices_commit_to_the_correct_earlier_observations",
    ),
    "authority": (
        "tests/test_exchange_progress.py::test_withdrawn_study_still_has_an_outstanding_callback[True]",
        "tests/test_exchange_live_revocation.py::test_committed_revocation_stops_remaining_callbacks_across_handles[False]",
        "tests/test_tuning_opportunities.py::test_guard_change_inside_host_stops_later_dispatch_and_preserves_historical_projection",
        "tests/test_intake_capabilities.py::test_http_discovery_does_not_grant_submission[True]",
    ),
    "readers": (
        "tests/test_runtime_projection_stream.py::test_same_root_prefix_change_aborts_close_and_is_detected_on_reopen[runtime_states]",
        "tests/test_runtime_batch.py::test_recheck_detects_earlier_run_damage_from_later_writes",
        "tests/test_observe_polling.py::test_concurrent_polls_see_one_sqlite_snapshot_and_detect_later_writes",
        "tests/test_observe_export.py::test_read_only_comparison_does_not_recover_a_lost_dispatch",
    ),
    "pricing": (
        "tests/test_reuse_direct.py::test_v2_and_v3_keep_the_original_evidence_and_stress_mean_screen",
        "tests/test_reuse_economics.py::test_single_unit_above_binary_precision_is_retained_in_cost_limit",
        "tests/test_observe_economics.py::test_generated_packets_preserve_the_pilots_after_restart_and_in_prefixes",
    ),
}
PINS: dict[str, str] = {
    "authority": "7df7e87b05d729476f94e0d64e50222fcc43ec5354405650f9df9d2bb62c0df3",
    "learning": "0bbbcc82097ecd3da31a4e94922318b8afe0c7b3f3accfbb41fe6fae2bb9a5d8",
    "pricing": "d5d537f880faa2535aafa9482c4da7fc651707b9b5d92701f51042b8fb0a7b2f",
    "readers": "e6657925ac010658d59422a2a31591f20be215e574b8514145c5feed9dae0b9b",
    "sessions": "2de4a8a79be8a8a526482f41d7a1fb01ab9849265c1407ca4764cda64ff37028",
}
type Record = dict[str, Any]


def implementation(tree: Path) -> Record:
    """All package sources/data, exercised examples and test configuration."""
    package = tree / "src" / "librsi"
    files = {
        p.relative_to(tree).as_posix()
        for p in package.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    files.update(
        (
            "pyproject.toml",
            "MANIFEST.in",
            "LICENSE",
            "tests/conftest.py",
            "examples/reuse_observer.py",
            "docs/implementation/operations/recursion/packet_pilot.py",
        )
    )
    digests = {name: evidence.sha((tree / name).read_bytes()) for name in sorted(files)}
    return dict(files=len(files), sha256=evidence.sha(json.dumps(digests, sort_keys=True).encode()))


def replay(group: str) -> Record:
    with evidence.snapshot(SOURCE) as tree:
        prior = implementation(tree)
        result = evidence.run_selection(tree, SOURCE, CHECKS[group])
        evidence.require(prior == implementation(tree), "Changed source during execution")
        return dict(group=group, implementation=prior, **result)


def validate(tree: Path, group: str, data: Record, expected: Record) -> None:
    require = evidence.require
    names = {node.partition("::")[0] for node in CHECKS[group]}
    require(
        data.get("group") == group and data.get("revision") == SOURCE,
        "Different selection or revision",
    )
    require(data.get("implementation") == expected, "Package inputs differ from the reviewed tree")
    require(
        data.get("tests") == {p: evidence.sha((tree / p).read_bytes()) for p in names},
        "Different case inputs",
    )
    phases = dict.fromkeys(("setup", "call", "teardown"), "passed")
    require(
        data.get("observations") == dict.fromkeys(CHECKS[group], phases),
        "Missing, changed or failed case",
    )


def check(tree: Path, criterion: str | None = None) -> Record:
    require = evidence.require
    public = implementation(tree)
    nodes = {}
    require(CHECKS.keys() == PINS.keys(), "Different boundary inventory")
    for group, selection in CHECKS.items():
        raw = (HERE / "checks" / (group + ".json")).read_bytes()
        require(evidence.sha(raw) == PINS[group], "Different selection receipt")
        validate(tree, group, json.loads(raw), public)
        for node in selection:
            require(node not in nodes, "Duplicate selection")
            nodes[node] = group

    comparison = evidence.compare(tree, SOURCE)
    require(comparison["cited_inputs_sha256"] == CITED, "Different direct citations")
    require(not comparison["summary"]["unresolved"], "Lost source or test declaration")
    rows = comparison["items"]
    # A test can be named under several criteria. Do not transfer results
    # to other parameters or transitive dependencies.
    linked = {
        k: {node: g for node, g in nodes.items() if node.partition("[")[0] in row["tests"]}
        for k, row in rows.items()
    }
    if criterion:
        require(criterion in rows, "Unknown criterion")
        return dict(
            revision=SOURCE,
            criterion=criterion,
            record=rows[criterion],
            selected_citations=linked[criterion],
            limitation="A named case can check only part of a requirement. No historical verdict was changed.",
        )
    changed = {key for key, r in rows.items() if r["changed"]}
    intersect = {key for key, cases in linked.items() if cases}
    return dict(
        revision=SOURCE,
        implementation=public,
        cited_inputs_sha256=CITED,
        criteria=len(rows),
        changed_files=len(comparison["changes"]),
        changed_rows=len(changed),
        changed_original_module=comparison["original_module"]["changed"],
        unresolved=comparison["summary"]["unresolved"],
        groups={k: len(v) for k, v in CHECKS.items()},
        observed_cases=len(nodes),
        overlapping_cases=len({n for cases in linked.values() for n in cases}),
        changed_rows_naming_a_selected_case=sorted(changed & intersect),
        changed_rows_without_a_selected_citation=sorted(changed - intersect),
    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--replay", choices=CHECKS, help="Reproduce a named selection from the pinned Git archive"
    )
    p.add_argument("--id", help="Trace one earlier criterion under the pinned inputs")
    p.add_argument("--tree", type=Path, help="Check supplied input bytes without Git or execution")
    args = p.parse_args()
    if args.replay:
        if args.id or args.tree:
            p.error("Replay uses only the pinned source and selection")
        result = replay(args.replay)
    elif args.tree:
        result = check(args.tree.resolve(), args.id)
    else:
        with evidence.snapshot(SOURCE) as tree:
            result = check(tree, args.id)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
