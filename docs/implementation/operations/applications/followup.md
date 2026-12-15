# Compare a recommendation with later evidence

Use [the supervised opportunity](observer.md) to record the original screen
and trial. The host can later publish a separate **Application follow-up**
in the same live workspace. The publication links the original estimate,
qualification, fresh measurements and final prices. The supervisor neither
requests fresh data nor acquires the ability to run or deploy the setting.

## Host integration

Start with the actual selected `trial` from a successful `submit_opportunity`
and the same owning `Observatory`. The host keeps the original submission
key. Obtain separate local authorization to run the
[native check](../../../tuning-followup.md) on new labeled groups, retain
metric rows and publish aggregate facts. Omit retention if the host forbids it.

```python
from librsi.observatory.followup import publish_followup

check = trial.prepare_followup(
    fresh_cases,
    controls=additional_direct_controls,
    retain_measurements=True,
    extra_cost=unbilled_prior_work,
)
# Review the quote, workload and permissions before the one new experiment.
report = check.run()
priced = check.account(
    extra_cost=additional_followup_bill,
    extra_per_use_cost=remaining_cost_per_use,
)
run_id = publish_followup(
    owner,
    priced,
    source_submission=original_submission,
    submission=publication_key,
    disclose=host_allows_local_aggregate,
)
publication = owner.wait(run_id)
```

The required `disclose` function takes no arguments. It must be safe on
both caller and supervisor threads and return literal `True`. A false
answer or exception withholds disclosure. It is checked before reading the
host evidence, before enqueueing, on the worker before linking the source,
before each page and before handing over the outcome. A queued withdrawal
can leave a generic failed publication with no aggregate. Withdrawal
between pages prevents subsequent release. Previously authorized writes
remain in history. A grant is checked at each handoff, so revocation cannot
undo a handoff already in progress.

Use a private workspace. Prices, counts, effects and fingerprints can
identify workloads. The adapter omits application names, configuration,
panel and control names, code, private measurements, request data, errors
and submission keys. Keep the private mapping of comparator numbers.
Control 0 is the incumbent. Previously registered controls retain their
numbers. Extra settings and functions get separate numbers. A new panel
number is local to its own table and implies no population match.

The publication uses a second stable key. Retrying the identical snapshot
with permission returns the original record, including a failed attempt.
Use a new key for a later settlement, a changed price, a changed guard
result or a newly authorized retry. The publication's own usage map is
empty. The trial and follow-up invoices are historical evidence and must
not be added to the bill again. Pausing or cancelling publication controls
only disclosure. Use `check.cancel()` to stop further measurements. A call
already entered can finish and incur its charge.

## Read the record

An Observatory run marked `completed` means the **publication** completed.
Inspect `outcome.evidence.decision` for the underlying experiment.

| Field | Interpretation |
| --- | --- |
| `forecast` | Selected ordinal, expected marginal gain, horizon, quoted next cost and expected and ranking net from the original screen. Unit, horizon and unit value can differ across stages. |
| `original` | Qualification, usage and weakest projected comparison under the initial prices. Missing original pricing stays unknown. |
| `followup` | Registered volume, counts, usage, lookup time, costs through measurement and the native gate. A pending reservation exposes its ceiling with unknown usage. An abort preserves the native debit without inventing a final price. |
| `comparisons` | Observed paired effects and intervals per fresh panel and control. `projection` uses prices through measurement. `priced` includes later charges when supplied. Each panel represents a separate possible future. |
| `account` | Final upfront cost, covered clock, extra recurring charge, lowest projected lower bound and first passing use. A new charge can add a hold. A favorable price cannot clear a prior veto. |
| `verification` | `recomputed` means native verification replayed privately retained metric rows. `native-only` uses the completed host handle without sample replay. `incomplete` means the study is pending or aborted. |
| `freshness` | Status of host use guards at capture. Successful checks have no continuing authority. A stale, denied, cancelled or unconfirmed guard keeps the decision on hold even if the prior economic comparison passed. |

Passing a `FollowUp` without `check.account()` publishes the earlier
snapshot. A favorable unpriced result stays on hold. Only a positively
accounted snapshot with successful guard checks gets `reason="supported"`.
An aborted attempt and pending reservation have `censored=true`. Neither
can support a recommendation. A separate disclosure grant is required for
any historical evidence after withdrawal of permission to use the advice.
Reading the publication never invokes a host guard or application callback.
It cannot reveal whether authority changed after capture. Deployment is
never authorized and `realized_impact` stays null.

## Check evidence without invoking the host

The publisher verifies a live submission bound to the selected decision,
the complete original summary including any pages, the native result and
plan, and the stored follow-up reservation. It recomputes any added charges
with the native accounting operation. Only the projected aggregates and
the disclosure guard reach the worker. Each evidence object is bounded to
16 KiB. A table beyond 4,096 comparisons is declined before enqueueing.

