# Which improvement method did the investigation use?

[Ordinary investigations](../../../../src/librsi/autonomous/engine.py)
· [Nested selection](../../../../src/librsi/recursion.py)
· [Contextual comparisons](../../../../src/librsi/contextual.py)
· [Observer](../../../../src/librsi/observatory/_native_recursion.py)
· [Focused checks](../../../../tests/test_observe_recursion.py)

Run `librsi observe --watch /path/to/profile --read-only` against a trusted
directory containing `investigations.sqlite`. Open an investigation. Its
selector events describe **how to search**. The proposal events concern
**what to change in the target**. These decisions have separate gates and
can have opposite outcomes.

The same evidence is available to an agent with no HTTP dependency.

```python
from pathlib import Path
from librsi.observatory.native import Native

reader = Native(Path("my-profile"))
for item in reader.view()["journals"]:
    if item["kind"] != "investigation":
        continue
    view = reader.read(item["id"])
    decision = view["events"][-1]["evidence"]["decision"]
    method = decision["recursion"]
    print(method["source"], method["depth"], method["stop_reason"])
    print(method["usage"], method["controls"], method["repayment"])
    print(decision["reason"], decision["qualification"], decision["adopted"])
    print(view["usage"], view["next_step"])
```

## Read the evidence in order

1. **Starting policy.** `requested` says whether this investigation requested
   a recursive comparison. A fixed search, existing policy, earlier development
   history and a new study are distinct. A history reference alone cannot
   establish that a past result changed the decision. The first proposal's
   `strategy` identifies the recorded method that actually ran.
2. **Before spending.** If present, `preflight` describes the available
   allowance, projected support, creditable searches, net bounds and reasons
   for withholding a comparison. Eligibility can still lead to a decline.
   `forecast` records historical or explicit assumptions. Both concern
   possible future reuse. Missing comparisons are null. A measured tie is zero.
3. **Paid evidence.** For a nested study, read `levels` from child to parent.
   Depth one decides the method for the target. A positive result deeper
   down can still lead to rejection here. For a contextual study inspect
   development, independent qualification and confirmation. The effect
   at each gate compares against the incumbent. Each named control reports
   the finalist's gain over that alternative and, if evaluated, the lower
   bounds of later comparisons. `unchanged` means leaving the target alone.
   A fixed probe is identified by its commitment. A missing held-out number
   means the comparison has no available measurement at that gate.
4. **Net value.** `repayment`, when supplied, uses the weakest protected lower
   bound, assumed future usage and the paid study cost. It estimates whether
   reuse could recover the cost. It cannot establish that the assumed work
   occurred. For studies without those controls the net comparison stays
   unknown. Use a separate follow-up to measure realized value.
   [Comparative cache research](README.md) illustrates how much the choice
   of control matters.
5. **Scope of the decision.** A qualified selector runs for this investigation.
   `selected_changed` compares complete normalized policies, including
   histories and program descriptions. `initial_policy_root` and
   `selected_policy_root` identify these policies. The shorter `initial_root`
   and `selected_root` cover only the tunable knobs. Compare these with a
   previous `search-selector` component's `after_root`. Matching identities
   show compatible settings, without making a claim of causal improvement.
6. **Target and adoption.** Check the trial count and strategy list, the
   target qualification result, the adoption policy, `native_root` and
   `after_root`. A component may itself be the target even with
   `recursive=False`. Only registered `librsi.*` names appear in `component`.
   Adoption describes what the host reported at completion. Inspect later
   monitoring and rollback records separately before relying on current state.

## Reconcile the invoice

Use **only** `view["usage"]` for the investigation total. The last event owns
that same invoice. `recursion.usage` is the inclusive selector share. Nested
levels overlap and carry `additive=false`. The terminal result counts one
outer effect. A decline keeps its charges. A pending selector callback can
have a known authorization and an incomplete provider bill. The host must
reconcile it before continuing. The observer cannot issue a retry.

The focused checks use generated fixtures through ordinary `RSI.improve`
and verify these recorded outcomes.

| Example | Recorded result |
| --- | --- |
| Nested comparison | 26 evaluations inside 55 selector evaluations inside 61 total. Both levels decline. The target still qualifies. |
| Grid veto | A positive forecast precedes a measured tie with grid after 24 evaluations. Neither protected panel opens. |
| Random control | A 72-evaluation study qualifies with a projected net of 22 in host utility units. The target remains unadopted. |
| Interrupted dispatch | One spent evaluation survives reconciliation with an additional 0.25 USD and a closed comparison. |
| [Governed selector](../../../../examples/verified_selector.py) | 12 evaluations and 180 compute units support an adopted component. A fresh profile reader uses matching knobs for a different target, with SciPy and local proposals. |

## What the reader checks

The [ordinary read limits](../../../observatory-native.md) apply. This
projection checks journal and measurement digests, ledger ancestry and
nested costs, contextual panel seals and thresholds, study and quote roots,
target trials and adoption consistency. It never opens a new comparison,
reinvokes an evaluator or repeats host verification. Digest checks detect
inconsistencies. They cannot authenticate the original writer or establish
that the host chose independent cases.

Only fixed labels, digests and aggregate quantities are exposed. Digests
may be guessable, especially for small search spaces. Restrict access to
authorized viewers. The summary retains the outer twelve levels, up to
eight declared controls plus the unchanged baseline and ten preflight
entries per list. Truncation flags distinguish omitted detail from missing
work. An unfinished comparison can have no known depth, qualification or
adoption. The selected prefix never includes a later decision.
