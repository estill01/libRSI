"""Independent controls for the finite scoped-claim profile."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

import pytest

from librsi.exchange.portable.scoped import (
    MAX_BYTES,
    MAX_INTEGER,
    Claim,
    Mapping,
    Refusal,
    evaluate,
    replay,
)

type Row = dict[str, Any]


def _id(record: object) -> str:
    raw = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _bool(name: str, op: str = "input", *args: str) -> Row:
    return dict(id=name, op=op, sort="bool", unit="bool", args=list(args))


def _int(name: str, unit: str, op: str = "input", *args: str, scale: int = 1) -> Row:
    return dict(id=name, op=op, sort="int", unit=unit, scale=scale, args=list(args))


def _literal(name: str, value: int) -> Row:
    return {**_int(name, "1", "literal"), "value": value}


def _claim(nodes: list[Row]) -> Row:
    return dict(
        schema_version="librsi.claim.v1",
        interpretation="Check this batch.",
        nodes=nodes,
        conclusion=nodes[-1]["id"],
    )


def thermal_claim(namespace: str = "librsi") -> Row:
    return {
        "schema_version": f"{namespace}.claim.v1",
        "interpretation": "The insulated case cooled by at least 3 °C during the test.",
        "nodes": [
            {**_int("initial", "°C", scale=10), "concept": _id("initial case temperature")},
            _int("final", "°C", scale=10),
            _int("drop", "deltaC", "sub", "initial", "final", scale=10),
            {**_int("target", "deltaC", "literal", scale=10), "value": 30},
            _bool("cooled", "ge", "drop", "target"),
            _bool("calibrated"),
            _bool("override"),
            _bool("damaged"),
        ],
        "assumptions": [dict(id="calibration", node="calibrated", evidence=_id("certificate"))],
        "exceptions": [dict(id="manual", node="override")],
        "failures": [dict(id="seal", node="damaged")],
        "conclusion": "cooled",
        "origin": _id("insulation test"),
    }


def thermal_mapping(claim: Claim) -> Row:
    batch = dict(initial=240, final=205, calibrated=True, override=False, damaged=False)
    return dict(
        schema_version=f"{claim.namespace}.mapping.v1",
        claim=claim.id,
        observations=[
            dict(
                node=n.id,
                unit=n.unit,
                scale=n.scale,
                value=batch[n.id],
                evidence=_id(["sample", n.id]),
            )
            for n in claim.nodes
            if n.op == "input"
        ],
        context=_id("laboratory-4"),
    )


def _empty(claim: Claim) -> Mapping:
    return Mapping.from_dict(
        dict(schema_version="librsi.mapping.v1", claim=claim.id, observations=[])
    )


def test_independent_wire_identity_with_defaults_and_private_trace() -> None:
    data = thermal_claim()
    claim = Claim.from_json(json.dumps(data, ensure_ascii=False).encode())
    normalized = deepcopy(data)
    for node in normalized["nodes"]:
        node.setdefault("value", None)
        node.setdefault("scale", 1)
    for key in ("exceptions", "failures"):
        normalized[key][0]["evidence"] = None
    assert claim.id == _id(normalized)
    assert claim.id == "09b727c41870031bc56f6fa8a2b01629e0eced1eb222d659648da55a0d6d9407"
    assert claim.to_dict() == normalized
    assert b"\\u00b0" not in claim.to_bytes()
    data["nodes"][1]["concept"] = None
    assert Claim.from_dict(data).id == claim.id
    data["nodes"][0]["concept"] = None
    assert Claim.from_dict(data).id != claim.id
    raw = thermal_mapping(claim)
    mapping = Mapping.from_json(json.dumps(raw))
    assert mapping.id == _id(raw)
    assert mapping.id == "723558e00aa89c5ec59ff7e871f8e4c336c5b3414b22c22c4546d91112f171b3"
    result = evaluate(claim, mapping)
    expected = dict(
        schema_version="librsi.evaluation.v1",
        claim=claim.id,
        mapping=mapping.id,
        conditions=[
            dict(id="calibration", role="assumption", value="true"),
            dict(id="manual", role="exception", value="false"),
            dict(id="seal", role="failure", value="false"),
        ],
        applicability="applicable",
        conclusion="true",
        failures=[],
        unresolved=[],
        conflicts=[],
        overflow=[],
        effectiveness="unmeasured",
        benefit="unmeasured",
        authorized=False,
    )
    assert result.to_dict() == expected and result.id == _id(expected)
    assert result.id == "6f0bda4de24c8ee7bd89a53664cf5ba8da4ac440dcd89ed4cdffd24dade9ca27"
    assert replay(claim, mapping, result.to_bytes())
    assert not replay(claim, mapping, b'{"authorized":false,"authorized":false}')
    assert replay(claim, mapping, result) and replay(claim, mapping, expected)
    assert not replay(claim, mapping, {**expected, "authorized": 0})
    assert not replay(claim, mapping, {**expected, "conclusion": "false"})
    assert not replay(claim, mapping, {**expected, "trace": []})
    assert [r.id for r in result.trace] == [n.id for n in claim.nodes]
    assert result.trace[2].value == 35 and result.trace[2].node.unit == "deltaC"
    assert result.trace[0].observations[0].evidence == _id(["sample", "initial"])
    assert result.trace[0].observations[0].evidence.encode() not in result.to_bytes()
    raw["observations"].reverse()
    reordered = Mapping.from_dict(raw)
    assert reordered.id != mapping.id
    assert evaluate(claim, reordered).conclusion == "true" and not replay(claim, reordered, result)


def test_namespace_and_delivery_are_pinned_by_the_caller() -> None:
    alternate = thermal_claim("local_lab")
    with pytest.raises(Refusal, match="version"):
        Claim.from_dict(alternate)
    claim = Claim.from_json(json.dumps(alternate), namespace="local_lab")
    mapping = Mapping.from_dict(thermal_mapping(claim), namespace="local_lab")
    assert evaluate(claim, mapping).schema_version == "local_lab.evaluation.v1"
    assert Claim.from_dict(thermal_claim()).id != claim.id
    wrong = Mapping.from_dict({**mapping.to_dict(), "schema_version": "librsi.mapping.v1"})
    with pytest.raises(Refusal, match="version"):
        evaluate(claim, wrong)
    assert not replay(claim, wrong, evaluate(claim, mapping))
    changed = Claim.from_dict({**alternate, "origin": _id("new study")}, namespace="local_lab")
    with pytest.raises(Refusal, match="claim_pin"):
        evaluate(changed, mapping)


def test_contradiction_overrides_exclusion_and_missing_with_sorted_conflicts() -> None:
    claim = Claim.from_dict(thermal_claim())
    data = thermal_mapping(claim)
    observations = data["observations"]
    observations[3]["value"] = True
    observations.extend(
        [
            {**observations[4], "evidence": _id("second"), "value": True},
            {**observations[0], "evidence": _id("third"), "value": 239},
            {**observations[2], "evidence": _id("fourth"), "value": False},
        ]
    )
    observations.pop(1)
    result = evaluate(claim, Mapping.from_dict(data))
    assert result.applicability == result.conclusion == "contradictory"
    assert result.conflicts == ("calibrated", "damaged", "initial")
    assert result.missing == ("final",) and result.unresolved == ("final", *result.conflicts)
    assert result.trace[4].state == "contradictory"
    assert result.trace[2].blocked_by == ("initial", "final")
    assert [v.value for v in result.conditions] == ["contradictory", "true", "contradictory"]
    assert not result.failures


@pytest.mark.parametrize(
    ("edits", "applicability", "conclusion", "failures"),
    [
        ({"calibrated": False, "override": None}, "inapplicable", "inapplicable", ()),
        ({"calibrated": None, "override": True}, "inapplicable", "inapplicable", ()),
        ({"override": True, "damaged": True}, "inapplicable", "inapplicable", ()),
        ({"calibrated": None, "damaged": True}, "unknown", "unknown", ()),
        ({"override": None}, "unknown", "unknown", ()),
        ({"initial": None, "damaged": True}, "applicable", "false", ("seal",)),
        ({"initial": None}, "applicable", "unknown", ()),
        ({"damaged": None}, "applicable", "unknown", ()),
        ({"initial": 215, "damaged": None}, "applicable", "false", ()),
    ],
)
def test_scope_precedes_failure_and_unknown_goal(
    edits: Row, applicability: str, conclusion: str, failures: tuple[str, ...]
) -> None:
    claim = Claim.from_dict(thermal_claim())
    raw = thermal_mapping(claim)
    raw["observations"] = [
        {**o, "value": edits.get(o["node"], o["value"])}
        for o in raw["observations"]
        if edits.get(o["node"], True) is not None
    ]
    mapping = Mapping.from_dict(raw)
    result = evaluate(claim, mapping)
    assert (result.applicability, result.conclusion, result.triggered_failures) == (
        applicability,
        conclusion,
        failures,
    )
    assert replay(claim, mapping, result.to_dict())


def test_exact_measures_logic_and_strict_missing_operands() -> None:
    data = _claim(
        [
            {**_int("start", "clock", "literal"), "value": 540},
            {**_int("end", "clock", "literal"), "value": 615},
            _int("elapsed", "min", "sub", "end", "start"),
            _literal("two", 2),
            _int("twice", "min", "mul", "elapsed", "two"),
            _int("also", "min", "add", "elapsed", "elapsed"),
            _bool("equal", "eq", "twice", "also"),
            _bool("less", "lt", "elapsed", "also"),
            _bool("leq", "le", "also", "twice"),
            _bool("more", "gt", "also", "elapsed"),
            _bool("all", "and", "equal", "less", "leq", "more"),
            _bool("promise", "implies", "less", "all"),
            _bool("same", "iff", "promise", "equal"),
            _bool("negated", "not", "same"),
            _bool("ok", "or", "all", "negated"),
        ]
    )
    claim = Claim.from_dict(data)
    result = evaluate(claim, _empty(claim))
    assert result.conclusion == "true" and result.trace[2].value == 75
    assert result.trace[4].value == 150
    data["nodes"][-2] = _bool("negated", "and", "same", "unavailable")
    data["nodes"].insert(0, _bool("unavailable"))
    incomplete = Claim.from_dict(data)
    assert evaluate(incomplete, _empty(incomplete)).conclusion == "unknown"


def test_overflow_is_local_and_large_intermediates_remain_exact() -> None:
    nodes = [_literal("base", 1 << 51), _literal("two", 2)]
    previous = "base"
    for i in range(2, 6):
        key = f"power{i}"
        nodes.append(_int(key, "1", "mul", previous, "base"))
        previous = key
    nodes += [_int("limit", "1", "mul", previous, "two"), _bool("above", "gt", "limit", "base")]
    claim = Claim.from_dict(_claim(nodes))
    result = evaluate(claim, _empty(claim))
    assert result.trace[-3].value == 1 << 255
    assert result.trace[-3].to_dict()["value"] == str(1 << 255)
    assert result.overflow == result.unresolved == ("limit",)
    assert result.conclusion == "unknown" and result.trace[-1].blocked_by == ("limit",)
    assert result.trace[-2].state == "overflow"


def test_refuse_unsupported_instead_of_adapting_or_coercing() -> None:
    base = thermal_claim()
    for change in (
        {"schema_version": "librsi.claim.v2"},
        {"expected_namespace": "local_lab"},
        {"interpretation": " "},
        {"interpretation": "x" * 4097},
        {"origin": "not-a-commitment"},
        {"conclusion": "initial"},
        {"nodes": [*base["nodes"], _bool("unused")]},
        {"failures": [{"id": "calibration", "node": "damaged"}]},
        {"failures": [{"id": "sensor", "node": "initial"}]},
        {"assumptions": [{"id": "gate", "node": "calibrated", "extra": 0}]},
    ):
        with pytest.raises(Refusal):
            Claim.from_dict({**base, **change})
    for index, mutation in (
        (0, {"id": "1invalid"}),
        (1, {"id": "initial"}),
        (0, {"sort": "float"}),
        (0, {"scale": True}),
        (0, {"scale": 0}),
        (0, {"scale": MAX_INTEGER + 1}),
        (0, {"unit": "not a unit"}),
        (0, {"unit": "bool"}),
        (0, {"args": ["final"]}),
        (0, {"value": 0}),
        (1, {"scale": 1}),
        (2, {"op": "add"}),
        (2, {"op": "mul"}),
        (2, {"concept": _id("unexpected")}),
        (2, {"args": ["target", "initial"]}),
        (2, {"unit": "°C"}),
        (3, {"value": MAX_INTEGER + 1}),
        (3, {"value": 1.0}),
        (3, {"value": True}),
        (4, {"op": "unknown"}),
        (4, {"args": ["drop"]}),
        (4, {"args": ["drop", "missing"]}),
        (4, {"args": ["cooled", "target"]}),
        (5, {"scale": 2}),
        (5, {"unit": "1"}),
        (5, {"op": "literal", "value": 1}),
    ):
        invalid = deepcopy(base)
        invalid["nodes"][index].update(mutation)
        with pytest.raises(Refusal):
            Claim.from_dict(invalid)
    for expr in (
        [_bool("x"), _bool("check", "eq", "x", "x")],
        [_literal("n", 1), _bool("check", "not", "n")],
        [_bool("x"), _bool("check", "or", "x")],
        [_bool("x"), _bool("check", "and", *(["x"] * 9))],
        [_int("x", "%"), _int("y", "%", "mul", "x", "x"), _bool("check", "eq", "x", "y")],
        [
            _int("x", "1", scale=2),
            _int("y", "1", "mul", "x", "x", scale=2),
            _bool("check", "eq", "x", "y"),
        ],
    ):
        with pytest.raises(Refusal):
            Claim.from_dict(_claim(expr))


def test_observations_require_typed_distinct_evidence_and_an_exact_slot() -> None:
    claim = Claim.from_dict(thermal_claim())
    data = thermal_mapping(claim)
    first = data["observations"][0]
    with pytest.raises(Refusal, match="duplicate_evidence"):
        Mapping.from_dict({**data, "observations": [first, first]})
    for change in (
        {"unit": "deltaC"},
        {"scale": 1},
        {"node": "drop"},
        {"node": "unknown"},
        {"value": False},
        {"evidence": None},
        {"value": -MAX_INTEGER - 1},
        {"value": "225"},
        {"value": 225.0},
        {"sort": "int"},
    ):
        with pytest.raises(Refusal):
            evaluate(claim, Mapping.from_dict({**data, "observations": [{**first, **change}]}))
    rows = [{**first, "evidence": _id(i)} for i in range(256)]
    result = evaluate(claim, Mapping.from_dict({**data, "observations": rows}))
    assert not result.conflicting
    assert result.missing == ("final", "calibrated", "override", "damaged")
    with pytest.raises(Refusal, match="count"):
        Mapping.from_dict({**data, "observations": [*rows, first]})
    with pytest.raises(Refusal, match="fields"):
        Mapping.from_dict({"claim": claim.id, "schema_version": "librsi.mapping.v1"})


def test_depth_expansion_and_aggregate_limits_count_referenced_paths() -> None:
    depth = [_bool("x")]
    for i in range(1, 33):
        depth.append(_bool(f"n{i}", "not", depth[-1]["id"]))
    assert len(Claim.from_dict(_claim(depth[:-1])).nodes) == 32
    with pytest.raises(Refusal, match="depth"):
        Claim.from_dict(_claim(depth))
    repeat = [_bool("x")]
    for i in range(1, 12):
        previous = repeat[-1]["id"]
        repeat.append(_bool(f"n{i}", "and", previous, previous))
    allowed = _claim(repeat[:-1])
    assert len(Claim.from_dict(allowed).nodes) == 11
    with pytest.raises(Refusal, match="expansion"):
        Claim.from_dict(_claim(repeat))
    with pytest.raises(Refusal, match="expansion"):
        Claim.from_dict(
            {**allowed, "assumptions": [{"id": "repeat", "node": allowed["conclusion"]}]}
        )
    inputs = [_bool(f"x{i}") for i in range(65)]
    names = [dict(id=f"gate{i}", node=node["id"]) for i, node in enumerate(inputs)]
    assert len(Claim.from_dict({**_claim(inputs[:-1]), "exceptions": names[:-1]}).nodes) == 64
    with pytest.raises(Refusal, match="inputs"):
        Claim.from_dict({**_claim(inputs), "exceptions": names})
    one = _claim([_bool("x")])
    many = [dict(id=f"a{i}", node="x") for i in range(96)]
    assert len(Claim.from_dict({**one, "assumptions": many}).assumptions) == 96
    with pytest.raises(Refusal, match="conditions"):
        Claim.from_dict({**one, "assumptions": many, "exceptions": [dict(id="extra", node="x")]})
    with pytest.raises(Refusal, match="count"):
        Claim.from_dict(_claim([_bool(f"x{i}") for i in range(257)]))


def test_document_boundary_and_refusals_do_not_echo_private_text() -> None:
    valid = json.dumps(thermal_claim()).encode()
    assert Claim.from_json(valid.ljust(MAX_BYTES)) == Claim.from_dict(thermal_claim())
    for bad in (
        valid.ljust(MAX_BYTES + 1),
        b'{"x":true,"x":false}',
        b'{"value":NaN}',
        b'{"x":Infinity}',
        b"\xff",
        json.dumps({**thermal_claim(), "interpretation": "\ud800"}),
        json.dumps({**thermal_claim(), "private_marker": "private_marker"}),
    ):
        with pytest.raises(Refusal) as error:
            Claim.from_json(bad)
        assert error.value.code and "private_marker" not in str(error.value)
