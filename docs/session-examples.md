# Improvement sessions you can run offline

Run these commands from a source checkout in a fresh CPython 3.12–3.14 virtual
environment. The scripts load the installed package and write durable sessions
to separate directories. They use no provider credentials and make no purchases.

```sh
python -m pip install .
python -I examples/session_support.py --directory support-study --summary
python -I examples/session_support.py --accuracy --directory accuracy-study --summary
python -I examples/session_support.py --combined --directory combined-study --summary
python -I examples/session_math.py --directory math-study --summary
```

For a self-contained check, run the following command from this same source
tree. It starts seven fresh profiles in temporary directories and checks the
raw public reports independently of the example summaries. The check verifies
both approval and decline across restarts, reconciles the invoices, compares
the held-out metrics with exact fixture counts and reruns the solver on the
specified identity and counterexample. The report contains version identities
and checkpoints for reproducibility. The temporary profiles are discarded.

```sh
python -I tools/qualify_sessions.py --output outcomes.json
python -I tools/qualify_sessions.py --check outcomes.json
```

The second command checks for drift with the same installation. Use the same
solver versions when comparing certificate identities. No example changes a
deployed service.

Omit `--summary` to see the complete report, including the per-round
assessments, constraints, audit, recommendation and receipts. Repeating the same
start in the same directory reads the existing result. Use fresh directories
for independent experiments. The [interfaces guide](session-interfaces.md)
shows how to preview a plan and use the same registered simulators through a
service.

## Improve survey responses while protecting tail latency

> Here is my support agent, ticket history and a $100 limit. Improve customer satisfaction without increasing response latency.

The [support adapter](../examples/session_support.py) registers the ticket
history, a versioned evaluator, two measurement definitions and a single
allowed change. The router can read the ticket text. Its initial dictionary
recognizes *invoice*, *parcel* and *password*. The alternate dictionary adds
*charge*, *shipment* and *login*. Only the evaluator sees the expected
destination and the simulated customer's reaction.

Each stage uses a distinct finite panel of 20 simulated customers. Each
customer submits one ticket and answers a fresh survey about the response to
that ticket. The simulator accounts for routing, wait time and customers who
remain dissatisfied even with a correct route. It measures time from arrival
through the last response byte on a simulated single worker receiving two
requests per second. The latency constraint forbids an increase in the
nearest-rank 95th percentile.

The simulated survey record binds the panel, ticket, executed configuration,
response time and answer. Replaying a baseline survey against a new dictionary
or a survey from another panel fails validation. This catches wiring mistakes
inside the trusted simulator. A digest cannot authenticate an external provider.
Individual tickets and survey records stay out of the public report.

| Independent final audit | Initial dictionary | Expanded dictionary |
| --- | ---: | ---: |
| Positive surveys | 7/20 (35%) | 16/20 (80%) |
| p95 response time | 204 ms | 169 ms |

The session recommends `dictionary_depth=1`. The original depth of 0 remains
active. Development costs $4, independent confirmation and verification cost
$3 each, and the final audit costs $3. The session ends after the one allowed
challenger, with $13 spent and $87 unused. The host sets each price in
simulated USD for the entire stage across both configurations. The service
clock and the speedup from the expanded index are also simulator assumptions.
In the summary, `lower` and `upper` bound improvement in the favorable direction.
For latency, a 35 ms reduction gives a positive gain of 35 ms.

