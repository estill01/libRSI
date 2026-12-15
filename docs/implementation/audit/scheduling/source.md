# Frozen source decision

The [source receipt](../evidence/dispatch-source-1a9b21a.json.gz) from
[1a9b21a](https://github.com/estill01/libRSI/tree/1a9b21a274bf73e35c7a864670bccdda0d9613c1/docs/implementation/audit/scheduling)
is fixed before evaluating any larger-case schedules. SHA-256 of the
compressed file is `e08b92d2bccd2490ca2086a36f429b6a85b3100532fc4f58bfa4a51c18f49ef8`.

The portfolio winner was `ready-steps` and `ready-fraction`. The highest
two individual methods were `ready-fraction` and `ready-tail`. Both
panels used ten fresh smaller problems. Numbers below show score changes
and two-sided lower limits, to two decimals. Six comparisons share 0.01.

Panel | Comparator | Mean | Adjusted lower
---|---|---:|---:
Qualification | Ordinary | +3.35 | −0.98
Qualification | Expert | +1.87 | −1.15
Qualification | Memory | −0.09 | −0.40
Confirmation | Ordinary | +2.07 | −1.64
Confirmation | Expert | +2.07 | −2.26
Confirmation | Memory | +0.24 | −0.81

**Keep ordinary search in the screened policy.** None of the six lower
limits cleared zero. Charge 300 schedules, 91 replay evaluations and the
full measured source time of 1.056745080 CPU seconds (1.084216450 elapsed
seconds). The [protocol](protocol.md) separately requires an offline
measurement of the frozen challenger. It cannot change this decision.

Run on the isolated Linux CPython 3.12.14 base installation of the
[identified wheel](../build-current.md) from a new private directory.
Use an absolute path to this directory as `study`. The receipt records
argument names relative to the working directory.

```sh
python -IB "$study/collect.py" source.json.gz
```

A new measurement changes the timer and hence the hash. Use the actual
source digest for the next stage. Preserve both phases together.
