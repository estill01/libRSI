"""Reconcile the installed checks, old-writer recovery and cost replays on eabcdef."""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from docs.implementation.audit import candidate, installed_results, observe, wheel_checks
from docs.implementation.audit.routing import review_prices
from docs.implementation.audit.routing.assemble import VERSIONS, require

type Row = dict[str, Any]
HERE = candidate.HERE
TARGET = candidate.TARGETS["eabcdef"]
WRITER = candidate.TARGETS["3239f26"]
PINS = {
    "upgrade": "6d82d7d16fe753dfec5ed66eb9782336d31909ace91696e0a7cd5862d6388db3",
    "ranges": "3e614cbe375c3c355e9d1d8ba06e3af154d4220a0504e054a5fa5ca0154d2a96",
    "exchange-runtime": "dbe14ae9d8d0e489c775bbbb4240e70fd67ef76e545414270a217ac5d37ae422",
    "discovery-runtime": "a309ffe4d1701b99dc1dbdd4f0bd75f001d93375707c86e6cb5c3d199175b0c1",
    "installed": "cc0d2597f06fd6783b96cc0d821a22becbce9c2f4ac7130f625fccbfde8a8256",
    "price": "6d9086f5f4c47e67594cbdaca2c092155a13c25c76d66af5136e7c8e8671100d",
    "rejected": "055d976ba918196b519980cb95af50e7d7190080c25865e9bbbebc814de931eb",
}


def read() -> Row:
    result = {}
    for key, pin in PINS.items():
        suffix = ".gz" if key == "rejected" else ""
        path = HERE / "evidence" / f"{key}-eabcdef.json{suffix}"
        require(candidate.sha(path) == pin, f"different {key} receipt")
        data = path.read_bytes()
        result[key] = json.loads(
            gzip.decompress(data) if suffix else data, object_pairs_hook=observe.unique
        )
    return result


def recovery(document: Row) -> None:
    prior = document["writer"]
    latest = document["reader"]
    inputs = dict(
        driver=candidate.sha(HERE / "upgrade_consumer.py"),
        example=candidate.reviewed(WRITER)["inputs"]["examples/adaptive_strategy.py"],
    )
    require(
        candidate.reviewed(TARGET)["inputs"]["examples/adaptive_strategy.py"] == inputs["example"],
        "different example",
    )
    for side, build in ((prior, WRITER), (latest, TARGET)):
        require(
            side["inputs"] == inputs
            and side["python"] == VERSIONS["312"]
            and side["modules"] > 0
            and side["wheel"] == build.digests[candidate.WHEEL]
            and side["revision"] == build.revision
            and [r["profile"] for r in side["cases"]] == ["passed", "timeout"],
            "different driver, profiles or build",
        )
    for before, after in zip(prior["cases"], latest["cases"], strict=True):
        late = after["profile"] == "timeout"
        require(
            before["original"] != before["applied"]
            and before["observed"]
            == (["verification-4"] if late else ["verification-4", "verification-5"] * 2)
            and after["receipt"] == before["receipt"]
            and after["active"] == before["original" if late else "applied"]
            and after["applications"] == 1
            and after["rollbacks"] == int(late)
            and after["verification"] == ("unavailable" if late else "verified")
            and after["decision"] == ("rolled-back" if late else "verified"),
            "different verification, decision or effects",
        )


def prices(document: Row) -> None:
    # All six original comparisons on all three readers were checked at the
    # preceding revision. Require byte-equivalent accounts after the upgrade.
    earlier = review_prices.read()
    review_prices.verify(earlier)
    require(
        document.keys() == earlier.keys()
        and all(values.keys() == VERSIONS.keys() for values in document.values())
        and document["pair"] == earlier["pair"],
        "lost scheduling comparison or reader",
    )
    for tag in VERSIONS:
        before, after = (d["price"][tag] for d in (earlier, document))
        check = document["check"][tag]
        require(
            after
            == {
                **before,
                "wheel": TARGET.digests[candidate.WHEEL],
                "revision": TARGET.revision,
                "archive": TARGET.source,
                "modules": 240,
            }
            and check["verified_members"] == TARGET.members
            and check["backend_versions"] == earlier["check"][tag]["backend_versions"]
            and check["recommendation"] == "qualified",
            "different installation or follow-up prices",
        )


def validate(records: Row) -> Row:
    build = candidate.reviewed(TARGET)
    require(records.keys() == PINS.keys(), "missing or unexpected evidence")
    wheel_checks.validate(records["installed"], TARGET, HERE / "authority-selection.json")
    failed, passed = records["rejected"], records["installed"]
    require(
        failed["exit"] == 4
        and not failed["collected"]
        and not failed["tests"]
        and all(
            failed[k] == passed[k]
            for k in (
                "architecture",
                "archive",
                "revision",
                "wheel",
                "runner",
                "command",
                "dependencies",
            )
        )
        and passed["inputs"]
        == {
            **failed["inputs"],
            "tests/test_calibrated_evaluation.py": candidate.sha(
                candidate.ROOT / "tests/test_calibrated_evaluation.py"
            ),
        }
        and "tests/test_calibrated_evaluation.py" not in failed["inputs"],
        "changed tests after the fixture correction",
    )
    recovery(records["upgrade"])
    prices(records["price"])
    wheel = TARGET.digests[candidate.WHEEL]
    installed_results.check_ranges(records["ranges"], wheel_hash=wheel, members=TARGET.members)
    discovery = records["discovery-runtime"]
    require(
        discovery["sha256"]["artifacts"] == build["artifacts"]
        and discovery["sha256"]["staged"].items() <= build["inputs"].items()
        and discovery["sha256"]["helper"] == candidate.sha(HERE / "verify_discovery_runtime.py"),
        "different example or helper",
    )
    installed_results.check_discovery(discovery, wheel_hash=wheel, members=TARGET.members)
    service = records["exchange-runtime"]
    require(
        TARGET.digests.items() <= service["sha256"].items()
        and service["installed"]["installed_files"] == TARGET.members
        and service["guides"]["private_restored"] is True
        and service["guides"]["anonymous_private_denied"] is True
        and not service["browser"]["errors"]
        and service["browser"]["initial"] == service["browser"]["final"] == 10,
        "missing service or restore",
    )
    for name, digest in service["sha256"].items():
        if name not in TARGET.digests:
            require(
                digest == build["inputs"].get(name, candidate.sha(candidate.ROOT / name)),
                "different service inputs",
            )
    kit = service["temporary_kit"]["measurements"]
    require(
        [m["python"] for m in kit] == list(VERSIONS.values())
        and all(
            m["assets"] == 3 and m["restored"] is True and m["readers"] == 4 and m["releases"] == 10
            for m in kit
        ),
        "incomplete kit",
    )
    return dict(
        revision=TARGET.revision,
        cases=len(passed["tests"]),
        discovery=discovery["guided"]["comparisons"],
        versions=list(VERSIONS.values()),
        resolutions=len(records["ranges"]["results"]),
        decisions=[c["decision"] for c in records["upgrade"]["reader"]["cases"]],
    )


if __name__ == "__main__":
    print(json.dumps(validate(read()), sort_keys=True, indent=2))
