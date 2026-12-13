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
collect independent fresh observations under the new conditions and pass
`dependencies` with current digests to an authorized `monitor` call. Restore
parents first. Reactivation cannot remove a dependency or change its name.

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
