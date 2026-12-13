# libRSI Internal Implementation Program

The [current program](program.md) tracks the computational architecture,
audit findings and integrated demonstrations. Edit [program.json](program.json)
and run `python docs/implementation/render.py`. The `--check` mode validates
the graph, evidence links and generated output in CI.
[Verification notes](verification.md) distinguish functional validation
from measured performance. See [session qualification](session-verification.md)
for the 32 additions in B17–B24 and [adaptive verification](adaptive-verification.md)
for the 20 additions in B25–B33. The [tracker](../tracker.md) indexes this program
and preserves the previous program's decisions. The latest [integrated session
review](session-recheck.md) maps every supplied EXT requirement to its executed
checks and records the installed-package scenarios separately. To verify that
exact source manifest, use commit `8d0c0ab87867e1f2ef6771af6d8874c66f26814d`.
The subsequent PR #47 merge adds [historical scheduling evidence](../native-sequence-benchmark.md)
and changes source archive contents. The original release measurements
remain attached to the tested revision.

## Canonical documents

- [`adaptive-operation-20260906.md`](adaptive-operation-20260906.md) — exact accepted adaptive-operation predecessor, Blocks 0–2; historical after the proposal-learning successor was authored.

- [`architecture-contract.md`](architecture-contract.md) — maintained architecture, namespace ownership, control-plane, domain-neutrality, semantic/infrastructure boundaries, persistence, and compatibility contract established by Block 0 and later maintained revisions.
- [`architecture-expansion-implementation-tracker.md`](architecture-expansion-implementation-tracker.md) — preserved predecessor architecture/refactor program, historical Blocks 0–25; its requirements are consolidated into the canonical tracker.
- [`scope-boundaries-and-early-dogfood-revision.md`](scope-boundaries-and-early-dogfood-revision.md) — **normative planning amendment** that narrows infrastructure scope, promotes incremental Software Factory consumption, adds early non-software dogfoods, stages Outcome contracts earlier, treats external optimizers/backends as replaceable capabilities, and defers HTTP/MCP compatibility commitment until projected semantic contracts stabilize.
- [`server-mcp-implementation-block.md`](server-mcp-implementation-block.md) — preserved Block 20A extension, consolidated as canonical Block 21.
- [`parallel-implementation-plan.md`](parallel-implementation-plan.md) — dependency graph, workstreams, merge waves, interface-freeze points, and parallel execution guidance. Read it together with the scope/dogfood revision; the revision controls where it narrows older scheduling guidance.
- [`implementation-status.md`](implementation-status.md) — preserved detailed evidence ledger through predecessor Block 2; live status is owned by `docs/tracker.md`.

## Historical planning authority

`docs/tracker.md` is the primary Block inventory, status, and acceptance source. The architecture contract defines stable architectural invariants. The predecessor tracker, maintained revision, extension, parallel plan, and evidence ledger are source inputs whose dispositions and exact hashes are recorded in the canonical tracker.

For that predecessor program, `scope-boundaries-and-early-dogfood-revision.md` is authoritative on these points:

- libRSI owns semantic integrity, not generic infrastructure platforms;
- mature optimizers, orchestrators, experiment platforms, coding agents, and storage systems are replaceable implementations behind libRSI contracts;
- domain neutrality is tested continuously beginning with Block 5 rather than first checked at canonical Block 25 (predecessor Block 24);
- Software Factory consumption begins incrementally as Blocks 5/8/12/15/16 stabilize, while canonical Block 23 remains its final integration acceptance gate;
- workflow-specific result contracts emerge with Blocks 10/11/15/17, while Block 19 stabilizes external projections;
- canonical Block 21 (predecessor Block 20A) server/MCP is a late compatibility projection over stable runtime/outcome/agent schemas rather than a semantic critical-path dependency.

## Maintenance

Keep earlier program records intact. Record new evidence, limitations and
status changes in the current register. Retain identities and qualification
inputs when carrying evidence forward to a successor.
