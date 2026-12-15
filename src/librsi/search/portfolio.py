"""Contextual method selection, portable performance histories and search program induction."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from random import Random
from typing import Any

from ..identity import FrozenMap, digest, freeze, thaw
from .records import SearchContext, Strategy, Trial, _large_count
from .space import Choice, Integer, Real, Space
from .strategies import BUILTINS


def selector_space() -> Space:
    """Tunable component of the selector, separate from the retained evidence."""
    return Space(
        {
            "exploration": Real(0, 3),
            "transfer": Real(0, 1),
            "patience": Integer(2, 32),
            "diversity": Real(0, 1),
        }
    )


def selector_defaults() -> dict[str, Any]:
    return {
        "version": 1,
        "exploration": 1.0,
        "transfer": 0.5,
        "patience": 8,
        "diversity": 0.25,
        "history": {},
        "programs": {},
    }


def characterize(space: Space) -> dict[str, Any]:
    """Coarse features transfer across different names, bounds and target implementations."""
    return {
        "real": sum(isinstance(d, Real) for d in space.values()),
        "integer": sum(isinstance(d, Integer) for d in space.values()),
        "choices": sum(isinstance(d, Choice) for d in space.values()),
        "conditional": sum(bool(d.when) for d in space.values()),
        "structural": any(
            isinstance(d, Choice) and any(isinstance(x, FrozenMap | tuple) for x in d.values)
            for d in space.values()
        ),
    }


# Operators act on normalized coordinates. This tiny tree language never evaluates
# arbitrary Python returned by a provider or recovered from a saved selector.
_LEAVES = ("left", "right", "best", "noise")
_OPS = ("mean", "reflect", "offset", "product")
_PARENTS = ("random", "local", "evolution")


def _verify(tree: Any, depth: int = 0) -> None:
    if tree in _LEAVES:
        return
    if depth >= 4 or not isinstance(tree, list | tuple) or len(tree) != 3 or tree[0] not in _OPS:
        raise ValueError("invalid generated optimizer expression")
    _verify(tree[1], depth + 1)
    _verify(tree[2], depth + 1)


def _expression(tree: Any, env: Mapping[str, float]) -> float:
    if isinstance(tree, str):
        return env[tree]
    a, b = _expression(tree[1], env), _expression(tree[2], env)
    return {
        "mean": (a + b) / 2,
        "reflect": 2 * a - b,
        "offset": a + (b - 0.5) / 4,
        "product": a * b,
    }[tree[0]]


@dataclass(frozen=True)
class Hybrid:
    """A reusable genetic program recombining coordinates of two search methods."""

    parents: tuple[str, str]
    expression: Any

    def __post_init__(self) -> None:
        if len(self.parents) != 2 or any(p not in _PARENTS for p in self.parents):
            raise ValueError("unknown generated optimizer parents")
        _verify(self.expression)
        object.__setattr__(self, "parents", tuple(self.parents))
        object.__setattr__(self, "expression", freeze(self.expression))

    @property
    def name(self) -> str:
        return "hybrid-" + digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {"parents": list(self.parents), "expression": thaw(self.expression)}

    def propose(self, context: SearchContext) -> Mapping[str, Any]:
        from dataclasses import replace

        rng = Random(context.seed)
        left, right = (
            BUILTINS[p].propose(replace(context, seed=rng.getrandbits(32))) for p in self.parents
        )
        assert isinstance(left, Mapping) and isinstance(right, Mapping)
        best = context.best
        incumbent = best.config if best else left
        point: dict[str, Any] = {}
        for name, d in context.space.items():
            if not d.active(point):
                continue
            if isinstance(d, Real | Integer) and d.high > d.low:
                width = d.high - d.low
                env = {"noise": rng.random()}
                for role, values in zip(_LEAVES, (left, right, incumbent), strict=False):
                    env[role] = (values[name] - d.low) / width if name in values else rng.random()
                value = d.low + width * min(1, max(0, _expression(self.expression, env)))
                point[name] = min(
                    d.high, max(d.low, round(value) if isinstance(d, Integer) else value)
                )
            else:
                point[name] = rng.choice((left, right, incumbent)).get(name, d.draw(rng))
        return point


def _invent(trials: Sequence[Trial], programs: Mapping[str, Hybrid], seed: int) -> Hybrid:
    """Select parents by observed progress, then splice and mutate their trees."""
    rng = Random(seed)
    ranking = sorted(trials, key=lambda t: t.reward, reverse=True)
    parents = list(
        dict.fromkeys(
            [t.strategy for t in ranking if t.strategy in _PARENTS] + rng.sample(_PARENTS, 3)
        )
    )
    fragments: list[Any] = [rng.choice(_LEAVES), rng.choice(_LEAVES)]
    previous = [programs[t.strategy] for t in ranking if t.strategy in programs][:2]
    for index, p in enumerate(previous):
        fragments[index] = (
            p.expression if isinstance(p.expression, str) else rng.choice(p.expression[1:])
        )
    fragments[rng.randrange(2)] = [rng.choice(_OPS), rng.choice(_LEAVES), rng.choice(_LEAVES)]
    return Hybrid((parents[0], parents[1]), [rng.choice(_OPS), *fragments])


def _prior(config: Mapping[str, Any] | None) -> dict[str, Any]:
    defaults = selector_defaults()
    values = {**defaults, **FrozenMap(config).to_dict()}
    if set(values) != set(defaults) or type(values["version"]) is not int or values["version"] != 1:
        raise ValueError("unsupported selector state")
    knobs = selector_space()
    knobs.validate({k: values[k] for k in knobs})
    if not isinstance(values["history"], dict) or not isinstance(values["programs"], dict):
        raise ValueError("selector requires history and programs")
    for arms in values["history"].values():
        if not isinstance(arms, dict):
            raise ValueError("invalid selector history")
        for samples in arms.values():
            if not isinstance(samples, list) or any(
                type(x) not in (int, float) or not 0 <= x <= 1 for x in samples
            ):
                raise ValueError("invalid selector rewards")
    return values


def reward(new: tuple[float, ...], incumbent: tuple[float, ...] | None) -> float:
    """Bound the lexicographic gain, allowing transfer across different units."""
    if incumbent is None or new <= incumbent:
        return 0.0
    for value, before in zip(new, incumbent, strict=True):
        if value != before:
            scale = max(abs(value), abs(before))
            if _large_count(value) or _large_count(before):
                # Match Python's exact comparison of int and float endpoints.
                # Normalizing each separately can erase a one-count win.
                gain = Fraction(value) - Fraction(before)
                return min(1.0, float(gain / Fraction(scale)))
            return min(1.0, value / scale - before / scale)
    raise AssertionError("improvement must change a score")


class Portfolio:
    """Contextual UCB with a discounted and capped prior from similar problems."""

    def __init__(
        self,
        space: Space,
        strategy: str | Sequence[str],
        strategies: Mapping[str, Strategy],
        selector: Mapping[str, Any] | None,
        family: str,
    ):
        self.adaptive = strategy == "adaptive"
        self.config = _prior(selector)
        self.programs: dict[str, Hybrid] = {}
        for name, spec in self.config["programs"].items():
            program = Hybrid(tuple(spec["parents"]), spec["expression"])
            if name != program.name:
                raise ValueError("generated algorithm identity mismatch")
            self.programs[name] = program
        if any(
            not name or name == "adaptive" or name in BUILTINS or name.startswith("hybrid-")
            for name in strategies
        ):
            raise ValueError("strategy names must be unique and unreserved")
        self.available = {**BUILTINS, **strategies, **self.programs}
        features = characterize(space)
        self.context = digest([features, family])
        self.history = self.config["history"].setdefault(self.context, {})
        self.numeric = not features["conditional"] and not features["choices"]
        self.design_size = 2 * len(space) + 1
        if self.adaptive:
            methods = ["scipy"] if self.numeric else ["random"]
            methods.extend(strategies)
            methods.extend(["local", "evolution", "random"])
            if not features["real"]:
                methods.append("grid")
            if self.config["transfer"]:
                # Carry forward only a method with positive evidence in this context.
                methods.extend(
                    sorted(
                        (name for name in self.programs if self._prior_gain(name) > 0),
                        key=self._prior_gain,
                        reverse=True,
                    )[:1]
                )
            if len(space) > 1:
                methods.append("bayesian")
            self.names = list(dict.fromkeys(methods))
        else:
            self.names = [strategy] if isinstance(strategy, str) else list(strategy)
        if not self.names or not set(self.names) <= self.available.keys():
            raise ValueError("unknown or empty strategy selection")
        self.plateau = 0

    def _prior_gain(self, name: str) -> float:
        prior = self.history.get(name, [])
        return sum(prior) / (len(prior) + 1)

    def record(self, trial: Trial) -> None:
        self.plateau = 0 if trial.reward else self.plateau + 1
        samples = self.history.setdefault(trial.strategy, [])
        samples.append(trial.reward)
        # Keep a bounded empirical distribution for each method and context.
        del samples[:-128]

    def ranking(
        self,
        trials: Sequence[Trial],
        seed: int,
        pending: Sequence[str],
        *,
        legacy_catalog: bool = False,
    ) -> list[tuple[str, FrozenMap]]:
        counts = Counter([t.strategy for t in trials] + list(pending))
        if (
            self.adaptive
            and len(trials) >= 4
            and (len(trials) > 4 or not any(name in self.programs for name in self.names))
            and (len(trials) - 4) % max(2, self.config["patience"] // 2) == 0
            and not pending
        ):
            program = _invent(trials, self.programs, seed)
            if program.name not in self.programs:
                self.available[program.name] = program
                self.programs[program.name] = program
                self.config["programs"][program.name] = program.to_dict()
                self.names.append(program.name)
            # The catalog spans families. A method independently rediscovered
            # here must compete even if another family already stored its tree.
            elif not legacy_catalog and program.name not in self.names:
                self.names.append(program.name)
        # Inventions compete for a single exploratory slot. Adding unproven
        # syntax trees must not by itself buy additional budget for their family.
        programs = [name for name in self.names if name in self.programs]
        rankings = []
        for name in self.names:
            if self.adaptive and name in programs and (len(trials) < 4 or name != programs[-1]):
                continue
            past = [t.reward for t in trials if t.strategy == name]
            prior = self.history.get(name, [])
            prior = prior[: max(0, len(prior) - len(past))]
            # Cap prior influence so even strong transferred methods stay uncertain.
            weight = self.config["transfer"] * min(1.0, 4 / max(1, len(prior)))
            effective = len(past) + weight * len(prior)
            wins = sum(v > 0 for v in past) + weight * sum(v > 0 for v in prior)
            expected = (sum(past) + weight * sum(prior)) / (effective or 1)
            p = (wins + 1) / (effective + 2)
            uncertainty = math.sqrt(p * (1 - p) / (effective + 3))
            # Expected reduction in variance of Beta-Bernoulli success probability.
            information = p * (1 - p) / (effective + 3) ** 2
            exploration = self.config["exploration"] * math.sqrt(
                math.log(2 + len(trials)) / (counts[name] + 1)
            )
            novelty = (
                1 / (1 + counts[name]) if self.plateau >= self.config["patience"] // 2 else 0.0
            )
            # Once the design has enough observations to fit all coefficients,
            # test the fitted model once before extrapolating from warm-up returns.
            fitted = (
                self.adaptive
                and name == "scipy"
                and len(trials) == self.design_size
                and not pending
            )
            index = 0.5 * (p + expected) + exploration + self.config["diversity"] * novelty
            forecast = FrozenMap(
                {
                    "context": self.context,
                    "observations": len(trials),
                    "expected_gain": expected,
                    "success_probability": p,
                    "uncertainty": uncertainty,
                    "information_gain": information,
                    "index": index,
                    "model_ready": fitted,
                    "prior_weight": weight * len(prior),
                }
            )
            rankings.append((name, forecast))
        return sorted(
            rankings, key=lambda item: (item[1]["model_ready"], item[1]["index"]), reverse=True
        )
