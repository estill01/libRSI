# Observe an ordinary tuning decision

Use [the existing application workflow](README.md) to prepare, price
and approve a comparison. The optional host adapter below places a real
opportunity decision in the supervisor's **live** journal. A browser can
read the journal without acquiring Python callbacks or a grant to call
the application. The host that holds the live decision owns execution.

```python
from pathlib import Path
from librsi.observatory import Observatory
from librsi.observatory.opportunities import submit_opportunity

def observe(decision, workspace: Path, request_id: str):
    with Observatory(workspace) as owner:
        run_id = submit_opportunity(owner, decision, submission=request_id)
        return owner.wait(run_id)
```

Use an already open owner when the application shares a running supervisor.
The helper uses the same queue, pause and cancellation controls, cost
reconciliation, history and recovery as other investigations. A single
workspace accepts one owning supervisor. Read-only consumers can attach
separately. Check that background execution on the worker thread is safe
for the supplied application methods.

Calling the helper explicitly authorizes publication of **local aggregate
measurements** to this workspace. The host still governs what may be measured,
replayed and shared. The registered component names, private settings,
requests, errors and source code stay out of the projection. Counts, prices,
performance effects and fingerprints may themselves be sensitive. Use a
private workspace and review the output of `decision.summary()` before
publishing any data to another audience.

## What the operator can inspect

1. The first plan contains `evidence.decision` with
   `workflow="opportunity"`. This is the measured screen with its current
   and reference forecasts, ranking and exclusions. No future result
   appears in this prefix. A denied or low-value proposal ends with a
   hold, without running a main trial. If a separate host pilot supplied
   the screen, the next checkpoint shows `evidence.pilot`. This includes
   the prior quote and actual usage even if the pilot eliminated every
   option. These earlier charges are separate from the supervised trial's
   ledger. The pilot is selection evidence only.
2. On a selected trial the native observer announces preparation and each
   actual split at its first callback. A boundary is checked before
   dispatch and around application work. A pause waits for a safe
   boundary. In-flight calls may finish. Time spent paused counts against
   a native deadline. Existing version and grant checks still apply.
3. The final outcome contains the same decision schema with qualification,
   fresh comparisons if reached, costs and the recommendation. Compare
   `outcome.evidence.decision`, excluding `workflow`, to the host's final
   `decision.summary().to_dict()`. Do this before subsequent withdrawal,
   since the live state can change after handoff. No adoption occurs.
4. Large records carry `evidence.page_counts` with full row totals.
   The bounded preview keeps the selected ordinal. Resolve it by ordinal,
   never by a truncated array index. Concatenate `evidence.opportunity_page`
   entries for the same `decision_root` and `field` in ascending zero-based
   `offset`. Candidates come from the initial plan or its pages.
   Comparisons come from the final outcome or the preceding comparison
   pages. Check contiguous coverage before replacing the preview arrays
   and verifying the host digest. The [page test](../../../../tests/test_observe_opportunities.py)
   reconstructs 28 candidates and 40 comparisons.

## Failure and recovery

* Stable submission IDs bind to the immutable private decision digest,
  which includes the selected plans, terms and host revision when supplied.
  Reuse an ID for the identical decision. A changed request conflicts.
  Keep the returned run ID to read history after restarting a host. Fresh
  case keys or new measurements can produce a different decision digest.
* The checkpoint receipt distinguishes application callbacks started
  in this dispatch from native ledger totals. A durable run may include
  earlier charges. A cached result is never a new independent observation.
  The adapter reports native usage once as a cumulative total. Do not add
  successive event snapshots. The count of started calls is a separate
  operational fact and does not establish a bill.
* A stopped or failed application without a returned native result emits
  `evidence.progress.native_usage_known=false`. Reconcile the native
  account before any retry. An empty usage map here cannot establish zero
  cost. Neither the caller's exception text nor the input enters the journal.
  A process crash can leave only the last recorded stage and call count.
* An interrupted operation is not automatically retried. Revoking a queued
  grant prevents experimental dispatch through that decision. The host can
  always withdraw the original trial with `trial.cancel()`. Use the
  supervisor's cancel control to wake a paused operation.

## Exercise locally

```sh
python -B -m examples.observatory_opportunities
python -IB -m pytest -q -p no:cacheprovider tests/test_observe_opportunities.py
```

The [example](../../../../examples/observatory_opportunities.py) runs
generated workloads **only in a temporary workspace**. It checks the
automatically selected comparison, an explicit target that fails against
a cheaper control, and a declined grant. Your actual history stays separate.

## Check a recommendation in the operator view

Run `librsi observe --read-only --workspace PATH` beside the owner. In
**Investigations**, open **Application opportunity**. The Decision path
lists each operation by register number. Inspect the disclosure under a
candidate for its grant, traffic measures, cost and scope. Choose a range
to inspect a longer register. It opens on the range containing the
selected operation. Measurements opens on the range with the lowest
projected bound. A partial preview at an earlier step is marked explicitly.

In the generated application above, operation 2 has 32 recent calls but
only five in the reference window. The private host register supplies
prices. At 50 periods the forecasts use 1,600 and 250 uses. Its ranking
uses the smaller net, 5,143 work units. The autonomous screen selects
operation 1 with 12 calls in each window and a ranking estimate of 17,918.

Under **Measurements**, compare qualification with the fresh measurements.
The finalist needs six work units against 73 for the baseline and 19 for
the cheaper control. In this generated example the paired differences are
constant, so each interval has zero width. At the host’s rates the limiting
gain per use is 13. The trial cost of 3,982 is 54 × 73 plus 40 setup.
At least 307 uses are needed to clear the minimum net of zero. At 600 uses
the first comparison projects +3,818. The explicit request for operation 2
projects −732 at 250 uses. It passes qualification and is held. Neither
outcome measures realized savings. A third, unauthorized decision has no
main experiment or native invoice.

Use **Costs & models** to distinguish a dispatch from the cumulative native
account. Export the host report and compare the summary root against the
JSON. The [browser checks](../browser.py) exercise the three application
paths with `--only workspace`. Use `--only trials` for the large register,
a paid pilot that found no improvement and a failed callback with an
unconfirmed invoice.
