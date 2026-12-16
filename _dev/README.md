# libRSI development handoff

**Start on `main`.** This directory brings the development reports and project history together for contributors working from a new machine or account. The implementation, tests and evidence are already in the repository. No files from the original cloud workspace are required.

[Executive brief · PDF](reports/libRSI-exchange-brief.pdf) · [Detailed review · Markdown](../docs/implementation/exchange/README.md) · [Original implementation register](../docs/implementation/program.md) · [Exchange follow-up](../docs/implementation/exchange/register.json)

## Start with the current framework

Read the [current guide](../docs/implementation/operations/current.md),
[pinned capability inventory](../docs/implementation/operations/capabilities.md),
[work tracker](../docs/implementation/operations/README.md) and
[interactive dependency graph](../docs/implementation/operations/graph.html).
The history below describes the original Exchange handoff. Later work includes
the [transfer program](../docs/implementation/transfer/README.md),
[criterion review](../docs/implementation/audit/criteria.md) and
[Observatory program](../docs/implementation/observatory/README.md).
The public Python, service and host-driven interfaces extend beyond the
demonstration catalog. Follow a matching fixture into the native workflow,
including its decision, accounting, authority and persistence, before proposing
new infrastructure.

For optional intelligence and knowledge transfer, read the
[target architecture and parallel work areas](../docs/implementation/operations/intelligence/architecture.md),
[original integration map](../docs/implementation/operations/intelligence/README.md)
and [L1 dependencies](../docs/implementation/operations/graph.html#L1).
Run `python -IB docs/implementation/operations/plan.py --ready` from the repository
root for open tasks with satisfied dependencies. The graph and register
separate installed checks, controlled comparisons and outside qualification.
Trace the owner of the request, authorization, measurement and invoice.
Keep consumer-specific approval lists and credentials outside this repository.

The [installed example](../docs/implementation/operations/intelligence/transfer/README.md)
and [six-route comparison](../docs/implementation/operations/intelligence/strategies/README.md)
retain the L12, L22 and L13 results. Use the
[three-installation rehearsal](../docs/implementation/operations/intelligence/qualification/README.md)
for correction handling. Hand off [L14 and L15](../docs/implementation/operations/intelligence/qualification/operators.md)
to independent owners. Local artifacts leave these gates open.

For opportunities, follow [one private decision](../docs/intelligence-demand.md)
from a measured shortfall through hosted evidence, comparison and follow-up.
The [installed change exercise](../docs/implementation/operations/intelligence/recipients/README.md)
uses a separately pinned review build. Keep historical builds unchanged.
Use the [recipient supplement](../docs/implementation/operations/intelligence/recipients/qualification.md)
to scope independent review.
The [second review build](../docs/implementation/operations/intelligence/recipients/build-v2.json)
adds research role appraisals and
[the cost of a measurement](../docs/implementation/operations/intelligence/measurement/README.md).
Keep the negative results when testing a successor.

### See an actual decision

Follow [the ordinary host](../docs/observatory.md#inspect-an-application)
through its saved 16 steps before using any demonstration. Look for a
training mean of 2.5 on the baseline, a second strategy with zero training
error, the independent review and the reuse of shadow cases. Check the
adopted snapshot with the owner. In the [model study](../docs/implementation/operations/generation/typed-results.md),
two proposals won every training case and still fell short. Preserve both
decisions when improving how the system explains itself.

Use the [existing agent interfaces](../docs/implementation/operations/interfaces.md)
for a new consumer. Reproduce the [installed application check](../docs/implementation/operations/installed.md)
to compare an autonomous choice, explicit request and denied work. The
same check exports two [interactive investigations](../docs/observatory.md#keep-an-investigation-offline)
that work after the service closes. On a third task the [first model-written
ranker](../docs/implementation/operations/retrieval/guides.md) beat the
historical reference but lost to the active comparison. Use the
[delivery record](../docs/implementation/operations/recordings/navigation.md)
to trace the application files and their viewer build. Consult [the evidence ledger](../docs/implementation/operations/qualification.md)
for checked revisions and [the work graph](../docs/implementation/operations/graph.html)
for prerequisites. A saved journal or demo outcome cannot close an independent
field or release gate. In particular, [E2E-009](../docs/implementation/operations/recursion/README.md)
still depends on the comparator, and [T-13 and T-14](../docs/implementation/operations/transfer/README.md)
require independent input before T-15 can decide scope. O-36 needs an authorized
operating environment.

Keep public library improvements optional, provider neutral and MIT licensed.
Prefer an adapter over a second lifecycle when a host wants to expose its
own cost schedule, evaluator, reasoning engine or remote control. Do not
publish private journals, provider credentials or unpublished workspace files.

## Resume implementation

Give the next collaborator this instruction.

> Open the public repository estill01/libRSI on main and read _dev/README.md. Check the current Git revision and any newer work before editing. Follow docs/implementation/operations/README.md and current.md to a matching public workflow. Inspect its original evidence and current limits. Use the original, Exchange and transfer registers plus the operational graph to find requirements, source and tests. Preserve historical measurements. Follow AGENTS.md and docs/testing.md for focused validation. Record the changes, tests and commit for the next handoff.

For a fresh local checkout that skips the large download archive, run

```sh
git clone --single-branch --branch main https://github.com/estill01/libRSI.git
cd libRSI
git log -3 --oneline
```

Reading requires no special repository access. Writing from another account requires that account's own GitHub authorization. The repository contains shared project records. It does not synchronize account-specific chat history, credentials or running services.

### Establish the work boundary

Check for local changes first. Reuse an existing development environment
when available. For a new checkout, use CPython 3.12–3.14 and a virtual
environment. The commands below are for a POSIX shell.

```sh
git status --short --branch
git rev-parse HEAD
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -IB docs/implementation/operations/plan.py --check
python -IB docs/implementation/operations/plan.py --ready
```

Pick the first relevant ready task in the [graph](../docs/implementation/operations/graph.html).
Read its required predecessors, acceptance and verification fields. Inspect
the current code and the named tests, then run the smallest checks that
exercise the boundary. For the distributed knowledge work, start with

```sh
python -m pytest -q \
  tests/test_intelligence_production.py::test_an_ordinary_native_measurement_replays_without_a_graph_provider_or_synthetic_premise \
  tests/test_discovery_issuer.py::test_fresh_interpreter_can_issue_from_an_independently_opened_catalog
```

These cover an observation made without a knowledge engine and an issuer
running in another process. Select the remaining tests by the affected path.
For a focused assignment skip broad suites and CI. The [release procedure](../docs/testing.md)
has a distinct scope.

### Leave work another contributor can reproduce

Record the starting and tested revisions, task IDs, changed public interfaces,
uncommitted paths, verification commands and outcomes, evidence locations,
known limitations and the next unblocked change. Pin the subject of an
experiment separately from the commit publishing its results. Update
the [target architecture](../docs/implementation/operations/intelligence/architecture.md)
and current routes when a boundary changes. Update the register, regenerate
the graph and run its `--check`. Record independent dependencies with the
party responsible for supplying evidence. Preserve the original registrations
and negative results.

## Historical Exchange results

| Question | Start here |
| --- | --- |
| What should we invest in next? | [Five-page owner brief](reports/libRSI-exchange-brief.pdf) · [printable HTML](reports/libRSI-exchange-brief.html) · [ranked recommendations](../docs/implementation/exchange/README.md#where-to-invest-next) |
| What was fixed and how was it tested? | [Full review](../docs/implementation/exchange/README.md) · [16 corrections and 12 follow-up tasks](studies/libRSI-exchange-register.json) · [qualification record](studies/libRSI-exchange-qualification.json) |
| What did the earlier experiments show? | [Session recheck](../docs/implementation/session-recheck.md) · [adaptive search](../docs/implementation/adaptive-verification.md) · [seven-domain results](../docs/discovery-studies.md) · [independent review](../docs/implementation/discovery-qualification-review.md) |
| What did the audits examine? | [Initial audit](reports/libRSI-audit.md) · [20 historical technical reviews](review/README.md) · [traceability by requirement](review/exchange/librsi-review-traceability.md) |
| How do applications share learning? | [Exchange guide](../docs/exchange.md) · [server operations and API](../docs/exchange-operations.md) · [working example](../examples/shared_learning.py) · [registry screenshot](reports/libRSI-exchange-registry.png) |
| Can I run it? | [Server kit](downloads/libRSI-exchange-server.zip) · [installation instructions](../docs/implementation/exchange/server.md) · [full source and distribution archive](https://github.com/estill01/libRSI/blob/archive/dev-handoffs/handoffs/libRSI-exchange-implementation.zip) |

### Interactive reports

Download the raw file and open it locally. GitHub's file viewer displays HTML source. All three reports work offline.

- [Complete project review](reports/libRSI-exchange-review.html) includes the evidence explorer, runtime comparisons, sharing trials and next steps.
- [Discovery decision report](reports/libRSI-discovery-report.html) includes the customer support timeline and seven-domain comparison.
- [Implementation tracker](history/libRSI-discovery-implementation.html) includes 362 requirements, 51 blocks, 127 dependencies and 27 integration waves.

## Status at the earlier Exchange handoff

- The original register marks 361 items verified. **E2E-009 remains inconclusive.** All 362 items have implementation references. For 196 items the strongest historical check covers a module. It does not isolate each acceptance clause.
- The separate 12-task follow-up covers the review, fixes, registry and trials. The initial run passed 2,216 tests and found two failures. Both corrected cases passed on the final installed wheel. The combined count of 2,226 passing cases and 93.37% coverage uses focused follow-ups. See [how the evidence was combined](../docs/implementation/exchange/README.md#release-evidence-and-limits).
- The [matched pilot](studies/libRSI-exchange-pilot.zip) found no general gain from sharing. In the [reserve experiment](studies/libRSI-exchange-reserve.zip), local screening matched the reserve strategy at lower cost on mixed demand. These generated workloads do not establish live effectiveness.
- Exchange supports private groups and separate moderated public-read registries. It uses a single SQLite writer. Shared advice requires an eligible local method, a fresh comparison and explicit local approval before reordering a compatible single-objective search. No public service or package release accompanies this handoff.

**Suggested next investigation.** Compare the price and benefit of an independent local screen with shared advice on unseen workloads. Include holds, repeated selection, context shifts and the cost of each trial. Preserve unfavorable evidence. See the [original program](../docs/implementation/README.md) before extending either register.

## Requirements and checkpoints

| Stage | Inputs and records |
| --- | --- |
| Initial program | [Architecture specification](inputs/architecture.md) · [original findings](reports/libRSI-audit.md) · [verification](../docs/implementation/verification.md) |
| Sessions | [Overview](inputs/addendum-introduction.md) · [32-item addendum](../docs/implementation/libRSI-implementation-addendum.md) · [extension](../docs/implementation/libRSI-extension.json) · [252-item snapshot](history/252-items.html) |
| Adaptive search | [Earlier 272-item snapshot](history/272-items.html) · [integrated 272-item tracker](history/libRSI-implementation.html) · [integrated data](history/libRSI-tasks.json) |
| Discovery | [90-item plan](../docs/implementation/libRSI-discovery-plan.md) · [extension](../docs/implementation/libRSI-discovery-extension.json) · [original planning kit](inputs/libRSI-discovery-handoff.zip) · [362-item data](history/libRSI-discovery-implementation.json) |
| Exchange | [Initial work plan](inputs/exchange-plan.md) · [follow-up register](../docs/implementation/exchange/register.json) · [evidence](../docs/implementation/exchange/evidence/) |

The exact source checkpoints before adding this handoff directory are [Discovery at f8d87c0](https://github.com/estill01/libRSI/commit/f8d87c0a8387f072e0ca6f6a54f4683862c65274) and [Exchange at 69a4135](https://github.com/estill01/libRSI/commit/69a4135dba1c770c6d2101eb08e16274cb138ef4). Their Git trees match the [original tree identifiers](history/libRSI-exchange-trees.json). Historical review notes may describe earlier versions or temporary file paths. Use the final review to check how each issue was resolved.

## Downloads and verification

The [archive branch](https://github.com/estill01/libRSI/tree/archive/dev-handoffs) preserves the 79 original handoff files. Download individual files there or use its restore instructions to recover the complete directory. The archive is separate from active development. Historical patches have already been incorporated. Several builds use version 0.3.0, so identify them by the hashes in their respective records.

From the repository root on Linux with Python 3.12, check the handoff, operating paths and pinned references without running experiments.

```sh
(cd _dev && sha256sum --check --quiet SHA256SUMS)
python3.12 -IB docs/implementation/operations/plan.py --check
python3.12 -IB docs/implementation/operations/plan.py --check-baseline
python3.12 -IB docs/implementation/operations/plan.py --capability K02
python3.12 -IB docs/implementation/operations/plan.py --ready
```

The reference check requires the original Git history. A ready task has
satisfied dependencies. Experimental uncertainty and independent approvals
can remain even when the list is empty. For the original Exchange manifest,
run `python3.12 -IB docs/implementation/exchange/verify.py` in a separate
checkout of `69a4135`. Keep subsequent qualification evidence separate.
Use the [testing guide](../docs/testing.md) to select relevant checks. The files under this directory are reference copies. The implementation and maintained registers live under [src](../src/librsi/) and [docs/implementation](../docs/implementation/).
