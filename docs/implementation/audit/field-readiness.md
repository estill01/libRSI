# Plan independent transfer measurements

**T-13 and T-15 remain open.** Use this preflight before committing
participants, time or outcome access. It can rule out a design without
enrollment. Even a passing design needs real permission and a live,
reviewed source. [The field protocol](../../exchange-field.md) governs
registration, measurement and replay.

## A design that looks feasible

The [worked study](../../../tests/test_exchange_field.py) uses 320
generated batches. It compares a new index with the better of a linear
scan and binary search. It charges 64 insertions, two verifications and
one membership operation per query. The declared absolute bound is 128
probes and the anticipated effect was 55 against **each** alternative
policy. At a 50/50 split between one and 32 queries, the ordinary
`field.project` check gives a best possible effect of 64 and requires
53. That projection uses the same ideal magnitude on both sides.

For this particular workload, binary search takes at most seven
probes per query. Both local methods take at least one probe for a
single query. The strongest possible gain on a selected batch is at
most `32 × 7 − (64 + 2 + 32) = 126`. The largest loss the policy can
avoid on a held batch is at most `64 + 2 + 1 − 1 = 66`. At the frozen
mix the ceilings are **63 versus local** and **33 versus blanket**.
No mix can support the proposed 55. Even a continuous choice of mix
bounds the smaller contrast by `126 × 66 / (126 + 66) = 43.3125`.
An anticipated 55 is impossible before considering additional overhead.

This corrects the interpretation of the planning assumption. The
[observed generated contrasts](../../exchange-conditions.md) and the
arithmetic assertions for the additional 320 generated panels still
stand. An interval can clear zero in a particular sample even when the
assumed effect for a prospective power calculation is unattainable.
The synthetic source is expired. Its graph and measured examples cannot
be used to enroll field participants.

## Run the preflight

Use the [installed field API](../../exchange-field.md#price-the-proposed-mix-before-enrollment)
or the [JSON driver](field_plan.py) with a matching checkout or wheel.
The API preserves the two complete pre-extraction reports, including their
projection hashes. The search bounds the affordable population first and
uses binary search over exact multiples of the same mix. In the sensitivity
case it now needs at most 15 assessments, including input checks.
Keep inputs and outputs private. No observations, network calls,
enrollment, ledger writes or host callbacks are involved.

```sh
umask 077
work=$(mktemp -d)
tool=docs/implementation/audit/field_plan.py
python "$tool" --demo original > "$work/original.json"
python "$tool" --check "$work/original.json"
python "$tool" --demo sensitivity > "$work/sensitivity.json"
python "$tool" --check "$work/sensitivity.json"
```

Both checks intentionally exit 1 for the proposed 320. Exit 2 means an
input error. Exit 0 means the current counts pass the arithmetic tests.
The sensitivity example changes the target to 30 and allows up to 4,096
families. It is an illustration using the same inactive source.

Design | Required at 320 | First eligible balanced count | Reserved probes
---|---:|---:|---:
Original target 55 | 53 | Impossible under these limits | 21,120 at 320
Sensitivity target 30 | 53 | 1,028 | 67,848 at 1,028

`first_size` preserves all joint proportions exactly, including the
fraction selected in each cell. It scales the smallest integer roster
with that mix up to the lesser of the fixed budget and 4,096 families.
A null result rules out this exact mix and scenario within those limits.
At 1,026 the sensitivity study still fails. No amount of additional
sampling justifies quietly changing a target, protected group, ceiling
or outcome definition after opening results.

## Prepare a real study privately

1. Obtain a current release with recorded evidence and any replication
   history. Pin the graph, original plan, independent training and
   validation records and compiled report. Confirm population, units,
   observation horizon, permitted use, ownership and source validity
   through cutoff. Reuse none of the worked example's identifiers.
2. Before accessing new outcomes, supply `plan.to_dict()`, a new
   `design.to_dict()`, `limits` and a `cells` list in the format emitted
   above. Each entry declares `population`, `stratum`, `families` and
   `selected`. Use a fresh, representative roster. Include every local
   alternative, including a cheaper simple method. Document its costs and
   any reason for infeasibility. Count related projects as one unit.
3. Justify the nonnegative integer `gain` and `loss` limits separately.
   They bound favorable **net** increments on selected and held families
   against the best feasible local method. Include transfer costs once
   here. Supply `transfer_floor` for the minimum transfer charge per
   assignment, used only to test the spending ceiling. Supply `study_floor`
   for additional unavoidable measurement costs per family. The script
   deducts that overhead and the original screening cost from both
   contrasts and includes both in minimum spend. Use zero for unknown
   cost floors and the plan's bound for unknown favorable magnitudes.
   Keep the original inference width. A tighter planning assumption
   requires independent justification.
4. Inspect all population and protected rows. A blocker in any cell
   rules out this scenario. Preserve the input, projection digest, host
   rationale, power, maximum censor count, cost basis and version.
   Freeze prospective decisions before committing the holdout.
5. Use `Ledger.register` only with independent, consenting hosts and
   unique lineage, panel, consent and holdout receipts. The reservation
   persists even if screening reveals an infeasible allocation. Call
   `check_registration(study, limits, expected_projection)` at every
   host authorization check to reject a changed allocation, changed design
   or impossible scenario. The projection binds arithmetic inputs.
   Independently validate the full study root, identities, permissions,
   graph, live release, review and remaining budget. Host checks must
   still be side-effect-free and deny by default.
6. Keep access, spend enforcement and interruption handling under host
   control. Prefer [`Ledger.run_each`](../../exchange-field.md#checking-permission-for-each-family)
   for separately callable families. It rechecks permission around each
   measurement and stops dispatching after a withdrawal. Its settlement
   callback must account for each missing result without collecting any
   more outcomes. With the single `Ledger.run` batch callback the host
   must also stop subsequent measurements inside that batch. Neither
   interface preempts running code. Cancel interruptible jobs, settle
   actual charges and record all losses, holds, failures and censoring.
   An interrupted panel stays spent. Protect the ledger and retain the
   evidence and replay roots separately.
7. Require independent [compatibility review](compatibility/README.md)
   covering the actual graph and corrections. The reviewer must be
   separate from participants. Review every lower and upper bound,
   protected error, withdrawal, failure, missed improvement and cost
   before considering any narrower scope. A favorable point estimate
   cannot override a veto. No field recommendation grants authority.

Focused controls are in [test_audit_field_plan.py](../../../tests/test_audit_field_plan.py).
They include a protected-stratum failure hidden at population level and
an authorization hook that rejects access before the measurement callback.
