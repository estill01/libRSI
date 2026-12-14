"""One bounded search, independent check and downstream use per stream generation.

This file also runs in an isolated interpreter with the pinned prior wheel.
It imports only that release's public search and accounting interfaces.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from time import perf_counter_ns
from typing import Any

import numpy as np

from librsi.resources import Budget, Ledger
from librsi.search import search

METHODS = ("identity", "normalize", "negative", "centroid")
type Row = dict[str, Any]


class Tasks:
    def __init__(self, gallery: list[Any], calibration: list[Any]):
        self.images = np.array([row[0] for row in gallery], dtype=float)
        self.labels = np.array([row[1] for row in gallery])
        self.centers = np.array([self.images[self.labels == k].mean(axis=0) for k in range(10)])
        self.probes = np.array([row[0] for row in calibration], dtype=float)
        self.truth = np.array([row[1] for row in calibration])

    @staticmethod
    def view(values: np.ndarray, style: str) -> np.ndarray:
        if style == "reversal":
            return 16 - values
        if style == "novel":
            return np.round(values * 0.33 + 2)
        return values

    def classify(self, method: str, pixels: np.ndarray) -> np.ndarray:
        if method == "normalize":
            values = pixels - pixels.min(axis=1, keepdims=True)
            pixels = 16 * values / np.maximum(1, values.max(axis=1, keepdims=True))
        elif method == "negative":
            pixels = 16 - pixels
        reference = self.centers if method == "centroid" else self.images
        nearest = ((pixels[:, None, :] - reference[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)
        return nearest if method == "centroid" else self.labels[nearest]

    def run(
        self, stream: list[Any], regime: str, seed: int, policy: Callable[[float], tuple[str, str]]
    ) -> Row:
        trials = []
        for generation, style in enumerate(("stable", regime, "stable")):
            start = perf_counter_ns()
            # Public probe images are independent of the six held-out images.
            index = (np.arange(6) + seed + generation * 6) % len(self.probes)
            calibration = self.view(self.probes[index], style)
            method, reason = policy(float(calibration.std() / 8))
            strategy = "adaptive" if method == "adaptive" else "grid"
            order = list(METHODS)
            if method in METHODS:
                order.remove(method)
                order.insert(0, method)

            def score(
                point: Any, x: np.ndarray = calibration, labels: np.ndarray = self.truth[index]
            ) -> tuple[float]:
                return (float((self.classify(point["op"], x) == labels).mean()),)

            result = search(
                {"op": order},
                score,
                strategy=strategy,
                max_trials=2,
                seed=seed + generation,
                ledger=Ledger(Budget(evaluations=2)),
            )
            assert result.best is not None
            proposed = result.best.config["op"]
            check, downstream = stream[generation * 2 : generation * 2 + 2]

            def infer(choice: str, case: Any, kind: str = style) -> bool:
                pixels = self.view(np.asarray([case[0]], dtype=float), kind)
                return int(self.classify(choice, pixels)[0]) == case[1]

            passed = infer(proposed, check)
            selected = proposed if passed else "identity"
            gate_ns = perf_counter_ns() - start
            accepted = infer(selected, downstream)
            trials.append(
                dict(
                    generation=generation,
                    policy=method,
                    decision=reason,
                    attempts=[(t.config["op"], t.scores[0]) for t in result.trials],
                    proposed=proposed,
                    passed=passed,
                    retained=selected,
                    verified_target=bool(accepted and passed),
                    quality=int(accepted),
                    gate_ns=gate_ns,
                    ns=perf_counter_ns() - start,
                )
            )
        return dict(score=sum(r["quality"] for r in trials) / 3, regime=regime, generations=trials)


if __name__ == "__main__":
    import librsi

    def request(contrast: float) -> tuple[str, str]:
        # The worker releases only a public context feature to the frozen
        # policy. Earlier check and downstream answers are never disclosed.
        print(json.dumps({"contrast": contrast}), flush=True)
        method, reason = json.loads(input())
        return method, reason

    tasks = Tasks(**json.loads(input()))
    print(json.dumps({"module": librsi.__file__}), flush=True)
    for line in sys.stdin:
        measurement = tasks.run(**json.loads(line), policy=request)
        print(json.dumps(measurement), flush=True)
