# Independent scoped v1 review

All materials here are synthetic. Run this exercise offline with a reader
independent of the one being assessed. Keep the received archive unchanged.
Record its SHA-256 over the exact ZIP bytes and check the file digests in
`SHA256SUMS`. Digest agreement alone says nothing about authorship.

## Produce your own answers

Read `contract.md` and `source-notes.md`. Each member of `inputs.json` pairs
an opaque case key with three fields. The harness supplies `namespace` as
trusted configuration. Treat `claim` and `mapping` as separate, untrusted
documents. The 1 MiB bound applies to each document. Each case key is the
SHA-256 of the entire supplied case in compact sorted JSON before normalization.
Keep all keys, including for disputed inputs.

1. Validate the claim before binding the mapping. Use `version` for an
   unsupported version, `operation` for an unknown operator, `expansion`
   for expansion beyond the limit, `claim_pin` for a stale claim ID and
   `binding_measure` for an observation with incompatible unit or scale.
2. For each accepted pair, return an object with exactly `claim`, `mapping`,
   `evaluation` and `ids`. The first three are complete normalized wire
   objects. The last maps `claim`, `mapping` and `evaluation` to the SHA-256
   of each respective normalized object. Exclude traces and in-record IDs.
3. Use exactly `{"refused":"CODE"}` for a refused pair, with the actual
   code. If you cannot process a case, use `{"unsupported":"REASON"}`.
   Record any ambiguity separately. Do not omit or repair a supplied input.
4. Freeze the complete UTF-8 response before opening any other materials.
   Return one object with exactly `packet_sha256` (lowercase hex digest
   of the received ZIP) and `answers` (an object keyed by case key).
   Keep it under 4 MiB. Exclude identities, credentials and private data.

## Also return a separate assessment

Record the date, reader version, how it was implemented, prior exposure to
these examples, any collaboration, whether independence holds and any
limitations. Give a reasoned assessment of the source interpretation and
each assumption, including correction authority, measurement fidelity,
unsupported constructs and disagreements. Keep the initial results intact.

Independently propose at least one new adverse recipient, a changed
measurement definition, a contrary correction and a source with no
permission to disclose. Use synthetic data. Preserve the proposed mappings
or the reasons for withholding them, the expected results and your reasons
separately from the fixed response. Flag which decisions require evidence
outside the calculation. A computational match alone cannot establish
source fidelity, authorizations, or measured value.
