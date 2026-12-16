# Five passes in one ordinary application

[Learning](../learning.md) · [Work graph](../graph.html#C22) · [Producer and checks](retained.py) · [Boundary tests](../../../../tests/test_observe_large_learning.py)

In a development environment with a local libRSI installation, run

```sh
python -IB docs/implementation/operations/performance/retained.py
```

The check creates a temporary uncompressed LocalLearningStore. Each of five
passes derives alternatives from two fresh observations, compares on two
further cases and requests evaluation only. No provider, worker or UI is
needed. The same account and strategy stay in use, with a different offset
target in each pass. This tests continued inspection. It makes no claim about adaptation quality.

| Pass number | Runtime bytes after commit | Selected stages |
| ---: | ---: | ---: |
| 1 | 16,814,080 | 13 |
| 2 | 33,705,984 | 13 |
| 3 | 50,798,592 | 13 |
| 4 | 67,850,240 | 13 |
| 5 | 84,922,368 | 13 |

At [05aa1f4](https://github.com/estill01/libRSI/tree/05aa1f4), crossing
67,108,864 bytes in the fourth pass put the database outside the reader's
scope. The five-pass catalog was empty and reported the journal unavailable.
With the larger indexed runtime bound, the same directory yielded five
passes and 20 runtime histories. A second run with the script above checked
all five result roots, dispositions and resulting strategy roots against
the original returns. It opened the newest and oldest again in a fresh
observer and checked that first steps excluded later results. All 143
source files retained their content hashes and modification times.

The 1 GiB outer bound applies to runtime SQLite files with the owned
schema. Beyond 64 MiB the reader checks that schema before indexing and
disables temporary automatic indexes. Other journal types keep their
existing limit. Selected serialized records and artifacts share a 64 MiB
allowance per pass, charging the larger of each stored and expanded
length. The SQLite work, value size, timeline, directory and input limits
still apply. A database below 1 GiB can exceed a different bound. This
run qualifies one 81 MiB profile. It does not establish latency, throughput
or successful inspection near the ceiling.
