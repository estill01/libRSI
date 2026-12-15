# When paying to compare two opportunities helped

On the ordinary workload, a small pilot found **49.65 MB more projected
savings** than the initial forecast. A fixed choice of full traces still
beat the pilot by its entire 2.08 MB cost. With more short answers the
initial forecast already chose well. On the short horizon the pilot
recommended no change and still cost 4.73 MB, including profiling.

These are projections from closed SQLite file lengths on the
[registered local workloads](pilot-protocol.md). The comparison used
the [61d6206 wheel](build-pilot.md) on CPython 3.12.14 with SQLite 3.53.1.
The profiles and independent panels were measured once. Future volumes
are assumptions. No deployed settings, latency improvements, billing
effects or general advantage of recursion follow from the results.

## Projected net file savings

The table uses decimal MB rounded to three places. Both direct choices
include the same initial profile. A hold pays for work already performed.
Doing nothing from the outset is free. The best of the two direct rules
is known only after observing both.

Scenario | Forecast | Pilot | Always answers | Always traces | Do nothing
---|---:|---:|---:|---:|---:
Ordinary | 19.362 | 69.016 | 19.362 | 71.097 | 0
More answers | 68.157 | 66.077 | 68.157 | 47.743 | 0
Short horizon | −2.650 | −4.735 | −4.668 | 0.104 | 0
One period | −2.662 | −2.662 | −6.799 | −7.627 | 0

Scenario | Pilot minus forecast | Minus answers | Minus traces | Minus best direct | Minus no action
---|---:|---:|---:|---:|---:
Ordinary | 49.654 | 49.654 | −2.081 | −2.081 | 69.016
More answers | −2.081 | −2.081 | 18.334 | −2.081 | 66.077
Short horizon | −2.085 | −0.067 | −4.839 | −4.839 | −4.735
One period | 0 | 4.137 | 4.964 | 4.137 | −2.662

The first two profiles differ enough to change which direct choice
pays best. Recommending traces universally would lose 18.33 MB against
the pilot in the second. The [previous workload](runtime-results.md)
already suggested trying traces, so this remains an important benchmark.
Do not pool the four scenarios or use them to tune a new threshold.

## What was paid for

In the first two scenarios the pilot estimated a lower limit of 4,096
bytes per answer and 49,152 per trace from four independent orders per
type. After both quotes and the main comparison it chose traces for
the ordinary scenario and answers for the second. These were still
exploratory decisions.

With 40 periods, four pilot traces saved 49,152, 49,152, 53,248 and
49,152 bytes. The paired lower limit was 45,899.23. Even before the
initial profile, 160 uses at that rate fell 995,579 bytes short of
the planning cost. The pilot held. The independent evaluation found
a small positive projection for a direct trace trial. At one period,
the ceiling ruled out both pilots before the first call.

Scenario | Schema and profile | Actual pilots | Answer trial | Trace trial | Independent panel
---|---:|---:|---:|---:|---:
Ordinary | 2,658,304 | 2,080,768 | 4,194,304 | 5,160,960 | 12,488,704
More answers | 6,283,264 | 2,080,768 | 4,202,496 | 5,160,960 | 12,488,704
Short horizon | 2,650,112 | 2,084,864 | 4,202,496 | 5,165,056 | 12,476,416
One period | 2,662,400 | 0 | 4,202,496 | 5,160,960 | 12,484,608

Each value is in bytes. Each main trial includes 24 calls and six
additional pairs. The pilot used 16 calls or zero. All eight trials
qualified without changing the active configuration. Independent
authorization paid for the control comparisons. Each policy pays for
only its own choice, plus its own setup and exploratory measurements.
No total pilot or main volume exceeded its quote. The independent
panel never entered a decision or a policy's bill.

## Operating panel

Each entry compares 24 fresh matched orders. All files passed the host
integrity and restoration checks. Each pair had the same state and
payload digests. The two larger compressed answers were orders 406 and
423 in the short-horizon scenario.

Scenario | Type | Wins / ties / losses | Plain bytes | Compressed bytes | Mean reduction
---|---|---:|---:|---:|---:
Ordinary | Answers | 24 / 0 / 0 | 2,850,816 | 2,752,512 | 4,096
Ordinary | Traces | 24 / 0 / 0 | 4,034,560 | 2,850,816 | 49,322.67
More answers | Answers | 24 / 0 / 0 | 2,850,816 | 2,752,512 | 4,096
More answers | Traces | 24 / 0 / 0 | 4,034,560 | 2,850,816 | 49,322.67
Short horizon | Answers | 22 / 0 / 2 | 2,834,432 | 2,752,512 | 3,413.33
Short horizon | Traces | 24 / 0 / 0 | 4,038,656 | 2,850,816 | 49,493.33
One period | Answers | 24 / 0 / 0 | 2,850,816 | 2,752,512 | 4,096
One period | Traces | 24 / 0 / 0 | 4,030,464 | 2,850,816 | 49,152

Multiply the unrounded mean by the profile count and assumed periods.
Subtract the relevant files in the previous table. For a hold, use zero
operating savings. The amount of data processed during research is a
chosen opportunity cost. A user who immediately deletes trial databases
might instead care most about processor and I/O time.

## Verify

With Python 3.12 or newer run
`python -ISB docs/implementation/audit/review_pilot.py`.
The [reader](review_pilot.py) checks the [pinned observations](evidence/pilot-61d6206.json.gz)
without importing the library. It regenerates the order digests, checks
every recorded file and its position, independently derives paired
bounds and checks the choices, costs and projections. It cannot reopen
deleted databases or reconstruct each payload from its digest alone.

To collect a separate series, first follow the [build instructions](build-pilot.md).
Use an unused output file. Keep observations separate from the frozen record.

~~~sh
"$tree/routing/venv312/bin/python" -IB "$a/pilot_observe.py" "$tree" "$scratch/pilot.json"
~~~
