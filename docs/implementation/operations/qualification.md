# What the local checks establish

[Work graph](graph.html#J1) · [Historical evidence](evidence.md) · [Reconciler](local_review.py) · [Individual receipts](checks)

## Source checkpoint

At [5f90022](https://github.com/estill01/libRSI/tree/5f900229e91d60076b87a700293f32b1db55aae3)
the direct declarations for all **394** earlier criteria resolve. Compared
with the [frozen review](https://github.com/estill01/libRSI/tree/91a1f44e6906d1cfed60d0f7c879b2180fa4ccad)
41 cited files changed, touching 101 criteria. Of the original 196 with
module-level evidence, 33 cite a changed file. This count includes tests,
packaging inputs and shared implementation files. It measures exposure to
changes. It cannot identify regressions or recertify the remaining rows.

The checkpoint compared 673 direct inputs. Their digest is
`a26b937012dae760616499f5edfc7f92228b3fd5310d3bff184e55e75e153db2`.
The separate 484-file source fingerprint is
`423bdd7b2b51276f361427cd1ca92725cd0e38f15048475f49b31431021309ef`.
It covers package sources and assets plus the configuration and fixture
inputs listed in `implementation()`. The revision pins the full tree,
including indirect test helpers. A test record stores each selected file
digest, exact parameter and setup, call and teardown result.

## Selected behavior

Nineteen cases passed in five separate selections on CPython 3.12.14 and
pytest 9.2.0. Each used a clean source archive with plugin autoload disabled.
These selections exercise different boundaries from the [earlier 29](evidence.md).
No earlier execution is credited to the new source.

| Selection | Cases | What the assertions cover |
| --- | ---: | --- |
| [Learning](checks/learning.json) | 4 | Distinct stage receipts for repeated cases, interrupted legacy verifier recovery, exact repeated-call postings and original request binding after a saved receipt. |
| [Sessions](checks/sessions.json) | 4 | Rehashed verification receipt for the wrong paid round, recorded event order, stale worker exclusion with retained charges and earlier observations bound to Discovery. |
| [Authority](checks/authority.json) | 4 | Outstanding monitoring call after withdrawal, suppression of later measurement dispatch across handles, permission change in a host callback and HTTP capability discovery without authority to submit. |
| [Readers](checks/readers.json) | 4 | Changed SQLite state under the same root, earlier run damage after later writes, concurrent history polls and read-only inspection of unresolved dispatch. |
| [Pricing](checks/pricing.json) | 3 | Legacy stress means, an exact difference above binary integer precision, independently recomputed application bills and prefix privacy after restart. |

Six cases name functions from the frozen audit. Eight of the 101 changed
criteria cite one of them. The other 93 have no matching named case in
this particular selection. A function may appear under several criteria.
A specific parameter can check only part of a function. The earlier verdict
and all previously unselected assertions remain visible. The thirteen
new cases exercise changed behavior without giving older rows automatic
credit.

## Inspect or reproduce

From the repository root, the first two commands use Python's standard
library and Git. They read the exact source revision in a temporary
directory. The third checks an already extracted source tree without Git.
It refuses later changes to measured inputs. Give it the directory of
the recorded checkout.

```sh
python -ISB docs/implementation/operations/local_review.py
python -ISB docs/implementation/operations/local_review.py --id E2E-009
python -ISB docs/implementation/operations/local_review.py --tree /path/to/5f90022
```

The `record` section keeps the original acceptance text, archived verdict,
counts and direct declarations from the historical comparison. The new
`selected_citations` names the current selection's exact overlapping cases.
The earlier focused selection belongs to a different revision.

To re-execute just one affected boundary, use the development interpreter.
This example runs three price checks. Replay executes only the pinned
source and writes its fresh receipt to standard output.

```sh
python -IB docs/implementation/operations/local_review.py --replay pricing > /tmp/pilot-review.json
diff -u docs/implementation/operations/checks/pricing.json /tmp/pilot-review.json
```

[Focused checks of the checker](../../../tests/test_operations_local_review.py)
cover different package or test bytes, missing or skipped phases, a changed
receipt and parameter-specific attribution. The comparator reports changed
files even when the tested function in them is unchanged. It cannot certify
host assertions, confirm performance in an external environment or confer
deployment approval.
