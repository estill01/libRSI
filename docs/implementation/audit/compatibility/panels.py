"""Deterministic v1 controls and new recipient mappings, independent of the reader."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from .reference import Row, normalize_claim, pin

PUBLISHED = {
    "claim": "09b727c41870031bc56f6fa8a2b01629e0eced1eb222d659648da55a0d6d9407",
    "mapping": "723558e00aa89c5ec59ff7e871f8e4c336c5b3414b22c22c4546d91112f171b3",
    "evaluation": "6f0bda4de24c8ee7bd89a53664cf5ba8da4ac440dcd89ed4cdffd24dade9ca27",
}


def node(
    name: str, op: str = "input", *args: str, unit: str = "bool", scale: int = 1, **extra: object
) -> Row:
    return dict(
        id=name,
        op=op,
        sort="bool" if unit == "bool" else "int",
        unit=unit,
        **({"args": list(args)} if args else {}),
        **({"scale": scale} if scale != 1 else {}),
        **extra,
    )


def cooling() -> Row:
    """Public documentation control with known independent SHA-256 identities."""
    claim: Row = dict(
        schema_version="librsi.claim.v1",
        interpretation="The insulated case cooled by at least 3 °C during the test.",
        nodes=[
            node("initial", unit="°C", scale=10, concept=pin("initial case temperature")),
            node("final", unit="°C", scale=10),
            node("drop", "sub", "initial", "final", unit="deltaC", scale=10),
            node("target", "literal", unit="deltaC", scale=10, value=30),
            node("cooled", "ge", "drop", "target"),
            node("calibrated"),
            node("override"),
            node("damaged"),
        ],
        assumptions=[dict(id="calibration", node="calibrated", evidence=pin("certificate"))],
        exceptions=[dict(id="manual", node="override")],
        failures=[dict(id="seal", node="damaged")],
        conclusion="cooled",
        origin=pin("insulation test"),
    )
    values = [240, 205, True, False, False]
    inputs = [n for n in claim["nodes"] if n["op"] == "input"]
    mapping = dict(
        schema_version="librsi.mapping.v1",
        claim=PUBLISHED["claim"],
        context=pin("laboratory-4"),
        observations=[
            dict(
                node=n["id"],
                unit=n["unit"],
                scale=n.get("scale", 1),
                value=v,
                evidence=pin(["sample", n["id"]]),
            )
            for n, v in zip(inputs, values, strict=True)
        ],
    )
    return dict(claim=claim, mapping=mapping, namespace="librsi")


def delivery() -> Row:
    """A recipient must have enough same-day time for all manifested crates."""
    return dict(
        schema_version="librsi.claim.v1",
        interpretation="The recorded handling window permits the manifested crates and five minutes of setup.",
        origin=pin("Receiving specification revision 1"),
        nodes=[
            node("opens", unit="clock", concept=pin("minute of opening on the local day")),
            node("closes", unit="clock", concept=pin("minute of closing on the same day")),
            node("crates", unit="1"),
            node("manifest", unit="1"),
            node("pace", unit="min"),
            node("zero", "literal", unit="1", value=0),
            node("setup", "literal", unit="min", value=5),
            node("window", "sub", "closes", "opens", unit="min"),
            node("handling", "mul", "crates", "pace", unit="min"),
            node("needed", "add", "handling", "setup", unit="min"),
            node("fits", "le", "needed", "window"),
            node("matching", "eq", "crates", "manifest"),
            node("valid", "and", "fits", "matching"),
            node("sameDay", "lt", "opens", "closes"),
            node("nonempty", "gt", "crates", "zero"),
            node("positivePace", "gt", "pace", "setup"),
            node("measurable", "and", "sameDay", "nonempty", "positivePace"),
            node("signed"),
            node("scanned"),
            node("consistent", "iff", "signed", "scanned"),
            node("override"),
            node("recall"),
            node("excluded", "or", "override", "recall"),
            node("damage"),
            node("swap"),
            node("logged"),
            node("traceable", "implies", "swap", "logged"),
            node("unlogged", "not", "traceable"),
        ],
        assumptions=[
            dict(id="windowAndLoad", node="measurable"),
            dict(id="recordAgreement", node="consistent"),
        ],
        exceptions=[dict(id="outsideProcedure", node="excluded")],
        failures=[
            dict(id="breakage", node="damage"),
            dict(id="replacementRecord", node="unlogged"),
        ],
        conclusion="valid",
    )


def bind(
    claim: Row, site: str, values: Row, *, namespace: str = "librsi", revision: str = "1"
) -> Row:
    observations = []
    for item in claim["nodes"]:
        key = item["id"]
        if item["op"] == "input" and key in values:
            fact = dict(node=key, unit=item["unit"], value=values[key])
            if "scale" in item:
                fact["scale"] = item["scale"]
            observations.append({**fact, "evidence": pin([site, revision, fact])})
    return dict(
        namespace=namespace,
        claim=claim,
        mapping=dict(
            schema_version=f"{namespace}.mapping.v1",
            claim=pin(normalize_claim(claim, namespace)),
            observations=observations,
            context=pin(site),
        ),
    )


def panel() -> dict[str, Row]:
    claim = delivery()
    base = dict(
        opens=480,
        closes=515,
        crates=3,
        manifest=3,
        pace=10,
        signed=True,
        scanned=True,
        override=False,
        recall=False,
        damage=False,
        swap=False,
        logged=False,
    )

    def recipient(site="east", *, omit=(), revision="1", **changes):
        values = {**base, **changes}
        for key in omit:
            values.pop(key)
        return bind(claim, site, values, revision=revision)

    vectors = {
        "published-cooling": cooling(),
        "threshold": recipient(),
        "adverse-short-window": recipient("west", closes=514),
        "adverse-damaged": recipient("north", damage=True),
        "adverse-two-failures": recipient("south", damage=True, swap=True),
        "same-values-new-revision": recipient(revision="2"),
        "missing-failure": recipient(omit=["damage"]),
        "failed-goal-missing-failure": recipient(omit=["damage"], manifest=4),
        "true-failure-missing-goal": recipient(omit=["manifest"], damage=True),
        "pending-scope": recipient(omit=["signed"]),
        "false-assumption": recipient(scanned=False),
        "excluded-missing-assumption": recipient(omit=["signed"], recall=True, damage=True),
        "reordered-observations": recipient(),
        "different-source-same-values": recipient("archive"),
    }
    vectors["reordered-observations"]["mapping"]["observations"].reverse()

    # Preserve supersession outside the wire profile. A correction replaces one
    # source's record. A contemporaneous contrary report adds another source.
    bad = vectors["adverse-short-window"]["mapping"]["observations"][1]
    current = recipient("west", closes=515)
    changed = current["mapping"]["observations"][1]
    changed["evidence"] = pin(
        ["west", "2", bad["evidence"], dict(node="closes", unit="clock", value=515)]
    )
    vectors["corrected-window"] = current
    for name, value in (("confirming-source", 515), ("sources-disagree", 514)):
        req = recipient()
        other = recipient("independent", closes=value)
        req["mapping"]["observations"].append(other["mapping"]["observations"][1])
        vectors[name] = req
    mixed = recipient(recall=True)
    mixed["mapping"]["observations"].extend(
        [
            o
            for o in recipient("independent", signed=False, closes=514)["mapping"]["observations"]
            if o["node"] in ("signed", "closes")
        ]
    )
    vectors["conflict-overrides-exclusion"] = mixed

    edited = {**claim, "origin": pin("Receiving specification revision 2")}
    vectors["stale-mapping"] = {**recipient(), "claim": edited}
    vectors["rebound-mapping"] = bind(edited, "east", base)
    vectors["alternate-namespace"] = bind(
        {**claim, "schema_version": "peer.claim.v1"}, "east", base, namespace="peer"
    )
    for key, mismatch in (("unit", "Clock"), ("scale", 10)):
        req = recipient()
        req["mapping"]["observations"][0][key] = mismatch
        vectors["wrong-" + key] = req
    unsupported = deepcopy(recipient())
    unsupported["claim"]["nodes"][8]["op"] = "div"
    vectors["unsupported-operation"] = unsupported
    vectors["unsupported-version"] = {
        **recipient(),
        "claim": {**claim, "schema_version": "librsi.claim.v2"},
    }

    wide: Row = dict(
        schema_version="librsi.claim.v1",
        interpretation="The exact product is nonnegative.",
        nodes=[node("factor", unit="1"), node("zero", "literal", unit="1", value=0)],
        conclusion="positive",
    )
    previous = "factor"
    for i in range(4):
        name = f"product{i}"
        wide["nodes"].append(node(name, "mul", previous, "factor", unit="1"))
        previous = name
    wide["nodes"].append(node("positive", "ge", previous, "zero"))
    vectors["wide-intermediate"] = bind(wide, "algebra", {"factor": 2**50})
    vectors["overflow"] = bind(wide, "algebra", {"factor": 2**53 - 1})
    repeated = [node("gate")]
    for i in range(12):
        previous = repeated[-1]["id"]
        repeated.append(node(f"g{i}", "and", previous, previous))
    vectors["excessive-expansion"] = {
        **recipient(),
        "claim": {**wide, "nodes": repeated, "conclusion": "g11"},
    }
    return {**vectors, **subgroup()}


def subgroup() -> dict[str, Row]:
    """Project the five public count panels into the scoped v1 arithmetic subset.

    For m > 0, max(0, urgent - errors) >= m iff urgent - errors >= m.
    This translation checks the guarantee only. A scoped evaluation has no
    numeric effect field and cannot represent the original conditional directly.
    """
    inputs = ["total", "correct", "urgent", "minimum"]
    claim: Row = dict(
        schema_version="librsi.claim.v1",
        interpretation="The aggregate guarantees the requested positive minimum of correct urgent cases.",
        nodes=[
            *(node(key, unit="case") for key in inputs),
            node("zero", "literal", unit="case", value=0),
            node("nonnegative", "ge", "correct", "zero"),
            node("bounded", "le", "correct", "total"),
            node("positive", "gt", "minimum", "zero"),
            node("subset", "le", "urgent", "total"),
            node("possible", "ge", "urgent", "minimum"),
            node("counts", "and", "nonnegative", "bounded", "positive", "subset", "possible"),
            node("errors", "sub", "total", "correct", unit="case"),
            node("residual", "sub", "urgent", "errors", unit="case"),
            node("enough", "ge", "residual", "minimum"),
        ],
        assumptions=[dict(id="validCounts", node="counts")],
        conclusion="enough",
    )
    path = Path(__file__).resolve().parents[2] / "transfer" / "fixtures" / "panels.json"
    panels = json.loads(path.read_bytes())
    return {
        "subgroup-" + row["id"]: bind(
            claim, "aggregate-" + row["id"], {key: row[key] for key in inputs}
        )
        for row in panels
    }
