# L13 · Does learning which source to consult repay its cost?

**Only against some alternatives in this synthetic study.** Across 48
matched tasks, automatic selection saved 2,416,200 microUSD over keeping
the direct incumbent. A fixed local worker saved 3,755,360. The selector
would still trail that worker by 53,360 if development were free.
These results do not estimate field value or the performance of a live model.

[Protocol](protocol.md) · [Inputs](design-v1.json) · [Proposal](model-v1.json) · [Ledger](ledger-v1.jsonl) · [Summary](summary-v1.json) · [Independent arithmetic](verify.py)

## Matched decisions

The [design](design-v1.json) was committed at `6a7c271` before model
collection or scoring. The optional interface yielded no valid answer.
Revision `a86b766` fixed the declared **model stand-in** at 560, 640
and 680 forwarded requests. Its quote is hypothetical. The other controls
use actual in-process interfaces on synthetic inputs. Delegation uses a
bounded local worker and a queue, with no remote provider. Retrieval
recreates the [original product](../transfer/pins-v1.json) under local
authority and checks its nominal conditions, without performing a purchase.
Computation tests a tariff graph on a conditional premise. Each source
can suggest a cutoff. Only the host runs the independent quality check.

Net totals in microUSD include setup, implementation overhead, failed
attempts, verification, delay and any breach charge. The two windows
contain the same 24 families. Losses count tasks with negative net after
the allocated development bill. Missed gain uses the best *observed*
fixed choice or stopping on each task. That hindsight total was 4,968,220.

| Strategy | First window | Later window | Both | Losses | Missed gain |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local search | 1,535,480 | 1,412,600 | 2,948,080 | 28 | 2,020,140 |
| Model stand-in | 1,844,360 | 872,320 | 2,716,680 | 20 | 2,251,540 |
| Computation | 2,167,080 | 1,284,760 | 3,451,840 | 23 | 1,516,380 |
| Retrieval | 1,320,000 | 894,800 | 2,214,800 | 32 | 2,753,420 |
| Delegation | 2,119,820 | 1,635,540 | 3,755,360 | 14 | 1,212,860 |
| Automatic | 1,723,020 | 693,180 | 2,416,200 | 24 | 2,552,020 |

Automatic selection used computation 26 times, the stand-in eight times
and local search twice. It stopped 12 times. The four development
families per hint made the cheaper graph route look reliable at low
and high difficulty. At the middle hint the stand-in had no observed
spread. The learned rule chose neither retrieval nor delegation. It
held eight proposals at verification, then two more failed on the outcome
panel. For example, at `assessment/570/7` the graph suggested 560.
Verification scores were 972, 957 and 962. One outcome scored 949,
below the 950 floor. With the breach penalty this cost 61,800 before
the training share. All arms kept the original direct alternative.

The 60 development records cost 1,257,000 in cash and 28,800 in delay.
The selector's net before that bill was 3,702,000. No development gains
or later outcomes were used to offset that bill or refit the selector.
The following differences are **automatic minus comparator** in
microUSD per task, after training. Paired resampling keeps the two
windows together. The ranges describe variation over designed families,
with no claim of population coverage.

| Comparator | Mean | 2.5% | 97.5% |
| --- | ---: | ---: | ---: |
| Local search | −11,080.83 | −31,915.83 | 11,529.17 |
| Model stand-in | −6,260.00 | −22,112.50 | 19,257.50 |
| Computation | −21,575.83 | −32,927.50 | −9,360.83 |
| Retrieval | 4,195.83 | −13,791.67 | 22,975.00 |
| Delegation | −27,899.17 | −50,507.50 | 2,870.83 |
| Stop | 50,337.50 | 17,205.83 | 86,929.17 |

## Reproduce

Use the two environments from the [installed replay](../transfer/README.md),
which pin the subject wheel at `40dd9c5`. Run from the repository root
with `work` pointing to the directory holding those environments.
The standard-library reader alone needs only Python 3.12 and this folder.

```bash
set -eu
dir=docs/implementation/operations/intelligence/strategies
for role in producer recipient; do
  "$work/$role/bin/python" -IB "$dir/study.py" > "$work/$role.jsonl"
  cmp "$dir/ledger-v1.jsonl" "$work/$role.jsonl"
done
python -ISB "$dir/verify.py" > "$work/summary.json"
cmp "$dir/summary-v1.json" "$work/summary.json"
```

The [study](study.py) reopens the development store before deciding.
Rows record the selected route, offer forecasts, restrictions, receipt
and training roots, probe mistakes, evaluation counts, verification and
outcome scores, economic components and disposition. An evaluation is one
cutoff check on a probe or graph, one nominal retrieval check or one table
lookup. These units have different costs. The worker checks all 48
cutoff and probe pairs per job. Only accepted implementations incur the
128-use overhead, even if they later fail. Time is a synthetic charge.
Both installations reproduced the 348-line file with SHA-256
`a431940cf5141eaa7813fa06ada4ac23799b6c66203c0f29a20df4fb0562cc4a`.
The separate reader derives every row and both receipt types from the
pinned inputs before recomputing the summary. The protected panels are
public and deterministic. Independent blinding remains external.

For a separately registered experiment, `python -IB proposal.py prompt`
emits the exact synthetic request from this directory. An approved host
may submit it through its own authenticated model interface and pipe one
JSON answer to `python -IB proposal.py project`. The projection proves
only the allowed shape and values. Keep model identity, provenance, cost
and approval with the operator. Never replace version 1 with a later reply.
