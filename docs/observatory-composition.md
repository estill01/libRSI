# Can these findings be used together?

Two reports can describe the same trial. A valid measurement can depend
on a withdrawn source. A recipient may be allowed to contribute a particular
derivative while being unable to disclose the original pack. Use
`record_composition` to show those distinctions in an application's existing
[Observatory history](observatory.md#inspect-an-application).

## Record the recipient's check

Call this helper from an `Investigation` callback. The application supplies
its `Context`, registered `Pack`, [recipient `Library`](intelligence-composition.md), current local reviews
keyed by member root and the required minimum support. The library checks
authority. Observatory records the result.

```python
from librsi.identity import digest
from librsi.observatory import record_composition, verify_composition

panel = "Review batching evidence"


def assess(context, library, pack, reviews, minimum, *, previous=None, trial=None):
    check = library.check(
        pack.root, action="compose", purpose="investigation",
        reviews=reviews, minimum=minimum, previous=previous, retain=True,
    )
    record_composition(
        context, check, panel=panel,
        comparison_root=digest(trial) if trial is not None else None,
    )
    return check
```

The example explicitly opts into local history. Reopen a `PackReview`
with `library.recall(check.root)` from the owner's journal. Omit `retain=True`
when local retention is unauthorized. After a correction, a
withdrawal or a change in local inputs, supply the prior review as
`previous` when checking the same pack. Use a fresh check for each action,
destination and output. The inspection view never recontacts a source.

When the application has already run an independent paired comparison,
pass the result returned by `record_comparison` as `trial`. The view links
to the matching earlier step. The application remains responsible for
showing that the comparison tests this pack. Optionally supply `usage` to
`record_composition` with cumulative run totals through the checkpoint.
Use [intelligence receipts](observatory-intelligence.md) for a consultation
or its economic assessment.

## Read the decision path

| Signal | Meaning |
| --- | --- |
| **Ready to test** | The screen passed at the recorded minimum. A minimum of zero allows a test proposal with no measured support. The host still has to authorize and fund a test. |
| **Permitted** | The requested use passed the rights check. Check the exact output under **Inspect review**. This establishes neither publication nor deployment. |
| **Incomplete**, **Conflict** or **Refuted** | Inspect missing checks, omitted meaning, contradictions and counterexamples. A positive result can fail a recipient's current conditions. |
| **Denied** or **Stale** | Inspect the blocked members and their dependencies. A changed permission or correction can also affect descendants. |

Expand a member to see its representation, status, measurement basis,
observed outcome and numbered dependencies. A workload match on an ordinary
observation verifies the same contract. A supported graph separately
checks the encoded conditions. Neither establishes future benefit. Numbers refer to positions in this pack. A single owner can supply several members. A measured finding may have no
computational claim. A supported computational claim may have no measured
outcome.

An evidence group connects measurements by shared observations or
ancestry. A chain of overlaps still counts once. Supporting groups count
the distinct, usable positive groups behind the best-supported claim and
its declared equivalents. Different groups alone cannot establish
independent replication. Unmeasured members have group zero in JSON.

## Verify a checkpoint

[Check the export](observatory.md#check-a-download) against an independently
saved file hash or the source history. Then match the selected decision
event to the owner's retained review and the same approved caption.

```python
def check_projection(event, original, trial=None):
    verify_composition(
        event["evidence"], original, panel=panel,
        comparison_root=digest(trial) if trial is not None else None,
    )
```

Verify the comparison separately with `verify_comparison`. Recheck rights
and current inputs before acting. Historical hashes cannot authorize a
later use.

The checkpoint includes member commitments, dependency links, aggregate
counts and decision codes. It omits identities of the parties, purposes,
destinations, raw observations, grant records and free-form reasons.
Captions, hashes and relationships can still identify related work.
Review them before sharing.
