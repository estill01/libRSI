"""Prospective comparison of libRSI research choices on disjoint OCR investigations."""

from __future__ import annotations

import json
import select
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from statistics import fmean
from time import perf_counter_ns
from typing import Any

import numpy as np

from librsi.discovery.learning import Episode, ResearchPolicy

from .applications import Application, Training
from .digits import METHODS, Tasks
from .evidence import Record, checksum

WHEEL = "7f6b8738886fdd7fdd4640c3708d2e82456b5c9d4b7370766f723ef0f1da7bd9"
DEFAULT_WHEEL = Path("/workspace/shared/librsi-0.3.0-py3-none-any.whl")


class SearchWorker:
    """Use the same interpreter, invocation pattern and limits for every arm."""

    def __init__(self, wheel: Path | None, *, gallery: list[Any], calibration: list[Any]) -> None:
        if wheel is not None and (not wheel.is_file() or checksum(wheel) != WHEEL):
            raise ValueError("supply the pinned 0.3.0 baseline wheel")
        path = wheel or Path(__file__).resolve().parents[2] / "src"
        self.process = subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-B",
                "-c",
                "import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')",
                str(path.resolve()),
                str(Path(__file__).with_name("digits.py")),
            ],
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        try:
            module = self.query(dict(gallery=gallery, calibration=calibration))["module"]
            if not module.startswith(str(path.resolve()) + "/"):
                raise ValueError("unexpected search release import")
        except BaseException:
            self.abort()
            raise

    def abort(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(timeout=5)

    def query(
        self, inputs: Record, *, choose: Callable[[float], tuple[str, str]] | None = None
    ) -> Record:
        assert self.process.stdin and self.process.stdout
        request: Any = inputs
        for i in range(4):
            self.process.stdin.write(json.dumps(request) + "\n")
            self.process.stdin.flush()
            if not select.select([self.process.stdout], [], [], 15)[0]:
                self.abort()
                raise TimeoutError("search worker did not deliver a response")
            reply = json.loads(self.process.stdout.readline())
            if "contrast" not in reply:
                return reply
            if choose is None or i == 3:
                raise ValueError("invalid worker request")
            request = choose(reply["contrast"])
        raise RuntimeError("search worker protocol violation")

    def close(self) -> None:
        try:
            self.process.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            self.abort()
            raise
        if self.process.returncode:
            raise RuntimeError("isolated search worker stopped abnormally")


class Research(Application):
    methods = ("base", "learner")
    expert = ("adaptive",)
    alternative = ("frozen",)
    design = "learner"
    routing = "learner"

    def __init__(
        self,
        training: Training,
        shared: Any,
        *,
        arm: str,
        wheel: Path = DEFAULT_WHEEL,
        isolated: bool = False,
    ):
        super().__init__(training, shared)
        groups = list(training.values())
        gallery = [r for rows in groups[:45] for r in rows]
        probes = [r for rows in groups[45:53] for r in rows]
        self.worker: SearchWorker | None = None
        self.revision: ResearchPolicy | None = None
        self.masked = arm == "without_transfer"
        self.frozen = "identity"
        self.tasks = Tasks(gallery, probes)
        if arm not in ("prior", "adaptive"):
            self.train(training, arm)
        if arm == "prior" or isolated:
            self.worker = SearchWorker(
                wheel if arm == "prior" else None, gallery=gallery, calibration=probes
            )
            self.preparation["isolated"] = True
        if arm == "prior":
            self.preparation["wheel"] = WHEEL

    def train(self, training: Training, arm: str) -> None:
        costs = dict.fromkeys(METHODS, 1.0)
        # Observe each available method on separate past investigations. No
        # future qualification labels enter the learner, even after a failure.
        history = []
        for i, (key, stream) in enumerate(list(training.items())[53:]):
            pixels = np.array([r[0] for r in stream], dtype=float)
            truth = [r[1] for r in stream]
            if i % 2:
                pixels = np.round(pixels * 0.5)
            for j, method in enumerate(METHODS):
                begin = perf_counter_ns()
                reward = float(np.mean(self.tasks.classify(method, pixels) == truth))
                history.append(
                    Episode(
                        key,
                        j,
                        "digits",
                        "generation",
                        {"contrast": float(pixels.std() / 8)},
                        costs,
                        method,
                        reward,
                        1.0,
                        usage={"elapsed_ns": perf_counter_ns() - begin},
                    )
                )
        self.frozen = max(
            METHODS, key=lambda k: fmean(float(r.reward or 0) for r in history if r.choice == k)
        )
        self.preparation.update(history=[r.to_dict() for r in history], frozen=self.frozen)
        if arm != "frozen":
            self.revision = ResearchPolicy.fit(
                history,
                scope="digits",
                dependencies={"digits": "1"},
                price=0,
                similarity=0.90,
                setup_cost=1,
            )
            self.preparation.update(
                policy=self.revision.root, training_cost=self.revision.training_cost
            )

    def choice(self, method: str, contrast: float) -> tuple[str, str]:
        if method == "prior":
            return "grid", "prior-grid"
        if method in ("adaptive", "base"):
            return "adaptive", "direct"
        if method == "frozen":
            return self.frozen, "fixed-global"
        assert self.revision
        features = {"contrast": contrast} if not self.masked else {"masked": True}
        choose = self.revision.transfer if method == "transfer" else self.revision.choose
        advice = choose(
            stage="generation",
            features=features,
            alternatives=dict.fromkeys(METHODS, 1.0),
            budget=2,
            fallback="identity" if self.masked else self.frozen,
        )
        return advice.choice, advice.reason

    def evaluate(self, method: str, identity: str, item: Any, seed: int) -> Record:
        regime, stream = item
        if self.worker:
            return self.worker.query(
                dict(stream=stream, regime=regime, seed=seed),
                choose=lambda x: self.choice(method, x),
            )
        return self.tasks.run(stream, regime, seed, lambda x: self.choice(method, x))

    def close(self) -> None:
        if self.worker:
            self.worker.close()
