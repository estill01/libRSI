# When does a qualified change pay for the investigation?

Three applications used [the same public tuner](tuning.md). Each supplied
an independent correctness check, separate development and qualification
data, and a final workload the tuner never saw. The study protocols and
comparators were fixed before collecting final outcomes. All three changes
qualified on their local objectives. **Only one scenario supported considering
a switch after charging the investigation.**

Application | What survived qualification | What happened on fresh inputs | Operating decision
--- | --- | --- | ---
[SQLite ticket queue](sqlite-application.md) | A partial index on pending items | It cut VM work by 568,302 callbacks on 12 read-heavy databases. Investigation alone used 889,264. The same index increased work on all 12 write-heavy databases. | Hold on both panels against both the default and a strong composite index.
[Checkpoint recovery](batching-application.md) | Persist after every 32 records | It saved bytes on all 24 ordinary tenants and lost on 20 of 24 with frequent interruptions. | Consider only at the longer ordinary horizon. At 2,048 streams, projected net savings were 2.41 million bytes, with an approximate 97.5% interval of 1.38 to 3.43 million. Hold after a shift or for one stream.
[Source distribution](artifact-application.md) | Bzip2 level 9 | It shrank a balanced cycle of 27 real source files by 7.23% but enlarged 12 files. The receiver also did more work. | Hold in all 18 registered combinations of link speed, volume and mix against three fixed policies.

## What these results support

* Record what an independently chosen local configuration can already
  achieve. The queue index saved just 10,774 callbacks on ordinary inputs
  against the strong composite comparator. Crediting all 568,302 callbacks
  to the search overstates its incremental value.
* Include every loss and charge for failed and unsafe settings. A useful
  interval for checkpointing depends on both the reuse horizon and the
  interruption rate. Monitoring the interruption rate is a condition of
  applying the estimate to future traffic.
* A smaller representation can still take longer to deliver. Express
  encoding, transfer, receiving and verification costs in a common unit
  before comparing designs. State which costs are observed and which
  depend on a hypothetical operating model.
* Count independent groups. Multiple runs on the same file, alternative
  bandwidth assumptions and overlapping horizons do not add independent
  replicates. Avoid pooling effects measured in incompatible units.

The studies exercise real SQLite, recovery and compression implementations.
The queue and recovery workloads are generated. The compression corpus is
one public project and its transfer scenarios are modeled. The experiments
do not include live customers, operator time, release risk, network variability
or production monitoring costs. A local hold means the measured case did
not clear its stated decision rule. It makes no claim about untested cases.

## Recheck the retained results

From a checkout with the development dependencies installed, re-evaluate
the archived measurements without any tuner calls. Each check follows a
different path from the code that produced the reported decision.

```sh
python -m pytest -q \
  tests/test_tuning_sqlite.py::test_archived_sq1_replays_every_python_answer_and_reconciles_qualification_and_net_decisions \
  tests/test_tuning_batching.py::test_registered_checkpoint_receipts_match_prefix_costs_and_decisions \
  tests/test_tuning_artifacts.py::test_archived_ar1_reconciles_every_charge_shift_and_conditional_decision
```

The checks reconcile 148 SQLite executions, 192 recovery receipts and
810 compression operations. They cannot authenticate the original clock,
machine or volume assumptions. Follow each study link for its acquisition
protocol, archive, exposure boundaries and limitations.
