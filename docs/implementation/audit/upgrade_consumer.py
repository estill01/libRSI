"""Pause after recording verification, then recover with a second installed wheel."""

from __future__ import annotations

import argparse
import json
import platform
import runpy
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from docs.implementation.audit.wheel_checks import build, observe, require

type Row = dict[str, Any]
WRITER = "3239f26"
EXAMPLE = "examples/adaptive_strategy.py"


class Pause(BaseException):
    """A controlled interruption after the verifier returns a receipt."""


def exercise(directory: Path, make: Any, *, timeout: bool, saved: Row | None) -> Row:
    from librsi import LearningCase, LocalLearningStore
    from librsi.application import (
        APPLY_CANDIDATE_ACTION_KIND,
        ROLLBACK_APPLICATION_ACTION_KIND,
        VERIFY_APPLICATION_ACTION_KIND,
    )

    def pair(phase: str, start: int) -> tuple[LearningCase, ...]:
        return tuple(
            LearningCase(f"{phase}-{i}", {"base": i * 10, "target": 11 * i + 3})
            for i in (start, start + 1)
        )

    profile = "timeout" if timeout else "passed"
    path = directory / profile
    shadow = pair("shadow", 2)
    fresh = pair("verification", 4)
    if saved is None:
        path.mkdir()
        with LocalLearningStore(
            path, profile_id=profile, initial_configuration={"offsets": [1]}
        ) as store:
            loop = make(store)
            for row in pair("train", 0):
                loop.run_task(row)
            original = store.active.root
            remember = store.remember
            score = loop.adapter.evaluate
            seen: list[str] = []

            def measure(config: Any, case: LearningCase) -> Any:
                if case.case_id.startswith("verification-"):
                    seen.append(case.case_id)
                    if timeout:
                        raise TimeoutError("verification time expired")
                return score(config, case)

            def record(pid: str, key: str, event: Any) -> None:
                remember(pid, key, event)
                if (
                    getattr(getattr(event, "action", None), "kind", None)
                    == VERIFY_APPLICATION_ACTION_KIND
                ):
                    raise Pause(event.root)

            loop.adapter.evaluate = measure
            try:
                with patch.object(store, "remember", record):
                    loop.learn(
                        "check", shadow_cases=shadow, verification_cases=fresh, activate=True
                    )
            except Pause as interrupted:
                receipt = interrupted.args[0]
            else:
                raise ValueError("expected an interruption after recording verification")
            state = store.runtime.resume("check:improvement")
            require(
                state and store.pending_pass == "check" and store.active.root != original and seen,
                "application must be active with a pending pass",
            )
            assert state is not None
            return dict(
                profile=profile,
                original=original,
                applied=store.active.root,
                improvement=state.root,
                receipt=receipt,
                observed=seen,
            )

    def deny(*args: Any, **kwargs: Any) -> None:
        raise ValueError("repeated an external observation or review")

    with LocalLearningStore(path, profile_id=profile) as store:
        require(
            store.pending_pass == "check" and store.active.root == saved["applied"],
            "different active revision or pass",
        )
        loop = make(store)
        loop.adapter.evaluate = loop.proposer.respond = loop.reviewer.review = deny
        result = loop.learn("check", shadow_cases=shadow, verification_cases=fresh, activate=True)
        state = store.runtime.resume("check:improvement")
        goal = "rolled-back" if timeout else "verified"
        require(
            store.pending_pass is None
            and result.disposition == goal
            and state
            and state.root == saved["improvement"]
            and result.native.request.improvement.request.budget.allocation_version == 1
            and store.active.root == saved["original" if timeout else "applied"],
            "different pass, charge or outcome",
        )
        entry = loop.history()[0]
        effects = [op.action.kind for op in entry.operations]
        verified = [
            op.root for op in entry.operations if op.action.kind == VERIFY_APPLICATION_ACTION_KIND
        ]
        require(
            verified == [saved["receipt"]]
            and effects.count(APPLY_CANDIDATE_ACTION_KIND) == 1
            and effects.count(ROLLBACK_APPLICATION_ACTION_KIND) == int(timeout),
            "lost the verification receipt or repeated an effect",
        )
        report = entry.report()
        require(
            report["rolled_back"] is timeout
            and report["repeated_cases"] == 0
            and (not timeout or report["reason"] == "verification time expired"),
            "lost disposition or verification reason",
        )
        root = result.native.root
    with LocalLearningStore(path, profile_id=profile) as reopened:
        replay = make(reopened)
        replay.adapter.evaluate = replay.proposer.respond = replay.reviewer.review = deny
        again = replay.learn("check", shadow_cases=shadow, verification_cases=fresh, activate=True)
        require(
            again.native.root == root and again.strategy_after == reopened.active,
            "completed replay changed the history or active selection",
        )
        return dict(
            profile=profile,
            decision=goal,
            result=root,
            active=reopened.active.root,
            verification=report["verification"],
            receipt=verified[0],
            applications=1,
            rollbacks=int(timeout),
        )


def run(tree: Path, directory: Path, *, begin: bool) -> Row:
    revision = (tree / "head").read_text().strip()
    target = build.TARGETS[revision[:7]]
    require(
        (target is build.TARGETS[WRITER]) == begin
        and sys.flags.isolated
        and sys.flags.dont_write_bytecode,
        "run the old wheel with --begin and a newer wheel to finish using -IB",
    )
    archive = tree / "source.tar"
    wheel = tree / "dist" / build.WHEEL
    require(
        revision == target.revision
        and build.sha(archive) == target.source
        and build.sha(wheel) == target.digests[build.WHEEL],
        "different distributions",
    )
    files = build.read_tar(archive, git=True, target=target)
    base = observe.installed(wheel, files)
    example = tree / "src" / EXAMPLE
    require(build.sha(example) == files[EXAMPLE], "changed example")
    inputs = dict(driver=build.sha(Path(__file__)), example=files[EXAMPLE])
    make = runpy.run_path(str(example))["make_loop"]
    record = directory / "interrupted.json"
    if begin:
        directory.mkdir()
        prior = None
    else:
        prior = json.loads(record.read_bytes(), object_pairs_hook=observe.unique)
        require(
            prior["inputs"] == inputs
            and prior["revision"] == build.TARGETS[WRITER].revision
            and prior["wheel"] == build.TARGETS[WRITER].digests[build.WHEEL],
            "different writer",
        )
    cases = [
        exercise(
            directory,
            make,
            timeout=bool(index),
            saved=None if prior is None else prior["cases"][index],
        )
        for index in (0, 1)
    ]
    doc = dict(
        revision=revision,
        wheel=build.sha(wheel),
        inputs=inputs,
        python=platform.python_version(),
        modules=observe.origins(base),
        cases=cases,
    )
    if begin:
        record.write_text(json.dumps(doc, sort_keys=True) + "\n")
        return doc
    return dict(writer=prior, reader=doc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--begin", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.tree, args.directory, begin=args.begin), indent=2, sort_keys=True))
