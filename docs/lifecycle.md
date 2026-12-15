# Serving verified revisions

`librsi.lifecycle.Lifecycle` keeps the serving configuration separate from
experiments. A component name equals the adaptive profile ID. The registry
promotes a revision only after replaying its native result and checking
independent review, fresh receipt-bound verification, target identity and
both configurations. The host explicitly delegates authority for each write.

## Publish and monitor

Given an adopted `LearningResult` from an isolated
[adaptive pass](adaptive-operation.md), use the exact baseline and profile
name. The example deliberately supplies a protected failure to exercise
suspension and rollback.

```python
from librsi.lifecycle import Lifecycle
from librsi.longitudinal import EffectivenessPolicy, Observation

def publish_then_suspend(database, name, initial, result):
    with Lifecycle(database, compress=True) as registry:
        prior = registry.initialize(name, initial)
        registry.adopt(
            name,
            expected=prior,
            configuration=result.strategy_after.state,
            result=result,
            context="production-v1",
            now=10,
            authorized=True,
        )
        incident = Observation(
            evidence_id="monitor-11",
            subject=registry.subject(name),
            context="production-v1",
            observed_at=11,
            disposition="rejected",
            protected_failure=True,
        )
        decision = registry.monitor(
            name, observations=(incident,), now=11, context="production-v1",
            policy=EffectivenessPolicy(max_age=30), authorized=True,
        )
        assert decision.action == "deactivate"
        assert registry.active(name) == prior
        return decision
```

Use a stable initial seed on reopen. Each component's serving pointer and
decision history change in one SQLite transaction. Publication checks the
currently served configuration against `expected` and records the entire
verified native proof. Replaying a previously suspended activation cannot
publish it again. Read `history(name)` to inspect the hash-linked event log.
`adoption_result(name, pass_id=...)` verifies the retained bytes and reconstructs
the original native decision.

The registry manages local configuration pointers. Hosts that change external
services still own authorization, effect reconciliation and rollback there.
The initial configuration is the host's trusted baseline. With no safe
fallback, suspension makes `active` raise `RequalificationRequired`.

## Decide when to requalify

Schedule `monitor` on new evidence, drift or the prior decision's
`next_review_at` using one monotonic tick scale. Without `authorized=True`
the call retains the evidence and recommendation without moving the serving
pointer. The tracked subject remains the monitored revision even while a
fallback serves requests. Bind every observation to this subject. Use
`Observation.from_assessment` when a full comparative assessment exists.
The host authenticates direct observations and reviewers.

[EffectivenessPolicy](longitudinal.md) determines approval expiry,
suspension, retirement and reactivation. A changed operating context marks
previous evidence stale. A new positive review must postdate a suspension or
retirement. Explicitly rejected or harmful outcomes can suspend immediately.

Pin a dependent component with
`dependencies={"parent": digest(registry.active("parent"))}` using
`librsi.identity.digest`. Publication or withdrawal of the parent suspends
affected dependents transitively in the same transaction. For each dependent,
restore the parents first. Collect fresh observations under the new
conditions and pass `dependencies` with current digests to **both** the
advisory and authorized `monitor` calls. Reactivation cannot remove a
dependency or change its name.

