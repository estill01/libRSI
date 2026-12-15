# When the stockroom learned a rule and kept the old one

[Registered design](protocol.md) · [Application](../../../../examples/stockroom/compare.py) ·
[Receipt and per-store differences](stockroom.json) ·
[Reconstruction checks](../../../../tests/test_stockroom_receipt.py)

**The search chose to build an inventory index at four requested items.
The recommendation stayed with scanning.** On mixed orders the learned rule
looked attractive against the incumbent. It did not establish enough value
against a fixed switch at three items. On a second panel weighted toward
single-item orders, it also failed to establish savings against the incumbent.

## What the engine did

The host registered one existing inventory method via `prepare_operation`,
supplied an objective of minimizing measured operation time, and required
exact answers against SQLite. The host owned the input data and restricted
settings to scan, index or five cutoffs. The two activity windows each had
36 orders. The host authorized a local comparison of up to 2,700 calls.
There was no model call and no authorization to deploy.

The two-window screen priced a 10-second investigation assuming half the
registered call time was recoverable over 360,000 future orders. The lower
of its two projected net gains was 9.37 seconds. These were estimates
against the incumbent. The timing used for screening came from host
traffic instrumentation. The native comparison also includes the operation
adapter. Neither this forecast nor the qualification outcome established
the value of the learned cutoff against a cheaper rule.

Grid search used six development stores to choose a cutoff. It saved
72.43 µs per request on average against the scan on six new qualification
stores. All six favored the challenger. The final review opened another
24 stores. A store contributed six orders to one panel. The engine
rotated arm order in verification and used the median of three timings
per order and setting. Results below weight stores equally. Positive
effects favor the proposed switch at four items.

| Fresh orders, 12 stores each | Comparator | Mean saved per order, µs | Adjusted interval, µs | Winning stores | Lower net seconds at 100,000 uses |
| --- | --- | ---: | --- | ---: | ---: |
| Mixed | Scan | 82.55 | 61.09 to 104.01 | 12 | +4.088 |
| Mixed | Always index | 5.83 | −0.44 to 12.10 | 11 | −2.065 |
| Mixed | Fixed switch at three | 0.95 | −3.79 to 5.69 | 8 | −2.400 |
| Small orders | Scan | 5.51 | −1.78 to 12.80 | 11 | −2.199 |
| Small orders | Always index | 13.77 | 11.45 to 16.09 | 12 | −0.876 |
| Small orders | Fixed switch at three | 3.22 | 0.16 to 6.27 | 10 | −2.005 |

The paired Student intervals split the 5% error allowance across six
contrasts. The last column applies each lower limit to 100,000 orders and
deducts the full host clock, once in each scenario. It is a projection.
The required lower net passed in one of six contrasts. The fixed switch
at three was also cheaper than both unconditional policies on average on
both verification panels. A future application should price that direct
choice first.

## What was paid and protected

The host generated 288 independent-reference answers over 48 stores.
There were 72 traffic observations, then 756 development, 216 qualification
and 1,728 verification calls. All measured responses agreed with SQLite.
The proposed setting scanned all 144 protected single-item verification
calls, representing 48 orders timed three times each. An
always-index control indexed them all. Correctness covers these inputs.
A latency guarantee for individual protected requests would require its
own threshold and evidence.

| Host clock | Seconds |
| --- | ---: |
| Generate cases and compute SQLite witnesses | 0.1461 |
| Observe two windows | 0.0085 |
| Prepare and compare opportunities | 0.0166 |
| Run the investigation and check advice | 1.8498 |
| **Total** | **2.0210** |

The native invoice through measurement was 1.7880 seconds. Native usage
through completion was 1.8207 seconds. Both are part of the host clock.
The measured lookup bodies accounted for 0.0906 seconds across all 2,700
calls. The remaining time includes transport, instrumentation, interpreter
and framework costs. A single run cannot attribute the remainder to one
component. Preparation, checking and dispatch overhead matter when the
underlying application runs in microseconds.
The [subsequent operation check comparison](check-cost.md) investigates
one of these costs on a separate fixture.

With the host clock, mixed orders need at least 33,085 uses to pass against
scan alone. The weakest lower net remained negative at every scheduled
horizon. It was −2.025 seconds at 1,000 uses, −2.400 at 100,000, and
−5.809 at 1,000,000. One extra microsecond of overhead per order takes
another 0.001, 0.1 and 1 second respectively. Increasing volume can magnify
uncertainty about a per-order loss. It cannot establish an unobserved
positive margin.

## Reproduce or verify

Design committed at [8c91d37](https://github.com/estill01/libRSI/commit/8c91d3711967635037b60eef6843ec03eae887cc).
The one study run used an isolated Git archive of
[1623e96](https://github.com/estill01/libRSI/commit/1623e960bd347cf3135c13a53ebfaac37d7b2a8f)
on Python 3.12.14 and SQLite 3.53.1. From a checkout with dependencies
installed, run `python -B -m examples.stockroom.compare` for a new local
timing. Expect the timing, digests and possibly the decision to vary.
Do not relabel a rerun on these stores as a new independent test.

For the recorded run use the two checks below. The first file verifies
the archived digests, reconstructs all 288 ordered reference answers
using counters independently of SQLite, reconciles dispatch and native
usage, and recomputes intervals, prices and break-even volumes from the
stored paired differences. The second exercises registration on other
stores and confirms that a withheld grant and changed version do not
trigger a comparison.

```sh
python -IB -m pytest -q -p no:cacheprovider \
  tests/test_stockroom_receipt.py tests/test_stockroom_opportunities.py
```

Generated stores, one local machine and this synchronous adapter limit
the evidence. Reconciliation verifies stored measurements and calculations.
It cannot authenticate the original clock, establish effects on customer
traffic or demonstrate a universal best cutoff.
