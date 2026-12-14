"""Bounded typed dataflow edits over host-authorized procedures."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from graphlib import CycleError, TopologicalSorter
from typing import Any, Self

from ..identity import FrozenMap, digest
from ..representations import Environment, Procedure
from ..representations.procedure import _check
from ..resources import Ledger
from .records import label, labels

type Data = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class Step:
    """An input port reads '$.field' or 'stage.field'. Only declared pure steps may merge."""

    program: Procedure
    ports: Mapping[str, str]
    pure: bool = False
    cache: tuple[str, str] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.program, Procedure) or "." in self.name or self.name == "$":
            raise ValueError("each graph stage needs a simple procedure name")
        if set(self.ports) != set(self.program.inputs):
            raise ValueError("missing input ports")
        if type(self.pure) is not bool or self.pure and self.program.capabilities:
            raise ValueError("a step requiring external effects cannot claim purity")
        if self.program.kind == "cache" and self.cache is None:
            raise ValueError("cache requires the source and its revision")
        if self.cache is not None:
            if isinstance(self.cache, str) or len(self.cache) != 2:
                raise ValueError("cache requires the source and its revision")
            object.__setattr__(self, "cache", (label(self.cache[0]), label(self.cache[1])))
        object.__setattr__(self, "ports", FrozenMap(self.ports))

    @property
    def name(self) -> str:
        return label(self.program.name)

    def to_dict(self) -> dict[str, Any]:
        return dict(
            program=self.program.to_dict(),
            ports=dict(self.ports),
            pure=self.pure,
            cache=list(self.cache) if self.cache else None,
        )


@dataclass(frozen=True, slots=True)
class Graph:
    steps: Sequence[Step]
    inputs: Mapping[str, str]
    outputs: Mapping[str, str]
    mandatory: Sequence[str] = ()
    dependencies: Mapping[str, str] = field(default_factory=FrozenMap)
    capabilities: Sequence[str] = ()
    layers: tuple[tuple[str, ...], ...] = field(init=False)
    signature: FrozenMap = field(init=False)

    def __post_init__(self) -> None:
        if not 1 <= len(self.steps) <= 128 or not self.outputs:
            raise ValueError("a bounded graph must produce an output")
        for key in ("inputs", "outputs", "dependencies"):
            object.__setattr__(self, key, FrozenMap(getattr(self, key)))
        object.__setattr__(self, "mandatory", labels(self.mandatory))
        object.__setattr__(self, "capabilities", labels(self.capabilities))
        for key, value in self.dependencies.items():
            label(key)
            label(value)
        by_name = {step.name: step for step in self.steps}
        if len(by_name) != len(self.steps) or not set(self.mandatory) <= by_name.keys():
            raise ValueError("duplicate stage or missing mandatory check")
        # Reuse Procedure's signature validation, including unused input ports.
        Procedure("input", "interface", "external", self.inputs, {"ok": "boolean"})
        sources = {"$": self.inputs, **{s.name: s.program.outputs for s in self.steps}}

        def resolve(ref: str) -> tuple[str, str]:
            node, sep, port = label(ref).partition(".")
            if not sep or port not in sources.get(node, {}):
                raise ValueError(f"unknown port {ref}")
            return node, sources[node][port]

        order: TopologicalSorter[str] = TopologicalSorter()
        for step in self.steps:
            program = step.program
            if not set(program.capabilities) <= set(self.capabilities):
                raise PermissionError("graph would add unauthorized effects")
            if step.cache and self.dependencies.get(step.cache[0]) != step.cache[1]:
                raise ValueError("stale cache dependency")
            children = [program]
            while children:
                child = children.pop()
                if any(self.dependencies.get(k) != v for k, v in child.dependencies.items()):
                    raise ValueError("missing or stale graph dependency")
                children.extend(child.stages)
            order.add(step.name)
            for name, ref in step.ports.items():
                previous, schema = resolve(ref)
                if schema != program.inputs[name]:
                    raise ValueError("incompatible input port")
                if previous != "$":
                    order.add(step.name, previous)
        try:
            order.prepare()
        except CycleError as exc:
            raise ValueError("cycle in dataflow") from exc
        layers = []
        while order.is_active():
            ready = tuple(sorted(order.get_ready()))
            layers.append(ready)
            order.done(*ready)
        object.__setattr__(self, "layers", tuple(layers))
        object.__setattr__(self, "steps", tuple(by_name[n] for group in layers for n in group))
        signature = FrozenMap({label(k): resolve(v)[1] for k, v in self.outputs.items()})
        object.__setattr__(self, "signature", signature)
        for name in self.mandatory:
            check = by_name[name]
            if check.program.outputs.get("ok") != "boolean" or not set(
                self.outputs.values()
            ) <= set(check.ports.values()):
                raise ValueError("mandatory check must inspect every returned port")

    def to_dict(self) -> dict[str, Any]:
        return dict(
            schema=1,
            steps=[s.to_dict() for s in self.steps],
            inputs=dict(self.inputs),
            outputs=dict(self.outputs),
            mandatory=list(self.mandatory),
            dependencies=dict(self.dependencies),
            capabilities=list(self.capabilities),
        )

    @classmethod
    def from_dict(cls, data: Data) -> Self:
        values = dict(data)
        if values.pop("schema", None) != 1:
            raise ValueError("unknown architecture version")
        steps = tuple(
            Step(**{**s, "program": Procedure.from_dict(s["program"])}) for s in values.pop("steps")
        )
        candidate = cls(steps, **values)
        if digest(data) != candidate.root:
            raise ValueError("noncanonical graph")
        return candidate

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def _upstream(self, ports: Iterable[str]) -> tuple[set[str], set[str]]:
        """Trace both whole stages and individual ports, including graph inputs."""
        refs = set(ports)
        needed = {port.partition(".")[0] for port in refs}
        for step in reversed(self.steps):
            if step.name in needed:
                refs.update(step.ports.values())
                needed.update(ref.partition(".")[0] for ref in step.ports.values())
        needed.discard("$")
        return needed, refs

    def _references(self) -> tuple[set[str], set[str]]:
        returned = set(self.outputs.values())
        return self._upstream(
            port
            for step in self.steps
            if step.name in self.mandatory
            for port in step.ports.values()
            if port not in returned
        )

    def validate_replacement(self, candidate: Graph) -> None:
        """Keep protected checker code and its independent references pinned."""
        if self.inputs != candidate.inputs or candidate.signature != self.signature:
            raise ValueError("edit changed the original interface")
        if not set(candidate.capabilities) <= set(self.capabilities):
            raise PermissionError("edit added unauthorized effects")
        original = {step.name: step for step in self.steps}
        proposed = {step.name: step for step in candidate.steps}
        for name in self.mandatory:
            before, after = original[name], proposed.get(name)
            if (
                after is None
                or name not in candidate.mandatory
                or before.program.root != after.program.root
                or before.cache != after.cache
                or before.pure != after.pure
            ):
                raise ValueError("candidate changed a mandatory check")
            for port, ref in before.ports.items():
                outputs = [key for key, value in self.outputs.items() if value == ref]
                expected = {candidate.outputs[key] for key in outputs} if outputs else {ref}
                if expected != {after.ports[port]}:
                    raise ValueError("edit bypasses a mandatory check")
        # Port names alone do not bind a computed reference. Pin its entire
        # upstream dataflow, including any inputs shared with the answer.
        references, ref_ports = self._references()
        for name in references:
            if name not in proposed or digest(original[name].to_dict()) != digest(
                proposed[name].to_dict()
            ):
                raise ValueError("edit changed a mandatory check's reference")
        # A stage shared with the answer may still expose a reference-only
        # output. An independent graph input has no producer to pin at all.
        stages, ports = self._upstream(self.outputs.values())
        new_stages, new_ports = candidate._upstream(candidate.outputs.values())
        if (references - stages) & new_stages or (ref_ports - ports) & new_ports:
            raise ValueError("an independent reference cannot supply the answer")

    def edit(
        self,
        *,
        remove: Sequence[str] = (),
        add: Sequence[Step] = (),
        rewire: Mapping[str, str] | None = None,
    ) -> Self:
        """Remove, insert or split steps, reconnecting old consumers atomically."""
        blocked = set(labels(remove))
        if blocked & set(self.mandatory) or not blocked <= {s.name for s in self.steps}:
            raise ValueError("cannot remove a mandatory or unknown stage")
        wires = dict(rewire or {})

        def redirect(ports: Mapping[str, str]) -> dict[str, str]:
            return {name: wires.get(ref, ref) for name, ref in ports.items()}

        retained = tuple(
            replace(s, ports=redirect(s.ports)) for s in self.steps if s.name not in blocked
        )
        result = replace(self, steps=(*retained, *add), outputs=redirect(self.outputs))
        self.validate_replacement(result)
        return result

    def insert(self, step: Step, *, rewire: Mapping[str, str]) -> Self:
        return self.edit(add=(step,), rewire=rewire)

    def simplify(self) -> Self:
        """Eliminate common pure subexpressions and unused pure stages only."""
        unique: dict[str, Step] = {}
        redundant: list[str] = []
        wires: dict[str, str] = {}
        references, _ = self._references()
        protected = set(self.mandatory) | references
        for step in self.steps:
            if not step.pure or step.name in protected:
                continue
            # A host declaring purity must also declare that names are labels.
            program = step.program.to_dict()
            del program["name"]
            key = digest([program, {k: wires.get(v, v) for k, v in step.ports.items()}, step.cache])
            previous = unique.setdefault(key, step)
            if previous is not step:
                redundant.append(step.name)
                for name in step.program.outputs:
                    wires[f"{step.name}.{name}"] = f"{previous.name}.{name}"
        result = self.edit(remove=redundant, rewire=wires)
        used = {ref.partition(".")[0] for ref in result.outputs.values()} | set(self.mandatory)
        removed = []
        for step in reversed(result.steps):
            if step.name in used or not step.pure:
                used.update(ref.partition(".")[0] for ref in step.ports.values())
            else:
                removed.append(step.name)
        return result.edit(remove=removed)

    def run(
        self,
        values: Data,
        *,
        ledger: Ledger,
        environment: Environment | None = None,
        workers: int = 1,
    ) -> FrozenMap:
        if type(workers) is not int or not 1 <= workers <= 128:
            raise ValueError("supply a bounded worker count")
        env = environment or Environment()
        if any(env.dependencies.get(k) != v for k, v in self.dependencies.items()):
            raise PermissionError("stale graph or cache revision")
        outputs = {"$": _check(self.inputs, values)}
        steps = {s.name: s for s in self.steps}
        for step in self.steps:
            step.program._authorize(env)

        def read(ports: Mapping[str, str]) -> FrozenMap:
            return FrozenMap(
                {k: outputs[ref.split(".", 1)[0]][ref.split(".", 1)[1]] for k, ref in ports.items()}
            )

        def evaluate(name: str) -> FrozenMap:
            step = steps[name]
            result = step.program.run(read(step.ports), ledger=ledger, environment=env)
            if name in self.mandatory and result["ok"] is not True:
                raise ValueError("mandatory verification failed")
            return result

        for layer in self.layers:
            if workers > 1 and len(layer) > 1 and all(steps[name].pure for name in layer):
                with ThreadPoolExecutor(max_workers=workers) as executor:
                    records = list(executor.map(evaluate, layer))
            else:
                records = list(map(evaluate, layer))
            outputs.update(zip(layer, records, strict=True))
        return read(self.outputs)
