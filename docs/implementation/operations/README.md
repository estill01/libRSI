# Operational integration and recursive effectiveness

[Capability inventory](capabilities.md) · [Interactive work graph](graph.html) · [Machine-readable tracker](register.json) · [Developer handoff](../../../_dev/README.md)

Start with the [workflow chooser](capabilities.md#choosing-a-path). The repository already implements governed improvement, learning from ordinary work, feedback-driven hypothesis generation, invention, recursive optimization, knowledge use and economic decisions. Observatory exposes a subset. Check the native owner's public operation, records and tests before adding a new lifecycle. A host retains authority for its objectives, references, data, effects, equipment and spending. Keep integrations optional and provider neutral.

## Getting to a real decision

The first milestone follows a real AdaptiveLoop pass from measured training work through a failed hypothesis, a subsequent proposal, comparison, review and retention or restoration. The native history is authoritative. A history viewer may explain it without acquiring permission to dispatch work. No implied provider use, confirmation or deployment follows from an active connection, a successful child operation or a favorable development result.

In parallel, track the evidence compiler, real application home, other native clients, per-operation model receipts and persistence costs. Rejoin at the application and installed-client checks. For experiments, fix control policies, available information, costs, analysis and stops before looking at outcomes. A useful negative result can complete the measurement while the benefit question stays open.

## Working in parallel

Open [graph.html](graph.html) locally. The initial view follows
[C2](graph.html#C2) through its direct dependencies. Pick **Waves** for
parallel work or **Whole branch** to isolate ancestors and descendants.
Search for a task, test or capability such as [K02](graph.html#K02).
Expand the capability under a task to compare its original evidence with
later work. Use the workstream and state filters together. **Ready** counts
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
