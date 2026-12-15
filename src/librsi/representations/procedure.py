"""Declarative computational targets with explicit host bindings and versioned state."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, fields, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, digest, thaw
from ..records import TargetRef, TargetSnapshot
from ..targets import TargetPolicy
from .expressions import arithmetic, validate_expression

if TYPE_CHECKING:
    from ..resources import Ledger

type Binding = Callable[[Procedure, FrozenMap, Ledger], Mapping[str, Any]]
_TYPES = {
    "text": (str,),
    "integer": (int,),
    "number": (float, int),
    "boolean": (bool,),
    "object": (FrozenMap,),
    "array": (tuple,),
}


def _identifier(text: str) -> str:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("expected a nonempty identity")
    return text


def _check(schema: Mapping[str, str], inputs: Mapping[str, Any]) -> FrozenMap:
    if not isinstance(inputs, Mapping):
        raise TypeError("expected named values")
    values = FrozenMap(inputs)
    if values.keys() != schema.keys() or any(
        type(values[k]) not in _TYPES[v] for k, v in schema.items()
    ):
        raise ValueError("values do not match procedure signature")
    return values


@dataclass(frozen=True, slots=True)
class Environment:
    """Host-owned authority. Never deserialize callable bindings from a candidate."""

    bindings: Mapping[str, Binding] = field(default_factory=dict)
    capabilities: frozenset[str] = frozenset()
    dependencies: Mapping[str, str] = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        object.__setattr__(self, "bindings", MappingProxyType(dict(self.bindings)))
        object.__setattr__(self, "capabilities", frozenset(self.capabilities))
        object.__setattr__(self, "dependencies", FrozenMap(self.dependencies))


@dataclass(frozen=True, slots=True)
class Procedure:
    """A standalone or composed, immutable program. Every revision is a target."""

    name: str
    kind: str
    implementation: str
    inputs: Mapping[str, str]
    outputs: Mapping[str, str]
    config: Mapping[str, Any] = field(default_factory=FrozenMap)
    parameters: Mapping[str, Any] = field(default_factory=FrozenMap)
    capabilities: tuple[str, ...] = ()
    dependencies: Mapping[str, str] = field(default_factory=FrozenMap)
    preconditions: tuple[str, ...] = ()
    postconditions: tuple[str, ...] = ()
    invariants: tuple[str, ...] = ()
    compute_units: int = 1
    stages: tuple[Procedure, ...] = ()
    transformations: tuple[str, ...] = ("tune", "substitute")
    parent: str | None = None
    jaz_origin: str | None = None

    def __post_init__(self) -> None:
        if self.parent is not None:
            _identifier(self.parent)
        if self.jaz_origin is not None:
            _identifier(self.jaz_origin)
        for key in ("name", "kind", "implementation"):
            _identifier(getattr(self, key))
        for key in ("inputs", "outputs", "config", "dependencies", "parameters"):
            raw = getattr(self, key)
            if not isinstance(raw, Mapping):
                raise TypeError(f"{key} must be a mapping")
            object.__setattr__(self, key, FrozenMap(raw))
        for key in (
            "capabilities",
            "preconditions",
            "postconditions",
            "invariants",
            "transformations",
        ):
            raw = getattr(self, key)
            if not isinstance(raw, (tuple, list)):
                raise TypeError(f"{key} must be a sequence")
            object.__setattr__(self, key, tuple(_identifier(x) for x in raw))
        for name, version in self.dependencies.items():
            _identifier(name)
            _identifier(version)
        if type(self.compute_units) is not int or self.compute_units < 1:
            raise ValueError("compute units must be positive integers")
        for key in (*self.inputs, *self.outputs):
            _identifier(key)
        if not self.outputs or any(
            t not in _TYPES for t in (*self.inputs.values(), *self.outputs.values())
        ):
            raise ValueError("invalid procedure types")
        if set(self.transformations) - {"tune", "substitute"}:
            raise ValueError("unknown structural transformation")
        if self.parameters:
            from ..search import Space

            Space.from_dict(dict(self.parameters)).validate(
                {k: self.config[k] for k in self.parameters if k in self.config}
            )
        before = {**self.config, **self.inputs}
        for cond in (*self.preconditions, *self.invariants):
            validate_expression(cond, before)
        for cond in self.postconditions:
            validate_expression(cond, {**before, **self.outputs})
        if self.implementation == "expression":
            expressions = self.config.get("expressions")
            if not isinstance(expressions, Mapping) or expressions.keys() != self.outputs.keys():
                raise ValueError("expression outputs must match signature")
            for code in expressions.values():
                validate_expression(code, before)
        object.__setattr__(self, "stages", tuple(self.stages))
        if self.stages:
            if any(not isinstance(p, Procedure) for p in self.stages):
                raise TypeError("stages must be procedures")
            if self.implementation != "pipeline" or len({p.name for p in self.stages}) != len(
                self.stages
            ):
                raise ValueError("expected pipeline with distinct stage names")
            schema = self.inputs
            for stage in self.stages:
                if stage.inputs != schema or not set(stage.capabilities) <= set(self.capabilities):
                    raise ValueError("incompatible stage signature or privileges")
                schema = stage.outputs
            if schema != self.outputs:
                raise ValueError("pipeline output mismatch")
        elif self.implementation == "pipeline":
            raise ValueError("pipeline requires at least one stage")

    def to_dict(self) -> dict[str, Any]:
        doc = {f.name: thaw(getattr(self, f.name)) for f in fields(self) if f.name != "stages"}
        if self.jaz_origin is None:
            # Preserve the wire format and roots of existing operator-owned programs.
            doc.pop("jaz_origin")
        doc["stages"] = [item.to_dict() for item in self.stages]
        return doc

    @classmethod
    def from_dict(cls, doc: Mapping[str, Any]) -> Procedure:
        spec = dict(doc)
        spec["stages"] = tuple(cls.from_dict(d) for d in spec.get("stages", ()))
        return cls(**spec)

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    @property
    def snapshot(self) -> TargetSnapshot:
        children = tuple(p.snapshot for p in self.stages)
        target = TargetRef(
            target_id=self.name,
            kind=self.kind,
            locator={"inputs": self.inputs, "outputs": self.outputs},
            components=tuple(
                TargetPolicy.component(component_id=p.target.target_id, target=p.target)
                for p in children
            ),
        )
        return TargetPolicy.snapshot(
            target, state=self.to_dict(), revision=self.root, components=children
        )

    def revise(self, **config: Any) -> Procedure:
        """Change only declared dimensions. Names and constraints survive every revision."""
        if "tune" not in self.transformations or not config.keys() <= self.parameters.keys():
            raise ValueError("parameter change outside declared space")
        combined = {**self.config, **config}
        if self.parameters:
            from ..search import Space

            # Switching a parent can deactivate old choices. Explicitly supplied
            # inactive keys still fail validation rather than vanishing silently.
            # Use the same normalized parent values as Space.validate.
            active: dict[str, Any] = {}
            for name, dim in Space.from_dict(self.parameters).items():
                if dim.active(active):
                    if name in combined:
                        active[name] = dim.normalize(combined[name])
                elif name not in config:
                    combined.pop(name, None)
        return replace(self, config=combined, parent=self.root)

    def substitute(self, candidate: Procedure) -> Procedure:
        """Preserve interface, protected conditions and allowable future edits."""
        protected = (
            "name",
            "kind",
            "inputs",
            "outputs",
            "preconditions",
            "postconditions",
            "invariants",
        )
        if (
            "substitute" not in self.transformations
            or any(getattr(self, k) != getattr(candidate, k) for k in protected)
            or not set(candidate.capabilities) <= set(self.capabilities)
            or not set(candidate.transformations) <= set(self.transformations)
        ):
            raise ValueError("incompatible substitution")
        return replace(
            candidate, parent=self.root, jaz_origin=candidate.jaz_origin or self.jaz_origin
        )

    def replace_stage(self, candidate: Procedure) -> Procedure:
        by_name = {item.name: item for item in self.stages}
        by_name[candidate.name] = by_name[candidate.name].substitute(candidate)
        return self.substitute(replace(self, stages=tuple(by_name.values())))

    def _authorize(self, environment: Environment) -> None:
        if (
            not environment.capabilities.issuperset(self.capabilities)
            or any(environment.dependencies.get(k) != v for k, v in self.dependencies.items())
            or (
                self.implementation not in ("expression", "pipeline")
                and self.implementation not in environment.bindings
            )
        ):
            raise PermissionError(
                f"unsatisfied implementation, permission or dependency for {self.name}"
            )
        for p in self.stages:
            p._authorize(environment)

    def run(
        self, inputs: Mapping[str, Any], *, ledger: Ledger, environment: Environment | None = None
    ) -> FrozenMap:
        """Return immutable outputs. Application authority stays with the host workflow."""
        host = environment or Environment()
        self._authorize(host)
        return self._execute(_check(self.inputs, inputs), ledger, host)

    def _execute(self, inputs: FrozenMap, ledger: Ledger, host: Environment) -> FrozenMap:
        local = ledger.child(self.name)
        local.charge(compute_units=self.compute_units)
        before = {**self.config, **inputs}
        if any(
            arithmetic(cond, before) is not True for cond in (*self.preconditions, *self.invariants)
        ):
            raise ValueError("procedure precondition or invariant failed")
        result: Mapping[str, Any]
        if self.stages:
            current = inputs
            for stage in self.stages:
                current = stage._execute(current, local, host)
            result = current
        elif self.implementation == "expression":
            result = {k: arithmetic(code, before) for k, code in self.config["expressions"].items()}
        else:
            result = host.bindings[self.implementation](self, inputs, local)
        local.check()
        outputs = _check(self.outputs, result)
        after = {**before, **outputs}
        if any(
            arithmetic(cond, after) is not True for cond in (*self.postconditions, *self.invariants)
        ):
            raise ValueError("procedure postcondition or invariant failed")
        return outputs
