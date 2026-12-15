# What does it cost to use an inventory recommendation?

**Keep the existing method for now.** When scanning was the only alternative,
the learned rule paid for itself on a mixture of small and large orders if
the host resolved it once and used a fixed conditional. With a simple direct
rule available, no path passed the [registered decision](protocol.md) on any
of the five workloads. The trial left the original scan active.

This is a local experiment on generated stores, with a real Python application,
SQLite reference answers and measured wall times. It describes
[deea5f9](../build-routing.md) on one Linux machine. Later changes to lookup
costs need fresh measurements.

## What the trial saw

Each interpreter profiled 18 requests, collected 36 more and ran 432 calls.
Eight development and four qualification stores each supplied orders of 1, 8
and 72 items. The trial chose the index for 8 through 72 items. A final eight
stores confirmed a mean gain over scanning, although at least one individual
request lost time on each interpreter.

CPython | In-trial saving per request, µs | 95% lower limit, µs | Worst reported request, µs | Billed time, s | First use repaying billed time
--- | ---: | ---: | ---: | ---: | ---:
3.12.14 | 203.7 | 190.6 | −2.6 | 1.546 | 8,109
3.13.5 | 213.2 | 205.8 | −24.8 | 1.498 | 7,278
3.14.10 | 166.0 | 156.7 | −2.9 | 1.360 | 8,681

The trial priced one second of lookup time at one second of investigation.
The eight group deltas determine this interval. The 24 requests supply the
volume check. Counting them as independent would overstate precision.

## What it cost to serve new orders

On 720 further stores, each of six methods ran six times per store. All
77,760 answers across the three interpreters passed the SQLite check. The
independent reconstruction regenerates the store inputs and checks the answer
commitments using a signed tally. The interpreters shared cases and a machine.

The mixed panel below uses requests of sizes 1, 8 and 72. Values are mean
microseconds per request over twelve block medians. The rule written by
hand indexes at five items or more. The fixed conditional and that rule
take the same branch on every request in this panel. Only the last two
paths repeatedly check the project. Batch timing includes case construction
and two checks per twelve orders. It excludes time waiting for a batch.

CPython | Scan | Index | Hand | Fixed conditional | Batch advice | Advice per call
--- | ---: | ---: | ---: | ---: | ---: | ---:
3.12.14 | 211.1 | 25.7 | 21.0 | 20.7 | 153.3 | 731.4
3.13.5 | 237.7 | 28.5 | 22.8 | 23.4 | 146.4 | 693.9
3.14.10 | 193.1 | 26.7 | 20.9 | 21.3 | 159.5 | 778.8

Use the paired lower limits after adjusting for all 135 contrasts. Each
column below after the clocks gives the first number of mixed requests
needed to pay the named cost against scanning alone.

CPython | Full investigation, s | Whole pilot, s | Fixed, investigation | Fixed, pilot | Batch, investigation | Batch, pilot
--- | ---: | ---: | ---: | ---: | ---: | ---:
3.12.14 | 1.865 | 8.372 | 10,647 | 47,802 | 41,860 | 187,952
3.13.5 | 1.807 | 8.396 | 8,651 | 40,190 | 21,048 | 97,787
3.14.10 | 1.646 | 8.230 | 9,792 | 48,947 | 55,472 | 277,284

At 50,000 requests, the fixed rule cleared the pilot cost against scanning
on all three versions, by 0.177 to 2.049 seconds at the adjusted lower
limits. Batch advice cleared investigation cost on two of three versions
and pilot cost on none. Advice on every call lost to scanning in all 12
mixed blocks on each interpreter, before charging investigation time.

Even the fixed conditional would need 424,140 to 550,094 mixed requests to
repay investigation time against indexing every order. No lower limit
supported a gain over the hand rule. On the changed mix of 1, 5, 16 and
96 items, it lost all twelve blocks to the hand rule on every interpreter,
by a mean 163–206 µs per request. The fallback was especially costly above
the measured upper bound. Testing the larger orders explicitly is safer
than extending the index to them on the strength of smaller orders.

The [complete table](results.csv) retains signed gains, simultaneous
intervals, wins, ties, losses, first uses and net lower bounds in seconds
at 50,000 requests. Positive favors the learned policy. Blank first-use
cells mean no finite repayment at the lower limit. Each cost column replaces
the previous cost. The pilot includes the investigation.

## Verify offline

Run from a full checkout with Python 3.12 or later. No installation, network,
model calls or experiments are needed for this reconciliation.

~~~sh
a=docs/implementation/audit/routing
python -IB "$a/analyze.py" --check
python -IB "$a/analyze.py"
~~~

The [raw record](../evidence/routing-deea5f9.json) includes all 18 original
files in losslessly recoverable form, environment versions, program digests
and installation checks. The additional history comparison replayed 212
recorded evaluations across eight development and 50 terminal schedules
per interpreter. It recovered the same two-rule order and result root.

To repeat collection follow the [isolated installation](../build-routing.md#local-replay)
then run `python -IB "$a/assemble.py" "$candidate"`. Retain the output with
its own build and measurements. The verifier targets the original study.
Timing and even the decision can change.

The native receipt records group differences, reference checks and a
commitment to underlying samples. It does not expose the individual
native call times. The verifier checks the reported worst request against
a necessary bound and cannot recover that minimum independently. All serving
durations are available. The simultaneous limits assume independent blocks
and reasonable Student approximations. Host drift, installation, memory,
queuing, ongoing monitoring and the work of adopting a change can affect
the decision. No production benefit or deployment approval follows.
