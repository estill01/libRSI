"""Cross-check the recovery presentation against independently reopened native records."""

from pathlib import Path
from typing import Any

import pytest

from librsi import LocalLearningStore
from librsi.lifecycle import Lifecycle
from librsi.observatory._recovery_demo import DEMO
from librsi.observatory.contracts import Context


@pytest.mark.slow
def test_recovery_and_rollback_match_serving_and_learning_journals(tmp_path: Path) -> None:
    events: list[dict[str, Any]] = []
    result = DEMO.run(Context("recovery", tmp_path, events.append, lambda: None))
    evidence = {e["source"]: e["evidence"] for e in events}
    pending = evidence["LocalLearningStore.pending_pass"]
    assert pending["active"] == evidence["AdaptiveLoop.preflight"]["baseline"]
    assert pending["pending"] == result.evidence["pass"]
    assert evidence["ReasoningResult.propose"]["extra_meals"] == [4, 2]
    assert [e["sample"]["value"] for e in events if e["sample"]] == [4, 0, 4, 0]
    assert [e["usage"]["evaluations"] for e in events if e["kind"] == "experiment"] == [
        2,
        8,
        12,
        16,
    ]
    assert events[-1]["usage"] == result.to_dict()["usage"] == DEMO.limits
    assert result.decision == "withdrawn"
    verified = evidence["LearningAttempt.report"]
    assert verified["mode"] == "disjoint" and verified["repeated"] == 0
    assert verified["verification"]["wins"] == 2
    assert verified["revision"] == evidence["CandidateReview"]["candidate"]
    assert verified["revision"] == evidence["Lifecycle.adopt"]["next_task_revision"]
    with LocalLearningStore(tmp_path / "profile", profile_id="meal-planner") as store:
        assert store.pending_pass is None and store.active.root == verified["revision"]
        assert len(store.feedback()) == 3  # Two feedback days plus one subsequent task.
    with Lifecycle(tmp_path / "service.sqlite") as registry:
        historical = registry.adoption_result("meal-planner", pass_id=result.evidence["pass"])
        assert historical.native.root == result.evidence["native"] == verified["native"]
        assert historical.adopted and historical.strategy_after.state == {"extra": 4}
        assert registry.active("meal-planner") == {"extra": 0}
        initial, adopted, review, rollback = registry.history("meal-planner")
    assert initial["state"]["active"] == rollback["state"]["active"]
    assert adopted["state"]["active"] == review["state"]["active"] == {"extra": 4}
    assert review["kind"] == "recommendation" and not review["authorized"]
    assert rollback["kind"] == "deactivate" and rollback["authorized"]
    assert review["decision"] == rollback["decision"]
    assert rollback["decision"]["reason"] == "protected_failure"
    assert rollback["decision"]["failure_ids"] == (result.evidence["failure"],)
    assert rollback["root"] == result.evidence["head"]
    assert evidence["Lifecycle.monitor"]["reviewed_head"] == review["root"]


def test_explicit_stop_is_distinct_from_demo_interruption(tmp_path: Path) -> None:
    class Cancelled(BaseException):
        pass

    events: list[dict[str, Any]] = []

    def stop() -> None:
        if events and events[-1]["kind"] == "checkpoint":
            raise Cancelled

    with pytest.raises(Cancelled):
        DEMO.run(Context("stop", tmp_path, events.append, stop))
    assert events[-1]["usage"]["evaluations"] == 2
    assert events[-1]["usage"]["compute_units"] == 0
    with LocalLearningStore(tmp_path / "profile", profile_id="meal-planner") as store:
        assert store.pending_pass == "walk-ins"
        assert store.active.state == {"extra": 0}
        assert len(store.feedback()) == 2
    assert not (tmp_path / "service.sqlite").exists()
