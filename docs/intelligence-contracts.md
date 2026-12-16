# A transport for optional advice

A host can use a local function or supply a transport to another process.
Each call passes a single UTF-8 JSON object in each direction. The receiver
gets a projection chosen by the caller. It receives no callback, approval
token, live budget object or automatic copy of an investigation.

Use [outside requests](intelligence-opportunities.md) for the reverse
direction, when a third party wants an application to consider new work.

## Try the wire format

```python
from librsi.identity import digest
from librsi.intelligence.contracts import Question, Reply, adapter

question = Question(
    operation=digest(["example", 1]),
    stage="reflection",
    contract="cache-review/v1",
    sources=("reviewer:v3",),
    terms=digest({"currency": "USD", "limit": 0}),
    fields={"misses": [5, 8]},
    maximum={"cost_usd": 0},
    expires_at=2_000_000_000,
)


def reflect(q):
    previous, current = q.fields["misses"]
    return Reply(
        request_root=q.root,
        status="answered",
        content={
            "summary": "Compare the two windows",
            "observations": [f"Misses changed from {previous} to {current}."],
            "open_questions": ["Did the workload change?"],
        },
        actual={"cost_usd": 0},
        expires_at=q.expires_at,
    )


reply = Reply.from_json(adapter(reflect)(question.encode()))
reply.validate(question)
print(reply.content["open_questions"][0])
```

This exercises encoding and content checks only. The adapter does no
authentication, accounting, expiry check against a clock or experiment.
A digest binds an object to its bytes under the stated encoding. It does
not identify who sent those bytes.

## Implement another endpoint

Use exactly the following members. No member is optional. Bound request
and response bodies before buffering them. Each message has a maximum
of 262,144 bytes. Reject duplicate object keys, non-finite numbers, nesting
beyond 48 levels in payloads and more than 32,768 total payload entries.
The Python decoder checks both input and normalized lengths.

| Question field | Meaning |
| --- | --- |
| `schema` | `librsi.intelligence.question/v1` |
| `operation` | Caller-supplied SHA-256 operation identity. Treat duplicate sends as the same physical work. Refuse a changed body under a previous operation. |
| `stage`, `contract` | Purpose and owner-selected, versioned content contract. |
| `sources` | Ordered, nonempty sequence of distinct public source revisions. |
| `terms` | SHA-256 of the terms the owner reviewed independently. |
| `fields` | Approved input fields only. Approval includes their nested content. |
| `maximum` | Nonnegative meters. Require explicit `cost_usd`, including zero. Optional meters are integer `model_calls`, `tokens`, `evaluations` and numeric `compute_units`. |
| `expires_at` | Exclusive UTC deadline in positive integer Unix seconds up to 2⁵³−1. |

| Reply field | Meaning |
| --- | --- |
| `schema` | `librsi.intelligence.reply/v1` |
| `request_root` | Lowercase SHA-256 of the canonical question, including its schema. |
| `status` | `answered`, `abstained`, `denied` or `unavailable`. |
| `content` | Nonempty object for an answer, empty object otherwise. |
| `actual` | Report all meters in the ceiling exactly once, even for a refusal. |
| `expires_at` | The same deadline or an earlier exclusive expiry. |

Use compact UTF-8 JSON with recursively sorted keys, Unicode characters
retained and no trailing newline. Preserve integer and floating-point
representations as in `librsi.identity.canonical_json`. When using another
encoder, hash the exact canonical request bytes sent by `Question.encode()`.
Names use ASCII letters or digits for the first character and may then
include `._:/+-` up to 128 characters in total. Sources and top-level
fields have a limit of 64 names each. Identities use lowercase SHA-256 hex.

## Distinguish the work being requested

[Structured reasoning](providers.md) already defines proposal validators
for `intake-routing`, `goal-operationalization`, `problem-decomposition`,
`hypothesis-generation`, `experiment-design`, `intervention-generation`,
`explanation`, `reflection` and `approach-revision`. The same validators
apply here. A host can require additional checks.

The other advisory stages require an explicit local validator for the
chosen content contract. They cover `understanding`, `opportunity`,
`retrieval`, `adaptation`, `representation`, `verification`,
`causal-investigation`, `strategy-selection`, `recursive-improvement`,
`research`, `replication` and `contribution`. A stage name confers no
special permission. Check a claim against the original evidence, perform
release checks before reuse, and apply local economics and permissions
separately. A provider's research report alone cannot change those rules.
