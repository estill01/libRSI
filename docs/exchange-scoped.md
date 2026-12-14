# Evaluate a scoped claim

`librsi.exchange.portable.scoped` checks whether a finite calculation holds for a particular set of recipient observations. The evaluator runs offline using integer arithmetic and Boolean operations. It returns an auditable result and a separate private trace. It cannot authenticate a sender, verify a written interpretation, prove the claim universally, measure an effect or authorize an action.

This is an optional wire profile with its own versions, identifiers and limits. A [portable Exchange graph](exchange-portable.md) has a different representation and purpose. A scoped claim cannot be uploaded as a graph or substituted for a package, release, evidence report or host authorization.

## A reproducible control

Two sensors report temperatures in tenths of a degree. The question is whether an insulated case cooled by at least 3 °C under the specified test conditions. A valid calibration is required, manual intervention excludes the case, and a damaged seal invalidates an otherwise successful test.

```python
from librsi.exchange.portable.scoped import Claim, Mapping, evaluate, replay
from librsi.identity import digest

claim = Claim.from_dict({
    "schema_version": "librsi.claim.v1",
    "interpretation": "The insulated case cooled by at least 3 °C during the test.",
    "nodes": [
        dict(id="initial", op="input", sort="int", unit="°C", scale=10,
             concept=digest("initial case temperature")),
        dict(id="final", op="input", sort="int", unit="°C", scale=10),
        dict(id="drop", op="sub", args=["initial", "final"],
             sort="int", unit="deltaC", scale=10),
        dict(id="target", op="literal", sort="int", unit="deltaC", scale=10, value=30),
        dict(id="cooled", op="ge", args=["drop", "target"], sort="bool", unit="bool"),
        dict(id="calibrated", op="input", sort="bool", unit="bool"),
        dict(id="override", op="input", sort="bool", unit="bool"),
        dict(id="damaged", op="input", sort="bool", unit="bool"),
    ],
    "assumptions": [dict(id="calibration", node="calibrated", evidence=digest("certificate"))],
    "exceptions": [dict(id="manual", node="override")],
    "failures": [dict(id="seal", node="damaged")],
    "conclusion": "cooled",
    "origin": digest("insulation test"),
})

readings = [
    ("initial", "°C", 10, 240),
    ("final", "°C", 10, 205),
    ("calibrated", "bool", 1, True),
    ("override", "bool", 1, False),
    ("damaged", "bool", 1, False),
]
mapping = Mapping.from_dict({
    "schema_version": "librsi.mapping.v1",
    "claim": claim.id,
    "observations": [
        dict(node=name, unit=unit, scale=scale, value=value, evidence=digest(["sample", name]))
        for name, unit, scale, value in readings
    ],
    "context": digest("laboratory-4"),
})

result = evaluate(claim, mapping)
assert result.applicability == "applicable" and result.conclusion == "true"
assert result.trace[2].value == 35  # 3.5 °C of cooling
assert not result.authorized and replay(claim, mapping, result.to_bytes())
```

The example uses synthetic commitments. A recipient must establish the meaning, collection time, freshness, independence and permitted use of actual measurements. Test agreement with another implementation by checking the following fingerprints for the default namespace.

| Record | Canonical SHA-256 |
| --- | --- |
| Claim | `09b727c41870031bc56f6fa8a2b01629e0eced1eb222d659648da55a0d6d9407` |
| Mapping | `723558e00aa89c5ec59ff7e871f8e4c336c5b3414b22c22c4546d91112f171b3` |
| Evaluation | `6f0bda4de24c8ee7bd89a53664cf5ba8da4ac440dcd89ed4cdffd24dade9ca27` |

## Read and identify records

Use `Claim.from_json(raw)` and `Mapping.from_json(raw)` for UTF-8 bytes or JSON strings. Bound file or stream reads to 1,048,577 bytes so oversized inputs are detectable. The limit is 1 MiB per document. The loaders reject repeated JSON keys, unknown fields, malformed text, floating-point values and unsupported versions. Use `from_dict` only for already decoded, unambiguous values. A refused document or incompatible mapping raises `Refusal`, a `ValueError` with a short `code` such as `version`, `operation`, `binding_measure`, `claim_pin` or `expansion`.

The default versions are `librsi.claim.v1`, `librsi.mapping.v1` and `librsi.evaluation.v1`. A host may configure a different trusted namespace matching `[a-z][a-z0-9_-]{0,62}`. Pass the same `namespace=` keyword to both loaders. Never derive this pin from an incoming document. The prefix participates in all three identities. A different prefix or any edit to a claim requires an updated mapping.

