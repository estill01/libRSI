"""A host allowlist of executable revisions for native adoption and rollback."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, digest
from .procedure import Environment, Procedure

if TYPE_CHECKING:
    from ..facade.learning_records import LearningCase, TaskMeasurement
    from ..resources import Ledger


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

    def __post_init__(self) -> None:
        if not self.versions:
            raise ValueError("register at least one procedure")
        object.__setattr__(self, "versions", tuple(self.versions))
        baseline = self.versions[0]
        for program in self.versions:
            if program != baseline:
                baseline.substitute(program)
            program._authorize(self.environment)

    def _resolve(self, configuration: Mapping[str, Any]) -> Procedure:
        key = digest(configuration)
        for program in self.versions:
            if program.root == key:
                return program
        raise ValueError("unregistered procedure revision")

    def validate_configuration(self, configuration: Mapping[str, Any]) -> None:
        self._resolve(configuration)

    def evaluate(self, configuration: Mapping[str, Any], case: LearningCase) -> TaskMeasurement:
        from ..facade.learning_records import TaskMeasurement

        procedure = self._resolve(configuration)
        self.ledger.charge(evaluations=1)
        inputs = {name: case.payload[name] for name in procedure.inputs}
        outputs = procedure.run(inputs, ledger=self.ledger, environment=self.environment)
        return TaskMeasurement(outputs, self.score(outputs, case))
