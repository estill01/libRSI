"""Reference bindings and a small, effect-free adapter conformance kit."""

from __future__ import annotations

import hashlib
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ..identity import FrozenMap, digest, freeze, thaw
from ..representations import Environment, Procedure
from ..resources import Budget, Ledger
from ..search import Space
from ..sessions.inputs import Scope
from .invention import Artifact
from .isolation import IsolatedPython
from .tracing import Span, Trace

type Config = Mapping[str, Any]
type Operator = Callable[[Config, Any], Any]


class Adapter(Protocol):
    """Bindings implement this contract with explicit host authority."""

    def snapshot(self) -> FrozenMap: ...
    def missing(self) -> tuple[str, ...]: ...
    def run(self, config: Config, inputs: Any) -> Any: ...
    def export(self, config: Config, goal: str) -> Artifact: ...
    def restore(self, artifact: Artifact, current: Config, goal: str) -> FrozenMap: ...


@dataclass(frozen=True)
class Binding:
    """A bounded host-owned callable. Never install a caller-supplied function here."""

    name: str
    initial: Config
    scope: Scope
    operator: Operator
    version: str
    required: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    dependencies: Mapping[str, str] = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if not self.name or not self.version or not callable(self.operator):
            raise ValueError("register an identified host function and revision")
        object.__setattr__(self, "initial", self.scope.validate(self.initial))
        object.__setattr__(self, "dependencies", FrozenMap(self.dependencies))
        object.__setattr__(self, "required", tuple(self.required))
        object.__setattr__(self, "capabilities", tuple(self.capabilities))

    @property
    def environment(self) -> str:
        return digest([self.name, self.version, self.scope.root, self.dependencies, self.required])

    def snapshot(self) -> FrozenMap:
        return self.scope.validate(self.initial)

    def missing(self) -> tuple[str, ...]:
        return tuple(sorted(set(self.required) - set(self.capabilities)))

    def run(self, config: Config, inputs: Any) -> Any:
        if self.missing():
            raise PermissionError("missing capabilities " + ", ".join(self.missing()))
        return thaw(freeze(self.operator(self.scope.execute(config), thaw(freeze(inputs)))))

    def export(self, config: Config, goal: str) -> Artifact:
        return Artifact.create(
            "config",
            self.initial,
            self.scope.validate(config),
            environment=self.environment,
            goal=goal,
            capabilities=self.required,
            dependencies=self.dependencies,
            checks=("baseline", "behavior", "replay"),
        )

    def restore(self, artifact: Artifact, current: Config, goal: str) -> FrozenMap:
        if artifact.baseline_root != digest(self.initial):
            raise ValueError("wrong original snapshot")
        return self.scope.validate(
            artifact.undo(
                self.scope.validate(current),
                environment=self.environment,
                goal=goal,
                dependencies=self.dependencies,
            )
        )

    @classmethod
    def workflow(
        cls,
        name: str,
        initial: Config,
        scope: Scope,
        stages: Mapping[str, Operator],
        *,
        version: str,
        record: Callable[[Trace], None] | None = None,
    ) -> Binding:
        pipeline = tuple(stages.items())
        if not pipeline:
            raise ValueError("register a nonempty sequence of stages")

        def run(config: Config, value: Any) -> Any:
            trace: list[Span] = []
            for n, (key, stage) in enumerate(pipeline):
                start = time.monotonic()
                value = stage(config, value)
                trace.append(
                    Span(
                        str(n),
                        key,
                        start,
                        time.monotonic() - start,
                        parents=(str(n - 1),) if n else (),
                        receipt=f"call-{n}",
                        costs={"evaluations": 1},
                    )
                )
            if record is not None:
                record(Trace(trace))
            return value

        return cls(
            name, initial, scope, run, version, dependencies={"pipeline": digest(list(stages))}
        )

    @classmethod
    def procedure(cls, program: Procedure, *, environment: Environment | None = None) -> Binding:
        env = environment or Environment()
        program._authorize(env)

        def run(config: Config, inputs: Any) -> Any:
            return program.revise(**config).run(inputs, ledger=Ledger(Budget()), environment=env)

        return cls(
            program.name,
            {k: program.config[k] for k in program.parameters if k in program.config},
            Scope(Space.from_dict(program.parameters)),
            run,
            program.root,
            required=program.capabilities,
            capabilities=tuple(env.capabilities),
            dependencies=program.dependencies,
        )

    @classmethod
    def python(
        cls,
        sources: Mapping[str, str],
        *,
        initial: str,
        entry: str = "main",
        runner: IsolatedPython | None = None,
    ) -> Binding:
        code = FrozenMap(sources)
        runtime = runner or IsolatedPython()
        return cls(
            entry,
            {"implementation": initial},
            Scope({"implementation": tuple(code)}),
            lambda config, inputs: runtime.run(code[config["implementation"]], inputs, entry=entry),
            digest(code),
            dependencies={"runtime": digest(runtime.dependencies)},
        )

    @classmethod
    def external(
        cls,
        executable: Path,
        options: Mapping[str, Sequence[str]],
        *,
        initial: str,
        authorize: bool = False,
    ) -> Binding:
        """Operator-pinned trusted text utility. Untrusted executables require another host."""
        path = executable.resolve(strict=True)
        pin = hashlib.sha256(path.read_bytes()).hexdigest()
        argv = {name: tuple(args) for name, args in options.items()}

        def run(config: Config, value: Any) -> str:
            if hashlib.sha256(path.read_bytes()).hexdigest() != pin:
                raise ValueError("changed tool dependency")
            if not isinstance(value, str) or len(value.encode()) > 65536:
                raise ValueError("supply a bounded text input")
            return subprocess.run(
                [str(path), *argv[config["mode"]]],
                input=value,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=True,
                env={"LC_ALL": "C"},
            ).stdout

        return cls(
            path.name,
            {"mode": initial},
            Scope({"mode": tuple(argv)}),
            run,
            digest(argv),
            required=("trusted-tool",),
            capabilities=("trusted-tool",) if authorize else (),
            dependencies={path.name: pin},
        )


def conform(
    binding: Adapter, config: Config, inputs: Any, measure: Callable[[Any], float], *, goal: str
) -> dict[str, Any]:
    """Exercise real local deterministic fixtures. This check confers no adoption authority."""
    if missing := binding.missing():
        return {"missing": list(missing), "conforms": False}
    original = binding.snapshot()
    base = binding.run(original, inputs)
    changed = binding.run(config, inputs)
    artifact = Artifact.from_dict(binding.export(config, goal).to_dict())
    candidate = artifact.apply(
        original, environment=artifact.environment, goal=goal, dependencies=artifact.dependencies
    )
    restored = binding.restore(artifact, candidate, goal)
    if (
        digest(config) != digest(candidate)
        or digest(base) != digest(binding.run(restored, inputs))
        or digest(changed) != digest(binding.run(candidate, inputs))
        or original != restored
        or binding.snapshot() != original
    ):
        raise ValueError("adapter failed candidate replay or restoration")
    return {
        "missing": [],
        "conforms": True,
        "baseline": measure(base),
        "candidate": measure(changed),
        "artifact": artifact.to_dict(),
        "restored": digest(restored),
    }