These are exact counts for the full simulated panels. They establish no effect
on live customers. A real service needs independently observed outcomes under
the candidate, defensible handling of unanswered surveys, representative load
and an appropriate [sampling and uncertainty model](session-metrics.md).
Historical answers alone cannot tell how customers would respond to a changed
system. The simulator can pass its own audit, but the session report's
`live_claim` stays false. A host can [bind an independent survey
source](session-interfaces.md#verify-an-independent-service-audit) to test a
live outcome. Supplying `live_claim=True` in evaluator metadata fails the
measurement and retains its bill.

To see what happens when the change is slower or satisfaction cannot be
observed, run these controls.

```sh
python -I examples/session_support.py --slow-tail --directory tail-study --summary
python -I examples/session_support.py --without-surveys --directory missing-study --summary
```

* With `--slow-tail`, two slow replies raise p95 to 289 ms even as mean
  latency falls. The development comparison rejects the change after $4.
* With `--without-surveys`, the planner asks for a satisfaction measurement
  before opening a session or spending money.
* An eight-customer test in the checkout's `tests/test_autonomy_acceptance.py`
  explicitly permits automatic adoption and
  evaluates an additional escalation-only challenger. It interrupts the
  process after publication and after a later latency regression triggers
  rollback. Reopening the session recovers one publication and one rollback,
  with $20 charged through adoption and $3 for monitoring. The original
  dictionary is active again.

## Reach the accuracy target, then decide whether to spend more

> Increase accuracy by at least 10% relative to the current system. Keep improving while the gains are worthwhile. When further progress becomes small, show what changed, how far we might get and what another round would cost. Wait for my decision.

The second registration scores correct routes over 50 distinct simulated
tickets per panel. An abstention counts as an error. A 10% relative improvement
on 40/50 requires 44/50. The first round confirms that result at $10. The
second dictionary expansion adds *receipt*, *courier* and *signin*, bringing
accuracy to 45/50. Six more attempts add no correct routes. The independent
audit confirms **80% to 90%**, a gain of 10 percentage points or 12.5% relative.
The complete panels make these finite-population results exact.

The [spending policy](session-policies.md) treats the target as a milestone.
It asks for review when two consecutive upper estimates fall below a useful
gain of 0.3 percentage points per $10. The estimates after rounds seven and
eight are about 0.216 and 0.136 points. These forecasts use development
observations for this search method and workload. The physically possible
maximum of 100% accuracy supplies a bound. There is no reliable ceiling
estimate.

The session pauses with depth 2 recommended and depth 0 active. Eight
$10 rounds plus a $3 audit leave $17 of the original $100. Silence buys
nothing. The $10 option needs $13 of authority for a round and a fresh audit.
The $25 option would require $28 and is unfunded.

After reviewing the report, the following Python code authorizes one more
round in the same directory. It uses the installed package and imports the
adapter from the checkout.

```python
from examples.session_support import registration
from librsi.sessions import Sessions

with Sessions("accuracy-study", registration(accuracy=True)) as sessions:
    report = sessions.report("accuracy")
    if report["status"] == "paused":
        approval = ("accuracy", report["checkpoint"], "one-more", 13)
        updated = sessions.resume(*approval)
        assert sessions.resume(*approval) == updated
        print(updated["spent"], updated["remaining"], updated["recommended"])
```

The extra round retains depth 2, with $96 spent and $4 remaining. To decline
instead, use amount `0` in the original decision. A decline ends further work
and preserves the recommendation. Reusing an approval ID with a different
amount or authorizing a stale checkpoint fails.

## Combine both requests in one submission

`--combined` joins the two quoted requests with a space. The host registers
all three measurements on the same 50-ticket panels as the accuracy exercise.
The host also supplies the priority order for choosing among feasible
alternatives. It ranks positive survey rate first and routing accuracy second.
The target requires both improved satisfaction and a relative accuracy gain
of at least 10%. The latency constraint remains strict.

| Independent final audit | Depth 0 | Depth 2 |
| --- | ---: | ---: |
| Positive surveys | 36/50 (72%) | 41/50 (82%) |
| Correct routes | 40/50 (80%) | 45/50 (90%) |
| p95 response time | 204 ms | 169 ms |

The first round reaches the target at $10. The session continues until review,
with $83 spent and depth 2 recommended. Here the 0.3 percentage point
threshold per $10 applies to **satisfaction**. The 28 percentage points
between 72% and 100% set the physical bound on improvement. The forecast
does not establish an attainable ceiling. The checkout's example tests in `tests/test_session_examples.py`
also replace survey answers with stale or altered responses and verify that
the failed confirmation remains on the invoice without a recommendation.

## Reduce arithmetic operations under an exact constraint

The [math adapter](../examples/session_math.py) uses the same session
controller with a typed objective. It asks for fewer arithmetic operators
while preserving the value of `x*x + 2*x + 1` for every real `x`. The search
allows addition, subtraction, multiplication and bounded nonnegative integer
powers. Each operator, including a power, costs one in this expression model.

1. Fit a polynomial of degree at most two from the original expression at
   integers −4 through 4. On restart, the adapter reconstructs the same fit
   using only those development inputs.
2. Ask Z3 for a real input where the two expressions differ. An unsatisfiable
   query verifies the identity. The adapter checks the proof before accepting
   the replacement procedure.
3. Check integers 5 through 10 and −10 through −5 in separate panels. The
   final audit executes both procedures at all **64** integers from 11 through
   74. Every result matches.

The recommendation is `(x + 1)**2`, reducing the count from **four to two**.
The run spends 1,642 of 24,576 compute units. These units account for
metered work. A lower expression count alone says nothing about runtime.
The summary includes the exact domain, solver versions, assumptions,
certificate and procedure references. There are no additional input
assumptions beyond the real arithmetic domain.
To reconstruct the executable from the audit in a fresh process, run the
following from the checkout.

```python
from examples.session_math import registration
from librsi.sessions import Sessions
from librsi.symbolic import Expression, verify

with Sessions("math-study", registration()) as sessions:
    evidence = sessions.report("quadratic")["audit"]["evidence"]
proof = verify(Expression(evidence["original"]), Expression(evidence["expression"]))
assert proof.record.root == evidence["certificate"]
replacement = proof.replacement()
assert replacement.root == evidence["procedure"]
```

Adding the product of all nine factors `(x - i)` for training integers `i`
gives a useful negative control. It matches every training point, then yields
362,916 instead of 36 at 5. To see Z3's counterexample, run the following.

```sh
python -I examples/session_math.py --negative-control --directory math-check --summary
```

The failed rewrite stops during development. The tests also force a timeout
and an unknown solver result. All three outcomes block substitution.

The real-number proof has a precise limit. At the binary64 value one step
from −1 toward zero the two evaluations differ. The executable checks reject
overflow at `1e308` and reject infinity for both expressions. A floating-point
deployment needs its own error contract. See the [symbolic guide](symbolic.md)
for the proof and replacement APIs.
