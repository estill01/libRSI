"""Keep five individually inspectable passes in a single ordinary host journal."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

from librsi import LearningCase, LocalLearningStore
from librsi.observatory.native import Native

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from examples.adaptive_strategy import make_loop  # noqa: E402


def snapshot(path: Path):
    result = {}
    for item in path.rglob("*"):
        if item.is_file():
            with item.open("rb") as stream:
                result[item] = (
                    item.stat().st_mtime_ns,
                    hashlib.file_digest(stream, "sha256").digest(),
                )
    return result


def evaluate(path: Path):
    expected = []
    sizes = []
    with LocalLearningStore(
        path, profile_id="long-run", initial_configuration={"offsets": [1]}
    ) as store:
        engine = make_loop(store)
        for n in range(5):
            points = [
                LearningCase(
                    f"observed-{n}-{j}",
                    {"base": n * 100 + j * 10, "target": n * 100 + j * 10 + 3 + j + n},
                )
                for j in range(4)
            ]
            for case in points[:2]:
                engine.run_task(case)
            outcome = engine.learn(f"pass-{n}", shadow_cases=tuple(points[2:]), activate=False)
            assert outcome is not None and outcome.disposition == "activation-disabled"
            expected.append((outcome.disposition, outcome.native.root, outcome.strategy_after.root))
            sizes.append((path / "runtime.sqlite").stat().st_size)
    before = snapshot(path)
    assert sizes[0] < 64 * 1024**2 < sizes[-1]
    view = Native(path)
    index = view.view()
    assert not index["issues"]
    ids = [j["id"] for j in index["journals"] if j["kind"] == "learning"]
    assert len(ids) == len(expected)

    def check(observer, i):
        entry = observer.read(ids[i])
        decision = entry["events"][-1]["evidence"]["decision"]
        assert decision["sequence"] == len(ids) - i
        assert not decision["active_changed"]
        assert (decision["reason"], decision["result_root"], decision["after_root"]) == expected[
            -1 - i
        ]
        return len(entry["events"])

    stages = [check(view, i) for i in range(len(ids))]
    again = Native(path)
    assert again.view() == index
    for end in (0, len(ids) - 1):
        assert check(again, end) == stages[end]
        first = again.read(ids[end], through=1)
        assert first["seq"] == len(first["events"]) == 1 and first["active"] == ""
        assert "decision" not in first["events"][0]["evidence"]
        assert expected[-1 - end][1] not in json.dumps(first)
    assert snapshot(path) == before
    return dict(
        runtime_bytes=sizes,
        journals=len(index["journals"]),
        passes_checked=len(expected),
        reopened=2,
        stages_latest_first=stages,
        unchanged_files=len(before),
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(evaluate(Path(directory))))
