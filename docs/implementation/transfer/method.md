# Transfer scope and verification

The [active register](README.md) follows the [Exchange review](../exchange/README.md).
The two earlier registers are pinned by SHA-256. Their evidence and historical counts
stay attached to the revisions they measured. Start here for new work on
cross-project transfer.

## What the checks can establish

1. A release attributes evidence to a method, source, workload, versions and time.
   Recorded, generated and simulated observations have different meanings. Verify
   the study design and source permissions separately.
2. A [portable claim](../../exchange-portable.md) contains definitions, units, a
   bounded computation, assumptions, exceptions and requirements. Replay detects
   a changed input or derivation. Reviewers must still check the intended claim
   against the original source and identify omissions.
3. A recipient binds facts to those exact meanings. Unknown or inapplicable premises
   block use. A claim about resolved cases cannot be silently recast as one about
   requests. Fresh release evidence, a matching local profile and the host's existing
   vetoes still govern.
4. A positive scenario increment can justify a local trial. Qualification requires
   independent observations. The [recipient](../../exchange-recipient.md) pairs
   each proposed method with the incumbent and compares the resulting lower net
   bound with the strongest simultaneous local upper bound. An uncertain local
   effect can block a transfer even when the local method is too uncertain to
   select. Include all feasible contenders and use the same baseline, population
   and cost horizon. Protect subgroups, keep failed trials and repeat the check
   as conditions change.
5. For a separate policy evaluation, freeze choices before opening the final
   panel. Execute each selection and the local-only selection on the same fresh
   cases. Charge actual study and setup costs, including failed trials. Keep
   these paired results separate from scenario forecasts and qualification bounds.

## Shared conformance vectors

[The claim](fixtures/subgroup.json) asks whether an aggregate accuracy guarantees
enough correct urgent requests. With `n` requests, `c` correct and `u` urgent,
there can be at most `n − c` errors in the urgent subset. Thus the sharp lower
bound is `max(0, u − (n − c))`. With 90 correct of 100 and ten urgent the bound
is zero. With 99 correct it rises to nine, conditional on the declared subset and
denominator. Neither result measures the actual subgroup performance.

[Five panels](fixtures/panels.json) include the threshold, both sides and a
changed population. Their expected bounds are 0, 8, 9, 10 and 18. The
[contract check](../../../tests/test_exchange_transfer_contract.py) independently
enumerates every feasible count and rejects stale replay. Conditional arithmetic
and matching expected vectors provide a small interoperability check. Neither
qualifies an entire evaluator or a general natural-language mapping.

The [ten revision controls](fixtures/contexts.json) start from the threshold
case. A source adapter projects just the four declared fields. Editing an
unrelated source field leaves this projection intact. Changing only the revision
of a referenced input invalidates the previous receipt even when the resulting
count agrees. Losing the denominator, disputing a premise or letting one expire
prevents a positive result. The forecast vector keeps the same conditional
number with a different assurance level.

## Interoperation across processes

Use the [ordered expression profile](../../exchange-scoped.md) when receiving
a claim and a separately identified mapping. Pin the agreed namespace and
version outside the incoming document. Compare the full normalized result.
Changing a price, revision, scope or unit can invalidate an earlier mapping.
A consumer should keep named assumptions, exceptions, conflicting facts,
unresolved values and failures visible. Record an unsupported operation or
a discrepancy before taking any further action.

Use a [full assessment report](../../exchange-report.md) to replay the
recipient's historical question separately. A positive lower bound for the
primary metric can coexist with a projected net loss once per-use overhead
is included. An unmeasured cost stays unknown. The host supplies its current
policy, clock and observations before making a new decision.

## Updating the graph

From the repository root run

```sh
python -IB docs/implementation/transfer/plan.py --ready
python -IB docs/implementation/transfer/plan.py --impact T-02
python -IB docs/implementation/transfer/plan.py --remaining T-15
python -IB docs/implementation/transfer/plan.py --json
python -IB docs/implementation/transfer/plan.py --check
python -m pytest -q tests/test_exchange_transfer_contract.py
```

For one unfinished goal, open **Remaining work** on its graph card or pass its
ID to `--remaining`. The command accepts multiple IDs, counts shared prerequisites
once and defaults to every task when no IDs are supplied. Completed goals have
no remaining rows. Each tab-separated row lists the earliest step, task, owner,
status, unfinished direct dependencies and title. A dash indicates that no
prerequisite remains. For example, T-13 and T-14 can proceed in parallel before
T-15. Recompute after a status change. Step numbers indicate dependencies and
give no estimate of calendar time. External work still needs independent input.

Each entry names an owner by function, its direct dependencies, acceptance
condition, limit and source references. The JSON view includes the transitive
schedule. The graph tool checks predecessor hashes, duplicate IDs, missing edges,
cycles, premature closure, evidence files, named checks and generated Markdown.
It never launches tests. For a changed node rerun its relevant checks and review
downstream tasks before changing their status. Use `checked` for scoped behavior,
`measured` for a study irrespective of the sign of its result, `active` for ongoing
work, `external` for work that depends on outside inputs and `planned` for an
unstarted task. Independent nodes can share a wave while requiring different
external inputs.

## Focused evidence

Use the [conditions study](../../exchange-conditions.md) for the lookup
experiment, and the [routing study](../../recipient-benchmark.md) for the
cost of inconclusive trials. Its larger exploratory comparison shows how a
context rule can skip useful knowledge or miss a shift.
Both are constructed studies. Their units, populations and statistical
targets differ.

The [wheel check](verify_installed.py) compares Python source bytes with
the checkout, installs the wheel without fetching dependencies, copies
three examples into a temporary directory and verifies their behavior
using the installed modules. The check uses the current interpreter's
dependencies. Run it in a prepared development environment with pip.

```sh
out=$(mktemp -d)
python -m build --wheel --outdir "$out"
python -IB docs/implementation/transfer/verify_installed.py "$out"/*.whl
```

The [recorded result](wheel.json) identifies the tested candidate by
hash. It covers that local interpreter and the listed examples. A rebuilt
wheel can differ in ZIP metadata. This record does not replace the
earlier regression or distribution inventories.
