# Legacy adaptive replay fixture

`learning_legacy.json` contains actual canonical inputs, ordinary feedback and
runtime transitions produced using the installed libRSI `c775bb41` wheel (source
fingerprint in the JSON), whose adaptive implementation matches the pre-change
`4f06a6c` main revision. It is not a hand-authored approximation of an old request.

The unchanged `examples/adaptive_strategy.py` supplied adapter, policy and provider
identities. Two profiles execute its two ordinary training inputs. One provider
raises `KeyboardInterrupt` after action persistence, leaving a pending request;
the other raises `OSError`, producing a completed native failure. Both use pass ID
`legacy`, the example's held-out inputs and `activate=False`.

The test restores the trace through public LearningStore/RuntimeStore writes,
checks the original state root, resumes the pending action with its exact request,
and reads the completed result without a new call. Old context shape and unknown
telemetry remain intact. No mutable environment or consumer profile is imported
by these replay tests.

## Historical application envelopes

`application_actions.json.gz` contains canonical apply actions extracted
from successful offline adaptive runs against the original sources at
`993129b` and `cf8dbc3`. The former used the scalar test adapter with
`TRAIN`, `SHADOW` and `FRESH`. The latter used the vector adapter with
quality before cost and `VERIFY`. Both started with one offset of 1,
selected the revision with offsets 3 and 4 and used the same strict risk
policy. The second revision wrote an explicit null `paired` field. It
preserved the semantic risk policy root, but its apply action embeds the
whole serialized command. The fixture checks that both wire representations
still round-trip and reject changes to the embedded envelope.

`learning_v2.json.gz` keeps the matching version 2 pass inputs and minimal
cache entries for two restart checks. The `timeout` fixture comes from the
`993129b` scalar profile. Its adapter timed out on the first verification
measurement, leaving a cached generic failure. It contains the original
measurement envelopes and failed verifier action result. The `screening`
fixture comes from the `cf8dbc3` vector profile, interrupted directly after
application. It contains training measurements and the exact screening
decision with the historical null field. Both tests rebuild the remaining
runtime transitions using the deterministic test providers and ordinary
store operations.
