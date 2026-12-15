# Which missing prices can the lookup recover?

Run `librsi demo matching` or choose **Recover unmatched catalog entries** in the demo catalog.
Use `librsi demo --report DEMO_ID --json` to read the saved measurements again.
The demo does no external work. All invoices, supplier codes and scenario prices are generated locally.

## What decides the next experiment

The [sample host](../../../src/librsi/observatory/_matching.py) supplies a catalog, two
diagnostic probes and two possible remedies. Exact lookup accepts a code like `ITEM-005`.
The supplier preview translates development aliases to catalog IDs. The formatting probe
converts `item 005` to `ITEM-005`. Neither probe can become the selected replacement.
Each probe competes against exact lookup on the same 12 lines. The criterion is the
fraction of requested lines returning their original price to the cent.

The proposal callback offers a remedy only when its matched, feasible probe shows a
positive gain. It sees development evidence and has no branch keyed to the batch name.
[Discovery](../../../src/librsi/discovery/decisions.py) ranks those proposals using
their measured effects and the available allowance. Only one more trial fits the
three-round limit. Prices constrain feasibility. This exercise prioritizes accuracy.

* **Acquisition** requests a versioned reference to the full, local 48-entry supplier
  index under a specific `Inquiry` grant. It maps supplier codes to catalog IDs. It
  contains no price, score or case ID. An authorized trial can resolve previously
  unseen supplier codes through this reference. The preview remains development-only.
* **Implementation** uses the supplied normalization rule on new lines without
  acquiring the index.
* **Exhaustion** follows when neither probe helps. No proposal survives. The final
  recorded selection is the last probe, with no recommendation or closing comparison.

The host requires a gain of at least 30 percentage points. A trial, confirmation,
verification and closing audit each compare the selected lookup to the baseline.
Confirmation, verification and audit use disjoint codes withheld from development.
No language model proposes these rules. The host authorizes evaluation only.

## Measured results

Every panel starts with four correctly priced lines out of 12. The two middle
columns count correct development prices after each probe.

| Batch | Supplier preview | Formatting | Next trial | Closing correct | Lookups | Scenario dollars |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| Supplier codes | 10 | 6 | Supplier index | 10/12, supported | 144 | 2 |
| Formatting | 6 | 10 | Format cleanup | 10/12, supported | 144 | 0 |
| Damaged codes | 4 | 4 | None | No audit | 48 | 0 |
| Changed mix | 10 | 6 | Supplier index | 4/12, unsupported | 144 | 2 |

The last batch repeats the first through verification. Its closing panel replaces
the six supplier codes with formatting errors. The qualified lookup loses its entire
gain. In that finding, `decision.target_met` remains true and `decision.audit_supported`
is false. The demo holds the original rule in all four batches.

The historical [DSC-048 check](sessions.md) varies simulated measurements under a single
plan. Here the inputs themselves vary. The menu digest stays fixed and the plan
digests change. Compare `provenance.development` and `provenance.closing` across the
first and last findings. Inspect `decision.history`, `selected`, `alternatives` and
`invoice.by_stage` in each finding for the [same checked view](sessions.md) that
an ordinary application receives from its session journal.

Each lookup consumes one evaluation before it runs. The two paired probes use 48 even
with zero scenario dollars. A full follow-up adds 96. The local index reserves up to
three scenario dollars and settles two. The [demo](../../../src/librsi/observatory/_matching_demo.py)
records **480 of 576 lookups and 4 of 12 scenario dollars** with zero actual fees and
zero model calls. Bookkeeping, elapsed time and CPU use are outside this meter.
Probe summaries are published after the corresponding session. Their cumulative usage
includes all work in that session. An interruption during measurement records settled
work, the pending minimum and the inclusive reservation separately.

## Recount an audit independently

The demo recounts the prices returned by both arms against the intact invoices outside
the session scorer. It checks both counts, the denominator and the target against the
journal before publishing. These checks share generated ground truth. The four panels
are finite censuses, with deliberate reuse between batches. They cannot establish
performance on another catalog.

Supervised demos remove scratch profiles after recording their aggregate findings.
For a source-level check, the following runs just the changed mix in a fresh directory.
It reconstructs the price of each closing line directly from its ordinal and leaves
the profile available to `librsi observe --watch`. The sample host is an internal
fixture. Applications provide their own registration through the public Sessions API.

```python
from pathlib import Path
from tempfile import mkdtemp

from librsi.observatory._matching import Catalog
from librsi.sessions import Request, Sessions

profile = Path(mkdtemp(prefix="catalog-check-"))
catalog = Catalog("shift", lambda: None)
with Sessions(profile, catalog.registration(), clock=lambda: 2) as sessions:
    plan = sessions.plan(Request())
    report = sessions.start("matching", Request(expected_plan=plan["root"]))
    bill = sessions.replay("matching")["invoice"]

original = {f"line-{n}": 100 + (n * 73) % 1409 for n in range(37, 49)}
counts = {
    arm: sum(prices[line] == cents for line, cents in original.items())
    for arm, prices in catalog.audit.items()
}
assert counts == {"exact": 4, "aliases": 4}
assert report["target_met"] and not report["audit_supported"]
assert bill["complete"] and bill["spent"] == {"evaluations": 144, "dollars": 2}
print(profile, counts)
```

Run `python -m pytest -q tests/test_observe_matching.py` to exercise the full comparison.
The [focused checks](../../../tests/test_observe_matching.py) exchange the input lines
under the same label, alter a returned price, cancel during a dispatched comparison
and reopen saved evidence without running the host again.
