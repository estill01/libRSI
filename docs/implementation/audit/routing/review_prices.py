"""Check all nine historical follow-up replays with only the standard library."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from docs.implementation.audit import candidate
from docs.implementation.audit.routing import price_consumer, review_serving
from docs.implementation.audit.routing.assemble import VERSIONS, require, unique

type Row = dict[str, Any]
OBSERVATION = candidate.HERE / "evidence/price-3239f26.json"
PIN = "b2fa5a0f753071de13b6314d78e57a4140213529b0163ecba239682c6a097601"


def read() -> Row:
    require(candidate.sha(OBSERVATION) == PIN, "unreviewed installation evidence")
    return json.loads(OBSERVATION.read_bytes(), object_pairs_hook=unique)


def verify(doc: Row) -> Row:
    target = candidate.TARGETS["3239f26"]
    candidate.reviewed(target)
    source = review_serving.read()
    reference = review_serving.verify(source)
    events = source["files"]["events"]
    require(
        doc.keys() == {"check", "pair", "price"}
        and all(x.keys() == VERSIONS.keys() for x in doc.values()),
        "different installation inventory",
    )
    accounts = doc["price"]["312"]["accounts"]
    require(accounts.keys() == VERSIONS.keys(), "incomplete replay")
    for tag, version in VERSIONS.items():
        record = doc["price"][tag]
        check = doc["check"][tag]
        require(
            record["schema"] == "librsi.audit.reconciled/v1"
            and record["python"] == version
            and record["revision"] == target.revision
            and record["archive"] == target.source
            and record["wheel"] == target.digests[candidate.WHEEL]
            and record["raw"] == review_serving.PIN
            and record["script"] == candidate.sha(Path(price_consumer.__file__))
            and record["reference"] == candidate.sha(Path(review_serving.__file__))
            and record["modules"] > 0
            and len(record["packages"]) == 100
            and record["packages"]["libRSI"] == "0.3.0"
            and check["verified_members"] == target.members
            and check["recommendation"] == "qualified"
            and check["backend_versions"].items() <= record["packages"].items(),
            "changed installation, dependency or script",
        )
        require(
            record["accounts"] == accounts
            and doc["pair"][tag] == dict(python=version, review=reference["consumer"]),
            "different results between installations",
        )
    summary: Row = {}
    for tag, account in accounts.items():
        (body,) = (e["value"] for e in events if e["tag"] == tag and e["action"] == "follow")
        check = reference["observations"][tag]["follow"]
        price_consumer.compare(account, body["report"], check)
        scan = account["panels"]["mix"]["baseline"]
        summary[tag] = dict(
            root=account["root"],
            seconds=account["total_cost"],
            lower_before=scan["original_projection"]["lower"],
            lower_after=scan["projection"]["lower"],
            repay=scan["projection"]["first_passing_use"],
            accepted=account["accepted"],
        )
    return summary


if __name__ == "__main__":
    print(json.dumps(verify(read()), sort_keys=True, indent=2))
