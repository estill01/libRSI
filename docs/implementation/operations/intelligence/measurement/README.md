# Is it worth testing before changing a lookup?

**Keep the direct alternative available.** In this generated workload,
choosing when to pay for an answer improved the observed total in both
windows. The advantage was uncertain against the strongest control in
each window, and severe losses increased. The rule failed the
[registered test](protocol.md). This exercise changes no live policy.

[Forecasts](choices-v1.json) · [Results](results-v1.json) · [Reader](audit.py) · [Verification tests](../../../../../tests/test_intelligence_measurement_study.py)

| Strategy | First window, net ticks | Changed traffic, net ticks |
| --- | ---: | ---: |
| Stop | 0 | 0 |
| Local reordering | 3,071 | 1,179 |
| Buy one method | 720 | −2,800 |
| Acquire both components | 492 | −20 |
| Local sample | 2,924 | 1,200 |
| Evaluation-only inquiry | 3,170 | 446 |
| Commission a measurement | 2,493 | 622 |
| Select among direct actions | 3,216 | 145 |
| Select from the full menu | **3,417** | **1,335** |

Each column has 122 observed eight-key batches and six unavailable
outcomes. A tick represents the value of one comparison. Fees and time
are hypothetical. Each strategy can stop. A measurement strategy pays
for its reply, even on failure, and for its actual follow-up. The table
uses observed net only. The ledger includes all 128 assignments per arm.

| Full menu versus strongest control | Difference per observed batch | Paired resampling range | Bounds including missing outcomes | Severe losses, full menu / direct |
| --- | ---: | ---: | ---: | ---: |
| First · direct choice | +1.65 | −1.11 to +5.08 | −0.49 to +2.70 | 2 / 1 |
| Changed · local sample | +1.11 | −7.46 to +9.46 | −1.09 to +1.98 | 13 / 12 |

The full menu commissioned 50 measurements, bought 28 evaluations,
sampled locally four times, picked the local method directly 40 times
and stopped six times per window. These are the initial decisions.
A later answer can lead to a purchase. Nine measurements returned no
answer in the first window and eight in the second. The reader spent
611 then 764 cash ticks and 244 delay ticks per window. Those totals
include 32 and 70 ticks respectively on assignments with no observed
outcome. Mean signed error (actual less forecast) went from −4.75 to
−21.82. Mean absolute error went from 29.68 to 56.53.

Of 64 hypothetical participants per role, 42 sponsors would help and 53
workers could accept. In each window of the full menu, 72 ticks of
sponsorship and 198 of the reader's ticks covered 270 ticks of worker
receipts. The worker's modeled labor was 108. Receipts do not add to
the reader's benefit. No independent participant, invoice or field
measurement was involved.

## Reproduction and audit

The [initial freeze](https://github.com/estill01/libRSI/tree/e25e8c2942bb802cbf88ced3260ccd5e768cce8b/docs/implementation/operations/intelligence/measurement)
preceded the first attempt. Its planner tried to price an empty action
set after a fee of nine left three ticks, below the minimum follow-up
price of four. The attempt ended before emitting choices or running the
scorer. The [correction](https://github.com/estill01/libRSI/commit/bdf36767489c6d554779de76fcb8c3cd20e2ce99)
keeps every family and explicitly maps a stop-only budget to zero
information value. The fee and delay remain payable if attempted.
No scoring rule, population or prices changed.

Use a trusted copy of this directory with the [second installed
build](../recipients/build-v2.json) in [two separate environments](../recipients/README.md).
The planner never reads the realized keys. The standard-library scorer
recomputes affordability, participant choices, conditional decisions,
forecasts and ranks before counting comparisons and settling expenses.
It uses the shared declared settings. Both installations emitted identical
choices. This is separate arithmetic by one operator.

```bash
set -eu
dir="$PWD/docs/implementation/operations/intelligence/measurement"
for reader in one two; do
  "$work/$reader/bin/python" -IB "$dir/study.py" > "$work/$reader-choices.json"
  cmp "$work/$reader-choices.json" "$dir/choices-v1.json"
  python -ISB "$dir/audit.py" "$work/$reader-choices.json" > "$work/$reader-results.json"
  cmp "$work/$reader-results.json" "$dir/results-v1.json"
done
```

Keep an [independent field comparison](../recipients/qualification.md)
separate. Its participants, authorization, real outcomes, pricing and
calibration need their own registration.
