# The choice of direct comparison changes the conclusion

**Try the simple ordering rules first on this workload.** The selector
study earned more than the default adaptive search on stable rankings.
It earned less than a two-probe search in every stable stream. A direct
rule using only the current request also earned more on average under
both stable and reversed ordering. No comparison cleared every control.

These are simulated catalog searches from the [512-use study](../../contextual-study.md).
The [secondary design](direct-controls.md) was committed at
[01cd25a](https://github.com/estill01/libRSI/tree/01cd25aafd205c29a65c2137bfd8a46b668fef2b)
before calculating alternative totals. The older headline finding was
already known. The added policies exploit a known feature of the simulator.
Treat these as sensitivity results on existing observations.

## Net value per use

The contextual procedure learns from history, screens proposals and
runs two independent checks before using a revision. Every decline still
pays its setup bill. Each group of 128 streams gets the same 512 tasks
per stream for every arm, with a fresh history in each stream. At matched
cap the direct methods may reinvest the saved setup allowance. At matched
depth every downstream search can make at most three calls. Negative
values indicate a loss relative to leaving the existing system alone.

| Policy | Stable, cap | Stable, depth | Reversed, cap | Reversed, depth |
| --- | ---: | ---: | ---: | ---: |
| Contextual | 1.901 | 1.831 | −0.652 | −0.610 |
| Default adaptive | 0.997 | 0.517 | 0.159 | 0.499 |
| Economics screen | 0.982 | 0.605 | 0.137 | 0.411 |
| Unchecked transfer | 3.990 | 4.083 | −1.591 | −1.501 |
| First options | 4.364 | 4.464 | −3.422 | −3.000 |
| First two only | 4.318 | 4.318 | −2.000 | −2.000 |
| Alternate ends | 2.896 | 3.318 | 1.980 | 1.733 |
| Follow stronger end | 3.380 | 3.318 | 2.709 | 2.802 |
| No change | 0 | 0 | 0 | 0 |

## What the differences mean

* **Stable, matched cap.** The decision to investigate a selector earned
  +0.904 units per use relative to adaptive search, adjusted interval
  [+0.411, +1.398]. It won 59 of 128 streams. Against trying options in
  order it lost 2.462 per use [−2.964, −1.961]. Trying just the first two
  also beat it in all 128 streams while spending 1,024 calls per stream.
  Much of the value was available from knowing where the catalog starts.
* **Reversal after qualification.** The old ordering then loses value.
  At matched cap, the contextual procedure lost 0.652 per use compared to
  making no change [−0.934, −0.370]. Trying the two ends first and following
  the better one beat the contextual procedure in all 128 streams. The
  signed difference was −3.361 [−3.650, −3.072]. This rule has no
  information about whether a reversal happened.
* **Depth and overhead.** The method that follows the stronger end also
  exceeded the contextual arm at matched depth on both panels. No budget
  or ordering supported a positive allowance for further implementation
  costs. The minimum simultaneous lower limits times 512 were −1,517 and
  −1,614 units on stable inputs, −1,869 and −1,900 on reversed inputs.
  These are lower bounds on the comparison with the strongest challenge.
  They do not estimate implementation costs.

This does not show that checking a revision lacks value. Unchecked
transfer had a larger loss under reversal. Direct knowledge of the
ordering is cheap in this domain. In another application the corresponding
control could be a good default, an existing ranking or a cheap probe.
Include its own discovery and running costs. Reuse only helps amortize
fixed expense. It cannot erase an ongoing disadvantage.

## Verification

Use the checkout with the locked Python dependencies. The first command
regenerates and compares the [block totals](evidence/direct-controls.json.gz)
and [full report](evidence/direct-controls.json). The second uses the
original generator to cross-check direct policy values and an independent
Student quantile implementation for all 32 contrasts.

~~~sh
python -IB docs/implementation/audit/direct_controls.py
python -B -m pytest -q tests/test_audit_direct_controls.py
~~~

The analysis used CPython 3.12.14. It reconciled 923,136 stored target
probes on 131,072 tasks, including shared prefixes, from 256 streams.
It also replayed setup outcome values using the recorded choices. A shared
prefix only needs one stored trace. Each arm still pays for all calls it
uses. Alternative responses were calculated from the same latent task
and availability draws. Selector training was not rerun.

Each action stores position, reward in thousandths and a failure bit.
A unit of reward is worth ten, so the reward in thousandths is gross
value in hundredths. Each call subtracts 100 hundredths. The compressed
block record stores gross and net totals and paired differences in those
integer units, along with SHA-256 commitments to each action sequence.
The uncompressed record SHA-256 is
`e0bd0d2dc4874ae78f306f2ea1fabbf0850a42dc36567c893bea0de3bfeaf303`.
The analysis uses two-sided Student intervals on paired stream means
adjusted for 32 contrasts. The original study used its own comparison
family, so its published intervals differ slightly. Real compute charges,
time, engineering work and the consequences of a bad action would need
to be measured in an application before using these results there.
