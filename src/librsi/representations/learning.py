"""A host allowlist of executable revisions for native adoption and rollback."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, digest
from .procedure import Environment, Procedure

if TYPE_CHECKING:
    from ..facade.learning_records import LearningCase, TaskMeasurement
    from ..reasoning.jaz.session import Discovery
    from ..records import Observation
    from ..resources import Ledger


def _generated(program: Procedure) -> bool:
    return program.jaz_origin is not None or any(_generated(stage) for stage in program.stages)


@dataclass(frozen=True)
class ProcedureAdapter:
    """Use full procedure documents as configurations in an AdaptiveLoop.

    The host registers every eligible implementation before making a proposal.
    Reviewing or measuring a candidate grants no permission to add bindings.
    """

    adapter_id: str
    versions: tuple[Procedure, ...]
    score: Callable[[FrozenMap, LearningCase], float | Mapping[str, float]]
    ledger: Ledger
    environment: Environment = field(default_factory=Environment)
    discoveries: tuple[tuple[Discovery, Observation], ...] = field(
        default=(), kw_only=True, repr=False
    )

    def __post_init__(self) -> None:
        if not self.versions:
            raise ValueError("register at least one procedure")
        object.__setattr__(self, "versions", tuple(self.versions))
        object.__setattr__(
            self, "discoveries", tuple((d, receipt) for d, receipt in self.discoveries)
        )
        baseline = self.versions[0]
        for program in self.versions:
            if _generated(program):
                raise ValueError("generated procedures require an independent discovery review")
            if program != baseline:
                baseline.substitute(program)
            program._authorize(self.environment)
        if self.discoveries:
            from ..reasoning.jaz.session import Discovery

            if not isinstance(self.adapter_id, str) or not self.adapter_id.strip():
                raise ValueError("a reviewed procedure adapter requires a versioned identity")
            bindings = {}
            for discovery, receipt in self.discoveries:
                if type(discovery) is not Discovery:
                    raise ValueError("expected a reviewed JAZ discovery")
                program = discovery._reviewed(receipt)
                baseline.substitute(program)
                program._authorize(self.environment)
                if program.root in bindings:
                    raise ValueError("duplicate discovery review for a procedure")
                bindings[program.root] = receipt.root
            # A resumed pass must still name the same discovery and reviewer.
            suffix = f":jaz:{digest(bindings)}"
            if not self.adapter_id.endswith(suffix):
                object.__setattr__(self, "adapter_id", self.adapter_id + suffix)

    def _resolve(self, configuration: Mapping[str, Any]) -> Procedure:
        key = digest(configuration)
        for program in self.versions:
            if program.root == key:
                return program
        for discovery, receipt in self.discoveries:
            snapshot = receipt.target_snapshot
            if snapshot and snapshot.revision == key:
                program = discovery._reviewed(receipt)
                if program.root == key:
                    return program
        raise ValueError("unregistered procedure revision")

    def validate_configuration(self, configuration: Mapping[str, Any]) -> None:
        self._resolve(configuration)

    def _application_guard(self, configuration: Mapping[str, Any]) -> AbstractContextManager[None]:
        """Hold the current review from the final host check through the store effect."""
        key = digest(configuration)
        for discovery, receipt in self.discoveries:
            snapshot = receipt.target_snapshot
            if snapshot and snapshot.revision == key:
                return discovery._review.application(receipt)
        return nullcontext()

    def evaluate(self, configuration: Mapping[str, Any], case: LearningCase) -> TaskMeasurement:
        from ..facade.learning_records import TaskMeasurement

        procedure = self._resolve(configuration)
        self.ledger.charge(evaluations=1)
        inputs = {name: case.payload[name] for name in procedure.inputs}
        outputs = procedure.run(inputs, ledger=self.ledger, environment=self.environment)
        return TaskMeasurement(outputs, self.score(outputs, case))
