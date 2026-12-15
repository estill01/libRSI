# Can a writer batch events without missing deadlines?

Run `librsi demo adaptive` or choose **Batch database writes without missing deadlines** in the demo catalog. Use `librsi demo --report DEMO_ID --json` with the returned ID to inspect saved evidence without starting another pass. An ordinary application can use [the same checked history reader](learning.md) on its own learning profile.

## Who decides what

[The sample host](../../../src/librsi/observatory/_adaptive_demo.py) supplies fixed, generated arrival times and a policy. It wants at least one fewer SQLite commit per stream on average, with no increase in rows waiting more than 6 simulated milliseconds. It permits one follow-up after a failed attempt. Only a fresh temporary profile can change.

The writer inserts every event into an in-memory SQLite table, flushes when the batch fills or its timer expires, and closes any remaining batch at stream end. It checks event order and counts late rows from the saved timestamps. Commits are real. The clock is simulated. No external model, application data or live database participates.

The proposer is a deterministic host implementation of the reasoning interface. It receives training feedback and prior trial results. [AdaptiveLoop](../../../src/librsi/facade/learning.py) runs the experiments, screens evidence, requests review and controls application, verification and rollback. The local reviewer requires both a successful shadow check and a bounded timer. It is a separate rule in the same host.

## Trace the result

| Stage | Measured behavior on the included streams |
| --- | --- |
| Ordinary feedback | Two ten-row streams each required ten commits and had no late rows. |
| First pass | The proposer tried the smallest observed stream length and half that length. Caps of ten and five rows cut mean commits to one and two. Mean late rows increased to 6.5 and 5. Both failed the deadline check. |
| Reflected follow-up | The longest observed wait was 74 ms. From failed training runs the proposer took the shortest and longest observed arrival spans within the deadline. A 1 ms timer averaged 9.5 commits, short of the required reduction. A 6 ms timer averaged three with no late rows. |
| Qualification | The historical comparison reused training. Two separate shadow streams also averaged three commits against ten. A rule-based review and explicit scratch approval preceded application. Two new post-application verification streams reproduced the reduction with no late rows. |
| Actual use | After reopening the profile, one more ordinary task used the persisted setting. It took three commits against ten for a fresh run of the initial policy. Neither arm incurred late rows. |

The full run spent **182 workload commits across 28 evaluations**. Two ordinary tasks, six first-pass measurements, eighteen follow-up measurements and two fresh comparisons are counted. Three proposer calls include the reflection. There was one review and no model charge. Bookkeeping writes and local compute are excluded. This tiny workload does not establish disk latency, throughput, financial savings or generalization to other traffic.

## Check the evidence

Read `evidence.pass_number` and `native_step` in the journal. Each pass is reconstructed with [Native](../../../src/librsi/observatory/native.py) after it finishes. The event usage totals cover work through that pass. The nested `pass_usage` describes saved measurements through the displayed step. Follow the first decision's `input_root` to the second pass's `predecessor_input`, then compare `candidate_roots`, `applied_root` and the reopened `active_root`. A review alone does not authorize a change. A rollback can restore the baseline after application.

Supervised runs remove scratch profiles after use. The retained projections include result roots, settings and measurements. To check the full records before cleanup, run `python -m pytest -q tests/test_observe_adaptive_demo.py`. [These focused cases](../../../tests/test_observe_adaptive_demo.py) independently count SQL commits, reopen the stored results and compare their roots. Changing training gaps changes the proposed timer. With activation disabled, accepted review leaves the initial writer intact. With sparse verification streams, the new setting saves no commits and the native rollback restores one commit per row.

## See why an idea stopped

The [browser check](browser.py) with `--only intelligence` launches the writer
and [lookup](discovery-demo.md) through the review controls in an empty
temporary workspace. It compares early exports to the complete records and
reopens both read-only. In the writer, all four proposed strategies got
measurements. Three reached the joint screen. The first two improved commit
counts but missed the wait requirement. In the second pass the first timer
had one supporting and one neutral comparison. Its recorded policy score was
0.7 when the experiment budget ran out. The second timer had two supporting
comparisons and reached 0.9. Those scores belong to the investigation policy.
Only the separate objective, guardrail, shadow, approval and application
evidence explains the final change.
