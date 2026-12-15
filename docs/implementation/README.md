# libRSI implementation program

Start with the [current work program](operations/README.md), its
[source-level capability inventory](operations/capabilities.md) and
[dependency graph](operations/graph.html). Each successor task links back
to existing behavior, a precise limitation and its acceptance test.

The earlier [Observatory implementation plan](observatory/README.md) tracks the
operational interface and its [interactive graph](observatory/graph.html).
Read the [maintenance decision](observatory/assessment.md) for intended use,
[installed results](observatory/installation.md) and open evidence requests.
The [frozen audit](https://github.com/estill01/libRSI/tree/91a1f44e6906d1cfed60d0f7c879b2180fa4ccad)
remains independently reproducible at that revision.

For the preceding program use the [engineering review](audit/README.md), the
[criterion-by-criterion assessment](audit/criteria.md) and the
[interactive dependency graph](audit/graph.html). Download and open the HTML
file locally. It embeds its own data. The earlier registers below retain their
original scopes and statuses.

The [transfer register](transfer/README.md) covers portable claims,
recipient decisions and independent evidence about when knowledge transfers.
Its [dependency graph](transfer/register.json) keeps the earlier
implementation and Exchange checkpoints intact.

The [review and sharing follow-up](exchange/README.md) tracks the
whole-project audit, corrections and shared registry separately. The
[exchange guide](../exchange.md) explains the public interfaces. Run
`python -IB docs/implementation/verify_predecessor.py --outcomes` to
reconstruct and check the exact historical discovery candidate. Its
evidence remains tied to that revision.

The [preserved program](program.md) tracks the computational architecture,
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

## Discovery integration

The [discovery plan](libRSI-discovery-plan.md) and [90 work items](libRSI-discovery-extension.json)
extend the preserved 272-item register. Use the [integrated dashboard](program.html)
offline to inspect priorities, dependencies, executed checks and study limits.
The [supplied planning view](libRSI-discovery-tracker.html) records the original
proposal. Current delivery states live in [program.json](program.json).
The [discovery qualification](discovery-verification.md) describes the
release gates and how to check the evidence.
Run `python docs/implementation/discovery_evidence.py history` to check the
retained benchmarks, release fixtures and original session measurements.
The discovery audit reconstructs the historical 272-item input and verifies
its raw JUnit measurements without rewriting the older qualification scripts.

### Reconcile corrections after a study

The [frozen study](../benchmarks/discovery/frozen.json) identifies every
source used to measure effects. The [comparison](discovery-study-source/comparison.json)
records which inputs changed before release, why they changed and which
regression checks exercised the corrections. Each changed or removed
original is preserved byte for byte under `discovery-study-source/` at
its former relative path with `.txt` appended. Files with matching hashes
can be read from the tested revision. Additions have no measured version.

Keep these inputs and the original study immutable. Record a review before
capturing the next qualification inventory. The evidence audit checks that
every changed input is accounted for and every named regression check passed.
The measured effects describe the earlier revision. Assessing the corrected
release prospectively requires new, independent panels.

### Reconcile a new qualification

Review the DSC states, actual changed files, findings and scientific limits in
a copy of the register outside the checkout. Keep the original requirement
fields intact. A task with an unresolved blocker needs a specific next step.
Collect the [tested inputs and reports](../testing.md) in a new external
directory. Retain `inputs.sha256`, gzip the raw XML and coverage JSON
as `full.xml.gz` and `coverage.json.gz`, and include `installed.json` from
the isolated consumer check. Keep reviewed command logs in the same directory.

Supply a commands JSON containing the base commit in `base` and the executed
`checks`. Each check records `command`, `python`, `exit_code` and the names
of its `artifacts`. The checks cover `fast`, `full`, `static`, `dependencies`,
`3.13`, `3.14`, `study`, `build` and `installed`. Keep the commands and
input versions tied to each actual run.

```bash
python docs/implementation/discovery_evidence.py prepare "$draft" "$commands" "$bundle"
```

This reconciles the reviewed draft against the measured cases, independent
studies and all current inputs. It writes a candidate `qualification.json`
and `program.json` beside the measurements. Review both before integrating.
Place the register in this directory and the qualification and its referenced
artifacts in `discovery/`. Preserve previous measurements. Regenerate the
views and verify with `python docs/implementation/render.py --check` and
`python docs/implementation/discovery_evidence.py check`.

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
