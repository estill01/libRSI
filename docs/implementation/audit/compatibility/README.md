# Scoped v1 compatibility review

**T-14 remains open for independent review.** This is an internal check of the
[public scoped contract](../../../exchange-scoped.md). The calculation in
[reference.py](reference.py) uses only the standard library. The
[case generator](panels.py) and expected answers were fixed before the first
comparison with the public reader. Both implementations agreed on 27 complete
normalized triples and six refusal codes. The results concern synthetic inputs.
They grant no authority and establish no empirical benefit.

## Hand off a blind challenge

From the repository root with Python 3.12 or later, export the inputs alone.

```sh
work=$(mktemp -d)
python -m docs.implementation.audit.compatibility.compare --inputs > "$work/inputs.json"
```

Give the reviewer the contract, this input file and the source assumptions below.
For a blind comparison, withhold the reference program, test assertions and the
retained answers until the reviewer has frozen their results. The file contains
one object per named case with a trusted `namespace`, a `claim` and a `mapping`.
Pin that namespace independently of both documents.

Ask for a JSON object keyed by the same case names. For an accepted document
pair the response must contain exactly `claim`, `mapping`, `evaluation` and
`ids`. The first three values are complete normalized documents. The last
object maps those same three names to their canonical SHA-256 identifiers.
Use `{"refused":"claim_pin"}` with the actual code for a refusal. A reviewer
unable to implement a case may use `{"unsupported":"reason"}`. Keep negative
conclusions, conflicting observations and unsupported cases in the submission.

Save the response as `$work/peer.json` and compare it locally.

```sh
python -m docs.implementation.audit.compatibility.compare --answers "$work/peer.json" > "$work/review.json"
```

A difference returns status 1. The report retains both answer hashes, refusal
codes, unsupported reasons and differences by JSON Pointer. Missing entries,
changed order and type changes such as false becoming zero count as differences.
Archive the original response, report, interpreter or reader version, date and
reviewer's assessment of source fidelity. Investigate every disagreement before
accepting compatibility. Preserve any correction as a new record.

## Review the source assumptions

- The cooling case uses the three public fingerprints. The five count panels
  use the [shared subgroup data](../../transfer/fixtures/panels.json).
  For positive minimum `m`, the guarantee `max(0, urgent − errors) ≥ m` is
  equivalent to `urgent − errors ≥ m`. Only this Boolean guarantee is translated.
  The separate portable graph also reports a numeric effect.
- The receiving case uses same-day local clock minutes, counts in whole crates,
  handling minutes for one crate and five minutes of fixed setup. The scope
  requires opening before closing, a positive crate count, pace above five
  minutes and agreement between signed and scanned flags. Manual override or
  recall excludes a run. Damage and an unlogged swap are distinct failures.
  Review whether these rules suit the intended population and whether the clock
  readings really refer to the same day.
- For receiving records the context commits to the synthetic site name. The
  evidence commits to the ordered JSON array `[site, revision, fact]`, where
  the fact contains the original node, unit, value and any explicit scale.
  Revision is a string. The west record at revision 1 closes at minute 514.
  Revision 2 replaces only the closing observation with 515 and commits to
  `[site, revision, prior_evidence, corrected_fact]`. A contemporaneous contrary
  source instead adds an observation without removing the first. Inspect both
  recordings and the policy that permitted supersession. A hash cannot establish
  authenticity, freshness or independence.
- Challenge the assumptions with a new adverse recipient, a changed measurement
  definition, a contrary correction and a source lacking permission. Preserve the
  proposed mapping or the reason for withholding it. Record any ambiguity in
  interpretation separately from computational differences. The wire result alone
  cannot decide these questions.

## Reproduce the internal comparison

After freezing the peer responses, run the reference in isolation and check the
[retained vectors](../evidence/compatibility.json) against the public reader.

```sh
python -I -S docs/implementation/audit/compatibility/reference.py "$work/inputs.json" > "$work/reference.json"
python -m docs.implementation.audit.compatibility.compare --answers "$work/reference.json"
PYTHONPATH=src python -m docs.implementation.audit.compatibility.compare --check
PYTHONPATH=src python -m pytest -q tests/test_audit_compatibility.py
```

The retained file deduplicates claim documents by `vectors[name].ids.claim`
in the top-level `claims` table. Each accepted vector retains its normalized
mapping, evaluation and three IDs. Refused vectors retain their input hash and
code. The input export regenerates every original document. The private trace
falls outside the wire result. The reference calculation assumes already decoded
panel inputs and covers the named challenges only. The public reader remains
responsible for parsing and validating arbitrary wire documents.
