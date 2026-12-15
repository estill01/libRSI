# Rechecking the original module references

[Locked selections](module-protocol.md) · [Build](build-activation.md) · [Criterion traces](executions.md)

The two additional runs on `b28c087` both completed on the first installed
attempt. Python 3.12.14 loaded libRSI from the installed wheel outside the
project. Both used the same 124-distribution development environment.

Selection | Passed cases | Functions | Loaded libRSI modules | Checked input files | Receipt SHA-256
--- | ---: | ---: | ---: | ---: | ---
[Contracts](evidence/contracts-b28c087.json) | 25 | 25 | 210 | 412 | `7c2f578e4aafe77b60398299a28f6730abca4f8ddd40a1064c235fc8755dfa32`
[Operations](evidence/operations-b28c087.json) | 26 | 24 | 203 | 414 | `56f56505302556571c58c8e4cac6d16f493c754b0ed49fefec29e24fa3bb6476`

## What these results change

Across the first twelve installed selections, 81 of the 196 original
module-reference criteria cited at least one observed function. The
final two added a match for each of the other 115. No test was added to
a criterion to obtain that match. The selections overlap because a
meaningful check can address several requirements.

* **175** of the 196 cite a function that ran on `b28c087`. The other
  **21** only match earlier installed builds. Use the exact variants and
  input hashes in each [trace](executions.md) before relying on a match.
* **80** have records for every cited function when earlier installed
  builds and archived reports are included. Just **14** have records for
  every function on this wheel. The other **116** have at least one
  citation without an execution in the records reviewed here.
* DEP-004 remains external. Checking packaging assumptions, rejecting
  metadata drift and running selected Linux installs leave CI untested.

## Inspect the checks

- [SYM-010](../../../tests/test_audit_symbolic_lean.py) tested three
  exported polynomial equalities against independent integer examples,
  inspected the axioms and required a compiler failure after substituting
  3 for 2 in a coefficient. This supports a small exact fragment in core
  Lean. It does not qualify arbitrary proof obligations or Mathlib.
- The [planner](../../../tests/test_jaz.py) retained a saved result and
  two charged calls through interruption. Continuation required explicit
  recovery and ended with three charged calls. [DSPy](../../../tests/test_dspy.py)
  used controlled model replies and a real program revision. These checks
  cannot establish how an external model will perform.
- In [DST-003](../../../tests/test_distributed.py), eight local coordinator
  objects competed for one job and exactly one acquired it. The
  [remote protocol check](../../../tests/test_audit_runtime.py) kept a
  serving profile active during a blocked callback. Cancellation prevented
  the result from taking effect and retained one charged evaluation.
  The callback returned after the test released it. A shared file and
  local threads do not reproduce network partitions or a machine failure.
- The [operations list](operations-selection.json) includes paired
  counterfactuals, distribution changes, stop rules, invalidation,
  recipient trials and repairs after a failed profile update. These
  exercise local mechanics. They supply no independent projects, source
  review or evidence of field benefit for T-13 through T-15.

Read the [acceptance text, findings and limits](criteria.md) alongside
each result. A passing case may check only one boundary or a refusal.
All earlier test failures and study outcomes remain in their own records.
