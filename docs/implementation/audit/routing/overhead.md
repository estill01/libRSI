# What does a fresh source check cost in use?

This is a new protocol. The [earlier measurements](README.md) stay attached
to `deea5f9`. On that wheel, checking the project on every request often
cost more than doing the original work. The new code caches a successful
content screen for exact path, rules and content matches within a project.
It still enumerates files, checks eligibility, reads and hashes every byte.
Among other changes, the new wheel also strengthens evidence handling.
This comparison estimates the difference between two complete builds on
one small application. It cannot isolate the contribution of one commit.

## Setup and stopping rules

Compare `deea5f9` and the first reviewed wheel built with this protocol
and the [collector](overhead.py). Use separate Linux base environments
on CPython 3.12.14, 3.13.5 and 3.14.10, in order. Use a single thread for
numerical libraries. Run once per build and interpreter from matching
clean exports of [stockroom](../../../../examples/stockroom/run.py).
Check wheel, installed code, source bytes, package versions, host code,
previous [serving procedure](collect.py) and project contents. Record
the revision, archive and installed wheel. Never put private project
contents in the results.

Start two long-lived worker processes per interpreter, with at most one
active at a time. Run one `routed()` study in each, before any serving
observations. Reuse the **design and development sample** of the earlier
[protocol](protocol.md) to reproduce its learned choice, including all
its costs. This is no further evidence for the search. Require 432 calls
plus profiling and capture, three repeats, correct responses, a qualified
index on lengths 8 through 72 and an unchanged scan incumbent for a
matched comparison. Preserve other outcomes and report them as unmatched.
Never rerun an interpreter to improve the decision or timing.

### E-27 · Installed serving comparison

Use 12 independent blocks per mix and 12 fresh stores per block. Each
store has one request. Use the earlier `record` procedure with panel
20 for lengths 1, 8 and 72, and 21 for 1, 5, 16 and 96. This covers
stores 8880–9167. The builds and interpreters see identical requests.
Alternate the first build on successive blocks. Reverse the starting
order on the second interpreter. Time the six serving paths in balanced
rotations. Count all 62,208 answers across six installations if all
trials match. Check every answer against SQLite and both commitments
against a separate calculation. Require the signaled method to agree
with the fixed rule for individual and batch resolution on every order.

For each arm and block take the median of six elapsed times divided by
twelve. Compare **excess time over applying the same rule directly**.
For each advisory mode subtract the new excess from the old excess.
A positive contrast means a smaller overhead. Also compare all three
implementations of the new policy against scan, index and an independent
rule indexing from five items with no upper bound. A positive contrast
means the policy is faster. Include choice, case construction where
required, actual execution and answer assembly in those timings.

Use two-sided paired Student intervals on 12 block differences, with
Bonferroni adjustment across 66 contrasts (12 overhead and 54 direct,
family error 0.05). Retain this divisor even if a build differs. Report
wins, losses and ties. Do not merge interpreters as independent samples.
Use the lower bound per request at 50,000 requests less the study's full
host clock for a conservative estimate. Require positive net against
**each** control for a favorable result on a mix. This is an operating
comparison including investigation. The next check adds the later
verification cost. No extrapolation to queue latency, larger projects,
cold start, concurrent writers or fleet traffic.

### E-28 · Can the application itself check the recommendation?

On the new build use the original qualified trial once with
`prepare_followup(..., mode="batch", retain_measurements=True)`.
Do this after the comparison without using any measured times to plan it.
Each case has a fresh SQLite answer. Use 12 independent stores per panel,
starting at 10000 for the ordinary mix and 10012 for the changed mix.
Each store submits one ready batch of 12 new orders cycling the same
lengths as above. For order `i` numbered from zero, draw 96 item codes
from 0 through 107 using a single stream seeded by `100000 + store`.
Set the first code to `i` before truncation to prevent duplicate orders.
The group key continues to come from the registered store argument.

Measure the original scan, fixed indexing, the rule at five, and actual
batch lookup plus execution on every case. Rotate paths in the public
API. Each path has three timed repeats, for 3,456 calls per interpreter
and 72 batch lookups. Compare per-order medians within store, then pair
the 12 store means. Do not treat 144 requests per panel as 144 independent
groups. Retain all costs, evidence, metric rows, settings counts, guards
and reasons, including holds. Verify the exported bundle without running
the application. Preserve its root independently.

Inherit 50,000 uses and the value of one second saved per second spent.
Include the full host time of `routed()` and charge preparation of new
data, answers and controls separately. The native decision additionally
charges the follow-up through final measurement and controls the six
comparisons within this user session. Also compute a stricter external
result with the complete measured host cost through report verification
and two-sided Bonferroni intervals over 18 contrasts across all three
interpreters. Each panel is a separate possible future. Require all
comparisons and correctness checks to pass before claiming a benefit.
The costs of the **separate E-27 experiment**, interpreter startup,
installation and ongoing monitoring are outside this user's scenario.
No result authorizes deployment.
