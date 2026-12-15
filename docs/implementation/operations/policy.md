# Did a learned policy change the next experiment?

An application using [Discovery](../../../src/librsi/discovery/decisions.py)
can bind a `ResearchMemory` and pin an approved `ResearchPolicy` revision in
`DiscoverySpec`. Point `librsi observe --watch` at the directory holding its
`sessions.sqlite`. In the last [session checkpoint](sessions.md), compare
`evidence.decision.research_policy` with `selected`, `history` and `invoice`.

| Status | What the saved selection establishes |
| --- | --- |
| `advised` | The controller accepted advice. `changed` compares the chosen option with the original default. Both may have the same kind. |
| `abstained` | Matching evidence was insufficient or offered no positive support for a switch. The default survived. |
| `unavailable` | The requested revision was unavailable at selection. Expiry, retirement, mismatched dependencies and a stale pin can all have this result. |
| Absent | No displayable policy review for this selection. This alone cannot establish whether a policy was registered. |

The historical estimate counts attempts and groups related sources before
calculating support. Missing rewards and failures can overlap. The score
accounts for uncertainty and the registered price. Earlier development cost
is separate from this session’s charges. A changed choice establishes neither
improvement nor current approval. Check the measured comparison and closing
audit separately, and use a matched control to investigate incremental value.

The [v1 intent](../../../src/librsi/discovery/journal.py) now seals the stage,
fallback position and reason when the controller checks a pinned revision.
The same funded options, stage and price constraints apply. No additional
policy call or authorization occurs. Older accepted advice can still show
support. Its missing fallback and stage stay unknown. The reader shows
the most recent selection only, suppresses details for withheld learning,
and omits private features, source lists, policy roots and method names.
The operator can check `ResearchMemory.history()` separately for qualification,
approval and monitoring evidence. The observer never opens that store.

## Reproduce a comparison

Run this from a checkout with libRSI installed. It uses the
[existing learning example](../../../examples/discovery_learning.py).

```python
from pathlib import Path
from tempfile import mkdtemp

from examples.discovery_learning import run
from librsi.observatory.native import Native

root = Path(mkdtemp(prefix="librsi-policy-"))
result = run(root)
assert result["reversal"]["monitor"]["retired"]
for name in ("control", "learner", "fallback"):
    reader = Native(root / name)
    for item in reader.view()["journals"]:
        record = reader.read(item["id"])
        decision = record["events"][-1]["evidence"]["decision"]
        print(root / name, decision.get("research_policy"), record["usage"])
```

The two advised sessions switched from search to transfer. Each used three
historical evidence groups and spent 32 fixture credits. After a harmful
reversal the fallback session retained search and spent eight. The separate
operator check establishes retirement. The full fixture used 1,829 simulated
credits including training, independent qualification and monitoring, with no
external charges. These generated classification tasks cannot establish a
general return on learning.

Run `python -m pytest -q tests/test_observe_research_policy.py tests/test_dsc_scenarios.py::test_dsc_080_learning`
to check the comparison, costs, fallback cases, privacy, tampering and recovery
of both current and earlier pending choices.
