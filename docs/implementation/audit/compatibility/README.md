# Scoped v1 compatibility review

**T-14 remains open for independent review.** This is an internal check of the
[public scoped contract](../../../exchange-scoped.md). The calculation in
[reference.py](reference.py) uses only the standard library. The
[case generator](panels.py) and expected answers were fixed before the first
comparison with the public reader. Both implementations agreed on 27 complete
normalized triples and six refusal codes. The results concern synthetic inputs.
They grant no authority and establish no empirical benefit.

## Hand off a blind challenge

From the repository root use Python 3.12 or later. No installed library
or network service is required to export or score the exercise.

```sh
work=$(mktemp -d)
python -B -S -m docs.implementation.audit.compatibility.packet --export "$work/independent-review.zip"
```

Give a new independent reviewer only that archive and its SHA-256. It
contains the [instructions](instructions.md), [source assumptions](source-notes.md),
the normative wire excerpt, all 33 cases with opaque keys and internal checksums.
The public worked example, case labels and expected answers stay out of the
packet. A mapping necessarily includes the digest of its associated claim.
This is a blind exercise by procedure. Anyone with the public repository
can look up answers, so ask about previous exposure and request original
adverse cases. Do not infer independence from a passing file.

Keep the frozen reply, separate assessment, reader version and any corrections
with the original archive. Compare on the same checkout used for the export.

```sh
python -B -S -m docs.implementation.audit.compatibility.packet --answers "$work/reply.json" > "$work/report.json"
```

Exit 0 means byte-equivalent canonical replies for all cases. Exit 1 means
disagreement. Exit 2 indicates invalid input or another error. An incomplete
reply or unsupported case is a disagreement. Reports include expected values,
so withhold them until the independent responses have been frozen. Even a
perfect match leaves T-14 external. Review the new cases, source fidelity,
permissions and any dissent separately before considering a scope decision.

## Reproduce the original named challenge

For local investigation or comparison with earlier saved results, export
the named inputs alone. These case names give hints about some answers.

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

## Review the standalone subgroup graph

This second packet covers [T-04](../../transfer/README.md#t-04) in the
portable graph format. The [scoped exercise](#hand-off-a-blind-challenge)
above covers a separate ordered expression profile. Ask for both before
assessing T-14. Neither by itself covers a new recipient's particular
measurement contract or the live release used in a field study.

```sh
python -B -S -m docs.implementation.audit.compatibility.subgroup --export "$work/subgroup-review.zip"
python -B -S -m docs.implementation.audit.compatibility.subgroup --answers "$work/graph-reply.json" > "$work/graph-review.json"
```

Send only the ZIP and its digest. It includes [reader instructions](subgroup-review.md),
the original graph and the sources for 23 cases. The five original panels
retain their exact revision strings, which can suggest an expected
answer. The ten original edits retain both before and after projections.
Eight more cases challenge changed scope, timing, unavailability, type,
forecasts and denominator errors. Case keys hide additional labels.
Withhold the [enumerator](subgroup.py) and tests until replies are frozen.
The local enumerator solves the fixed aggregate problem by enumerating
allocations and computing binding hashes. It is specialized to this graph.
The packet compares whole receipt objects, receipt IDs, forecast status,
the ability to replay the prior receipt and the changed bindings and
findings. Record reviewer-proposed examples separately.

### Reproduce the subgroup comparison internally

The graph and answer hashes were fixed at [1d5e304](https://github.com/estill01/libRSI/tree/1d5e304/docs/implementation/audit/compatibility)
before running the complete new reply comparison. Use the exact packet
and the [current local candidate](../build-current.md). The isolated reader
imports the installed public library and takes no expected answers.

```sh
python -IB docs/implementation/audit/compatibility/subgroup_reader.py "$work/subgroup-review.zip" > "$work/local.json"
python -B -S -m docs.implementation.audit.compatibility.subgroup --answers "$work/local.json"
```

All 23 complete responses matched in three separate Linux installs on
CPython 3.12.14, 3.13.5 and 3.14.10. The raw reply SHA-256 was
`ae8f8dc0ca75b7bee4191f0e3aa9361a1ce25924d4e554e2828d12b91760a1dd`
in each. Eight checks cleared, five failed their requirement, five were
inapplicable, three unresolved and two stale. Cold, incremental and
replayed evaluations agreed, including on adverse cases. Changing only
the minimum to ten leaves the numeric floor at nine and changes all
three finding bindings through the scope guard. Removing the changed
finding list while keeping the receipt ID intact fails the comparison.

These cases share one synthetic graph. This result does not establish
independence, coverage of any other expression language, actual source
authenticity or fitness for use on a live release.
