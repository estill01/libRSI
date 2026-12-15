# Compact instruction follow-up

The [first study](original.json) returned an incomplete response at its
16-token output ceiling. No candidate was tested. The host retained the
charge and did not retry. The [original design](protocol.md) remains the
primary observation.

For a separate exploratory check, use one additional fresh session with
the same generated data, model, ceiling, decimal grammar, direct control,
gates and accounting. Keep the depth/count pairs in their original order.
Replace the initial instruction with this shorter one.

> Each pair is [ID, score]. Which ID has the highest score? Take the smallest ID on ties. Reply with one integer only.

The host version includes the alternate instruction. The measured output
must independently satisfy the same validator. Keep the new observation
regardless of outcome. This comparison was designed after the first
failure, so it cannot independently validate a prompt-selection strategy.

The core reference for this follow-up is
`b55c941a3b2389c2261f29034c4140068145198f`.
Local SHA-256 identities before inference were
`1a6d4371367de92b60709db8bee17c9d80e55e7cd84d171a2ae1d5b02c041c4e`
for `examples/model_proposals.py` and
`0472548586da6bc981ccf249dbf8f14c14e014239a7263433ee611d49f2d4132`
for `examples/session_generation.py`.
