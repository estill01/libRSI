# Seeing a measurement stop

[Operational work graph](../graph.html#E3) · [Recipient workflow](../../../exchange-recipient.md) · [Field collection](../../../exchange-field.md) · [Focused checks](../../../../tests/test_exchange_progress.py)

A study can be withdrawn while a host function is still running. A reservation can be fully paid with zero calls entered. A loop can settle successfully and the result can still be withheld. Keep these facts separate.

## Track a single measurement window

```python
from librsi.exchange.bridge import MeasurementProgress

progress = MeasurementProgress()
try:
    impact = agent.trial(**authorized_arguments, progress=progress)
finally:
    status = progress.snapshot().to_dict()
```

Use the same optional keyword with `Recipient.trial` or `Agent.monitor`. While the worker runs, another thread can call `progress.snapshot()`. A live poll reads committed withdrawal in the recipient's journal and the process-local counts. It holds no write transaction while waiting on a host. The two sources can advance independently. A snapshot grants no authority. Use a fresh handle for each invocation, including retries.

| Field | Interpretation |
| --- | --- |
| `stage` | `waiting` means no new committed window has been observed. This includes a historical replay. `admitted` means prepaid between callbacks, `measuring` means a callback is outstanding, `settled` means the measurement loop returned, and `stopped` means it exited with an exception. |
| `withdrawn` | A committed revocation as of the journal check. Null means unknown. False does not prove that every permission remains valid. The final snapshot retains the observation at loop exit. |
| `prepaid_evaluations`, `cost_usd` | Fixed charges at admission. A stop, failed measurement or unentered arm does not refund them. Variable external costs still require host accounting. |
| `entered`, `returned`, `failed`, `outstanding` | Entered equals valid returns plus failed or invalid calls plus outstanding calls. An outstanding call can finish after withdrawal. |
| `suppressed` | At exit, prepaid evaluations that were never entered. During a blocked call no future suppressions have been confirmed yet. |
| `stop_reason` | Distinguishes withdrawal, lost permission, host cancellation, exhausted budget, interruption and other errors. No private exception text is returned. |
| `observer_errors` | An optional notification failed. The first ordinary failure disables that observer and leaves accounting and permission checks in place. |

`MeasurementProgress(on_update=callback)` can also send immutable records after admission, after each arm and at exit. Intermediate push updates leave withdrawal unknown to avoid replaying the journal for each observation. Poll for the most recent state. Notifications run outside writer transactions and can take time. There is no notification between the final dispatch guard and the start of a measurement. Withdrawing inside a notification takes effect at the next authority check. An observer failure cannot confer authority or replace missing evidence.

The handle is local and ephemeral. Other processes can revoke through the existing journal. They cannot infer an outstanding count from a missing result. After a worker crash, use the original paid reservation and audit, and reconcile any unknown host activity separately. The framework cannot terminate arbitrary host code.

## Inspect an authorized comparison in Observatory

An operator can register a [Network](../../../../src/librsi/observatory/network.py) with one `Verification`, a private panel, a ledger and a local measurement function. The built-in environment factory supports inspection only. Open **Network** and choose **Connect** to query the pinned registry. Review a shared finding before choosing **Start local verification**. The host checks the grant and the reviewed evidence again before charging. This action grants no publication, advice or deployment authority. **Review disclosure** displays a separately prepared outgoing package. Only **Authorize and submit** sends it.

The two views answer different questions.

| View | Evidence and interpretation |
| --- | --- |
| **Network → Measurement calls** | The current local `verification.measurement` comes from `MeasurementProgress.cached()`. Reading `GET /api/network` does not query the registry, check a credential or probe the recipient journal. A blocked callback can therefore show one call in flight and withdrawal **Unknown** even after another process has withdrawn the study. The trial can remain **Reserved** after dispatch stops because it has no confirmed result. |
| **Investigations → Verify a shared finding locally** | The recorded decision uses `outcome.evidence.measurement`. Before the decision, or when a stop prevented one, the view shows the latest measurement checkpoint through the selected step. **Measurements** links to the cumulative counts at each checkpoint. **Costs & models** shows the charge separately from the approved limits. Reviewing an earlier step never imports newer counts. |

**Unsettled** includes outstanding callbacks and prepaid calls still waiting to start. When the counts reconcile, this equals `prepaid_evaluations − returned − failed − suppressed`. A shortfall in valid returns alone cannot identify a suppression. A cancelled investigation can leave the study unrevoked. Even a settled measurement can fail the final eligibility review.

**Refresh** queries the registry and replaces the in-memory snapshot. **Disconnect** clears it. A saved reservation or completed trial may have no current callback counts. Historic charges and observations remain in the investigation. Reusing an existing trial result supplies no new measurement window. The Network integration displays the registered verification. Hosts running independent `Agent.monitor` windows can use the handle above for each window.

## Reproduce the browser check

Run the [focused driver](measurement_browser.py) from the checkout with an installed `librsi[server]` command. The outer Python needs Playwright and Chromium. The [temporary host](measurement_host.py) uses only generated orders, a private loopback registry, disposable identities and a simulated price. No application data or provider configuration is needed.

```sh
python -B -m docs.implementation.operations.transfer.measurement_browser \
  --cli "$PWD/.venv/bin/librsi" --browser /usr/bin/chromium \
  --output /tmp/librsi-live-verification
```

At 360 and 1,360 pixels, the driver compares displayed counts with the actual snapshot and journal. It checks local file hashes and credential lookups around reads, inspects the outgoing package without submitting it and verifies the recipient and registry records after shutdown. Each scenario prepays 512 calls for $2.56 in simulated charges.

| Scenario | Valid returns | Suppressed | Study withdrawn at exit | Result recorded |
| --- | ---: | ---: | --- | --- |
| A second recipient handle withdraws the study during the first call | 1 | 511 | Yes | No |
| The operator cancels the investigation during the first call | 1 | 511 | No | No |
| The host completes all 256 pairs | 512 | 0 | No | Yes |

The exercise checks observability and authorization boundaries. It provides no independent evidence of transfer across organizations.

## After field collection

`field.Report.settlement()` returns counts for assignments, holds, losses, missed improvements and censored comparisons, plus the charge in study units and an authorization-loss flag. It counts each family once across protected strata and excludes identities, observations and censor text. Loss and censoring may overlap. A missing comparison alone does not establish that a call was never dispatched. Use the host settlement record for that distinction.

In the focused withdrawal fixture a second handle revoked the study with one callback outstanding. On return, one valid call and 511 suppressed calls accounted for all 512 prepaid evaluations. The trial kept its charge of 20 and monitoring kept its charge of 5. When withdrawal followed the last callback, all 512 calls returned and the result was still withheld. A field collection stopped after its first loss, kept 199 censored assignments and 402 charge units, and held scope. These are controlled tests.
