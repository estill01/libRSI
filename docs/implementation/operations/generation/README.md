# When a local model could not supply a usable routing depth

A separate [worker reservation study](typed-results.md) later measured two
valid proposals from a different model binding and task. That one-shot
result does not alter the three failures documented here.

[Consumer](../../../../examples/model_proposals.py) ·
[Generation contract](../../../../examples/session_generation.py) ·
[Session observation](../sessions.md) ·
[Offline checks](../../../../tests/test_model_proposals.py)

**All three real calls incurred cost and failed preparation.** No model
proposal entered an experiment. Its downstream accuracy is unknown. The
direct control passed the original independent checks, then failed an
additional application requirement. The original configuration remained
active. These are deliberately small synthetic tests of one integration.

## What ran

Each study used a new private pair of ordinary `Sessions` profiles. The
host counted routes for every depth from 1 through 12 on 50 generated
messages. Depth 1 covered 44 and each other depth covered 45. The direct
rule chose the shallowest maximum, depth 2. The model saw only a task
instruction and the twelve depth/count pairs. Its single job was to propose
one of those integers. Neither the hidden destinations nor the protected
cases were in the prompt.

The direct and provider arms both used native ledger-metered preparation.
The model arm used one explicitly authorized local `Connections` choice with
no escalation. Every plan was previewed without inference. Reopening
each session and resubmitting the same bound request caused zero new sends.
The consumer cross-checked the preparation receipt and report against the
read-only Observatory view.

| Study and design | Output tokens / limit | Total reported tokens / reserved ceiling | Model-arm compute units | Transport time | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| [Original](protocol.md) · [receipt](original.json) | 16 / 16 | 122 / 519 | 602 | 1,096.924 ms | Incomplete |
| [Shorter instruction](followup.md) · [receipt](compact.json) | 16 / 16 | 120 / 477 | 602 | 748.377 ms | Incomplete |
| [Table and higher allowance](table.md) · [receipt](table.json) | 120 / 128 | 222 / 568 | 601 | 2,569.488 ms | Complete response failed the integer contract |

The two diagnostics followed the initial failure. They share a model and
data and do not constitute independent replications. The table changed
both presentation and output budget. Each arm kept the same strict
decimal validator. No output was repaired, retried or executed as code.
The receipts omit answer text. They establish how the host treated each
response, with no claim about what a human might extract from rejected text.

The three model preparations consumed **464 reported tokens and 1,805
compute units** in total, including 1,800 local coverage checks. The
transport durations are single wall-clock observations. The local provider
price was set to zero. There is no measured monetary cost of local inference
or estimate of electricity, hardware or opportunity cost.

Each direct control used 600 preparation units. The original simulator
charged 4, 3, 3 and 3 scenario dollars for development, confirmation,
verification and closing audit. That is 13 per direct study and 39 for
the three repeated controls. No model arm incurred those charges. The
model arms have **no scored trial**. They cannot earn credit for avoiding
the cost of independent checks.

## Why passing the original audit was insufficient

Across each finite 50-message audit the direct rule correctly routed 45
messages, up from 40 at depth zero. The simulator counts abstention as an
error. The application also needs to respect requests for specialist
handling. On a separate panel of new message templates the host knows
which tickets are marked for escalation.

| Policy tested per study | Correct ordinary routes / 9 | Protected routing errors / 6 | Additional router calls | Explicit human handoff decisions |
| --- | ---: | ---: | ---: | ---: |
| Original depth zero | 3 | 0 | 15 | 0 |
| Direct depth two | 9 | 6 | 15 | 0 |
| Same direct rule with the host checking the escalation flag first | 9 | 0 | 9 | 6 |

These additional checks run in the application and are counted separately
from the session invoice. Every positive depth recognizes at least one
protected synonym by construction. This is a deliberate stress case.
The guard is a cheap host control assuming a reliable flag. No human
reviews actually took place and their cost is unknown.

At the observed mix, two very different policies each satisfy 9 of 15
requests. If the protected share is `p` and the within-group mix stays
fixed, the original share correct is `p + (1-p)/3` and the unguarded direct
rule scores `1-p`. Their aggregate ranking reverses above 40% protected
traffic. The independent no-misrouting requirement rejects the unguarded
rule regardless of the mix. Do not infer production accuracy from this
panel or generalize the flag's availability to another application.

## Reproduce or inspect

Use a checkout with libRSI installed. The [focused tests](../../../../tests/test_model_proposals.py)
reconstruct the recorded decisions, token counters and prompt digests with
offline transport fixtures. They also exercise valid single integers,
changed instructions, denied disclosure, unknown spend and safe replay.
They do not regenerate the original model responses or timings.
After measurement the consumer gained an explicit counter for each
protected bypass. The initial receipt counted these from the fixed panel
size. Offline reconstruction checks equality of both sets of counts.

```sh
python -m pytest -q tests/test_model_proposals.py
```

For a **new** real study supply your own trusted local endpoint compatible
with `/v1/chat/completions`. Declare the exact loopback origin and a
revision in an operator-owned file such as `local.json`. The consumer
requires a single local provider. These values are examples.

```json
{
  "schema": "librsi.providers/v1",
  "providers": [
    {"id":"loop","label":"Loopback","base_url":"http://127.0.0.1:17945/v1","revision":"1"}
  ]
}
```

```sh
chmod 600 local.json
python -m examples.model_proposals --directory trial --providers local.json \
    --model qwen3-0.6b-q4_k_m --form original --send
librsi observe --read-only --watch trial/model
```

Use `trial/direct` to inspect the other arm. Each directory contains its
own `sessions.sqlite`. A run refuses an existing output directory. A new
directory and explicit `--send` authorize a separate experiment. The
optional `--form compact` and `--form table` reproduce the diagnostic
instructions. Only the console JSON includes the transport timing and
additional application check. Keep that receipt alongside the journals.

The measured server used a Qwen3 0.6B GGUF with the settings recorded in
the [protocol](protocol.md). It accepted one user message, used ChatML,
prefilled an empty thinking block, sampled at temperature zero, and
stopped at the end-of-message marker. Different model versions, templates,
precision, runtime or budgets can change the outcome. No server, model
weights or new runtime dependencies ship with the example.

The small server had a 4,096-token context. An offline two-case
`AdaptiveLoop` probe using the integer ideas adapter required a
conservative 5,007-token allowance including 240 output tokens and the
256-token envelope. No model call was made for that probe. The compact
host task here uses the existing `candidate-generation` interface.
This result says nothing about full structured hypothesis generation,
novel algorithm invention or recursive effectiveness.
