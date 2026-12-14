# Reproduce an Exchange assessment

A recipient can reproduce a reported decision locally with the same release,
recipient profile, optional local evidence and assessment time. This includes
the publication state, supporting and adverse replications, their source
identities, the local baseline, horizon, measurement definitions, signed
operating changes and comparison costs. See the [eligibility rules](exchange.md).

```python
from librsi.exchange.portable.report import Report

# Snapshot only the records that this recipient is allowed to inspect.
report = Report(release=release, profile=profile, local=local, now=timestamp)
record = report.to_bytes()
reference = report.id

# Use a separately retained reference when an external copy must be pinned.
reproduced = Report.from_json(record, expected_id=reference)
decision = reproduced.assessment.decision
```

The sender and recipient use the same explicit v1 namespace. The default is
`librsi`. Pin another lowercase namespace at both ends only for a known
compatible contract. Never select the namespace based on untrusted content.
The process interface accepts a single local JSON object on standard input
and writes the complete reproduced object to standard output.

```sh
python -IB -m librsi.exchange.portable.report --expected-id "$REPORT_ID" < original.json > replay.json
```

The input limit is 1 MiB. The versioned object contains exactly
`schema_version`, `release`, `profile`, `local`, `now` and `assessment`.
Include the complete typed outputs of the native records. Use JSON null for
absent local observations. The clock uses integer UTC epoch seconds. Maintain
array order and distinguish booleans, integers and floating-point numbers,
including integral floats such as `20.0`. The identity is SHA-256 over the
compact, sorted UTF-8 encoding produced by `librsi.identity.canonical_json`.
The checker reconstructs all inputs, recomputes the assessment and compares
the complete canonical identities. A different version, an altered estimate,
a duplicate key or a missing field fails. Exit status 2 indicates refusal.

A successful replay can return `hold` or `incompatible`. A positive average
improvement can have negative net value after operating and test costs. An
incompatible baseline leaves projected net value unknown. A projection
cannot establish realized impact. An independent
[local comparison](exchange-recipient.md) and follow-up observations are
needed for that question.

## Trust boundary

The input can include private recipient facts. Keep both files on approved
storage. The command performs no network requests, writes no registry entries
and issues no grants. A matching identity shows that the current evaluator
reproduces a self-consistent historical snapshot. Check the sender, consent,
evidence quality, correction history and current release separately. Before
acting, evaluate again with fresh host observations and current policy.
