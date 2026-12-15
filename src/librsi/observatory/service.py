"""Read projections and explicit commands available to the terminal, HTTP and host."""

from __future__ import annotations

from typing import Any

from .catalog import demo, demos
from .contracts import Document
from .journal import Conflict
from .reports import RECORDING, recording
from .supervisor import Observatory


class RequestError(ValueError):
    """A message that contains no provider or application data."""


def fields(
    payload: Document, *, required: tuple[str, ...] = (), optional: tuple[str, ...] = ()
) -> None:
    if not set(required) <= payload.keys() or payload.keys() - set(required) - set(optional):
        raise RequestError("Missing or unexpected input. Refresh the plan.")
    if "submission" in required and not isinstance(payload["submission"], str):
        raise RequestError("Supply a submission ID.")


class Service:
    def __init__(
        self,
        supervisor: Observatory,
        *,
        name: str = "Local workspace",
        goals: Any = None,
        connections: Any = None,
        network: Any = None,
        native: Any = None,
    ) -> None:
        self.supervisor = supervisor
        self.name = name
        self.goals = goals
        self.connections = connections
        self.network = network
        self.native = native

    def info(self) -> Document:
        return dict(
            workspace=self.name,
            readonly=self.supervisor.readonly,
            demos=[entry.describe() for entry in demos()],
            recording=RECORDING,
            features={
                "goals": self.goals is not None,
                "connections": self.connections is not None,
                "network": self.network is not None,
                "native": self.native is not None,
            },
        )

    def read(self, run_id: str, *, through: int | None = None) -> Document:
        return (
            recording(through)
            if run_id == RECORDING
            else self.supervisor.read(run_id, through=through)
        )

    def submit(self, data: Document) -> str:
        if self.supervisor.readonly:
            raise PermissionError("Read-only")
        fields(data, required=("submission", "demo"))
        return self.supervisor.submit(
            demo(data["demo"]), submission=data["submission"], mode="demo"
        )

    def control(self, run_id: str, payload: Document) -> Document:
        fields(payload, required=("action",))
        if run_id == RECORDING:
            raise Conflict("A recording has no operational controls.")
        return self.supervisor.control(run_id, payload["action"])
