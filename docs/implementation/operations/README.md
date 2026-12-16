# Operational integration and recursive effectiveness

[Current capabilities](current.md) · [Pinned inventory](capabilities.md) · [Interactive work graph](graph.html) · [Machine-readable tracker](register.json) · [Developer handoff](../../../_dev/README.md)

Start with the [workflow chooser](capabilities.md#choosing-a-path). The repository already implements governed improvement, learning from ordinary work, feedback-driven hypothesis generation, invention, recursive optimization, knowledge use and economic decisions. Observatory exposes a subset. Check the native owner's public operation, records and tests before adding a new lifecycle. A host retains authority for its objectives, references, data, effects, equipment and spending. Keep integrations optional and provider neutral.

For ongoing implementation, see the [target architecture](intelligence/architecture.md),
[versioned contracts](intelligence/architecture.md#compatibility-checklist) and
[focused resume procedure](../../../_dev/README.md#establish-the-work-boundary).

## Getting to a real decision

Start with the [application walkthrough](../../observatory.md#inspect-an-application).
An ordinary [AdaptiveLoop](learning.md) owner can write the entire pass
without a viewer. Open it read-only, follow the primary error from 4.5 to
1.5, inspect the competing strategies and notice which two cases were reused.
[Reconcile its cost](reports.md) and [verify a download](downloads.md).
For a rejected first proposal and later recovery, try the [SQLite writer](adaptive-demo.md)
in **Demonstrations**. Keep the host, session and viewer permissions separate.

| Need | Public path and evidence |
| --- | --- |
| An entry point for my application | [Automatic and explicit starts](applications/README.md), [application map](applications/map.md), [agent interfaces](interfaces.md) and [workspace scope](workspace.md) |
| What proposed a change and why | [Branches](branches.md), [provider receipts](provider.md), [confirmed and uncertain charges](accounting.md), [typed model investigation](generation/typed-results.md) and [retrieval replay](retrieval/README.md) |
| The next decision in a long study | [Sessions](sessions.md), [paid rounds](rounds.md), [policy advice](policy.md), [information acquisition](inquiry.md) and [invention](invention.md) |
| What improved, what it cost and what remained active | [Target qualification](recursion/targets.md), [paired checks](applications/panels.md), [later traffic](applications/followup.md) and [recursion pilot](recursion/application.md) |
| Whether to invest in improving search | [Selector receipts](recursion/observer.md), [preregistered comparisons and sensitivity](recursion/README.md) and [direct cost controls](recursion/demo.md) |
| What transfers across hosts | [Reversal on documentation links](retrieval/guides.md), [field evidence and independent review](transfer/README.md), [revocation and callback progress](transfer/measurement.md) |
| Operating limits | [Persistence](performance/README.md), [application timing](performance/application.md), [retained history](performance/retained.md), [offline application views](recordings/navigation.md) and [demonstration recordings](recordings/README.md) |
| What has actually been checked | [Original criteria](evidence.md), [source qualification](qualification.md), [installed consumers](installed.md) and the per-task evidence in the graph |

Use [current.md](current.md) to look up all 58 capabilities. It supplies the
graph's current guide, inspection path and limitation for each entry. Keep
the original source classifications and all 90 Discovery references in
[capabilities.md](capabilities.md) pinned. To change an operating path, edit
the corresponding table row in the current guide and regenerate the graph.
A link check establishes that the guide exists. Verify the described operation
and the privacy and cost boundaries separately.

## Optional intelligence and computational knowledge

Start with the [target architecture and contributor guide](intelligence/architecture.md)
for the complete path from discovery through production, composition,
recipient verification, correction and restricted reuse. The [integration map](intelligence/README.md) traces the existing owners of
reasoning, experiments, provider charges, prior knowledge and verification.
Open [L1](graph.html#L1) and choose **Whole branch** for the new work.
[L14](graph.html#L14) and [L15](graph.html#L15) require separate evidence
from independently operated systems. Review the
[installed controls](intelligence/transfer/README.md) and
[matched acquisition results](intelligence/strategies/README.md)
before using the [operator worksheet](intelligence/qualification/operators.md).

## Opportunity discovery and improvement

Start at [M1](graph.html#M1) with an objective and a measured shortfall.
[M2–M5](graph.html#M2) follow a lead into a local comparison and possible
research request. [M6–M8](graph.html#M6) test what can be learned about
attention, matching and the host's own implementation. [M9](graph.html#M9)
checks [separate installations](intelligence/recipients/README.md).
[M10](graph.html#M10) and [M11](graph.html#M11) add [owner review and field
results](intelligence/recipients/qualification.md) to the existing L14 and L15 gates.
[M12](graph.html#M12) covers host-supplied checks, [M13](graph.html#M13)
issuer changes and [M14](graph.html#M14) measured outcomes.
[M15](graph.html#M15) separates investigation from acquisition.
[M16](graph.html#M16) checks a price against the next best choice and
[M17](graph.html#M17) follows realized decisions into learning. All development
checks can proceed while independent owner decisions remain pending.

[M18](graph.html#M18) asks what a new observation could change.
[M19](graph.html#M19) separates the economics of receiving, sponsoring
and contributing research. [M20](graph.html#M20) [tests those forecasts
and expenses](intelligence/measurement/README.md) under changing conditions
on generated cases.

[M21](graph.html#M21) accepts a private sum and count when a host keeps
no individual records. [M22](graph.html#M22) follows that measurement
through [restricted advice and follow-up](intelligence/recipients/README.md#a-private-meter-and-the-later-decision)
in clean installations.

## Working in parallel

Open [graph.html](graph.html) locally. The initial view follows
[C2](graph.html#C2) through its direct dependencies. Pick **Waves** for
parallel work or **Whole branch** to isolate ancestors and descendants.
Search for a task, test or capability such as [K02](graph.html#K02).
Expand the capability under a task to compare its current operating path
with the original evidence and later work. Use the workstream and state filters together. **Ready** counts
planned or active tasks whose prerequisites cleared. It excludes independent
review and unresolved scientific questions.

```sh
python -IB docs/implementation/operations/plan.py --ready
python -IB docs/implementation/operations/plan.py --impact C1
python -IB docs/implementation/operations/plan.py --capability K02
python -IB docs/implementation/operations/plan.py
python -IB docs/implementation/operations/plan.py --check
```

In a checkout with Git history, use `plan.py --check-baseline` to
resolve the pinned files and line ranges against the original tree.
To share the map outside a checkout, use `plan.py --portable /tmp/plan.html`
after committing the inputs. It creates a new file with the register,
capability descriptions and assessments embedded. Only following a source
or document link needs network access. Internal evidence links in that copy
point to the exact commit used to generate it. To check a local or portable
map, run [review_graph.py](review_graph.py) with Playwright installed,
`--browser /path/to/chromium` and optionally `--graph /tmp/plan.html`.

Edit the [register](register.json) and regenerate the graph together. Each task has a public capability map, dependencies, acceptance rule, required check, observed effect and evidence. Cite files and optionally named tests with `path.py::test_name`. Include the actual input revision, selection and result in measurement notes. A graph check validates dependency closure and evidence references. It cannot certify a run. Use an isolated focused check of the affected public workflow before marking a task checked. Record important negative or incomplete results.

| State | Meaning |
| --- | --- |
| planned / active | Work remains or has started. Readiness depends on the exact predecessor set. |
| checked | Implemented and behaviorally checked in the stated scope. |
| measured | A scoped experiment ran. Read the effect independently of task completion. |
| inconclusive | Available evidence cannot establish the requested effect. |
| external | Specific independent input or operational approval is required. |

A result in a synthetic fixture cannot establish production or field performance. Keep E2E-009 and the independent T-13 / T-14 → T-15 decision open where warranted. Local build and consumer evidence are distinct from O-36 deployment qualification.

## Earlier programs

The [original 362](../program.md) include the 90 Discovery entries, followed by [12 Exchange items](../exchange/register.json) and [20 transfer tasks](../transfer/register.json). Preserve the [frozen audit](https://github.com/estill01/libRSI/tree/91a1f44e6906d1cfed60d0f7c879b2180fa4ccad/docs/implementation/audit) and [Observatory program](../observatory/README.md). The later 239 audit and 36 Observatory work items cover engineering and validation. Do not add them to the denominator of 394 requirements. An entry in an older register supplies context, never automatic credit for a new build.
