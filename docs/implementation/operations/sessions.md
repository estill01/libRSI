# Inspect a Sessions or Discovery decision

Point [Observatory](../../observatory-native.md) at the directory containing
`sessions.sqlite`, or at the root containing a registered Discovery profile.
Use a trusted directory whose viewers can see aggregate decisions and costs.

```python
from pathlib import Path
from librsi.observatory.native import Native

reader = Native(Path("my-profile"))
for item in reader.view()["journals"]:
    if item["kind"] == "session":
        record = reader.read(item["id"])
        checkpoint = record["events"][-1]
        print(checkpoint["title"], checkpoint["detail"])
        decision = checkpoint["evidence"].get("decision")
        if decision:
            print(decision["selected"], decision["alternatives"])
            print(decision["invoice"], record["next_step"])
```

## What the journal establishes

* Each receipt shows the latest recorded state of one action, in reservation
  order. The final checkpoint alone shows the decision. Reading a shorter
  prefix hides later charges, limits and outcomes. A pending charge survives
  cancellation until the host reconciles it.
* `selected` refers to the pending or last attempted round. A diagnostic probe
  can be the last attempt. `recommendation_round` identifies the qualified
  recommendation separately. A null value means there is no recorded winner.
  A scope review has a quoted cost and a closing reserve, with no authority
  to dispatch while the decision is pending.
* Discovery saves an intent with the eligible options, prediction, costs and
  any accepted ordering advice. The view gives the number of options and up
  to six alternatives at the time of selection. A null menu means unavailable.
  The latest policy decision has its own forecast and up to six price estimates.
  These may concern continuing after that selection. A zero-spend comparison
  and a forecast with insufficient data are distinct.
* `history` summarizes up to six completed rounds. It keeps the last six,
  or an earlier recommendation and the last five. `confirmation` and
  `verification` show qualification statuses. A null means that gate has no
  recorded result. `development_gain` is the primary metric change, which
  can differ from a multi-objective learning reward. A recorded
  `learning_withheld` flag suppresses that comparison. A missing flag alone
  cannot establish that a memory write occurred.
* `checkpoint["round_history"]` gives the [complete sequence](rounds.md#inspect-all-completed-rounds)
  when there are completed rounds. Each row links the choice and public
  measurements to receipt steps. `audits` links the separate closing checks.
  Older exports and shorter prefixes can lack this field.
* `advice_counts` covers all completed rounds. The recorded source may be
  a local catalog, a learned policy revision or an Exchange lease. A lease
  can guide a method choice. Its presence by itself cannot establish that
  the choice changed, that it helped or that the lease is still valid.
* New Discovery intents seal an optional `construction` record in their
  existing v1 digest. The read view exposes `selected.origin` (a supplied
  menu, metered preparation, native search or a proposal hook), the registered
  change `level` and the `basis` of its estimate. A menu duplicate returned
  by the hook keeps its original source. Existing intents retain their old
  identities, including while paused. Their missing fields remain unknown.
  An allowed level alone does not establish which operations the host ran.
* Baseline and observed values come from the last selection's primary
  **development** comparison. A proxy can improve while independent tests fail.
  The view shows confirmation and verification through qualification status,
  the target milestone, and whether the closing audit covered the recommended
  round and supported its target. It withholds protected measurements.
* The first-hit charge ends at the first round that met the target. The
  invoice includes later audits, adoption and follow-up work. Do not add
  stage totals to the invoice. Memory is a peak. A metered preparation action
  can include model calls and tokens. Absence of those meters leaves model use
  undetermined. A meter with zero usage may appear in account balances and
  be absent from the settled invoice.
* Saved application, publication, monitoring and active state have separate
  fields. Later monitoring can revoke a change while earlier checks still
  support the historical target. Only the host can establish current liveness,
  source availability, permission or the live deployment.

## Connect an ordinary recipient

After [screening a study](../../exchange-recipient.md), pass a fresh
[measurement handle](transfer/measurement.md) to each authorized trial
and monitor window. The following wiring uses host-owned `trial_args`
containing the pinned candidate, grant, fresh panel, measurement function
and ledger. The host separately supplies `advice_grant`, a live function
for current facts, and an approved session request.

```python
from librsi.exchange.bridge import MeasurementProgress
from librsi.sessions import Sessions

progress = MeasurementProgress(on_update=show_counters)
impact = agent.trial(
    source, host, profile, study_id=study_id, progress=progress, **trial_args
)
if impact.status == "eligible" and advice_grant is not None:
    bound = agent.bind(
        source, host, profile, study_id=study_id, current=current_candidate,
        grant=advice_grant,
    )
    with Sessions(directory, bound) as sessions:
        report = sessions.start(session_id, request)
```

Read `directory` with the same `Native` adapter shown above. Inspect
`agent.audit(study_id)` privately for approvals and later revocation.
Session history retains earlier advice after withdrawal. Its callback
counters only attest to what happened during the measurement window.
Keep the recipient and credentials with the application. Observatory
needs only the saved session directory to display the decision.
The [network scenario](../../observatory-network.md#follow-the-advice-into-an-experiment)
shows this path across three fresh sessions.

## Evidence and limits

The [reader](../../../src/librsi/observatory/_native_sessions.py) checks
the saved account, receipts, inclusive invoice and trial bindings. Discovery
additionally replays sealed intents and checks the development projection.
It applies the registered read filters to saved report fields, then emits
bounded categories and aggregates. It never opens a host controller to
recompute a forecast or enumerate fresh opportunities. Unrecognized or
legacy controller shapes keep the generic receipt view. File and receipt
bounds are the same as the other [native projections](../../observatory-native.md).
These checks establish consistency within the available records. They cannot
authenticate the original writer or independently rerun the experiment.

The [focused cases](../../../tests/test_observe_sessions.py) compare a
registered Discovery decision card and an ordinary `Sessions.public_report`
with native reads. They also exercise cancellation with a late bill, paid
stopping, scope denial, rollback and a changed intent inside an otherwise
valid account. Reusing DSC-048 changes only the simulated responses.

| Host action in DSC-048 | Visible choice | First target spend | Total spend | Closing evidence |
| --- | --- | ---: | ---: | --- |
| Acquire an index | Acquisition | $29 | $30 | Direct checks and closing audit supported the target |
| Host method named reformulate | Invention | $26 | $27 | Direct checks and closing audit supported the target |
| No further proposal | Probe, then search exhausted | — | $16 | No direct assessment |

The method named reformulate registers an **architecture** change. A private
method label cannot justify claiming a problem reformulation. These figures
are synthetic test invoices. They show that measured inputs alter a governed
choice. They do not establish the value of an acquisition in a new application.

## Inspect the operator view

From a watched session, open **Decision path** for the eligible choices,
proposal source, predictions and gates. Use **Measurements** for the latest
available development comparison and retained rounds. Open **Costs & models**
for individual action receipts, their ceilings, pending charges and inclusive
totals. The decision and quotes become visible only at the account checkpoint.
An earlier view contains the latest retained action receipts in reservation
order. There is no saved wall-clock playback.

The [browser check](browser.py) with `--only controllers` follows three fresh
DSC-048 profiles. Two diagnostics informed either an acquisition or invention.
The first session quoted 15 for the chosen action, settled 3 for the
acquisition itself, reached the target at 29 and closed at 30 host dollars.
The second closed at 27. The third exhausted its menu at 16 without a
recommendation. A separate cancelled session retained a reservation of 8.
The browser matched the original service snapshot and report. No profile
changed while it was watched.

For an executable explanation of why a controller might choose one method,
another or neither, follow [the lookup demonstration](discovery-demo.md).
