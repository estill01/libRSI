# Does a fixed job setting still earn its cost?

The [original comparison](results.md) showed that per-batch advice could
erase the value of using `max` in place of sorting. This check uses the
[new fixed-job interface](../../../../examples/freight_job.py) on fresh
synthetic shipments. It tests the application path and decision rules on
the same family, with no new claim about transfer.

Freeze the collector and plan before the main run. Development used
separate inputs starting at 90,000,000 and the collector's preview offsets.
The preview approved a fixed setting versus sorting, refused a duplicated
setting and held against an independent `max` operation.

Run one resident process per interpreter, in order, with the same checkout
and CPython 3.12.14, 3.13.5 and 3.14.10. Each executes three independently
authorized jobs. Rotate the first comparator by interpreter. Each job
starts with a different set of synthetic shipments numbered from
60,000,000 plus 100,000 times the interpreter index plus 1,000 times the
job position (both zero-based). Each observes the same kind of already
loaded module, then targets the invoice maximum. Each has 12 profile
calls, 12 new examples, ten new SQL answers and at most 132 calls in the
original comparison. Use the same rates as the [first study](protocol.md)
and 240,000 future uses. Hold when observation, qualification or inclusive
impact fails. Do not substitute another trial.

1. With only sorting available, review the one-pass setting against
   sorting. The limit is 144 calls on 24 new consignments.
2. If the direct setting is already available, the handoff must stop
   before a duplicate follow-up. Keep all original costs. This tests
   duplicate detection when the host learns of an option late. A host
   that already trusts it before the original study could skip both.
3. If a separate direct implementation exists, include it alongside
   sorting. The limit is 216 follow-up calls. Keep the result even if
   direct selection wins or the evidence is inconclusive.

A versioned fixed job does not resolve a setting for each input. Check
zero such lookups and replay the exact retained observations, controls
and costs. Record the wall clock from observation through original trial,
then through preparation, comparison and receipt verification. Check
the inclusive bill again with the entire job duration, including local
accounting and handoff. Exclude process launch, imports, output and
deployment. These are elapsed times on a single host. The lower net is a
projection under the registered horizon and price. Report all nine jobs,
including any early holds. No deployment is authorized.

To repeat from this revision with project dependencies installed, use
fresh output paths. The collector imports the checkout explicitly.

```sh
f=docs/implementation/audit/freight
work=$(mktemp -d)
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
"$PY312" -IB "$f/fixed.py" --collect "$work/3.12.14.json"
"$PY313" -IB "$f/fixed.py" --collect "$work/3.13.5.json"
"$PY314" -IB "$f/fixed.py" --collect "$work/3.14.10.json"
"$PY312" -IB "$f/fixed.py" --pack "$work"
```
