"""Upgrade a pending local pass without changing the saved native quote."""

from __future__ import annotations

import runpy
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi import LearningCase, LocalLearningStore
from librsi.application import VERIFY_APPLICATION_ACTION_KIND
from librsi.facade import learning
from librsi.improvement import ImprovementRequest

make_loop = runpy.run_path(str(Path(__file__).parents[1] / "examples/adaptive_strategy.py"))[
    "make_loop"
]


@pytest.mark.slow
@pytest.mark.parametrize("version,units", [(1, 1), (2, 1), (1, 2)])
def test_resume_after_receipt_requires_the_original_improvement_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: int, units: int
) -> None:
    shadow = tuple(
        LearningCase(f"shadow{i}", {"base": i * 10, "target": i * 11 + 3}) for i in (2, 3)
    )
    improve = learning.improve

    def prior(host: Any, request: ImprovementRequest, *rest: Any) -> Any:
        # Older releases serialized the fixed, zero-retry pass without
        # allocation_version. Keep every other request field for replay.
        assert request.budget.allocation_version == 2
        budget = replace(request.budget, allocation_version=version, max_resource_units=units)
        prior_request = replace(request, budget=budget, lineage=(*request.lineage[:-1], budget.ref))
        return improve(host, prior_request, *rest)

    with LocalLearningStore(
        tmp_path, profile_id="audit", initial_configuration={"offsets": [1]}
    ) as store:
        loop = make_loop(store)
        for i in (0, 1):
            loop.run_task(LearningCase(f"training{i}", {"base": i * 10, "target": i * 11 + 3}))
        baseline = store.active
        remember = store.remember

        def pause(pass_id: str, key: str, record: Any) -> None:
            remember(pass_id, key, record)
            if (
                getattr(getattr(record, "action", None), "kind", None)
                == VERIFY_APPLICATION_ACTION_KIND
            ):
                raise KeyboardInterrupt

        with monkeypatch.context() as patch:
            patch.setattr(learning, "improve", prior)
            patch.setattr(store, "remember", pause)
            with pytest.raises(KeyboardInterrupt):
                loop.learn("check", shadow_cases=shadow, activate=True)
        assert store.pending_pass == "check"
        applied = store.active
        assert applied != baseline
        original = store.runtime.resume("check:improvement")
        assert original is not None

    with LocalLearningStore(tmp_path, profile_id="audit") as store:
        loop = make_loop(store)

        def unexpected(*args: Any, **kwargs: Any) -> None:
            pytest.fail("the saved pass must not repeat any external observations or effects")

        for obj, name in (
            (loop.adapter, "evaluate"),
            (loop.proposer, "respond"),
            (loop.reviewer, "review"),
            (store, "apply_snapshot"),
        ):
            monkeypatch.setattr(obj, name, unexpected)
        if units != 1:
            with pytest.raises(ValueError, match="envelope has drifted"):
                loop.learn("check", shadow_cases=shadow, activate=True)
            assert store.pending_pass == "check"
        else:
            result = loop.learn("check", shadow_cases=shadow, activate=True)
            assert result.adopted and store.pending_pass is None
            saved = result.native.request.improvement.request
            assert saved.budget.allocation_version == version
            assert saved.ref == original.run.intent
            assert (
                loop.learn("check", shadow_cases=shadow, activate=True).native.root
                == result.native.root
            )
        assert store.active == applied
        assert store.runtime.resume("check:improvement") == original
