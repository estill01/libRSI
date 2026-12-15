# From a broad goal to a maintained change

Thirteen [selected cases](lifecycle-selection.json) exercised the installed
[consumer wheel](build-consumer.md) on Linux x86-64 with CPython 3.12.14.
All passed, including setup and teardown. The [receipt](evidence/lifecycle-2eea04e.json)
identifies 12 distinct test functions, 410 inputs, 202 imported package
modules and 124 distributions. Its SHA-256 is
`e8a662771d8ea183131d4b966e97907119f2c931fe762c53d0f9e0247b38928c`.
Each example has its own data. The common wheel also has
[38 separate checks](evidence/installed-2eea04e.json).

Requirement | What the assertions distinguish
--- | ---
[E2E-001](criteria.md#e2e-001) | The same support request led to a proposal after six development calls. On two fresh topics, four more calls supported a handoff only when the reference answers were current. Neither result authorized application.
[E2E-002](criteria.md#e2e-002) | A measured label replaced a nuisance feature. A separate proxy-selected winner lost on direct measurement. Replaying made no new calls.
[E2E-003](criteria.md#e2e-003) | JAZ, DSPy and GEPA proposed corrections of 10, 6 and 4. The local policy verified 4. Reflection contained only the three development readings. The example used five deterministic inference calls.
[E2E-004](criteria.md#e2e-004) and [005](criteria.md#e2e-005) | Generated methods were selected and reused. Changing the declared family removed prior weight. The portfolio comparison recomputed per-arm spending and held-out gains. A protected validation loss kept the qualification panel closed.
[E2E-006](criteria.md#e2e-006), [007](criteria.md#e2e-007) and [010](criteria.md#e2e-010) | Three local admissions had different roots and disjoint observations. The second kitchen tested transferred advice before adoption. Other cases excluded overlapping source evidence and changed the next choice after a transfer loss.
[E2E-008](criteria.md#e2e-008) | A verified internal selector was actually used by a subsequent task after 12 evaluations and 180 compute units. This specially constructed family cannot answer [E2E-009](revision-cost.md).
[E2E-011](criteria.md#e2e-011) | A surplus violation withdrew the transferred rule. After fresh qualification and restart the kitchens packed 64 and 61 meals for 60 orders. Another test interrupted publication, recovered without measuring again and refused stale approval.

**Operating limits.** These are controlled tasks, including simulated
kitchens and locally supplied references. Multiple criteria cite several of
the same functions. Those citations count the same execution once. A
specific assertion still needs inspection and a general field effect
requires independent new data. The [execution index](executions.md)
includes the previous reports.

Four tests used most of the 214.70 s observed by pytest. Three kitchen
admissions took 99.82 s, internal selector adoption 40.39 s, recovery
after publication 33.24 s and the correction example 30.63 s. Each
value sums its recorded phase times. These single process readings include
work beyond publication. They motivate a separate cost investigation.

## Repeat just this selection

Use the `2eea04e` [development installation](build-consumer.md#reproduce-the-checks)
and a fresh output file, from the audit checkout.

~~~sh
a=docs/implementation/audit
"$tree/dev/bin/python" -IB "$a/wheel_checks.py" "$tree" \
    "$a/lifecycle-selection.json" "$work/lifecycle.json"
~~~

The runner copies the tests and examples from the reviewed Git archive.
Working-copy application sources are outside the import path. Compare
case identities and outcomes, and keep any new receipt separate.
