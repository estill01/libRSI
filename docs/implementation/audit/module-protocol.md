# Revisit the original module citations

At [7359000](https://github.com/estill01/libRSI/tree/7359000bf46d0b5464c6db76575a8f2c4c71a6fb)
all 196 original criteria with module-level evidence had been reviewed.
Each had at least one archived execution. Eighty-one also cited a test in
an installed selection. The remaining 115 include changed implementations.
Their old passes alone give little assurance about current behavior.

Keep the published citations fixed when choosing checks. Use two small
selections of previously unobserved functions on the installed
[b28c087 wheel](build-activation.md).

1. [Computational contracts](contracts-selection.json) has 25 cases.
   Inspect actual application of a revised procedure, planner authority,
   constrained search, accounting, rejected or interrupted proposals,
   symbolic certificates and package contracts. Include both correct
   statements and a coefficient mutation under Lean 4.21.0 core.
2. [Operational behavior](operations-selection.json) has 26 cases from
   24 functions. Inspect reservations, exact retry and revocation,
   restoration after drift, grouped experiments, stopping decisions,
   interacting components, transfer and durable feedback.

The two selections are connected to 73 and 63 of the original 196
respectively, with overlap. Each of the 115 has at least one citation in
the union. Some tests address several related behaviors. Include additional
controls where a shared check is especially weak. For example, looking for
a theorem header cannot establish that a kernel accepts the exported proof.

Collect each exact list outside the checkout. Retain any failed execution
and identify the cause before crediting a repeated observation. Keep
actual package-level tests separate from tests of project metadata.
An installation on Linux and a rejected version range do not run CI.
Treat isolated observations and the original criterion assessment
separately. Record which citations still have no execution in the reviewed
records and which were exercised only on earlier software.

The native Lean executable for the first selection reports commit
`6741444a63ee` and SHA-256
`cbf5fd536e142ef1beaccf33f788fd8a7f3f29fb214e75c11319a8d8677b4b2b`.
Pass its absolute path in `LIBRSI_LEAN`. This is an additional host input.
The observation records Python packages and test files. It does not attest
to every file of the external compiler or its libraries. The checks target
core Lean. They do not compile the separate Mathlib output.

~~~sh
a=docs/implementation/audit
test -x "$LIBRSI_LEAN"
export LIBRSI_LEAN
for selection in contracts operations; do
    "$tree/dev/bin/python" -IB "$a/wheel_checks.py" "$tree" \
        "$a/$selection-selection.json" "$work/$selection.json"
done
~~~

Use the reviewed development installation and a fresh output path as in
the [build instructions](build-activation.md#reproduce).
