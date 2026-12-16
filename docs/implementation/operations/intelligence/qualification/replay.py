"""Read the three synthetic publications offline. A saved snapshot cannot grant current use."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from librsi.exchange import Evidence
from librsi.exchange.contracts import decode
from librsi.exchange.portable import Publication
from librsi.identity import digest

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "metered"))
import reference as meter  # noqa: E402

ARCHIVE = "91514c132209476de73228cef7b00a3d89ef39f7034c430d1af52cccde3b8b14"
DISPOSITIONS = "3215925afe3f8b262e16e65848fd5f4da22d6c0bff9aaf27ed70529c9bf2f841"
SERVER_DISTRIBUTIONS = "e21295ce3915cd3aa94e7d24b2f7545826a96bc60cbb3ce174ecf26013500dd1"


def load(path: Path, expected: str) -> dict:
    with path.open("rb") as stream:
        raw = stream.read(1_048_577)
    if len(raw) > 1_048_576 or sha256(raw).hexdigest() != expected:
        raise ValueError("Oversized or changed artifact")
    return decode(raw)


def replay(path: Path, expected: str) -> dict:
    record = load(path, expected)
    report = load(HERE / "rehearsal-v1.json", DISPOSITIONS)
    control = load(HERE.parent / "metered/publication-v1.json", meter.PUBLICATION_SHA256)
    build = load(
        HERE.parent / "transfer/build-v1.json",
        "14feec1319647aeee64d0aaf0eff8b9f6dada4c8ae91bbbafe4ac786680faf89",
    )["installed"]
    roles = dict(
        producer=build, recipient=build, server=dict(build, distributions=SERVER_DISTRIBUTIONS)
    )
    if (
        set(record) != {"schema", "builds", "report", "chain"}
        or record["schema"] != "librsi.exchange.rehearsal.archive/v1"
        or digest(record["builds"]) != digest(roles)
        or record["report"] != digest(report)
    ):
        raise ValueError("Wrong archive or execution profile")
    stages = ("original", "adverse", "correction")
    if set(record["chain"]) != set(stages):
        raise ValueError("Missing or extra publication")
    snapshots = {}
    for name in stages:
        item = record["chain"][name]
        pub = Publication.from_dict(item["publication"])
        pins = meter.publication_checks(pub, adverse=name != "original")
        if digest(item) != digest(
            dict(
                pins,
                publication=pub.to_dict(),
                package_version=pub.release.package.version,
                comparison=pub.release.package.comparison(pub.release.organization),
            )
        ):
            raise ValueError("Publication commitments differ")
        snapshots[name] = pub
    first, later, revised = (snapshots[name] for name in stages)
    source = Publication.from_dict(control["publication"])
    release = first.release
    if not (
        release.organization == "origin"
        and release.publisher == "author"
        and first.registry.visibility == "private"
        and first.registry == later.registry == revised.registry
        and release
        == replace(
            source.release,
            root=release.root,
            package=replace(source.release.package, destination=first.registry.destination),
        )
    ):
        raise ValueError("Changed publisher, audience or initial package")
    (warning,) = later.release.replications
    shifted = Evidence.from_dict(report["original"]["trials"]["shift"]["observed"])
    if not (
        warning.actor == "sibling"
        and warning.organization == release.organization
        and warning.origin == release.root
        and warning.terms == release.package.terms
        and warning.expires_at == release.package.expires_at
        and warning.evidence == shifted
        and digest(shifted.to_dict()) == report["notice"]["shared"]
        and later == replace(first, release=replace(release, replications=(warning,)))
    ):
        raise ValueError("Wrong warning or changed original")
    package = replace(
        release.package,
        version=2,
        limitations=(
            "Generated data. A shifted trial breached the quality floor on "
            "64 of 64 batches. Require a fresh local audit."
        ),
    )
    root = package.root(release.publisher)
    new_release = replace(later.release, package=package, root=root)
    corrected = replace(
        later, release=new_release, knowledge=replace(later.knowledge, package=root)
    )
    if revised != corrected or root == release.root:
        raise ValueError("Incorrect correction or missing original warning")
    return dict(
        schema="librsi.exchange.rehearsal.review/v1",
        source=expected,
        packages=[release.root, root],
        warning=digest(warning.to_dict()),
        historical=["supported", "unresolved", "unresolved"],
        current_authority=False,
        independent_qualification=False,
        field_effect="unmeasured",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=HERE / "archive-v1.json")
    parser.add_argument("--expected", default=ARCHIVE)
    args = parser.parse_args()
    print(json.dumps(replay(args.archive, args.expected), indent=2, sort_keys=True))
