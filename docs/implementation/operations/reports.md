# Inspect a decision and reconcile its cost

Use the report controls in the investigation view to save **text** for
reading and **JSON** for independent inspection. Keep the run ID, revision
and last visible event number together. The two files describe the same
snapshot when all three match. A later view of a changing journal can have
a different revision.

## Read without launching work

With an authorized [local observer](../../observatory-native.md), an agent can
read the same service snapshot in process. This prints each report and the title of its first
event. It saves nothing.

```python
from pathlib import Path
from librsi.observatory import Observatory
from librsi.observatory.native import Native
from librsi.observatory.reports import report
from librsi.observatory.service import Service

watcher = Native(Path("my-profile"))
with Observatory(Path("viewer"), readonly=True) as viewer:
    service = Service(viewer, native=watcher)
    for item in watcher.view()["journals"]:
        if item["kind"] == "runtime":
            continue
        snapshot = service.read(item["id"], revision=item["revision"])
        print(report(snapshot))
        first = service.read(item["id"], through=1, revision=item["revision"])
        print(first["events"][-1]["title"])
```

Over HTTP use `GET /api/runs/{id}/report` with `style=text` or `style=json`,
`through` set to the visible event number, and `revision` from the matching
snapshot. A changed revision produces HTTP 409. Fetch the new revision and
review what changed before comparing downloads. Use the JSON numbers for
analysis. Some text values are rounded to twelve significant digits.

## Follow the decision

| Record | What to compare |
| --- | --- |
| [AdaptiveLoop](learning.md) | Frozen inputs, preceding pass, reflected evidence, hypotheses, training and later gates. Check candidate and metric roots, direction, effect interval, required threshold, paired wins and losses. A repeated verification panel adds no fresh cases. Follow the governance, application and rollback receipts separately. |
| [Model use](provider.md) | Compare the request and receipt roots with the owner's ledger. A routing receipt can cover multiple attempts. Native provider and model identifiers are digests. A missing receipt cannot establish zero model use. |
| [Sessions and Discovery](sessions.md) | Compare the recorded menu and choice with the measured development gain. The last selection can differ from the recommendation. Review the closing audit, authorization, saved application state and monitoring separately. |
| [Recursive improvement](recursion/observer.md) | Read the forecast before spending and the actual selector findings. Inspect paid declines and direct alternatives. Local method qualification and changing the target have separate gates. |
| [Application trial](applications/observer.md) | Match the decision root to the host register. Check why each numbered operation advanced or was held. Compare the projected net against each available control and the accepted qualification. Realized impact requires follow-up. |

In JSON inspect the last event's `evidence.decision` for native workflows.
A registered application trial puts its selection in a plan event and the
final comparison in `outcome.evidence.decision`. Large candidate lists and
control comparisons span numbered pages in the event stream. A prefix can
contain a selection, receipt or governance result without a terminal outcome.

## Avoid counting a cost twice

* Start from the visible snapshot's `usage`. Never sum successive snapshots.
  A blank meter has no known total in that view. A recorded zero is an
  observed quantity. An unsettled callback can increase the final bill.
* Child journals, model debits, selector levels, stage charges and first-hit
  costs overlap their enclosing totals. Quotes and estimates concern a
  prospective choice. A retained provider allowance can exceed the actual bill.
* Previous pilot effort is displayed separately from the main application
  trial. Its costs can already be included in a ranking estimate. Check the
  stated accounting scope before evaluating payback.

The [text formatter](../../../src/librsi/observatory/reports.py) receives only
the selected snapshot. It has no evaluator, model or write capability. A
report inherits the host's disclosure boundary, including captions, linkable
digests and aggregate measurements. Restrict access accordingly. The
[focused checks](../../../tests/test_observe_decision_reports.py) compare
read-only HTTP downloads with service records, early prefixes, failed sends,
late settlement and native outcomes.

## Recheck the learning view

Run the [ordinary example](learning.md) with its optional caption file.
Open the watched pass, then select **Measurements** by keyboard. Open
the verification row to check the method and wins on the paired cases.
This example's training means are 2.5, 0 and 0.5. Both candidates passed
the screen, with lower improvement bounds of 2 and 1 respectively.
Candidate 1 advanced. The same two shadow cases were measured again
during verification (mean absolute error 4.5 to 1.5). Reports distinguish
that observation from planned overlap in passes with no verification.

**Decision path** shows the nomination and actual handoff separately.
The screen can precede a handoff during recovery. Independent review does
not authorize application. Inspect the approval reference, application,
verification and eventual strategy individually. A child journal is a
separate record with potentially overlapping charges. Select an earlier
step before exporting to examine only the visible evidence.

For a repeatable browser check, use the [driver](browser.py) with
`--only learning` and separately `--only reasoning`. The latter uses a
development interpreter at `.venv/bin/python` to generate test profiles.
Override it with `LIBRSI_REVIEW_PYTHON`. The web server always uses the
specified installed CLI. Only the driver requires Playwright.
