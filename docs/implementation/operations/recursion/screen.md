# Keep the bounded trial

The [registered screen](protocol.md) at
`283061d6a6b843e7bf42210299890ff1daa90eff` left enough room to
compare the policies on fresh streams. **It did not establish an
advantage for learning a search strategy.** No trial stream was opened
for this screen.

- On the first serving window, insertion at the least recent position
  led LRU and all alternatives by at least three hits on 21 jobs, LFU
  on 14, MRU on seven, clock and alternate admission on one apiece.
  Three policies cleared the four-job requirement.
- The two individually strongest historical actions tied the greedy
  pair for best direct value at 33.4375 points per job. Each differed
  from the proposed pair on **36 of 96 jobs**, counting unordered
  action sets. The required minimum was ten.
- An oracle choosing separately on each serving window grossed 39.09375
  hits per job. With two probes and the full acquisition, checking and
  proposal allowance spread over 168 uses, the smallest remaining upper
  bound against a direct policy was **5.2811 points per job** (4,621/875).
  This is above 0.25. It excludes clock prices for all policies and grants
  the oracle free hindsight, switches and monitoring. It holds only for
  this fixed development mix.

The [receipt](screen.json.gz) retains all 48 training and 96 screen
jobs with their measured outcomes and every proposal score. Its SHA-256
is `eb133478df88c6cabd0ad7c7379463f8f6f5fe61b16520bd1d2351efb12d8be7`.
One CPython 3.12.14 run on Linux x86-64 took 0.656982882 CPU seconds
and 0.657456173 elapsed before writing the receipt. It ran against a
clean archive of the registered revision. There were no retries or
excluded cases. The protocol was committed locally before measurement.
It was not externally timestamped by an independent registry.

To repeat the collection, use that archive and the project's Python
dependencies. From its root run the command below with a new destination.
Compare observations independently of the fresh clocks.

```sh
PYTHONPATH=src python -B docs/implementation/operations/recursion/cache_screen.py fresh.json.gz
```
