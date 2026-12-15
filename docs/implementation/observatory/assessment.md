# Maintenance assessment

**Move libRSI to maintenance and integration-driven development for bounded,
local investigations.** A developer can now start from the repository,
measure an alternative, inspect the result and its cost, and take that
same path from an application or an agent. I found no remaining local
blocker to that use. Keep production qualification and field claims open.

[Install evidence](installation.md) · [Browser exercise](browser-notes.md) ·
[Wheel checks](wheel-cases.json) · [Current graph](graph.html) ·
[Prior engineering review](../audit/release.md)

## Why stop foundational work here

The [launcher](../../observatory.md) runs the ordinary comparison without
credentials. A [target registration](../../observatory-goals.md) lets an
application supply units, alternatives, a scorer, protected outcomes and
independent examples. A single accepted plan can then run the comparison,
check fresh cases, stop, and produce a report. The caller retains deployment
authority. The [agent](../../../examples/observatory_agent.py) reached the
same report as the CLI on the installed wheel. Two submissions with one ID
produced one 18-score study. The application can also
[expose existing evidence](../../observatory-native.md) without surrendering
control of its writer.

The important limit is the quality of the host's measurements. A prompt
cannot establish a valid score, a representative population, an independent
holdout or a right to act. Inspection offers leads. Directory-based execution
currently supports a narrow Python integer selector with trusted tests and
Linux isolation. A registered operation is the usual path for real
applications. Start with a shadow comparison against the strongest cheap
alternative. Record the cost of scoring, implementation, serving and
monitoring before considering a change.

## What the evidence supports

