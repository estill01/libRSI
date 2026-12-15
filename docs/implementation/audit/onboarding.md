# Try both ways to start

After [installing the reviewed wheel](build-activation.md) in a fresh virtual
environment, use this command from the corresponding review checkout.

~~~sh
python -IB docs/implementation/audit/onboarding.py
~~~

The [checker](onboarding.py) runs only the two reviewed guide examples
from this checkout, in temporary files. Use trusted sources. It checks the
build receipt, 393 installed package files and both guide hashes first.
It needs no external model, worker or registry. It prints JSON. No project
or deployment is changed.

## What to look for

- **Discovery** starts with [a module and a workload](../../tuning-modules.md).
  The CLI maps the call from `orders:replay` to `orders:highest` before
  importing that module. The guide then authorizes one replay for profiling
  and a separate one for collection. The timing trial covers four development
  and two qualification groups. Two settings and three repeats cost at most
  36 calls. A rejection keeps `sort`. A qualification suggests `scan`.
  The checker compares the resulting setting with a direct maximum on
  three more inputs, including a tie and negative numbers.
- **Explicit optimization** starts with [a compression objective](../../tuning.md)
  and a rule requiring exact decoding. The four levels on six development
  groups and the two final arms on four new groups cost at most 32 calls.
  Three additional payloads must round-trip using the suggested level.
- The JSON `charged` field describes each trial. CLI inspection, both
  replays, the extra correctness probes and integration time are separate.
  Calling `run()` again on the completed trial returns the original object.
  Its `available` flag is false because no new execution can start.
  Both functions keep their original keyword defaults regardless of advice.

## Observed on Linux

[One complete run per base installation](evidence/guides-b28c087.json)
used the development wheel at `b28c087`. All three spent 36 and 32 trial
compute units respectively, with no model calls, tokens or monetary charges.

CPython | Timing decision | Explicit decision | Unchanged defaults
---|---|---|---
3.12.14 | Reject, keep sort | Recommend level 6 | Sort and level 0
3.13.5 | Recommend scan | Recommend level 6 | Sort and level 0
3.14.10 | Recommend scan | Recommend level 6 | Sort and level 0

**Do not infer a Python version effect.** The decision on the two fresh
timing groups varied even on the same interpreter during preparation.
An early manual check incorrectly expected the trial to remain available
after completion. The first checker also compared an immutable sequence
to a plain list. Both checks stopped in the observer and were corrected
before collecting this table. These examples demonstrate how advice and
a refusal reach the caller. Neither the single timing runs nor the
repetitive compression inputs establish performance on a new application.
