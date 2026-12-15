# SQLite ticket queues under a write surge

## Frozen protocol SQ1

Will an index selected on read-heavy workloads repay tuning over twelve
fresh customer databases? What happens if writes dominate instead? This is
a finite, offline application study using Python's `sqlite3` and synthetic
ticket data. It grants no deployment authority. Freeze this protocol before
running the registered cases. Record any failure or deviation with the results.

### Workload and controls

Use a new in-memory SQLite connection for every layout and database.
Load 192 tickets, build the selected index, then apply two committed batches
of inserts and updates. After each batch fetch the first five open tickets
for each requested tenant, ordered by descending priority, descending update
time and ascending ticket ID. Return the ID, priority, update time and subject.
All layouts have the same integer primary key. Compare these fixed choices.

| Name | Secondary index |
| --- | --- |
| `none` | None, the existing default |
| `tenant` | Tenant |
| `tenant_state` | Tenant and open flag |
| `queue` | Tenant, open flag and all three ordering keys |
| `pending` | Tenant and all three ordering keys, restricted to open tickets |

For ordinary databases each batch inserts eight rows, updates eight rows and
serves 24 reads. For write-heavy databases each batch inserts 128 rows and
updates 128 rows. Serve only the five mandatory reads in the write-heavy
regime. The first batch reads tenant 0, whose eight highest ranked tickets
tie across the cutoff, and tenant 6, whose only ticket just closed. The
second reads tenant 6 after reopening, tenant 7 with only closed tickets and
absent tenant 8. Other traffic goes to tenants 0 through 5. Draw tenant 0
with probability 0.25 in even groups and 0.80 in odd groups, with the rest
uniformly divided across tenants 1 through 5. The same database inputs and
queries apply to all layouts.

### Allocation and decision

The unit is one database. Use one `Case` per group. Seed Python's `Random`
from the full SHA-256 integer of UTF-8 `SQ1/{stage}/{i}` with decimal indices
starting at zero. Use four `development` groups and four `qualification`
groups, both ordinary. Reserve twelve new `ordinary` groups and twelve new
`write_heavy` groups exclusively for the final evaluation. Development
fixtures must use separate labels.

Run `librsi.tuning.tune` once with the four challengers in table order,
the grid strategy and `none` as the function default. Minimize total work
with a minimum improvement of one callback and the native 95% paired
qualification rule. Require zero answer or state mismatches and at most
32 database pages of 4,096 bytes per case. Independently replay mutations
in a Python dictionary, filter and sort each requested queue in Python and
compare every returned row in order, including ties and empty results.
Check every column of the final table. Freeze the returned configuration
before any final execution. If the tuner abstains, keep `none` and its full
tuning bill.

Evaluate all five layouts on both final panels outside the tuner, rotating
layout order by group index. Report wins, ties, losses, worst group and total
work saved against both `none` and the preselected strong `queue` index.
Also give the cheapest feasible fixed layout in hindsight as a diagnostic.
Keep panels separate. A panel supports a benefit over a comparator only
when the tuner qualified a change, every hard guard passed, no individual
database used more work than that comparator, and aggregate savings remain
positive after tuning. Otherwise hold. Report skewed groups separately and
retain every loss. A missing arm, query error or broken reference invalidates
the matched result. No retries to improve the result, extra cases or
post-evaluation changes to the recommendation.

### Accounting

Count progress-handler callbacks at interval one from the first connection
setup SQL through the final state scan, query plan inspection and page
checks. Record load, index build, writes, reads and audit work separately.
Include transactions. Disable the statement cache. Record Python and
SQLite versions. Callback counts are specific to the SQLite build and
include any instrumented statement preparation. They do not measure disk
I/O or predict wall-clock latency.

For each twelve-database deployment alternative sum the comparator work
minus the chosen work and subtract every tuning callback once, including
the default, rejected alternatives and qualification. Charge even a failed
search. Report the entire five-layout audit cost separately. Never add
the two deployment alternatives. Record native tuning usage, wall time
and process CPU time for tuning and each panel. The timings include Python
validation and orchestration. They are secondary measurements and carry
no conversion into SQLite operations. No providers, network services or
customer data are involved.