| Question | Observation | Limit |
| --- | --- | --- |
| Can a new installation run the workflow? | Two reproducible distributions, three fresh pip environments, a locked checkout launch, 23 distinct demo histories, a standard-library client and a browser exercise. | Linux x86-64 and CPython 3.12.14 for this build. [Exact inputs](receipt.json) matter because earlier builds share the version number. |
| Did an alternative help? | The wheel measured 93,671.5 to 62,490.625 bytes on average over eight fresh generated log files. All 106 compression attempts decoded exactly. | Encoding took about 78 ms more per fresh file on that run. No service changed its compression level. |
| Did it work outside the catalog? | A [project check](browser-notes.md#installed-client-and-python-project) read the native result separately. Five held-out cases averaged 80.8 versus 23 comparisons. Five other audit cases averaged 81.6 versus 23. Repeating without fresh cases spent zero evaluations. | The source stayed unchanged. The measured operation count gives no general latency guarantee. The registered batch example uses simulated timing. |
| Can advice become wrong? | With [two isolated application profiles](../../observatory-network.md), B gained 24.10 percentage points, then lost 91.58 after the order mix changed. It stopped recommending the rule. A withdrew the publication. | Real loopback HTTP, synthetic orders, one process and one organization. Zero external replications. A compatible computation alone did not predict transfer. |
| Does learning repay its costs? | The [routing exercise](../../observatory-routing.md) used 7.5 units per receipt versus 9.25 for the closest passing alternative. The learned policy was suspended after accuracy fell to 50%. | The assumed saving needed 489 uses to turn positive before monitoring. The changed workload arrived first. There is no measured financial return. |
| Did recursion help? | The [selector example](../../observatory-learning.md) charged 122 checks including history. A direct check was better. The [earlier study](../audit/recursion-results.md) attempted 72 revisions over 36 independent streams. None qualified. | The extra 5,904 evaluations yielded no incremental gain. All eight [CPU cost settings](../audit/revision-cost.md) were unfavorable. The effect of a successful general revision is unknown. |

These are separate claims. Independently scoring held-out cases tests an
alternative within a study. Repeating the procedure through another interface
tests the implementation. Neither supplies another organization's experience.
Use direct optimization by default. Revisit recursion when a proposed change
can alter real choices, expected reuse can plausibly cover learning and
verification, and a preregistered test can beat strong direct methods after
all costs. Keep failed attempts and reversals in that accounting.

## Checks at the integration boundaries

The [11 installed cases](wheel-cases.json) exercise the parts most likely
to change the meaning of evidence or an authorization. The runner imported
libRSI from the verified wheel, used isolated Python with pytest 9.2.0 on a
separate test path, disabled plugin autoload and checked imported module
origins again after execution. It ran only the named tests from the source
export. The record retains case names, test input digests and outcomes.
For a local repeat, install the wheel with the server extra and pytest
in a clean environment. Use the matching checkout for test files.

```sh
python -IB - <<'PY'
import json, os, pytest
from pathlib import Path
os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
checks = json.loads(Path("docs/implementation/observatory/wheel-cases.json").read_text())
raise SystemExit(pytest.main(["-q", "-p", "no:cacheprovider", *checks["requested"]]))
PY
```

- **Decision authority.** [Goal intake](../../../tests/test_observe_goals_intake.py)
  preserved the host's accuracy floor and rejected an unregistered increase,
  hidden extra condition or instruction to deploy. A recommendation,
  independent check, permission and active configuration are distinct.
- **Concurrency and persistence.** [Sixteen concurrent submissions](../../../tests/test_observe_workspace.py)
  with the same ID ran a single callback. Restart preserved the receipt.
  Altered or missing events blocked replay. An unclean exit leaves work
  interrupted on writable recovery. Reconcile uncertain charges before any
  new attempt. The [native reader](../../../tests/test_observe_native.py)
  exposed a current prefix and rejected altered data for both tested
  runtime filenames.
- **Accounting.** [Concurrent model sessions](../../../tests/test_observe_connections_routing.py)
  shared one call allowance. A shorter request could not expand disclosure
  beyond the reviewed choices. [Denied admission](../../../tests/test_observe_model_accounting.py)
  could not select another expert. Treat unknown charges as outstanding
  and retain actual overruns. Host rates and provider enforcement matter.
  The tests use fixtures. They establish no live provider quota, pricing,
  output quality or service reliability.
- **Exchange.** [Revocation during a pause](../../../tests/test_observe_network.py)
  stopped the first prepaid measurement and left the 512-evaluation charge.
  Disconnecting inside the first callback allowed that callback to finish
  and stopped the remaining calls. Losing permission with the last score
  retained all 512 charges and withheld the trial result. Committed local
  revocation blocks subsequent dispatch or reduction. It cannot terminate
  code already running. A host needing immediate termination must provide
  cooperative cancellation or worker isolation. Remote withdrawal, local
  study revocation and advice expiry are separate operations.

Keep Observatory on trusted loopback. A local client can request the action
key. It provides no multi-user authentication. Use `--read-only` for passive
inspection. The local supervisor serializes up to 16 admitted jobs, waits
for cooperative checkpoints and retains history on disk. A host is
responsible for callback deadlines, external effects, profile backups,
retention, and what information projections may disclose. A digest can
detect ordinary corruption against a trusted record. It cannot prove the
truth of the inputs or protect against a malicious owner.

## Open gates and when to return

The [frozen assessment](https://github.com/estill01/libRSI/tree/91a1f44e6906d1cfed60d0f7c879b2180fa4ccad/docs/implementation/audit)
examined 362 original requirements, 12 Exchange tasks and 20 contextual
transfer tasks. Its findings remain **382 covered, 3 partial, 3 inconclusive
and 6 external**. Of 196 original module-level references, 195 had a covered
judgment and one depended on CI. Those are historical judgments. The
current checks do not reclassify them. The plan checks predecessor hashes.
The [retained discovery inputs](../audit/retain.py) include the previous
routing runtime so the [predecessor verifier](../verify_predecessor.py)
can still reconstruct its own release.

| Gate | Required evidence |
| --- | --- |
| **External participation · O-35** | [T-13](../audit/field-readiness.md) needs a feasible preregistered comparison, a current reviewed source and consenting independent projects. The earlier projected effect was infeasible. [T-14](../audit/compatibility/README.md) needs a separate interpretation and compatibility review. T-15 waits for both, including failures, costs and protected groups. |
| **Production · O-36** | R-03 requires representative supported deployments, load and fault testing, independent worker recovery and authorized rollback of actual effects. A local demonstration cannot close it. Validate each real provider separately with approved data and spending. |
| **Release evidence** | CI and the broad regression and coverage program were skipped. REV-4, EXT-032, DSC-088 and DEP-004 retain their [prior limits](../audit/release.md#outstanding-evidence). ADP-020 and AUD-007 still need historical inputs or pinned tools. No general release or publication is implied. |
| **Scientific effectiveness** | E2E-009, DSC-084 and EX-8 remain inconclusive about incremental or transferable gains. A stronger claim needs new independent cases and a prespecified comparison with simpler alternatives. |

Maintain the existing interfaces and regressions. Reopen foundational
work for a reproducible failure, a concrete downstream integration that the
current contracts cannot express, an operational incident, or new evidence
that changes the decision. No additional open-ended research is required for
the local handoff.
