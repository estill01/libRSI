"""Measure and export a structural change for an existing local project.

Run with an empty scratch directory. No credentials, network or model provider.
"""

from __future__ import annotations

import argparse
import inspect
import json
import random
import time
from pathlib import Path
from typing import Any

from librsi.discovery.client import Discovery
from librsi.discovery.consumer import reproduce
from librsi.discovery.onboarding import inspect_project
from librsi.sessions import Host

GOAL = "Reduce comparisons. Preserve existing behavior."


def fixture(source: Path, *, seed: int = 83111) -> None:
    """Create a fresh, independent project. The integration only sees its files."""
    source.mkdir(parents=True)
    (source / "demand.py").write_text(
        "def peak(samples):\n    return sorted(samples)[-1]\n", encoding="utf-8"
    )
    generator = random.Random(seed)
    tests = ["from demand import peak", "", "def test_peak():"]
    for _ in range(20):
        values = generator.sample(range(-400, 500), 24)
        # An independent reference supplied by the project owner.
        answer = values[0]
        for reading in values[1:]:
            if reading > answer:
                answer = reading
        tests.append(f"    assert peak({values}) == {answer}")
    (source / "test_peak.py").write_text("\n".join(tests) + "\n", encoding="utf-8")


def run(directory: Path, *, seed: int = 83111) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError("choose an empty scratch directory")
    source = directory / "original"
    fixture(source, seed=seed)
    profile = directory / "profile"
    started = time.perf_counter()
    client = Discovery.project(profile, source)
    preview = client.preview("project", GOAL)
    if not preview["ready"]:
        raise RuntimeError(preview["questions"])
    report = client.run("project", GOAL, request_id="first", plan_root=preview["root"])
    elapsed = time.perf_counter() - started
    if not report["audit_supported"]:
        raise RuntimeError(f"qualification unavailable ({report['reason']})")
    # Reopen the existing journal without buying a second experiment.
    reopened = Discovery.project(profile, source)
    replay = reopened.replay("project", "first")
    bundle = reopened.export("project", "first")
    (directory / "bundle.json").write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
    (directory / "change.patch").write_text(bundle["patch"], encoding="utf-8")
    (directory / "rollback.patch").write_text(bundle["inverse_patch"], encoding="utf-8")
    verified = reproduce(bundle, source, directory / "verified", expected_root=bundle["root"])
    restored = reproduce(
        bundle,
        directory / "verified",
        directory / "restored",
        expected_root=bundle["root"],
        undo=True,
    )
    if (
        restored["source_root"] != inspect_project(source).root
        or restored["source_root"] != preview["inventory_root"]
        or verified["root"] != bundle["candidate_root"]
        or replay["invoice"]["spent"] != report["spent"]
    ):
        raise ValueError("verification, replay or restoration mismatch")

    # The comparison counts explicit constructor arguments, not estimated
    # engineering time for a hypothetical hand-written integration.
    fields = [
        name
        for name, p in inspect.signature(Host).parameters.items()
        if p.default is inspect.Parameter.empty
    ]
    measured = report["review"]["measured"]
    return dict(
        status=report["status"],
        goal=GOAL,
        source_root=preview["inventory_root"],
        entry_points=preview["inventory"]["entry_points"],
        outcome_root=report["outcome_root"],
        baseline=measured["comparisons"]["baseline"],
        recommended=measured["comparisons"]["candidate"],
        behavior=measured["behavior"]["candidate"],
        active=report["active"],
        change=report["recommended"],
        qualification=report["audit_supported"],
        bundle_root=bundle["root"],
        consumer=verified,
        rollback=restored,
        first_verified_seconds=elapsed,
        spent=report["spent"],
        questions=len(preview["questions"]),
        manual_bindings=0,
        existing_host_required_fields=fields,
        setup_steps=[
            "Install wheel with dependencies on a Linux host with libseccomp.",
            "Point Discovery.project at a state directory and the authorized source.",
            "Preview the request and run under the returned plan root.",
        ],
        scope="Finite supplied regression tests, comparison counts only. Consumer replay used 16 additional local panel evaluations.",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--seed", type=int, default=83111)
    args = parser.parse_args()
    print(json.dumps(run(args.directory, seed=args.seed), sort_keys=True))


if __name__ == "__main__":
    main()
