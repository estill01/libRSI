# Evidence continuity for A2–A4

[Work graph](graph.html#A2) · [Frozen criteria](../audit/criteria.md) · [Comparison and replay tool](evidence.py) · [Selected case receipt](evidence-cases.json)

The public registers contain 362 original, 12 Exchange and 20 contextual transfer requirements. Their acceptance text and audit judgments remain fixed. The historical evidence names 1,286 test functions. Records establish execution for 668 of them across multiple revisions. The 196 original rows initially supported by module references now have 647 distinct named citations in the later audit, 348 with execution records. This still leaves substantial gaps.

The comparison below uses **91a1f44e6906d1cfed60d0f7c879b2180fa4ccad** as the frozen review and **7239c3597fcf3160ccda9140d069887c50f53dbe** as the measured source snapshot. Neither follows a moving branch. The audit's last installed candidate is a third revision, **b28c087355bfdea63191ea71e8339bf346f10fd7**.

| Measure | All 394 | Original module cohort of 196 |
| --- | ---: | ---: |
| At least one archived installed citation | 234 | 196 |
| Every cited function observed somewhere in the archive | 201 | 80 |
| Every cited function observed on the last installed candidate | 14 | 14 |
| Directly cited file changed since the frozen review | 26 | 14 |
| Unresolved citations at the measured source snapshot | 0 | 0 |
| Changed rows with at least one focused case at the measured snapshot | 26 | 14 |

For the later 5f90022 comparison and the new focused selections, see
[local qualification](qualification.md). Its input digests, execution
receipts and exact test parameters are independent of the table above.

## Inspect a claim

Run from the repository root with Python 3.12 or later. Static comparisons need only the standard library and Git for archived revisions. Use `--worktree` even without Git to see local edits. This mode and other revisions never inherit the measured snapshot's focused results.

```sh
python -ISB docs/implementation/operations/evidence.py --id T-08
python -ISB docs/implementation/operations/evidence.py --all
python -ISB docs/implementation/operations/evidence.py --worktree
python -ISB docs/implementation/operations/evidence.py --revision 91a1f44e6906d1cfed60d0f7c879b2180fa4ccad
python -IB docs/implementation/audit/execution.py --all
```

The first command shows the acceptance text, historical verdict and counts, file differences, current declaration lines, exact focused node IDs and cited functions still unselected. A zero line marks a whole-file citation. A null line or null after-digest indicates a lost declaration or unavailable input. A parameterized case records only the selected parameter. To inspect older variants and failed attempts, use `audit/execution.py --id T-08` from the implementation directory.

The comparison reads the frozen graph after checking it against the pinned qualification manifest. The verifier itself was excluded from that manifest, so its digest is checked separately for DSC-090. The tool hashes each of 673 directly cited inputs and statically resolves names. It does not import the target application. A byte change anywhere in a cited file flags every referring criterion, even when its method still resolves and a focused test passes. Indirect dependencies, changes to the execution environment, and the adequacy of assertions require separate review.

## Change impact and limits

Nine direct inputs changed between the specified revisions. A row may occur under several inputs. The 26 affected rows collectively cite 275 distinct functions. The selection exercised **21 of those functions**. The other 254 were not run here. The two additional cited functions exercise the field harness. Five newer tests cover integration points outside the original citations. No affected criterion received a new blanket verdict.

| Direct input | Criteria | What the focused cases establish | What they leave open |
| --- | --- | --- | --- |
| `src/librsi/runtime/sqlite.py` | ECO-001, ECO-002, ECO-004, AUD-009 | Late retries preserve one invoice. Exact usage of 2⁵³ + 1 survives reopening. Damage in a later write rolls back both runs. | Other interruption points, storage scale and full metering coverage. |
| `src/librsi/discovery/_routing_runtime.py` | DSC-039, DSC-040 | A shared policy routes support and numeric tasks. An interrupted admission releases the reserved model call. Denial prevents fallback. | Behavior and invoices of live providers. |
| `src/librsi/intake/grounding.py` | E2E-001 | Percentage wording preserves registered constraints. Scoring or baseline drift stops before fresh evaluation. | General understanding of unregistered objectives. |
| `src/librsi/cli/main.py` | API-006, EXT-027, DSC-066 | Ambiguous CLI input is refused, unauthorized paths and foreign profiles fail, and a public report omits operator evidence. | Complete transport and installed-version parity. |
| `src/librsi/exchange/client.py` | EX-4, T-06 | Audience pins and inconsistent replies are checked. A lost grant during identity lookup prevents publication. | All response shapes and remote operator behavior. |
| `src/librsi/exchange/bridge.py` | EX-4, EX-5, EX-8, T-08, T-09 | Dispatch stops after revocation or cancellation. Partial measurements cannot become a completed result. | Cancellation of code already running outside the framework. |
| `examples/shared_learning.py` | EX-8 | Loopback trials retain both favorable and adverse outcomes. The shifted workload blocks transfer. | Independent field benefit and scale. |
| `pyproject.toml` | DEP-003, DEP-004, DEP-005 | Source metadata, license, builder and lock constraints. | Fresh builds and supported interpreter matrix. DEP-004 retains its external gate. |
| `tests/block26_release_audit.py` | DEP-001 through DEP-008, DSC-089, REV-4 | Dependency and installed-file checks detect selected drift. A SciPy reference and two interchangeable reasoning backends exercise computational behavior. | New distribution qualification, exhaustive dependency equivalence, repeated builds and suite coverage. |

### Revocation and negative evidence

A revocation changes future authority. In the trial and monitoring tests the writer could commit while one measurement was running. That call returned, the next callback was refused, and the prepaid 512 evaluations remained charged. A separate pause before the first callback allowed revocation to prevent all calls after prepayment. Cancellation during the second arm prevented reduction and completion. These are distinct from killing work already dispatched to a host.

The field harness retained the first loss of 50 units, marked the remaining assignments undispatched, accounted for 402 units of charges and held the decision. The complete fixture also matched the batch report. T-13, T-14 and T-15 still need their independent inputs and decision. The focused harness checks provide no independent replication or deployment evidence.

## Reproduce and verify

The live audit join again follows `SQLiteRuntimeStore._check_projections`. The declaration was on the concrete class at line 170 in the frozen review. Revision `0004ac2` moved it to the sole direct base `_RuntimeReader`, line 136 at the measured snapshot. The resolver checks this single reviewed path with the existing static binding scanner. It refuses ambiguous, shadowed, missing or unrelated owners. The archived review references and rendered views were left intact.

A separate clean Git archive of `91a1f44` passed `python -ISB docs/implementation/audit/verify_release.py` with 1,998 manifest files and 945 matching build inputs. Its execution summary matched the read-only join above across 19 historical and 14 installed reports. Across both source comparisons all 394 acceptance texts, prior verdicts, original cohort flags and archived counts matched. Comparing the frozen revision to itself produced zero changed or unresolved rows. Run the old release verifier only inside its own archive and leave the frozen graph unchanged.

With the project's development dependencies, run the exact selected nodes from the pinned source snapshot in a temporary directory. The command prints a fresh receipt and does not replace the published one.

```sh
python -IB docs/implementation/operations/evidence.py --run
python -m pytest -q tests/test_audit_continuity.py \
  tests/test_audit_plan.py::test_three_preserved_registers_and_review_coverage \
  tests/test_audit_plan.py::test_reviews_reject_forged_assertions_and_collisions \
  tests/test_audit_execution.py::test_every_criterion_resolves_to_a_report_with_exact_executions \
  tests/test_audit_execution.py::test_earlier_failures_and_current_external_status_survive_the_join
```

On Python 3.12.14 with pytest 9.2.0, all 29 selected cases passed twice. Both normalized receipts have SHA-256 `91f3561223b15ebaa46e81a6045eebfbbc32aba1966007e229a5bf8831f38a26`. The receipt retains test-file hashes and separate setup, call and teardown outcomes. The 18 focused evidence checks passed, including mutations of a declaration, cited source, named test, missing input and failed test phase. These runs used source imports, synthetic fixtures and local services. They do not establish current wheel qualification, CI status or production performance.
