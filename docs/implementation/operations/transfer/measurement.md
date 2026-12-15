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

## After field collection

`field.Report.settlement()` returns counts for assignments, holds, losses, missed improvements and censored comparisons, plus the charge in study units and an authorization-loss flag. It counts each family once across protected strata and excludes identities, observations and censor text. Loss and censoring may overlap. A missing comparison alone does not establish that a call was never dispatched. Use the host settlement record for that distinction.

In the focused withdrawal fixture a second handle revoked the study with one callback outstanding. On return, one valid call and 511 suppressed calls accounted for all 512 prepaid evaluations. The trial kept its charge of 20 and monitoring kept its charge of 5. When withdrawal followed the last callback, all 512 calls returned and the result was still withheld. A field collection stopped after its first loss, kept 199 censored assignments and 402 charge units, and held scope. These are controlled tests.
