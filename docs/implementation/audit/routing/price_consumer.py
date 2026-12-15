"""Reconcile the saved application reviews with the public wheel, without new orders."""

from __future__ import annotations

import json
import math
import platform
import sys
from importlib import metadata
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from docs.implementation.audit import candidate, observe
from docs.implementation.audit.application_costs import root as digest
from docs.implementation.audit.routing import review_serving as independent
from docs.implementation.audit.routing.assemble import require

type Row = dict[str, Any]
ROOTS = {
    "312": "49128f8c347b4eb492c0dc4ba6a650a38e607cca3d6dd0f938b9dae3938ba82c",
    "313": "82193515e48e3e271ecd246fe44e17df29aa51e476b7187636173925f28b92d5",
    "314": "0c3d6bd0499933bee191a2d46532617ecb3ace1609d3f5c1967e2a4421488c65",
}


def close(a: float, b: float) -> bool:
    return math.isclose(a, b, abs_tol=1e-12, rel_tol=0)


def compare(value: Row, original: Row, checked: Row) -> None:
    """Check all six original intervals. Use only the host-clock adjustment."""
    require(
        value["root"] == digest(value)
        and original["root"] == checked["root"] == value["report_root"]
        and value["accepted"] is original["accepted"] is checked["accepted"] is False
        and value["deployment_authorized"] is False
        and value["active"] == original["active"]
        and value["reasons"][: len(original["reasons"])] == original["reasons"],
        "lost decision or receipt",
    )
    shift = checked["total_s"] - checked["native_s"]
    require(
        close(value["original_cost"], checked["native_s"])
        and close(value["total_cost"], checked["total_s"])
        and close(value["extra_elapsed_cost"], shift)
        and value["panels"].keys() == checked["panels"].keys(),
        "different host cost or missing panel",
    )
    reasons = list(original["reasons"])
    for panel, controls in checked["panels"].items():
        rows = value["panels"][panel]
        require(rows.keys() == controls.keys(), "missing control")
        for label, effect in controls.items():
            before = original["panels"][panel][label]["projection"]
            after = rows[label]["projection"]
            require(
                before == rows[label]["original_projection"]
                and close(after["lower"], effect["native_lower_s"] - shift)
                and all(close(after[k], before[k] - shift) for k in ("lower", "net", "upper"))
                and after["uses"] == before["uses"]
                and after["clears_net"] is (after["lower"] > 0),
                "changed comparison or interval",
            )
            if before["clears_net"] and not after["clears_net"]:
                reasons.append(dict(panel=panel, control=label, reason="additional-cost"))
    require(value["reasons"] == reasons, "changed hold reasons")


def review() -> Row:
    from librsi.autonomous import Result
    from librsi.tuning import account_followup

    source = independent.read()
    expected = independent.verify(source)["observations"]
    events = source["files"]["events"]
    answers = {}
    for tag, pin in ROOTS.items():
        (body,) = (e["value"] for e in events if e["tag"] == tag and e["action"] == "follow")
        clock = body["host_ns"]
        # The original plan has already paid for producing the new orders.
        seconds = (clock["total"] - clock["data"]) / 1_000_000_000
        account = account_followup(
            Result.from_dict(body["source"]),
            body["plan"],
            body["report"],
            expected_root=pin,
            followup_seconds=seconds,
        ).to_dict()
        compare(account, body["report"], expected[tag]["follow"])
        answers[tag] = account
    return answers


def installed(tree: Path) -> Row:
    root = tree / "src"
    require(
        root == candidate.ROOT and sys.prefix != sys.base_prefix and sys.flags.isolated,
        "run this export with the isolated installation",
    )
    inputs = observe.inputs(root)
    here = Path(__file__).resolve()
    for f in (here, Path(independent.__file__)):
        inputs[str(f.relative_to(root))] = candidate.sha(f)
    archive = tree / "source.tar"
    revision = (tree / "head").read_text().strip()
    observe.archive_check(archive, root, revision, inputs)
    wheel = tree / "dist" / candidate.WHEEL
    base = observe.installed(wheel, inputs)
    accounts = review()
    return dict(
        schema="librsi.audit.reconciled/v1",
        revision=revision,
        archive=candidate.sha(archive),
        wheel=candidate.sha(wheel),
        script=candidate.sha(here),
        reference=candidate.sha(Path(independent.__file__)),
        raw=independent.PIN,
        python=platform.python_version(),
        packages={d.name: d.version for d in metadata.distributions()},
        modules=observe.origins(base),
        accounts=accounts,
    )


if __name__ == "__main__":
    print(json.dumps(installed(Path(sys.argv[1]).resolve()), sort_keys=True, allow_nan=False))
