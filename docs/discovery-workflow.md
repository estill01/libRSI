# From an application to a decision

Use the [project and service guide](discovery-guide.md) for installation
and registration. Start with a disposable directory. The following
demonstrations run offline from an installed package and a checkout or
source archive. They require no credentials. The two project examples
require working Linux seccomp and `libseccomp.so.2`.

```bash
python -I examples/discovery_support.py --activation --output support.json
python -I examples/discovery_project.py project-review --seed 91723
python -I examples/discovery_math.py --directory math-review
python -I examples/discovery_learning.py > learning.json
```

Pass fresh paths to start independent demonstrations. Running a project
adapter in isolation is one layer of protection. The operator must also
control mounts, permissions, load, data, dependencies and service identities.
Use a dedicated low-privilege host for unfamiliar projects.

## Find and verify a better ticket router

[The support application](../examples/discovery_support.py) contains
separate lookup and reasoning stages. Its owner requests a 10% relative
accuracy gain, no loss of required behavior and no increases in operating
cost or p95 latency. Investigation should continue past the target until
returns diminish. The application receives only tickets and a configuration.
The independent evaluator keeps the reference destinations. Every direct
cohort contains 100 tickets from ten distinct accounts, ten events per
account. Development, confirmation, verification, audit and monitoring
use separate panels.

The finite target is 0.80 × 1.10 = 0.88. Nine corrected lookups and one
new mistake give a net improvement of eight tickets. Formatting changes
alone leave the loss unchanged. A distractor helps check for confounding.
An ideal substitution uses the development labels to diagnose headroom
and is excluded from deployment. A more expensive configuration gets
every answer right but increases both simulated serving cost and p95.

| Decision | Accuracy | Cumulative investigation cost in simulated dollars |
| --- | ---: | ---: |
| Baseline | 80% | 0 |
| First independent milestone, expanded index | 88% | 18 |
| Final audit, expanded index and contextual decision | 90% | 67 |
| Decline further work | 90% historical audit | 67 |
| Approve one more trial including a new audit | 90% historical milestone | 72 |

The last two rows describe separate branches. In the default branch the
original configuration remains active. Each accepted ticket still has one
well-formed response. The fixture price stays at $0.01 per ticket and
p95 stays at 23 simulated milliseconds. These are controlled population
results. They say nothing about satisfaction or the latency of a live
support system.

The example verifies the handoff in a fresh copy, checks that a formerly
missed expression now routes correctly and restores the original bytes.
With `--activation` it also exercises a third branch on a copy of the
closed local profile. An explicit owner approval is followed by new
measurements. A later protected regression restores the baseline. A
separate host would have to authorize, perform, verify and undo any
external deployment.

Vary the workload independently of the chooser by calling
`investigate(path, cause="reason")` or
`investigate(path, cause="exhausted")` in the example module. The first
case changes which stage has the larger measured gain. The second
finds no feasible beneficial change and declines to buy low-value
information. Both reuse the same operators, limits and controller.

## Follow the same decision path on another target

The public `DiscoveryClient` wraps registered `Sessions`. Legacy
`librsi.discovery.Discovery` remains the procedural knowledge record.
The owner registers an immutable `DiscoverySpec` on a `Host`. The
specification binds the actor, profile, environment, prices, dependencies,
source versions and permitted actions. Bump the registration revision
when changing an executable callback. Reuse the original profile only
under the same authority and evidence boundary.

1. Preview a goal and hard limits. Resolve any missing input, then pass
   the exact preview root to `run`. The root pins the authorized plan.
   A registration can limit which policies callers may choose.
2. Bind static `Route` entries to host prices and cohort sizes. An
   optional pure callback maps a `Development` view to `Proposal`
   values. It can use measured scores, permitted features, matching probes
   and previously evaluated configurations. Neither private comparisons
   nor a hidden reference belong in that callback. It cannot override
   host prices or sampling, reuse a diagnostic configuration as a
   deployable one, or grant its own permissions. Each offered configuration
   stays bound to its original method, even if it was never selected. Register paid preparation
   as a metered action. Never initiate paid work from the pure callback.
