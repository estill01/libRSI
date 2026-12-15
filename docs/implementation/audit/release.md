# Release assessment for local evaluation

**Use this build for bounded local investigations. Keep the current
application in service until a separately authorized comparison supports
a change.** Production qualification is open. The default recommendation
on the studied workloads is to try direct optimization first.

[Check the build](build-activation.md) · [Verify the snapshot](snapshot.md) ·
[Explore dependencies](graph.html) · [Read individual judgments](criteria.md)

## What to install

Use the MIT-licensed [development revision](https://github.com/estill01/libRSI/tree/b28c087355bfdea63191ea71e8339bf346f10fd7).
The wheel and normalized source archive use the existing version number
`0.3.0`. Earlier files have the same names. Check their [digests](build-activation.md)
and use a fresh environment. No distribution was published by this review.

With a verified wheel in the current directory and dependencies available,
run the following in a virtual environment. Replace `./project` with a local
directory. The inspection reads project files without importing the application.

~~~sh
python -m pip install ./librsi-0.3.0-py3-none-any.whl
python -I -m librsi inspect ./project --workspace --human
~~~

To exercise both starting points on small included workloads,
[run the guide checker](onboarding.md). It verifies the installed
package and guide files first. One example can decline to switch even
when the faster choice saves time on both qualification cases.

- **No objective yet.** Inspect the [workspace map](../../tuning-workspace.md)
  for supported operations, tests and measurement ideas. For trusted Python
  code, [scout a loaded module](../../tuning-modules.md) in a representative
  replay. Compare time share and expected value, then authorize capture on
  fresh inputs. Scouting runs application code. Inspection alone cannot
  determine whether a change is safe or worthwhile.
- **Known objective.** Supply [a target, metric, cases and constraints](../../tuning.md).
  Compare against a strong direct alternative, including a no-change
  option. [Recheck the real serving path](../../tuning-followup.md) on
  separate groups, including protected cases, lookup and research costs.
- **Other applications.** Use a [host operation](../../tuning-operation.md)
  for explicit bindings, including another language. The built-in automatic
  path supports a bounded set of Python signatures. It cannot safely infer
  effects, rights to disclose data, units, independent groups or business
  value from an arbitrary project.
- **External computation.** [Replaceable proposers](../../tuning-providers.md),
  [portable calculations](../../exchange-portable.md) and
  [worker messages](../../distributed.md) work under host-supplied authority.
  Keep qualification cases and decision rights local. A proposed setting,
  exact symbolic result or worker receipt alone cannot authorize adoption.

## What has been checked

Reviewers inspected source paths, named assertions and study evidence.
The [reviews](reviews/) preserve the earlier register status separately.
Covered means there are concrete checks for the stated behavior. It does
not imply that all tests were rerun on this build or that a change helped.

Register | Criteria | Covered | Partial | Inconclusive | External
--- | ---: | ---: | ---: | ---: | ---:
Original | 362 | 355 | 2 | 2 | 3
Exchange | 12 | 10 | 1 | 1 | 0
Contextual transfer | 20 | 17 | 0 | 0 | 3
Total | 394 | 382 | 3 | 3 | 6

All 394 entries have a [trace to a named passing execution](executions.md)
in the retained material. Much of it predates this build. Of the original
[196 module references](module-results.md), 195 have a covered judgment and
one depends on CI. Each cites an installed case on at least one of nine
builds. Only 14 have every cited function represented on this candidate.

The candidate had 101 passing cases across four focused selections on
CPython 3.12.14. Clean base installations on Linux also exercised CPython
3.13.5 and 3.14.10. Exact variants, input drift and the earlier two Exchange
failures remain visible. The [verifier](snapshot.md) rejects a changed
criterion, missing study, fabricated result or stale view. This establishes
consistency with the trusted revision, subject to the stated limits.

## Operational boundaries

- A study owner can [revoke a recipient investigation](../../exchange-recipient.md).
  Once committed, revocation blocks the next measurement dispatch or
  reduction, including in another process using that journal. Work already
  dispatched can finish. Use cooperative interruption or host worker controls
  for an immediate stop. Local ledger cancellation, owner revocation,
  remote withdrawal and invalidation of an advice lease have distinct scope.
- Preserve reservations after ambiguous execution. Check the [worker invoice
  and lease](../../distributed.md) before retry. Retain independent input
  identities and receipts through restart. A rejected late result can still
  cost an evaluation. Back up journals before changing versions.
- A [paired adoption comparison](build-activation.md) kept the verified result,
  every charge and the history through eight cross-version restarts with
  no new measurements. Median paired process CPU fell 56.1% on one known
  thermometer workflow in four pairs. The result does not quantify a
  general speedup, concurrent throughput or recovery from arbitrary failures.
- Local rollback restores an eligible prior choice only within the host's
  authority. External side effects, already shared information and an
  application deployment need separate recovery procedures. Recheck after
  drift and fail closed if the local record cannot support a decision.

## What the experiments warrant

The [application studies](../../application-evaluations.md) exercised
SQLite, interrupted processing and compression. A qualified choice could
still cost more than it saved. Less frequent checkpointing supported a
conditional gain at the longer ordinary horizon and lost on 20 of 24
tenants under frequent interruption. In [shipping](freight/results.md),
a stronger direct option changed the case for further search. These are
local results under recorded assumptions.

For [E2E-009](recursion-results.md), 72 attempts in 36 independent streams
produced no qualified selector. The extra 5,904 evaluations bought no
additional downstream gain over ordinary search. [Charging CPU as well](revision-cost.md)
kept all eight settings unfavorable. This measures the decision to try
recursion. The effect of a genuinely successful revision remains unknown.
A [separate stable simulation](direct-results.md) beat default adaptive
search and lost to simple direct rules. Fund another selector investigation
only with evidence that decisions can differ, enough expected reuse to
recover all costs and a credible comparison against cheaper methods.
Keep failed attempts, monitoring and reversals in the bill.

## Outstanding evidence

Question | Remaining work
--- | ---
[REV-4](criteria.md#rev-4) and [EXT-032](criteria.md#ext-032) | Full regressions and current integrated coverage were outside this review. The historical coverage result also leaves [DSC-088](criteria.md#dsc-088) open.
[ADP-020](adaptive-history.md) | Recover the original compressed adaptive source archive and its earlier dashboard generator. Matching rebuilt members alone cannot reproduce the missing records.
[DEP-004](criteria.md#dep-004) and [AUD-007](utility-artifacts.md) | CI was skipped. Utility payload digests matched, but establishing build provenance requires the original pinned source and tools.
[E2E-009](criteria.md#e2e-009), [DSC-084](criteria.md#dsc-084) and [EX-8](criteria.md#ex-8) | The evidence does not establish transferable incremental gains. Preserve negative and null results. Define new comparisons and costs before accessing fresh outcomes.
[T-13](field-readiness.md) and [T-14](compatibility/README.md) | In parallel, obtain a feasible preregistered study with consenting independent projects and a separate source and recipient review. The packets support a blind comparison. Local agreement does not establish independence.
[T-15](criteria.md#t-15) | Wait for both independent inputs. Reconcile costs, misses, losses and protected groups before narrowing or retiring specific transfer conditions. No broad transfer authority is granted.
[R-03](README.md#r-03) | Establish supported deployment environments, load, fault recovery and rollback in an authorized setting. No production deployment was attempted.

Use **Remaining** in the [graph](graph.html) to see independent requests
and the decision that depends on them. Use **Criteria** to inspect the
implementation, individual cases and the limits of each review.