A [maintenance tick](autonomous.md#monitor-replace-and-recover) checks the
target's pins before reserving examples or resuming measurements. If a
dependency changes, the registry suspends the dependent and changes its
history head. The tick checks the head before each target and evaluator
call and again when recording the decision. A running callback can finish.
The host still owns cancellation and reconciliation of external effects.

For a direct review, hold the registry open and bind the observations to
the same parent versions throughout. The following example takes a
host-supplied `assess` function returning an independent `Observation`.
The host must actually run that function against the specified revisions.

```python
from librsi.identity import digest
from librsi.longitudinal import EffectivenessPolicy

def review_dependent(registry, name, parent, now, assess):
    head = registry.history(name)[-1]
    pins = {parent: digest(registry.active(parent))}
    check = registry.review_guard(
        name, expected_head=head["root"], dependencies=pins,
    )
    check()
    observation = assess(head["state"]["subject"], pins, now)
    return registry.monitor(
        name, observations=[observation], policy=EffectivenessPolicy(max_age=5),
        now=now, dependencies=pins, expected_head=head["root"],
        authorized=False,
    )
```

Inspect the resulting event's `review_dependencies` while the subject awaits
a new binding. For a later authorization, pass those pins, the reviewed
event's root as `expected_head`, the same context and the current time.
A changed head requires a fresh decision. Unpinned observations recorded
while awaiting a new binding, including those from older profiles, remain
in history. They retain adverse findings and cannot confirm reactivation
or clear a fallback failure. Supplying pins only at authorization cannot
retroactively qualify an earlier observation.

## Enforce a fallback review

An [autonomous maintenance tick](autonomous.md#monitor-replace-and-recover)
checks both revisions when a fallback exists. If the fallback fails a
protected constraint, an advisory tick records the failure in
`fallback_review` and leaves serving unchanged. To apply the recommendation
later, inspect the event and pass its exact head to the authorized call.

```python
review = registry.history(name)[-1]
decision = registry.monitor(
    name, policy=EffectivenessPolicy(max_age=5), now=review["now"],
    context=review["decision"]["context"],
    authorized=True, expected_head=review["root"],
)
```

An intervening event makes that head stale. Reopen the history and review
the new decision before authorizing it. A pending failure follows the exact
fallback for this adoption across restarts and intervening observations.
The authorized event links to the failure in `fallback_review_source` when
it enforces an earlier review. Withdrawal also stops an already serving
fallback and suspends dependents. The decision's `action` describes the
tracked revision, so check the serving pointer even when it says `retain`.

Before withdrawal, a strictly later paired check can clear a pending
failure. Its evidence must still be current at authorization. The history
records the measured pair in `fallback_check` and links a clearance to both
the prior failure and new evidence in `fallback_clearance`. Silence, a
same-tick pass, a tracked-only observation and the passage of time cannot
clear the failure. A withdrawn fallback remains available for comparisons
only.

For direct monitoring, report failed metrics with `fallback_violations` and
the exact `expected_head` sampled. Set `fallback_checked=True` only after
measuring both revisions against the same protected criteria. Supply that
head, one fresh observation of the tracked subject in the current context
and tick, and all failed fallback metrics. An empty sequence with this
attestation means the measured fallback passed. The host authenticates
the measurement and grants authority separately.

## Check two independent adoptions together

Use `investigate_adoptions` after both components have separately passed
native verification and entered service. Supply each exact pass ID and an
evaluator revision. The evaluator receives a frozen mapping of component names
to configurations. Every case runs four times with both changes, each change
alone and both original baselines. Keep the evaluator free of serving effects.

For example, suppose two schedulers independently raised their worker counts
from one to two. The host has capacity for three workers. The following
function assumes both named passes have been published under the default
context and that tick 12 follows publication.

```python
from librsi.longitudinal import EffectivenessPolicy
from librsi.resources import Budget, Ledger

def check_capacity(registry):
    def evaluate(pair, sample):
        total = pair["ingest"]["workers"] + pair["export"]["workers"]
        return min(total, sample["capacity"]), total <= sample["capacity"]

    study = registry.investigate_adoptions(
        {"ingest": "ingest-pass-2", "export": "export-pass-3"},
        study_id="shared-capacity-12",
        evaluator_revision="worker-limit-v1",
        cases=({"capacity": 3}, {"capacity": 4}),
        evaluate=evaluate,
        ledger=Ledger(Budget(evaluations=8)),
        now=12,
    )
    (contrast,) = study["analysis"]["overall"]["interactions"]
    assert contrast["effect"] == -0.5
    assert len(study["protected_failures"]) == 1
    return study["root"]

def withdraw_export_with_approval(registry):
    return registry.monitor(
        "export",
        interaction_id="shared-capacity-12",
        policy=EffectivenessPolicy(max_age=10),
        now=13,
        authorized=True,
    )
```

The interaction measures how much one change's effect differs when the
other is present. It is descriptive. The example's negative contrast alone
cannot justify a rollback. A protected failure must occur with both changes
present, and all three control configurations must pass on every case.
An authorized host chooses which component to suspend. The policy checks
the original measurement time and records the study root as failure evidence.
Any intervening decision on either component blocks that use of the study.
Restoring the suspended component requires fresh independent review.

The registry rejects dependent pairs, missing native proofs and unavailable
baselines. It checks both serving histories during sampling and commits the
complete report to both histories together. Repeating the same completed
request returns the saved result without new measurements.
`registry.interaction_result("ingest", study_id="shared-capacity-12")`
checks both proofs and recomputes the contrast after restart or rollback.
The journal retains case digests, measurements and admissibility flags.
The host supplies independent cases and reconciles costs for interrupted
work that did not commit.

## Develop a simpler replacement

```python
from librsi.lifecycle import Lifecycle
from librsi.resources import Budget, Ledger

with Lifecycle() as registry:
    registry.initialize("solver", {"base": 1, "unused": True, "bonus": 2})
    study = registry.investigate(
        "solver",
        components=("unused", "bonus"),
        cases=({"x": 3}, {"x": 5}),
        evaluate=lambda config, case: (
            case["x"] + config.get("bonus", 0), True
        ),
        costs={"unused": 5, "bonus": 1},
        ledger=Ledger(Budget(evaluations=8)),
    )
    assert study.candidates[0]["removed"] == ("unused",)
    assert study.candidates[0]["cost_saving"] == 5
```

The evaluator returns a measurement and an admissibility flag. The study
measures the full configuration and all single and paired deletions on common
cases. Use `exhaustive=True` for all subsets of at most twelve removable keys.
The [component analysis](components.md) retains interactions, redundancy,
counterproductive effects and any unverified minima. Passing suggestions
separate cost savings from quality gain. An investigation cannot publish its
own suggestions. Qualify them on fresh data before calling `adopt`.

Run `python -m pytest tests/test_managed_lifecycle.py` to exercise the example
mechanisms, including verified adoption and rollback across reopen.
