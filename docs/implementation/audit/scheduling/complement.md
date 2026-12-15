# Would a cheaper rule choose the same two probes?

**Yes, on the eight development jobs.** Start with the rule with the
highest individual mean, `ready-fraction`. Score each possible second
rule by what it adds to the first, keeping the fallback on every job.
The best addition is `ready-steps`. This takes 13 pair comparisons after
ranking the individual rules. The [original search](collect.py) over all
91 pairs selected the same two rules in reverse order.

For these frozen choices, **the gross score is identical on any job**
where both probes always run, their scores are independent of order and
the host takes the maximum including the same fallback. This equivalence
is algebraic. It says nothing about timing, policies that stop early,
or what a different development sample would select. No new panel is
needed to compare the quality of identical actions.

## One job accounted for the entire fitted gain

This [post hoc calculation](complement.py) uses the [source receipt](source.md).
Its only outcome data are the eight development schedules per rule.
The [original decision](README.md) stands.

Choice | Mean development score
---|---:
Leader alone or top two individual rules | 87.669770
Leader plus best addition | 87.744959
Best of all pairs | 87.744959
Best of all 14 scores separately on each job | 87.744959

Only `ta03` improved. Completion time fell from 1,428 to 1,418, adding
0.601510 points on that job and **0.075189** on average. Even knowing all
14 outcomes in advance would add no further quality on this table.
Omitting `ta03` makes the exhaustive search pick `ready-long` with
`ready-fraction` by the declared tie order. Recomputing both the ranking
and the exhaustive pair on seven jobs at a time gives zero gain over the
top two on every omitted job. These fits overlap and supply no independent
replications.

Against the leader alone, the [tariff](protocol.md) of 0.1 for a second
probe already exceeds the mean gain before setup or CPU. Against the
two-probe individual ranking, suppose the fitted gap repeated exactly
and recurring costs were equal. The 300 schedules, 91 cached comparisons
and recorded setup CPU cost 31.147745080 points. A strictly positive net
would need 415 uses with free history or 253 if the direct arm also paid
12.185113073 to gather and rank its own table. These hypothetical counts
are sensitive to the assumed gap. The new greedy rule has no measured
runtime or deployment bill.

## Before buying a new comparison

For any fixed two-probe search, compare the leader, the top two and the
best addition to the leader on development data. Check whether the
proposed policy can change either action or its cost. A better pair can
exclude the leader entirely, as a [small counterexample](../../../../tests/test_scheduling_complement.py)
shows. When distinct policies remain plausible, freeze the controls and
prices before collecting fresh independent histories and unseen jobs.
Include returned calls, reinvestment, failed attempts and the cost of
keeping the incumbent. Adjust for all planned comparisons.

Run from the repository root with Python 3.12 or later.

```sh
python -IS docs/implementation/audit/scheduling/complement.py
```

The checker pins the source hash and identifiers, reconstructs each
integer lower bound from the recorded score and completion time, checks
all 91 reported means and uses exact fractions for the analysis. JSON
shows fractions as strings. It uses aggregate setup charges, opens no
terminal archive and does not rerun dispatch or the [witness checks](verify.py).
