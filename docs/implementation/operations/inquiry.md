# Did Discovery obtain the information it requested?

On an ordinary [Discovery session](sessions.md), look for
`evidence.decision.inquiry` in the final checkpoint. It summarizes the most
recent linked acquisition receipt and its round. `count` counts linked
requests. The receipt timeline and `invoice.by_stage` cover all rounds.

* `pending` means the reservation remains open. A dispute retains the full
  hold. The deadline can pass or the session can be cancelled while a
  dispatched request still awaits settlement. A release returns an unused hold.
* `status` describes the saved request or reply. A denied, expired, revoked,
  cancelled or over-budget answer can still incur a charge. `reconciled`
  records settlement without a result. `maximum` and `actual` apply to the
  acquisition alone. Its charge is already in the session bill.
* `scope` describes the original development-only or operational grant.
  `window_elapsed` uses the saved clock and includes the retention deadline
  for an accepted reply. A false value cannot establish current rights.
  The application still has to check availability before using the source.
* `trial` records the separate development comparison. A refused reply can
  close a round without a comparison. `unjoined` means parallel arms have
  receipts and their combined result is still missing. An accepted reply
  by itself says nothing about its contribution to performance.

The [reader](../../../src/librsi/observatory/_native_inquiry.py) checks the
request identity, plan, choice, quote, reply digest and comparison binding
where present. It omits source, respondent, references, fields, custom meter
names, free text and raw identifiers. Older unbound records keep their
generic charges. Withheld learning suppresses the acquisition summary. A
read never asks a provider, renews permission or advances the saved clock.

## Check a dispute and settlement

From a checkout with libRSI installed, run the existing DSC-034 fixture with
the public Sessions API. Its three-dollar reservation and two-dollar reply
are simulated. The follow-up comparison costs one more simulated dollar.

```python
from pathlib import Path
from tempfile import mkdtemp

from librsi.observatory.native import Native
from librsi.sessions import Request, Sessions
from tests.test_dsc_information import _adapter, _inquiry

profile = Path(mkdtemp(prefix="saved-inquiry-"))
reader = Native(profile)
host = _adapter(_inquiry(), [])
with Sessions(profile, host, clock=lambda: 1) as session:
    report = session.start("consult", Request())
    question = report["discovery"]["questions"][0]["id"]
    [item] = reader.view()["journals"]
    for disposition, ref in (("disputed", None), ("accepted", "local-ref")):
        session.answer(
            "consult", question, source="catalog", version="v1", respondent="owner",
            reference=ref, actual={"dollars": 2}, disposition=disposition,
        )
        event = reader.read(item["id"])["events"][-1]
        print(event["evidence"]["decision"]["inquiry"])
print(profile)
```

The first checkpoint has one dispute, no trial and an unknown actual charge.
The second has one settled trial and the same dispute count. Run
`python -m pytest -q tests/test_observe_inquiry.py tests/test_dsc_information.py::test_dsc_034_acquire`
to check late answers, overlapping protected cases, interrupted parallel
trials, modified records and compatibility with legacy receipts.

## Which development tests actually helped?

`evidence.decision.diagnosis` describes the most recent set of probes run
against one common baseline. It can survive a later change of method. The
round number links each probe to its measured trial. The reader shows up to
six probes, retaining an earlier diagnostic recommendation when necessary.

* `gain` is the mean signed change across matched groups. Positive favors
  the probe. A census describes only that finite panel. Paired intervals
  use independent group means and adjust for multiple comparisons.
* `fixed` and `broken` count individual failures repaired or introduced.
  `distinct_fixes` counts the union of repairs by feasible probes, so a line
  recovered twice counts once. `unknown_loss` counts baseline failures
  still uncovered. When the metric supplies no case-level failure labels,
  these counts stay unknown.
* `diagnostic` indicates a trial that cannot qualify a replacement. Its
  measured effect can still identify a useful next test. `recommended_round`
  refers to that suggestion. The separate `decision.recommendation_round`
  identifies a qualified candidate. Check the closing audit in either case.
* `cost_dollars` is the recorded development comparison charge, including
  both arms. Information requests and later checks have their own receipts.
  The session invoice already includes all of these charges.

An unexpected effect in a negative control flags confounding and suppresses
the suggestion. A 95th-percentile objective requires a distributional
comparison. It gets no invented per-case effects. Exhausting the registered
menu cannot prove an optimum. Full ceiling analysis still requires the
registered application, its available options and its price assumptions.

The [reader](../../../src/librsi/observatory/_native_diagnosis.py) rechecks
the original measurement bindings and recomputes the matched contrasts
from the charged development observations. It runs no experiment and
publishes no individual outcomes, labels, case identifiers, features or
application-specific stage names. A withheld member hides the matched panel.

In the [catalog example](discovery-demo.md), two probes repair six and two
different invoice lines. The diagnostic suggestion points to round one.
Only round three reaches the direct checks. A new mix removes the entire
gain in the closing audit. Run `python -m pytest -q tests/test_observe_diagnosis.py`
to verify that case, the three DSC-048 choices, a confounded control, hidden
evidence, paired parallel work and altered summaries.
