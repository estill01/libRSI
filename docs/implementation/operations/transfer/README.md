# Transfer evidence and independent review

[Work graph](../graph.html#I1) · [T-13 to T-15](../../transfer/register.json) · [Field protocol](../../../exchange-field.md) · [Withdrawal and settlement](measurement.md) · [Local readings](readiness.json)

**I1 has local evidence. I2 and I3 still require independent participants. I4 cannot decide transfer scope until both return.** No study was opened, no reviewer was contacted and no application was authorized. The checks use synthetic inputs.

## Recheck locally

From the root of a development checkout, run `python -IB docs/implementation/operations/transfer/readiness.py --check`. Omit `--check` to inspect a fresh JSON report without updating any files.

The [driver](readiness.py) uses the existing field projection, scoped expression reader, full subgroup graph evaluator and separate reference calculations. At source revision `fdeab0355b37e845e0b149a1f18ae49a5af52e21`, the canonical JSON digest was `238ab34ae14441c0972b196b8444dee50fa48f0019fe3512f76635dcd935a198`.

| Synthetic lookup design | Required effect | Ceiling versus local / blanket | Reserved probes | Outcome |
| --- | ---: | ---: | ---: | --- |
| 320 families, target 55 | 53 | 63 / 33 | 21,120 | Impossible. The upper limit across all mixes is 43 whole probes. |
| 1,026 families, target 30 | 31 | 63 / 33 | 67,716 | Underpowered at this mix. |
| 1,028 families, target 30 | 30 | 63 / 33 | 67,848 | First balanced count that passes the arithmetic checks. |

Both the population and its protected group were checked. The target-30 sensitivity analysis assumes a larger budget. It does not rescue the original claim or authorize use of that expired source. The counts are specific to the [worked lookup design](../../audit/field-readiness.md).

The local reader matched all 33 scoped vectors, including six expected refusals covering units, scale, claim pin, operator, version and expansion. Of 27 accepted pairs, only the original mapping replayed the original cooling receipt. Supplying the same values from another source or revision invalidated it. The second reader matched all 23 subgroup receipts against independent arithmetic enumeration. The two panels overlap. They supply no independent projects, reviewer or new recipient measurements.

## I2 · Independent field comparison

Before accessing any new outcomes, the study owner still needs these inputs.

1. A current permitted release, its replication and correction history, original graph, frozen condition plan, disjoint training and validation records, and replayed report and graph digests. Check validity through the proposed cutoff.
2. Independently consenting recipient families with lineage, panel, holdout and consent commitments, explicit populations, protected strata, authorized data uses, withdrawals and deadlines. Account for ancestry and overlap with the source and previous panels.
3. A preregistered local comparison including the incumbent and strongest feasible alternatives. Explain exclusions and bind each numerator, denominator, unit, direction, observation horizon, fallback and cost. Include setup, verification, screening, measurement and failures.
4. A funded design with justified gain and loss ceilings, anticipated effect, uncertainty, censor allowance, protected cell mix, per-family cap, total cap and stopping rules. Reprice and check every cell with the [field planner](../../audit/field_plan.py). The public planning API requires no access to outcomes.
5. A sealed roster and independent authorization through the host's study process. Use `field.Ledger.register` and recheck actual capacity before opening a panel. Use `run_each` for authorization at family boundaries. Preserve held, adverse, missed and censored assignments and the full cost of withdrawal. Replay the closed report from the original registration and its pinned digest.

A screen or a valid cost projection never substitutes for consent. A simulated observation, lost authorization or missing compatibility review withholds scope even if a subset looks promising.

## I3 · Blind semantic review

The two [existing packets](../../audit/compatibility/README.md) have different contracts. The recipient of a blind review should receive only the generated ZIPs through an authorized channel. Keep this report, the checker, reference answers and previous assessments out of the blind exercise.

```sh
umask 077
private=$(mktemp -d)
python -B -m docs.implementation.audit.compatibility.packet --export "$private/scoped.zip"
python -B -m docs.implementation.audit.compatibility.subgroup --export "$private/subgroup.zip"
```

A separate reviewer needs to provide the original responses and an assessment of source fidelity, meaning, units, revisions, correction authority, conflicts, limitations and prior exposure. Request new adverse mappings, changed definitions, a contrary correction and a source lacking permission to disclose. Keep unsupported cases and disagreements. Record the reader version, collaboration, provenance, conflicts of interest and assessment of independence in the host's private records.

For each reply, the [intake helper](review.py) runs offline using only the standard library. Here `reply.json` is the unmodified response and `assessment` is the separate reviewer assessment, optionally including a bundle of new challenge cases. Files are bounded to 4 MiB each. The target directory must be new and outside this public checkout.

```sh
tool=docs/implementation/operations/transfer/review.py
seal=$(python -ISB "$tool" retain scoped "$private/scoped.zip" "$private/reply.json" \
    "$private/initial" --assessment "$private/assessment")
printf '%s\n' "$seal"
```

Retain that receipt digest separately, before opening the comparison. The first step checks the sent packet and stores the exact bytes of the reply **without scoring or parsing it**. A malformed reply remains available for review. Preserve the original when a correction arrives. Use another new directory for the correction, keeping its connection to the original in the private review record.

```sh
python -ISB "$tool" compare "$private/initial" "$seal"
```

The second step verifies the digest, retained bytes and packet revision before invoking the existing comparator. A mismatch returns exit 1 and preserves the individual discrepancies in the private `comparison.json`. The console reports only a count for a completed comparison. Repeat for `subgroup` using its own packet, reply, directory and digest. No local result authenticates a reviewer or evaluates the written assessment. Exercise new cases separately and retain unresolved interpretation issues.

## I4 · Scope decision

Combine the independently replayed field report with the independent interpretation review. Confirm that both cover the same release, mappings, corrections, populations, controls and cost basis. Report the comparison against both the best local and blanket policies, uncertainty, protected-group outcomes, missing evidence and excluded populations. Explain retain, narrow, hold or retire for each proposed condition. Preserve a hold where evidence is missing. Recheck current permission before any use. No automatic adoption follows from this exercise.

## Verification scope

The following selection passed **15 cases** on an isolated archive of `fdeab03` with the local readiness driver, receipt, intake helper and new test file added. It covers infeasible arithmetic, replay, packet binding, preserved disagreements, release expiry, withdrawal, field controls and the absence of independent authority.

```sh
python -m pytest -q tests/test_transfer_readiness.py \
  tests/test_exchange_field.py::test_authorization_and_reviewer_are_bound_before_opening \
  tests/test_exchange_field.py::test_protected_loss_cannot_be_pooled_away \
  tests/test_exchange_field.py::test_one_simulated_observation_blocks_scope_even_with_a_recorded_source \
  'tests/test_field_dispatch.py::test_first_loss_and_every_remaining_assignment_survive_a_stop[revocation]' \
  tests/test_field_graph.py::test_projected_inputs_cannot_be_rebound_dropped_or_partially_padded \
  tests/test_audit_compatibility.py::test_disagreements_preserve_types_missing_fields_and_unsupported_answers \
  tests/test_audit_subgroup.py::test_revised_scope_invalidates_unchanged_arithmetic_and_withholds_bad_counts
```