3. The controller recomputes eligible actions after observations.
   [Diagnosis and pricing](discovery-decisions.md) use measurements when
   present and mark assumptions. Include preparation, acquisition,
   comparison, confirmation, verification and final audit in the grant.
   The ledger retains failures and unresolved charges. See the
   [parallel evaluation contract](discovery-parallel.md) for concurrent
   development measurements.
4. Set an action's `review_risks` and `review_checks` together to require
   further consent. Review the exact method, proposed change, price, checks
   and alternatives in `discovery.scope_review`. Acceptance releases only
   that proposal under the existing allowance. Refusing expansion keeps
   the incumbent and can use the already reserved closing audit. Declining
   the investigation cancels future work. A changed objective, measurement
   contract or environment requires a new plan.
5. Inspect `first_hit_round`, `first_hit_cost`, `best`, `audit_supported`,
   `recommendation_current` and `active_version` separately. A high
   development measurement may fail a gate. A previously confirmed target
   may later lose audit or monitoring support. The audit supplies no tuning
   labels. The projected result and the active revision have different jobs.
6. At a plateau inspect `discovery.ceilings`, `discovery.next` and the
   forecast. Each suggested continuation includes the terminal checks.
   Review its uncertainty, restrictions and expected future demand. Submit
   the checkpoint plus a fresh approval ID and a bounded amount, or decline.
   A hypothetical price grants no spending authority. A finite search
   rarely establishes a mathematical performance bound.
7. Use `replay` to reconcile decision and invoice IDs after a restart.
   Use `export` to obtain an actionable no-change decision or a qualified
   artifact. Verify it against the independent manifest root. Test it in
   a disposable copy under the approved environment and dependencies before
   requesting a local application.

## Recover an interrupted operation

| Observed state | Operator response |
| --- | --- |
| Pending information request | Check the registered question ID and source, then submit the authoritative answer and inclusive bill. |
| Uncertain evaluator charge | Reconcile its original action ID with a known invoice. The failed measurement supplies no evidence. |
| Grant expired after a local change | Replay the exact application approval. Recovery checks the lifecycle pass before settling the original fee. A change awaiting verification can be restored without a new paid call. |
| Monitoring payment disputed | Settle the bill first. Retry the approval or monitoring operation. Other applications on this target remain fenced. |
| Consent withdrawn | Repeat `rollback` with the exact artifact root and withdrawal ID. A cancelled account can still restore a settled local revision. |
| New source version or changed target | Reinspect the target, recheck rights and request fresh evidence. A stale approval cannot transfer to the new plan. |

Never invent a zero invoice for a timed-out operation. Keep the profile,
its lifecycle database, proof directory and evidence together when moving
or restoring state. Copy only a closed profile with all writers stopped.
Keep the operator's transaction, privacy and backup controls around this
local store. Recovering a local journal cannot determine the outcome of
an unrecorded remote change.

## Other end-to-end examples

- [Project inspection](../examples/discovery_project.py) turns a small
  directory with literal tests into a reversible source patch. It measures
  comparisons on independent lists and checks the generated code against
  trusted outputs. Unsupported programs ask for a host binding.
- [Mathematical reformulation](../examples/discovery_math.py) evaluates
  exact binomial coefficients under different input regimes. It measures
  arithmetic work, charges dispatch overhead and rejects an inaccurate
  shortcut. See [invention](discovery-invention.md) and
  [bounded routing](discovery-routing.md).
- [Repeated investigations](../examples/discovery_learning.py) purchase
  permitted labels, retain a procedure, compare a revised policy to a
  matched control, encounter drift, withdraw harmful advice and qualify
  again. The fixture reports the research cost separately. See
  [information rights](discovery-information.md) and
  [research memory](discovery-learning.md).

These are acceptance controls. For empirical comparisons, effect sizes,
negative outcomes and field limitations, use the
[study report](discovery-studies.md).