Each `id` equals the lowercase SHA-256 digest of `to_bytes()`. Encode the normalized `to_dict()` record as compact UTF-8 JSON with keys in sorted order, decimal integers, ordinary JSON escaping, non-ASCII characters unescaped and arrays in their original order. No external prefix or envelope is hashed.

- A claim requires its explicit version, a nonblank `interpretation` of up to 4,096 characters, ordered `nodes` and one Boolean `conclusion` node ID. The lists `assumptions`, `exceptions` and `failures` default to empty. Each condition has an `id`, a Boolean `node` and optional `evidence`. IDs must be distinct across the three lists. Condition evidence and claim `origin` default to null.
- Every node requires `id`, `op`, `sort` and `unit`. Absent `scale`, `args` and `value` normalize to 1, an empty array and null respectively. Only an input may specify a `concept` commitment. Its field is omitted from canonical JSON when absent or null.
- A mapping requires its explicit version, exact `claim` ID and an `observations` array, possibly empty. Optional `context` defaults to null. Every observation specifies one input `node`, `unit`, `value`, a required `evidence` commitment and a `scale` defaulting to 1. Multiple sources may report the same input. Each node and evidence pair must be unique.
- Commitments use 64 lowercase hexadecimal characters. Node and condition names match `[A-Za-z][A-Za-z0-9._-]{0,79}`. Every operand must name an earlier node. Every node must contribute to at least one condition or the conclusion.

## Exact operations and bounds

An integer represents its signed numerator divided by `scale` in the declared unit. The numerator and positive scale are bounded in magnitude by 2⁵³ − 1. The Boolean sort has unit `bool` and scale 1. A Boolean value and an integer are distinct. Integer units may be `1`, `%`, `°C` or labels matching `[A-Za-z][A-Za-z0-9_./%-]{0,47}`, excluding `bool`. Comparisons and observations require exact case-sensitive units and scales. No conversion or rounding occurs.

| Operations | Admitted form |
| --- | --- |
| `input`, `literal` | No operands. Only a literal supplies a non-null scalar value |
| `add`, `sub` | Two matching integer measures. Matching absolute readings permit subtraction only. `clock` yields `min` on the same day and `°C` yields `deltaC`, preserving scale |
| `mul` | Two integers, at least one of unit `1` and scale 1. Retain the other measure. Absolute readings are excluded |
| `eq`, `lt`, `le`, `gt`, `ge` | Two matching integer measures, Boolean result |
| `and`, `or` | Two through eight Boolean operands |
| `not`, `implies`, `iff` | One Boolean for negation, two for implication or equivalence |

A claim permits at most 256 nodes, 64 input slots, depth 32 counting a leaf as one, and 96 total conditions. A mapping permits up to 256 observations. Each node has expansion size one plus the sum of its operands' sizes, counting repeated references on each path. Sum the sizes of the conclusion and each condition root, add two per root and one per input slot, and reject totals exceeding 4,096. The evaluator computes this budget without expanding the graph.

A calculated magnitude above 256 bits leaves an explicit overflow. Every operation needs all its operands. Unknown input or overflow propagates an unknown value, and conflicting evidence propagates a contradictory value. The private trace preserves exact integers. Its `to_dict()` encodes intermediate integers beyond the safe JSON range as decimal strings.

## Read the verdict

1. Conflicting observations make applicability and conclusion `contradictory`, even if some gate excludes the case.
2. Otherwise a false assumption or true exception makes both `inapplicable`. This takes precedence over missing scope information.
3. Remaining undecided assumptions or exceptions leave both `unknown`.
4. Within an `applicable` scope, any true failure forces a `false` conclusion, including when the goal itself is unknown. A pending failure changes a true goal to `unknown`. A false goal stays false.

`result.to_dict()` includes the evaluation version, claim and mapping IDs, condition results, applicability, conclusion, failures and unresolved inputs. The ordered `conditions` array contains `id`, singular `role` and a string `value` in assumption, exception and failure order. `failures` lists triggered IDs only for an applicable claim. `unresolved` concatenates missing inputs in graph order, overflow nodes in graph order and sorted conflicting inputs. The latter two lists also appear as `overflow` and `conflicts`. Both `effectiveness` and `benefit` remain `unmeasured` and `authorized` is always false.

Keep `result.trace` local. Each entry contains the node, its state, exact available value, contributing observations for an input and any directly blocking predecessors. The trace is excluded from the evaluation ID and wire result. `replay(claim, mapping, result)` recomputes and compares the entire wire projection. It accepts an evaluation object, dictionary or JSON document. A failed or unresolved conclusion can replay successfully. Even result digests may disclose information about predictable inputs. Apply a separate disclosure policy before sharing any record.
