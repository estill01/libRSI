# Portable applicability checks

A publisher can describe a hypothesis as a small, versioned graph of calculations and conditions. A recipient supplies local measurements, checks the conditions and gets a replayable receipt. The graph can rule out an idea before spending resources on an experiment. **A clear result never authorizes a trial, installs a method or certifies an empirical improvement.** The [Exchange eligibility checks](exchange.md), evidence review, host constraints and independent local comparison still apply.

## Try two contexts offline

Run [the example](../examples/portable_knowledge.py) with `python examples/portable_knowledge.py`. It asks whether a quick first pass can save CPU time by avoiding some full checks. It also requires a mature independent outcome audit and excludes any bypass of required full checks. With illustrative inputs for one day, the result changes with the workload.

| Context | Avoided full checks | Added work | Net forecast | Decision |
| --- | ---: | ---: | ---: | --- |
| Request routing | 600 × 50 ms | 1,000 × 8 ms + 2,000 ms | 20,000 ms | Clear for further consideration |
| Page transcription | 40 × 70 ms | 250 × 8 ms + 4,000 ms | −3,200 ms | Fails the positive savings requirement |
| Request routing with a changed audit definition | Same counts | Same costs | Withheld | Outside the scope of the graph |

The routing host checks correct resolution and no reopen for seven days. The transcription host compares with manually corrected text. Each must establish its own quality rubric and independently verify that its audit satisfies the declared condition. A count of closed tickets alone fails that check. Hosts may investigate an analogous hypothesis in different domains. Each Exchange release still has its own exact metric, workload, baseline, audience, method and evidence.

## Build and replay a standalone graph

```python
from librsi.exchange.portable import Knowledge, evaluate, replay

graph = Knowledge.from_dict({
    "schema": 1,
    "package": None,
    "version": 1,
    "inputs": {
        "n": {"type": "int", "unit": "job", "definition": "Audited jobs in one day"}
    },
    "nodes": {"enough": ["ge", "n", 100]},
    "claims": [{
        "id": "volume", "kind": "requirement", "node": "enough",
        "statement": "At least 100 jobs qualified for independent review"
    }],
})
encoded = graph.to_bytes()
assert Knowledge.from_bytes(encoded).root == graph.root

# The host maintains this contract independently of the received document.
facts = {"n": {
    "value": 120, "unit": "job", "definition": "Audited jobs in one day",
    "revision": "audit-3", "status": "observed",
}}
receipt = evaluate(graph, facts)
assert receipt.verdict == "clear"
assert replay(graph, facts, receipt.to_dict())
```

All records support `to_dict()` and `from_dict()`. Use `Knowledge.from_bytes()` on untrusted files to reject duplicate fields, malformed UTF-8, non-finite numbers and oversized input. Bound reads to 65,537 bytes so an overlong file can be rejected. JSON field names are exact. Unknown fields are rejected. The graph root is the SHA-256 digest of canonical JSON for `["librsi.exchange.portable.v1", graph.to_dict()]`. Use `graph.root` to avoid depending on file formatting or map order. Claim order is significant.

## Wire contract for schema 1

- `package` is null for offline analysis or the lowercase SHA-256 fingerprint of one immutable v1 package and publisher. A graph with an anchor always requires that exact `Release` at evaluation and replay. `version` is an integer from 1 through 1,000,000,000, independent of the package version.
- `inputs` contains 1–32 entries. Each entry has `type` of `int` or `bool`, a `unit`, and a printable, trimmed `definition` of 1–256 characters. A definition can name a versioned local measurement contract. Match its meaning before binding. Copying a publisher's label onto an unrelated local value bypasses that responsibility.
- `nodes` contains 1–128 entries. Each entry is a flat JSON array with an operator followed by literal integers, literal Booleans or names of inputs and other nodes. Names must resolve. The graph must be acyclic. Inputs and nodes have distinct names. Each must contribute to at least one claim.
- `claims` is an ordered list of 1–32 records with a unique `id`, a `kind`, a `node` referring to an input or calculated node, and a printable, trimmed `statement` of 1–512 characters. Include at least one requirement. Reviewers should check that each statement expresses what its calculation checks.
- Names, claim IDs and fact revisions match `[A-Za-z0-9][A-Za-z0-9._+-]{0,127}`. Text is inert. The language has no functions supplied by a sender, loops, imports, network primitives or file references.
- The canonical graph is at most 65,536 UTF-8 bytes. A registry submission must also fit the 65,536-byte HTTP limit **including** the surrounding disclosure object. Local facts, bindings, receipts and counterexamples stay with the recipient.

### Arithmetic and units

| Form | Result |
| --- | --- |
| `["add", x, y]`, `["sub", x, y]` | Integer with matching units |
| `["mul", x, y]` | Integer with multiplied units |
| `["lt", x, y]`, `["le", x, y]`, `["gt", x, y]`, `["ge", x, y]` | Boolean from ordered integers with matching units |
| `["eq", x, y]` | Equality between two Booleans or integers with matching units |
| `["not", p]`, `["and", p, q]`, `["or", p, q]` | Boolean logic |
| `["if", p, x, y]` | Select one of two like-typed values with a Boolean condition |

