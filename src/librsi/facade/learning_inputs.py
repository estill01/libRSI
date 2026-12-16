"""Freeze learning context and bounded follow-up admission before host calls."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast

from ..identity import FrozenMap, digest, thaw
from ..records import Observation, record_from_dict
from .learning_history import attempt, ordered_inputs
from .learning_host import case_from_record
from .learning_records import STAGE_BINDING, LearningCase, LearningPolicy, binds_stage
from .learning_store import LearningStore

_DEFAULTS = {"history_limit": 2, "reflect_on_failure": False, "max_followups": 1}
_UNSUCCESSFUL = frozenset(
    {
        "failed",
        "no-supported-revision",
        "no-useful-improvement",
        "governance-rejected",
        "governance-failed",
        "rolled-back",
        "application-failed",
    }
)


def cases(policy: LearningPolicy, values: Sequence[LearningCase]) -> tuple[LearningCase, ...]:
    if not isinstance(values, Sequence):
        raise TypeError("evaluation cases require a finite sequence")
    if not 2 <= len(values) <= policy.max_cases:
        raise ValueError("evaluation case count must be between 2 and max_cases")
    items = tuple(values)
    if any(not isinstance(item, LearningCase) for item in items):
        raise TypeError("evaluation cases must be LearningCase values")
    if len({item.case_id for item in items}) != len(items):
        raise ValueError("evaluation case ids must be unique")
    if len({digest(item.payload) for item in items}) != len(items):
        raise ValueError("evaluation cases must contain distinct payloads")
    return items


def _keys(policy: LearningPolicy, case: LearningCase) -> set[tuple[str, str]]:
    keys = {("case", case.case_id), ("payload", digest(case.payload))}
    if policy.group_key:
        group = case.payload.get(policy.group_key)
        if group is None or (isinstance(group, str) and not group.strip()):
            raise ValueError("every case needs a nonempty grouping key")
        keys.add(("group", digest(group)))
    return keys


def _disjoint(
    policy: LearningPolicy, new: Sequence[LearningCase], old: Sequence[LearningCase]
) -> None:
    blocked = {key for case in old for key in _keys(policy, case)}
    if any(blocked & _keys(policy, case) for case in new):
        raise ValueError("evaluation cases must be fresh held-out ids, payloads and groups")


def _heldout(previous: Sequence[Observation]) -> tuple[LearningCase, ...]:
    return tuple(
        case_from_record(row)
        for inputs in previous
        for key in ("shadow", "verification")
        for row in _records(inputs, key)
    )


@dataclass(frozen=True)
class LearningPlan:
    """Upper bounds for a new pass. Backend and evaluator internals are host-owned."""

    unused: int
    duplicates: int
    protected: int
    incompatible: int
    eligible: int
    selected: int
    due: bool
    adapter_calls: int
    proposer_calls: int
    reviewer_calls: int
    model_calls: int | None = None
    cost_usd: float | None = None


def selection(
    store: LearningStore,
    policy: LearningPolicy,
    adapter_id: str,
    previous: Sequence[Observation],
    *,
    shadow_count: int,
    verification_count: int,
    activate: bool,
) -> tuple[tuple[Observation, ...], LearningPlan]:
    if type(activate) is not bool or any(
        type(n) is not int or n < 2 or n > policy.max_cases
        for n in (shadow_count, verification_count)
    ):
        raise ValueError("invalid case count or activation choice")
    consumed = {item["root"] for row in previous for item in row.value["feedback"]}
    protected = {key for case in _heldout(previous) for key in _keys(policy, case)}
    seen: set[str] = set()
    eligible: list[Observation] = []
    unused = duplicate = blocked = incompatible = 0
    # Indexed stores avoid materializing previously consumed task artifacts.
    # External stores retain the original portable feedback contract.
    fetch_unused = getattr(store, "unused_feedback", None)
    available = store.feedback() if fetch_unused is None else fetch_unused(consumed)
    for row in reversed(available):
        if row.root in consumed:
            continue
        unused += 1
        if row.value["adapter_id"] != adapter_id or not policy.accepts(row):
            incompatible += 1
            continue
        case = case_from_record(cast(Observation, record_from_dict(thaw(row.value["case"]))))
        if protected & _keys(policy, case):
            blocked += 1
            continue
        payload = digest(case.payload)
        if payload in seen:
            duplicate += 1
            continue
        seen.add(payload)
        eligible.append(row)
    chosen = tuple(reversed(eligible[: min(policy.max_feedback, policy.max_cases)]))
    n = len(chosen)
    due = n >= policy.min_new_feedback and store.pending_pass is None
    return chosen, LearningPlan(
        unused,
        duplicate,
        blocked,
        incompatible,
        len(eligible),
        n,
        due,
        (policy.max_candidates + 3) * n
        + 2 * shadow_count
        + (2 * verification_count if activate else 0)
        if due
        else 0,
        1 + int(policy.reflect_on_failure and bool(previous)) if due else 0,
        int(due),
    )


def _records(inputs: Observation, key: str) -> tuple[Observation, ...]:
    return tuple(cast(Observation, record_from_dict(thaw(row))) for row in inputs.value[key])


def prepare(
    store: LearningStore,
    *,
    policy: LearningPolicy,
    adapter_id: str,
    proposer_id: str,
    reviewer_id: str,
    pass_id: str,
    shadow: tuple[LearningCase, ...],
    verification: tuple[LearningCase, ...],
    activate: bool,
    repeat_verification: bool = False,
    follow_up_to: str | None,
) -> Observation | None:
    if not isinstance(pass_id, str) or not pass_id.strip() or type(activate) is not bool:
        raise ValueError("learning requires a pass id and boolean activation choice")
    if follow_up_to is not None and (
        not isinstance(follow_up_to, str) or not follow_up_to.strip() or follow_up_to == pass_id
    ):
        raise ValueError("follow-up requires a different predecessor pass id")
    configuration: dict[str, Any] = {
        "policy": policy.to_dict(),
        "adapter_id": adapter_id,
        "proposer_id": proposer_id,
        "reviewer_id": reviewer_id,
        "activate": activate,
        "follow_up_to": follow_up_to,
        "shadow": [item.record.to_dict() for item in shadow],
        "verification": [item.record.to_dict() for item in verification],
        "verification_mode": "repeat" if repeat_verification else "disjoint",
    }
    existing = store.pass_input(pass_id)
    if existing is not None:
        # Old passes retain their original request shape. Only newly introduced
        # default options are elided; enabling/changing one rejects exact replay.
        binds_stage(existing)
        saved = existing.value["configuration"]
        for key, default in _DEFAULTS.items():
            if key not in saved["policy"] and configuration["policy"][key] == default:
                configuration["policy"].pop(key)
        if "follow_up_to" not in saved and follow_up_to is None:
            configuration.pop("follow_up_to")
        if existing.value.get("learning_version") != 3:
            configuration.pop("verification_mode")
        if digest(saved) != digest(configuration):
            raise ValueError("pass id already names different configuration or cases")
        return existing
    if store.pending_pass is not None:
        raise RuntimeError("another learning pass is pending")
    if repeat_verification:
        if shadow != verification:
            raise ValueError("repeat verification must remeasure the shadow cases")
    else:
        _disjoint(policy, verification, shadow)
    previous = ordered_inputs(store)
    baseline = store.active
    scoring = FrozenMap(policy.scoring())
    fields = set(scoring) | {"additional_objectives", "guardrails", "objective_priorities"}
    compatible = tuple(
        row
        for row in previous
        if row.target_snapshot == baseline
        and row.value["configuration"]["adapter_id"] == adapter_id
        and {key: row.value["configuration"]["policy"].get(key) for key in fields}
        == {key: scoring.get(key) for key in fields}
    )
    selected = list(compatible[-policy.history_limit :]) if policy.history_limit else []
    inspected = {}
    depth = 0
    if follow_up_to is not None:
        predecessor = next(
            (row for row in compatible if row.value["pass_id"] == follow_up_to), None
        )
        if predecessor is None:
            raise ValueError("follow-up baseline or scoring differs from its predecessor")
        prior = attempt(store, predecessor)
        inspected[predecessor.root] = prior
        if prior.disposition not in _UNSUCCESSFUL:
            raise ValueError("follow-up requires a completed unsuccessful predecessor")
        depth = predecessor.value.get("follow_up_depth", 0) + 1
        allowance = min(policy.max_followups, predecessor.value.get("follow_up_allowance", 1))
        if depth > allowance:
            raise ValueError("follow-up allowance exhausted")
        if any(row.value["configuration"].get("follow_up_to") == follow_up_to for row in previous):
            raise ValueError("predecessor already has a follow-up; resume it")
        if not policy.history_limit:
            raise ValueError("follow-up requires retained history")
        selected = (
            [row for row in selected if row != predecessor][-(policy.history_limit - 1) :]
            if policy.history_limit > 1
            else []
        )
        selected.append(predecessor)
        feedback = _records(predecessor, "feedback")
    else:
        allowance = policy.max_followups
        feedback, plan = selection(
            store,
            policy,
            adapter_id,
            previous,
            shadow_count=len(shadow),
            verification_count=len(verification),
            activate=activate,
        )
        if not plan.due:
            if plan.incompatible and plan.unused >= policy.min_new_feedback:
                raise ValueError("feedback scoring semantics changed; use a separate profile")
            if plan.protected and plan.unused >= policy.min_new_feedback:
                raise ValueError("insufficient feedback outside protected held-out cases")
            return None
    if any(row.value["adapter_id"] != adapter_id or not policy.accepts(row) for row in feedback):
        raise ValueError("feedback scoring semantics changed; use a separate profile")
    training = cases(
        policy,
        tuple(
            case_from_record(cast(Observation, record_from_dict(thaw(row.value["case"]))))
            for row in feedback
        ),
    )
    old_heldout = _heldout(previous)
    _disjoint(policy, training, old_heldout)
    _disjoint(
        policy,
        tuple(case_from_record(row) for inputs in selected for row in _records(inputs, "training")),
        old_heldout,
    )
    old_cases = (
        *training,
        *old_heldout,
        *(case_from_record(row) for inputs in previous for row in _records(inputs, "training")),
    )
    _disjoint(policy, shadow, old_cases)
    _disjoint(policy, verification, old_cases)
    historical = tuple(
        (inspected[row.root] if row.root in inspected else attempt(store, row)).feedback
        for row in selected
    )
    inputs = Observation(
        kind="learning.pass",
        target_snapshot=baseline,
        value={
            "pass_id": pass_id,
            "learning_version": 3,
            "measurement_binding": STAGE_BINDING,
            "sequence": 1 + max((row.value.get("sequence", 0) for row in previous), default=0),
            "configuration": configuration,
            "feedback": [row.to_dict() for row in feedback],
            "training": [case.record.to_dict() for case in training],
            "shadow": configuration["shadow"],
            "verification": configuration["verification"],
            "history": [row.to_dict() for row in historical],
            "follow_up_depth": depth,
            "follow_up_allowance": allowance,
        },
        source_refs=(
            baseline.ref,
            *(row.ref for row in feedback),
            *(row.ref for row in historical),
        ),
    )
    store.begin_pass(inputs)
    return inputs