To check the exported table, use the final record and its ordered events.
Keep the full table separate from the preview.

```python
from librsi.identity import digest

body = dict(publication["outcome"]["evidence"]["decision"])
root = body.pop("root")
source = owner.read(body["source_run"])
assert source["revision"] == body["source_revision"]
initial = source["outcome"]["evidence"]["decision"]
assert initial["root"] == body["summary_root"]
assert initial["decision_root"] == body["decision_root"]
assert initial["result"]["result_root"] == body["source_root"]
if len(body["comparisons"]) != body["comparison_count"]:
    rows = []
    for event in publication["events"]:
        page = event.get("evidence", {}).get("followup_page")
        if page:
            assert page["root"] == root and page["offset"] == len(rows)
            assert page["total"] == body["comparison_count"]
            rows.extend(page["rows"])
    assert len(rows) == body["comparison_count"]
    body["comparisons"] = rows
assert digest(body) == root
```

Keep the trusted native `plan_root`, `report_root` and `account_root`
separately. A reviewer with permission for the original result, plan and
retained samples can run `verify_followup` and `account_followup` as
described in [offline verification](../../../tuning-followup.md#review-without-calling-the-application).
An aggregate digest checks linkage and integrity. It cannot establish
independence of samples, honesty of a host or realized value in production.

## Reproduce the SQLite comparison

```sh
python -B -m examples.observatory_followup
python -IB -m pytest -q -p no:cacheprovider tests/test_observe_followup.py
```

The [example](../../../../examples/observatory_followup.py) uses a temporary
workspace by default. Pass `--workspace PATH` for a dedicated empty
directory, then run `librsi observe --read-only --workspace PATH`. Both
generated applications exercise the ordinary integration. No generated
records enter an existing application history.

Each study retrieves orders from a read-only in-memory SQLite database.
The application checks the ordered rows against a Python reference and
counts SELECT statements with SQLite's trace callback. Here one read
means one SELECT regardless of the underlying page or disk I/O. A second check
uses `1 + floor(items / page_size)` because a full final page requires
one more query. Each order is one group. The setup uses 16 real calls
on generated orders and disjoint sets of 6 development, 6 qualification,
8 verification and 8 later orders. The first sets have 24 items per
order. The later set has 32.

* The screen assumes 512 uses and a marginal saving of 6.25 reads per
  use. At a quote of 1,412 work units, expected net is +1,788.
* The trial selects pages of eight. The incumbent needs 25 queries,
  the registered four-item setting needs 7, and the finalist needs 4.
  The initial invoice is 8 setup plus 54 callbacks. The trial prices the
  weakest gain of 3 over 500 uses at +1,438 before accounting for SQL work.
* The host adds the 678 measured SQL reads to the earlier bill. Each
  later callback and each SQL read cost one assumed unit. Advice costs
  another 0.5 per projected use. Costs are illustrative rates, with no
  external spending. The volume of 500 is a host forecast.

| Later controls | Fresh reads per order | Callbacks | SQL reads | Total upfront | Projected net vs each control at 500 uses | Result |
| --- | --- | ---: | ---: | ---: | --- | --- |
| Incumbent, four-item | 33, 9 vs 5 | 24 | 376 | 1,140 | +12,610 and +610 | Supported |
| Same plus fixed eight-item | 33, 9, 5 vs 5 | 32 | 416 | 1,188 | +12,562, +562 and −1,438 | Hold |

At the limiting original control the measured gain is 4 queries. After
the recurring cost, `3.5 × 500 − 1140 = 610`, first positive at 326 uses.
With the extra fixed alternative, the advised path ties all eight pairs
on query count. That alternative eliminates the prospective gain. In
real use, include every available comparator. The different scenarios
illustrate why controls matter. Repeated equal-sized orders give constant
paired differences and zero-width intervals. Nothing here estimates
latency, database load under concurrency or production savings.

## Trace the comparison in the browser

Open **Application follow-up** in Investigations. The original forecast,
original limiting control and later comparison can use different horizons
and references. The signed numbers cannot be read as a time series of
realized profit. Use **Original recommendation** to request the exact
recorded revision. A conflicting revision leaves the original unavailable.

**Measurements** separates the comparison to each control from the net
requirement. Inspect both the paired counts and additional charges. The
host checks freshness at publication. A record can retain positive past
gates and still show **Hold** after a grant changes. Under **Costs & models**
the ledger totals refer to the host's original work and its subsequent
comparison. Publishing those facts creates no new measurement invoice.

Recreate these checks with the [browser runner](../browser.py) and
`--only followup`. It checks the two SQLite comparisons, an altered source
revision, stale permission, partial work, a missing final price, a separate
repricing, forty comparisons and disclosure withdrawn between pages.