Integers, including all intermediate results, must stay within ±10¹⁵. Use explicit fixed units for scaled quantities. Booleans and integers are distinct. Overflow makes the affected branch unresolved. All referenced values must be valid, including both arms of a conditional and both operands of a logical operation.

An integer unit is `1`, a label such as `ms`, or a ratio such as `ms/job` or `1/job`. Labels start with an ASCII letter and contain up to 31 additional ASCII letters, digits, dots, underscores, plus signs or hyphens. The label `bool` is reserved. Use `1` for a canceled ratio. Boolean inputs use `bool` or `1`, with an exact spelling match at binding. A literal integer adopts the companion unit in comparisons, sums, differences and conditional branches. It is dimensionless in multiplication. Named dimensionless quantities always retain their type.

Products cancel equal factors and sort the remaining unit names, with up to eight factors across numerator and denominator. For example `ms/job` times `job` gives `ms`. Use `infer_units(inputs, nodes)` from `librsi.exchange.portable` to validate an incomplete draft and inspect inferred units before assigning claims.

## Interpret a receipt

The host provides only declared input names. Each fact has `value`, `unit`, `definition`, `revision`, `status` and optionally `expires_at` in UTC Unix seconds. An observed or forecast fact requires a typed value. Disputed or unknown facts may have a null value. Missing, unknown or disputed facts block dependent conclusions. A type, unit or definition mismatch makes the dependent claim inapplicable. At the expiry instant a fact becomes stale. The host should advance revisions even when a new observation produces the same number.

| Claim kind | Interpretation |
| --- | --- |
| `assumption` | Must be true for the graph to apply |
| `exception` | Must be false for the graph to apply |
| `requirement` | Boolean test of the candidate within that scope |
| `effect` | Integer estimate or calculation within that scope |

If a scope condition fails or cannot be established, all requirements and effects are withheld. Within scope, failed requirements give a `violated` verdict and keep the calculated effects visible for diagnosis. The most restrictive applicable verdict wins in the order `stale`, `inapplicable`, `violated`, `unresolved`, `clear`. Check `receipt.issues`, `receipt.release_issues` and the individual findings for the underlying reasons.

A finding with `assurance="computed"` follows by recomputing the declared expression from supplied observations. Its correctness is conditional on the inputs and the encoding. A forecast anywhere in the dependencies, including the scope conditions, gives `assurance="forecast"`. Withheld values carry `assurance="unresolved"`. A successful replay verifies exactly the same computation, including a failed check or a hypothetical forecast. It does not establish scientific validity, causal attribution, trustworthy measurements or permission to act.

For a failed, concrete condition, call `counterexample(graph, facts, receipt, claim="volume")` with the corresponding facts. It first replays the receipt, then returns the relevant input records. A witness involving a forecast describes a hypothetical case. Missing evidence alone cannot produce a counterexample. Treat even hashes of small private values as sensitive.

### Invalidation

Use one `Evaluator()` per private serial session. Calling `session.evaluate(graph, facts, release=release)` retains only the last run. A local revision, value, status, expiry or contract change invalidates the dependent computations. The evaluator reuses unchanged branches and reports their names in `session.reused`. It never uses downloaded results as a cache. `replay()` always starts cold.

`new.changed(old)` lists changed input and node bindings. `new.changed_findings(old)` also tracks changes to statements, scope and the release evidence. A changed scope fact may invalidate all conclusions even when the arithmetic is identical. The receipt binds the full release snapshot, including replications. An unpublished, future, expired or retracted evidence snapshot blocks the check. Adverse results, failures or breaches prevent a clear verdict. A new favorable replication also requires a fresh receipt.

## Attach to a reviewed Exchange release

Start with a current release from a non-sample registry. Both the [embedded registry and HTTP client](exchange-operations.md) expose the following operations. These examples assume `author`, `curator` and `reader` are separately authenticated connections and `release` is the current parent. The publisher must have permission to share every field under the same terms and audience.

```python
from dataclasses import replace

attached = replace(graph, package=release.root)
submitted = author.submit_knowledge(attached, disclose=True)
pending = curator.knowledge(release.root, pending=True, expected_root=submitted.root)
# After independently checking the exact graph, text, scope and disclosure.
curator.review_knowledge(
    release.root, pending.root, approve=True, reason="Checked definitions and calculation"
)
```

The receipt for a registry write contains the graph root and state. The original package, fingerprint and published evidence do not change. Each independently reviewed graph version has its own pin. For discovery, `reader.knowledge(release.root)` returns the current publication. For use, supply an expected graph root from a trusted local policy and refresh the current release and publication.

```python
expected_root = attached.root  # Persist only after local review.
current = reader.get(release.root)
publication = reader.knowledge(current.root, expected_root=expected_root)
if not publication.matches(current, expected_root):
    raise PermissionError("Release evidence or graph changed")
result = evaluate(publication.knowledge, facts, release=current)
assert replay(publication.knowledge, facts, result, release=current)
```

If the pin changes, reports change during lookup, or the registry cannot confirm current status, stop and reassess. Refresh immediately before use and during long-running work. Offline replay alone cannot detect a later withdrawal. An authorized publisher or curator can call `withdraw_knowledge(release.root, expected_root, reason="Definition changed")` without retiring the underlying release.

To learn a condition from independent local comparisons, see [Learn where a transfer holds](exchange-conditions.md).
