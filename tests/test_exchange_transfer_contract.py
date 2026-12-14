"""Small cross-implementation vectors for a subgroup claim and a stale premise."""

from __future__ import annotations

import json
from pathlib import Path

from librsi.exchange.portable import Knowledge, evaluate, replay

HERE = Path(__file__).resolve().parents[1] / "docs/implementation/transfer/fixtures"
ROOT = "1824d92db47f59db15730813ed40fce3efe21a653ffa754d873d3b98ff111c57"


def test_conditional_guarantee_against_independent_enumeration() -> None:
    graph = Knowledge.from_bytes((HERE / "subgroup.json").read_bytes())
    assert graph.root == ROOT
    panels = json.loads((HERE / "panels.json").read_bytes())
    assert len(panels) == 5
    for panel in panels:
        facts = {
            name: dict(
                value=panel[name],
                unit=spec["unit"],
                definition=spec["definition"],
                status="observed",
                revision=panel["id"],
            )
            for name, spec in graph.inputs.items()
        }
        possible = [
            n
            for n in range(panel["urgent"] + 1)
            if 0 <= panel["correct"] - n <= panel["total"] - panel["urgent"]
        ]
        receipt = evaluate(graph, facts, now=1)
        assert min(possible) == panel["floor"] == receipt.findings[-1].value
        assert all(n >= panel["minimum"] for n in possible) is panel["expected"]
        assert receipt.verdict == ("clear" if panel["expected"] else "violated")
        assert replay(graph, facts, receipt.to_dict(), now=2)
        # A previous derivation cannot be carried across an input revision.
        for change in (
            {"revision": "later"},
            {"definition": "Urgent resolved requests only"},
            {"unit": "ticket"},
            {"status": "disputed"},
            {"expires_at": 2},
        ):
            altered = {**facts, "urgent": {**facts["urgent"], **change}}
            assert not replay(graph, altered, receipt, now=2)
            if "revision" not in change:
                assert evaluate(graph, altered, now=2).verdict != "clear"
        del facts["urgent"]
        assert evaluate(graph, facts, now=1).verdict == "unresolved"


def test_frozen_revision_vectors_and_selective_replay() -> None:
    graph = Knowledge.from_bytes((HERE / "subgroup.json").read_bytes())
    controls = json.loads((HERE / "contexts.json").read_text())
    assert controls["schema"] == 1 and len(controls["mutations"]) == 10
    panel = next(
        x for x in json.loads((HERE / "panels.json").read_bytes()) if x["id"] == controls["base"]
    )
    now = controls["now"]
    initial = {
        name: dict(
            value=panel[name],
            unit=spec["unit"],
            definition=spec["definition"],
            status="observed",
            revision=panel["id"],
        )
        for name, spec in graph.inputs.items()
    }
    receipt = evaluate(graph, initial, now=now)
    for row in controls["mutations"]:
        facts = initial.copy()
        field = row["input"]
        # An unrelated source edit isn't part of the projected input set.
        if field in facts:
            if row["patch"] is None:
                del facts[field]
            else:
                facts[field] = {**facts[field], **row["patch"]}
        result = evaluate(graph, facts, now=now)
        assert result.verdict == row["verdict"], row["id"]
        assert result.findings[-1].value == row["floor"], row["id"]
        assert result.has_forecast is row["forecast"], row["id"]
        assert replay(graph, facts, receipt, now=now) is row["reuses"], row["id"]
