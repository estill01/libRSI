# Independent review of the aggregate subgroup graph

Use an independent offline reader to assess the standalone graph in
`inputs.json`. Record the SHA-256 of the exact archive, verify its file
digests and keep your first answers frozen. This exercise uses synthetic
data. Work from the declared meaning and inputs before consulting any
other sources. Keep unsupported results and disagreements.

The question is whether the aggregate alone guarantees a required
number of correct urgent cases. Each urgent case belongs to the same
set of distinct requests counted in the window. Only aggregate counts
are known. Independently enumerate the feasible allocations. Assess
whether the statements express that guarantee, how a changed denominator
or definition affects it and what it says about actual performance.

## Scope and canonical identity

The one graph is unanchored with schema 1. Each case has `now` in UTC
Unix seconds, a source, and an optional prior source under `previous`.
Evaluate both at `now`. Project each source to just the declared inputs
before binding. Ignore edits outside this projection. No credentials,
live packages or external calls are required. Original revision strings
are part of fact identity even where their labels suggest a result.

Write `H(x)` for lowercase SHA-256 of compact UTF-8 JSON with object keys
sorted, literal non-ASCII characters, no added whitespace, no floats
and unchanged array order. Case keys are `H(case)`. The graph ID is
`H(["librsi.exchange.portable.v1", graph])`.

## Binding and computation

- Normalize each present fact to `value`, `unit`, `definition`, `status`,
  `revision` and `expires_at` (default null). A missing fact is null.
  Find the first issue per input in this order. Absence is `missing`.
  Expiry at or before `now` is `expired`. A disputed or unknown status
  gives `disputed` or `unknown`. A unit or definition mismatch yields
  `contract`. A non-integer, including a Boolean, yields `type`.
  Otherwise the issue is null.
- An input binding is `H(["input.v1", name, spec, fact, issue])` where
  `spec` is the matching graph input object. A node binding is
  `H(["term.v1", name, call, parents])` where `call` is its entire
  expression array and `parents` is the list of bindings of named
  operands in expression order, excluding literal operands.
- Resolve named operands by dependency. `ge`, `gt` and `le` are ordered
  comparisons. `sub` subtracts the second integer from the first.
  `and` requires both Booleans. `if` selects the second operand when
  the first is true and the third otherwise. Require all inputs even
  in an unselected branch. Integers in this graph count cases. Literal
  zero takes the other operand's unit.
- An expired premise gives `stale`. A contract or type error gives
  `inapplicable`. Other issues give `unresolved`. In a combination,
  use the first applicable status in that order. An invalid premise
  withholds its dependent values, including the assumption when affected.
  A concrete false assumption gives `inapplicable` and retains its own
  false value. Withhold the requirement and effect when the assumption
  fails or is unavailable. Both inherit its verdict.
- Passing assumptions and requirements give `satisfied`. A false
  requirement gives `violated`, leaving an in-scope effect visible
  with verdict `computed`. Overall verdict priority is `stale`,
  `inapplicable`, `violated`, `unresolved`, then `clear`.

## Return complete wire results

For each case produce the following object. Return `{"unsupported":"reason"}`
for any portion you cannot implement, with the limitation in your assessment.

- `receipt` contains exactly `knowledge` (graph ID), `package` and
  `release` (both null), `release_issues` (empty array), `verdict`,
  `bindings` (all input and node bindings by name), `issues` (only
  non-null issues by input name) and `findings` in claim order.
- Each finding contains the claim's `id`, `kind` and `node`, its
  `verdict`, `value` (null if withheld), `unit` (`bool` or `case`),
  `inputs` (sorted names of all dependencies including applicable scope
  guards), `assurance` and `binding`. A null value has `unresolved`
  assurance. A forecast dependency, including in scope guards, gives
  `forecast` assurance on an available value. Otherwise use `computed`.
- Scope identity is `H([[assumption_claim, assumption_node_binding]])`.
  The finding binding is
  `H(["finding.v1", null, [], claim, node_binding, guard])` using the
  entire corresponding claim. Use null for the assumption's guard and
  scope identity for the others.
- `receipt_id` is `H(["librsi.exchange.portable.receipt.v1", receipt])`.
- `has_forecast` is true when any finding assurance equals `forecast`.
- `replays_previous` indicates canonical equality of the entire receipt
  with a cold evaluation on the previous source. `changed` lists changed
  binding names. `changed_findings` lists claim IDs whose finding binding
  changed. Sort both lists. Use null for these three fields when there
  is no previous source.

Return one UTF-8 object with `packet_sha256` (lowercase hexadecimal digest
of this ZIP) and `answers` (the map from all case keys to results).
Keep under 4 MiB. In separate notes record the date, reader version,
independence and prior exposure, source assumptions, unsupported cases,
correction authority, ambiguities and adverse examples. Supply at least
one fresh adverse mapping and a case where a premise should be withheld.
A computational match cannot establish measurement fidelity, quality,
causality or permission to act.
