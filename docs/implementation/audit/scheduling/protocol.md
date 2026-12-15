# Can changing the search order improve larger scheduling problems?

Freeze this design before evaluating any of the 50 terminal schedules.
This is a new, bounded E2E-009 experiment using the [installed public
candidate](../build-current.md). It asks if searching over two-probe
portfolios improves ordinary search after paying for the decision. It
does not reopen or change the prior [selector results](../recursion-results.md).

## Population and split

Use the public [job shop collection](../../../benchmarks/discovery/inputs/README.md)
already in the repository. Its authorship, data and prior small-instance
studies are known. The previous Discovery adapter accepted at most 480
operations. Freeze the entire **larger** complement for terminal work,
without using solution times or past candidate rankings to pick cases.
Keep ten instances in each of five groups. Report SWV11–20 (50 × 10),
TA41–50 (30 × 20), TA51–60 (50 × 15), TA61–70 (50 × 20) and TA71–80
(100 × 20), and all 50 together.

Order within both size classes by SHA-256 of UTF-8 `selector-1/` followed
by the original case ID. From the smaller class take eight for development,
ten for qualification and ten for confirmation. Disallow repeated pairs of
operation durations and machine routes. These are public benchmark cases,
with related generators. They are new to this selector procedure. They
cannot establish what will transfer to independent physical plants.

## Intervention

Minimize the completion time of the last job, with no machine overlap or
job precedence violations. A schedule is represented by a sequence of job
indices in dispatch order. Start each next operation at the first time the
job and machine are both free. Require exact replay, coverage of every
operation and agreement with the published lower bound as an inequality.
The score is `100 × published lower bound / completion time`. Every arm
keeps the ordinary earliest-start, shortest-operation schedule as a fallback.
A tie earns zero gain.

The [collector](collect.py) implements seven priority rules under two
dispatch modes. The ready mode considers all operations with the earliest
start. The conflict mode takes the resource of the earliest finishing
operation and considers operations on it that could start before that
finish. Rank by duration, remaining work, remaining count, waiting time,
remaining tail, duration as a fraction of remaining work, or next-resource
load. The collector fixes direction and ties. No method sees a terminal
outcome, future job or lower bound to make a dispatch choice.

1. The inner libRSI search tries all 14 rules once on each development
   problem. The outer libRSI grid search evaluates all 91 unordered
   two-rule portfolios against that table. Maximize the mean of the best
   feasible score in each row, with fallback. Keep the first maximizing
   pair in the declared order. This improves a search policy through
   another search. It changes the proposal order available to a two-call
   investigation. It does not modify the native adaptive portfolio's code.
2. Also freeze the top two individual methods by mean score with fallback,
   breaking ties by declared order. This direct memory rule uses the same
   observations without optimizing complementarity. Give it free access
   to that history as a demanding control. Account separately for what
   would change if a host had to acquire the eight development rows.
3. On each fresh panel, evaluate the frozen pair against ordinary adaptive
   search, the memory rule and a conventional expert pair using most work
   remaining under both dispatch modes. Give all four methods two probes.
   Require positive paired lower limits on each of the six quality
   differences, with two-sided Student tests sharing 0.01. Run both panels
   even if the first comparison fails. Never tune again.
4. Save and identify this result by hash before running the larger jobs.
   The **screened** policy retains ordinary search after any failed gate.
   The **challenger** is the frozen proposal evaluated offline regardless
   of gate outcome. Its result cannot overrule the screen. This second
   question distinguishes what was proposed from what a cautious adopter
   would actually have used.
5. For each terminal job run the two methods plus the direct controls.
   Use a common seed from the first eight hexadecimal digits of SHA-256
   of the UTF-8 job name. Order arms by SHA-256 of `arm/JOB/ARM`. Reuse
   one measured result where an arm is identical by definition. Keep the
   schedule and invoice for every probe, including losses and ties.

## Costs and alternative uses of the same resources

Source measurement requires 8 × 15 + 20 × 9 = **300** schedule calls.
That includes 28 baseline schedules, 112 development probes and 160 fresh
probes. Charge all 91 cached portfolio evaluations separately. Terminal
measurement requires 32 calls on each of 50 jobs, including the shared
baseline and arms for both horizons. An incomplete pilot, infeasible
schedule, changed input, changed accounting or missing case invalidates
the comparison. Keep rejected attempts. A failure cannot justify a
different seed or a substitute case.

At 50 uses the learner pays six setup schedules per job plus two target
probes. At an **illustrative** 300 uses the learner pays one plus two.
The second setting assumes the same mix on future jobs. It uses measured
three-probe controls on the same 50 jobs, with no additional independent
replications. Compare each policy with seven alternatives.

- Ordinary adaptive search at two probes.
- Adaptive search reinvesting the setup allowance at eight or three probes.
- A deeper expert portfolio at the same eight or three probes, ordered by
  most work, remaining count, remaining tail and next-resource load, with
  conflict mode first in each pair.
- One conflict-mode most-work probe, the two-probe expert, and the two
  highest-ranked historical rules. Each returns unused calls.
- No change, with zero incremental work and value.

Value one point on the quality scale at one unit. Charge 0.1 unit per
checked schedule, 0.001 per cached portfolio comparison, plus one unit per
measured CPU second. These are declared values for two distinct resources,
a per-check allowance and computation. They are assumptions, not market
prices. Charge the full source CPU clock from corpus loading through gate
decision, including research controls. Charge each search through schedule
checking and trial reconciliation. The terminal baseline and common
corpus loading are shared by all policies. Record them outside incremental
effects. Exclude earlier imports, installation, research archive writing,
independent post-study rechecks, human engineering, deployment and support.
For stress, triple all rates and use the larger of the arm's CPU and
elapsed time, including its amortized setup. Price gains only once.

## Decision

Use [assess_reuse](../../../reuse.md) in [estimate.py](estimate.py) with
one terminal job per paired observation. Allocate the common source bill
at the frozen horizon before comparing jobs. The pilot's `jobs=1` denotes
the size of an observation after this allocation. No independent redraw
of the shared source stage is implied. Evaluate two policies × two horizons
× six subsets × seven contrasts. Use two-sided paired Student intervals
with Bonferroni allocation of 0.04 across all 168 comparisons. Count each
job once per contrast. Include signed differences and all costs, even if
a control was guaranteed to retain the same choice.

For a conditional economic advantage require every adjusted lower limit
and every stress mean above zero for that setting. A broad claim across
sizes also requires all five groups. A favorable challenger outcome alone
does not qualify the screened policy. The finite observed means remain
descriptive. Intervals assume independent representative job differences
conditional on one source run and may be unreliable within small or
related benchmark families. Do not combine groups as independent sites
or claim production effects.

Run the source and terminal phases in a new local directory using
CPython 3.12.14 and the wheel at `c5d2660`. The [checks on invented
jobs](../../../../tests/test_audit_dispatch.py) exercise accounting and
fallback before the research run. The terminal program must receive
the source result and its digest. Record the commit used and keep both
receipts for independent schedule and statistical verification.
