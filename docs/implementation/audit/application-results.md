# A useful change can lose under a different request mix

The index earned a recommendation for large stock queries. **Keep scanning
when one policy must also handle single-item requests.** In a separate study
with fresh stores, every small query slowed down on each interpreter. The
framework withheld the change even though every large query got faster.
Nothing was deployed. The digit example recommended vectorized distance
evaluation. It includes the cost of converting the request to a NumPy array.

[Protocol](application-scope.md) · [Build](build-current.md) ·
[Recorded outputs](evidence/applications-c5d2660.json) ·
[Independent recalculation](application_costs.py)

## Measurements

These are paired microseconds **saved per request**, rounded to one decimal,
with Student intervals. Each panel has eight stores or eight queries.
The independent program tests use 95% intervals. The two panels in the
combined inventory decision each use 97.5% intervals. Positive rows had
eight wins and negative rows had eight losses. No output checks failed.

Program and verification panel | Python 3.12.14 | Python 3.13.5 | Python 3.14.10
--- | ---: | ---: | ---:
Stockroom, bulk only | 559.6 [546.7, 572.4] | 596.6 [568.1, 625.1] | 462.4 [457.5, 467.4]
Combined study, bulk | 555.7 [533.8, 577.7] | 608.2 [552.9, 663.5] | 459.5 [449.3, 469.7]
Combined study, single item | −18.0 [−18.9, −17.0] | −22.6 [−28.1, −17.2] | −19.1 [−20.1, −18.2]
UCI digit search | 97.1 [93.2, 100.9] | 124.6 [107.1, 142.1] | 111.9 [95.6, 128.3]

Each run used all 120, 168 or 132 calls respectively. Independent SQLite
queries and a scalar Euclidean-distance witness supplied the reference
answers. Single-item requests failed the request-mix check, lower-bound
test and net projection. A route based on order size would require its
own study on fresh stores. These observations do not identify the best
threshold. A current user with different hardware or request sizes needs
local confirmation.

## How many uses would cover the time spent?

Each cell shows the first use count that clears the paid measurement time,
then the count with the complete time inside `main` through trial return.
Both use the same lower bound on seconds saved. The host clock **replaces**
the internal charge. Adding the two would double count experimentation.

Panel | Python 3.12 | Python 3.13 | Python 3.14
--- | ---: | ---: | ---:
Bulk only | 1,414 → 1,704 | 1,446 → 1,728 | 1,764 → 2,102
Combined, bulk | 1,700 → 2,061 | 1,833 → 2,186 | 1,918 → 2,327
Combined, single item | Never | Never | Never
Digit search | 3,908 → 25,242 | 4,126 → 22,453 | 3,057 → 24,858

For example, on 3.12 the digit study charged 0.364 s through measurement,
while the outside timer measured 2.354 s including 1.958 s for preparation.
At the assumed 200,000 searches the projected lower margin including the
host clock is 16.30 s. The observed trials do not establish demand or
realized savings. Clocks exclude earlier imports, installation and ongoing
maintenance. There was one run per interpreter on the same Linux machine
and the input sets are reused across interpreters. Do not pool the rows
as evidence from separate sites.

## Check and repeat

~~~sh
python -IS docs/implementation/audit/application_costs.py
~~~

The checker verifies both receipt hashes and normalized stdout, matches the
wheel and Python versions, independently integrates the Student density for
each design, checks paired deltas, signs and request counts, then recomputes
the charges, projections and reasons for withholding. It cannot attest to the
physical timer or sensor. Replaying the arithmetic requires no package imports.

For a new observation, follow [the local build](build-current.md). Point
`PYTHON312`, `PYTHON313` and `PYTHON314` at the specified interpreters
if they are not discoverable by uv. Use the populated offline cache,
including locked binary wheels. From the review checkout run

~~~sh
sh docs/implementation/audit/measure_apps.sh "$candidate"
~~~

The [runner](measure_apps.sh) creates one locked base environment per
interpreter under `$candidate/applications`. It checks all 366 installed
files against the wheel, verifies package consistency, imports ten
backends, exercises local registry and recommendation recovery, then runs
the examples in order. Keep all JSON outputs. Timings and therefore
decisions may vary. A replay is a separate observation.
