"""Check measurement order and handling of holds without opening the registered panels."""

import json
from contextlib import contextmanager
from io import StringIO

from docs.implementation.audit.routing import overhead


def test_paired_blocks_alternate_and_unmatched_trials_survive_without_reopening(
    monkeypatch, tmp_path
):
    old, new = tmp_path / "old", tmp_path / "new"
    for tree, rev in ((old, overhead.PREVIOUS), (new, "new")):
        tree.mkdir()
        (tree / "head").write_text(rev)

    class Job:
        def __init__(self, name, tag):
            self.name = name
            self.tag = tag

        def wait(self):
            return 0

    @contextmanager
    def launch(tree, tag):
        yield Job(tree.name, tag)

    def receive(job, *action):
        if not action:
            return {"matched": job.tag != "314" or job.name == "new"}
        return {"request": action}

    for k in (
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OMP_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "LITELLM_LOCAL_MODEL_COST_MAP",
        "HF_HUB_OFFLINE",
        "PYTHONPATH",
    ):
        monkeypatch.setenv(k, "mock")
    monkeypatch.setattr(overhead, "launch", launch)
    monkeypatch.setattr(overhead, "receive", receive)
    log = StringIO()
    overhead.compare(old, new, log)
    rows = [json.loads(line) for line in log.getvalue().splitlines()]
    for j, tag in enumerate(("312", "313", "314")):
        events = [e for e in rows if e["tag"] == tag]
        assert [(r["action"], r["build"], r["matched"]) for r in events[:2]] == [
            ("open", "old", tag != "314"),
            ("open", "new", True),
        ]
        expected = []
        if tag != "314":
            for mix in range(2):
                for i in range(12):
                    for arm in ("new", "old") if (j + i) % 2 else ("old", "new"):
                        expected.append(("block", arm, ["block", mix, i]))
        expected.extend(
            [
                ("follow", "new", ["follow"]),
                ("close", "old", ["close"]),
                ("close", "new", ["close"]),
            ]
        )
        assert [(r["action"], r["build"], r["request"]) for r in events[2:]] == expected
