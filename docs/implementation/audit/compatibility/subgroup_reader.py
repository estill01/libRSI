"""Check the pinned synthetic packet with an installed portable reader.

Run as a standalone file with the library installed. Uses no local answers.
For internal reproduction only. Withhold until the peer's reply is frozen.
"""

from __future__ import annotations

import io
import json
import sys
from hashlib import sha256
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from librsi.exchange.portable import Evaluator, Knowledge, evaluate, replay

PACKET = "1f10c5542c994ba3356907b71b43c84fc58b7fd8f39948d1b14dcb21fefd862c"
type Row = dict[str, Any]


def answer(graph: Knowledge, row: Row) -> Row:
    now = row["now"]
    facts = {key: v for key, v in row["source"].items() if key in graph.inputs}
    session = Evaluator()
    prior = row["previous"]
    previous = session.evaluate(graph, prior, now=now) if prior is not None else None
    result = session.evaluate(graph, facts, now=now)
    if result != evaluate(graph, facts, now=now) or not replay(
        graph, facts, result.to_dict(), now=now
    ):
        raise ValueError("Cold, incremental and replay receipts must agree")
    return dict(
        receipt=result.to_dict(),
        receipt_id=result.root,
        has_forecast=result.has_forecast,
        changed=list(result.changed(previous)) if previous else None,
        changed_findings=list(result.changed_findings(previous)) if previous else None,
        replays_previous=replay(graph, facts, previous, now=now) if previous else None,
    )


def submission(data: bytes) -> Row:
    if sha256(data).hexdigest() != PACKET:
        raise ValueError("Expected the frozen subgroup review")
    with ZipFile(io.BytesIO(data)) as archive:
        inputs = json.loads(archive.read("inputs.json"))
    graph = Knowledge.from_bytes(json.dumps(inputs["graph"]).encode())
    return dict(
        packet_sha256=PACKET,
        answers={key: answer(graph, row) for key, row in inputs["cases"].items()},
    )


if __name__ == "__main__":
    print(json.dumps(submission(Path(sys.argv[1]).read_bytes()), sort_keys=True, indent=2))
