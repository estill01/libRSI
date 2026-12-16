"""Read projections and explicit commands available to the terminal, HTTP and host."""

from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING

from .catalog import demo, demos
from .contracts import Demo, Document
from .journal import SCHEMA, Conflict
from .lessons import guidance
from .reports import RECORDING, recording
from .supervisor import Observatory

if TYPE_CHECKING:
    from ..providers.connections import Connections
    from .application_map import ProjectMap
    from .goals import Goals
    from .native import Native
    from .network import Network


class RequestError(ValueError):
    """A message that contains no provider or application data."""


def fields(
    payload: Document, *, required: tuple[str, ...] = (), optional: tuple[str, ...] = ()
) -> None:
    if (
        type(payload) is not dict
        or not set(required) <= payload.keys()
        or payload.keys() - set(required) - set(optional)
    ):
        raise RequestError("Missing or unexpected input. Refresh the plan.")
    if "submission" in required and not isinstance(payload["submission"], str):
        raise RequestError("Supply a submission ID.")


def _projection(record: Document) -> Document:
    """Use native labels where present. In particular do not infer adoption."""
    category = record["kind"]
    last = record["events"][-1]
    outcome = None
    if record["state"] == "completed":
        outcome = {
            field: record[field]
            for field in (
                "baseline",
                "observed",
                "verified",
                "approved",
                "active",
                "usage",
                "limitation",
                "next_step",
            )
        }
        outcome.update(
            title=last["title"],
            summary=last["detail"],
            decision=last["disposition"] or "completed",
            source=last["source"],
            evidence=last["evidence"],
        )
        last["outcome"] = outcome

    learning = category == "learning"
    plan = dict(
        key="native-" + category,
        title=record["title"],
        summary="Reconstructed from frozen pass inputs, checked runtime transitions and measurement records."
        if learning
        else "Checked aggregate observations from a local journal.",
        capability="Workspace monitoring",
        objective=record["events"][0]["detail"]
        if learning
        else "Observe the host’s saved " + category + " without dispatching new work.",
        method=last["source"],
        constraints=["Read-only", "The host owns all operational decisions."],
        limits=record["limits"],
        workload="Learning pass · logical stage order"
        if learning
        else "Native " + category + " · original timestamps unavailable",
    )
    return dict(
        schema=SCHEMA,
        id=record["id"],
        mode="native",
        state=record["state"],
        seq=record["seq"],
        revision=record["revision"],
        started=None,
        updated=None,
        events=record["events"],
        usage=record["usage"],
        plan=plan,
        outcome=outcome,
        limitation=record["limitation"],
        next_step=record["next_step"],
    )


class Service:
    """One startup-selected set of capabilities. HTTP accepts data only."""

    def __init__(
        self,
        supervisor: Observatory,
        *,
        name: str = "Local workspace",
        goals: Goals | None = None,
        connections: Connections | None = None,
        network: Network | None = None,
        native: Native | None = None,
        application_map: ProjectMap | None = None,
    ) -> None:
        self.supervisor = supervisor
        self.name = name
        self.goals = goals
        self.connections = connections
        self.network = network
        self.native = native
        self.application_map = application_map

    def info(self) -> Document:
        # Report only registration counts. Opening a workspace has no need
        # for model identities, application prompts, data or active probes.
        available = self.goals.catalog()["targets"] if self.goals is not None else ()
        return dict(
            application=dict(
                targets=sum(1 for t in available if t["mode"] == "live"),
                project=self.goals is not None and self.goals.project is not None,
            ),
            workspace=self.name,
            readonly=self.supervisor.readonly,
            demos=[entry.describe() for entry in demos()],
            guidance=guidance(),
            recording=RECORDING,
            features={
                "goals": self.goals is not None,
                "connections": self.connections is not None,
                "network": self.network is not None,
                "native": self.native is not None,
                "application_map": self.application_map is not None,
            },
        )

    def read(
        self,
        run_id: str,
        *,
        through: int | None = None,
        revision: str | None = None,
        include_count: bool = False,
    ) -> Document:
        """Optionally expose the extent of the same journal without sending later results."""
        if run_id == RECORDING:
            view = recording(through)
            if include_count:
                view["event_count"] = recording()["seq"]
        elif run_id.startswith("native-") and self.native:
            try:
                native = self.native.read(run_id, through=through)
                view = _projection(native)
                if include_count:
                    view["event_count"] = native["steps"]
            except ValueError:
                raise Conflict(
                    "This journal is busy or unavailable. Refresh Investigations after the host commits."
                ) from None
        else:
            view = self.supervisor.read(run_id, through=through, include_count=include_count)
        if revision is not None and view["revision"] != revision:
            raise Conflict("This snapshot changed. Open it again to inspect current evidence.")
        return view

    def viewer(self, run_id: str, *, through: int, revision: str) -> bytes:
        """Return one read-only HTML copy at an explicit application checkpoint."""
        from .portable import _application

        if type(through) is not int or through < 1 or not revision:
            raise RequestError("Choose the step and revision for an interactive copy.")
        row = self.read(run_id, through=through, revision=revision)
        if row["mode"] not in ("live", "native"):
            raise RequestError("Use an application investigation for an interactive copy.")
        try:
            return _application(row)
        except ValueError:
            raise RequestError(
                "Cannot package these steps. Select an earlier step or download JSON."
            ) from None

    def resources(self, kind: str) -> Document:
        if kind == "application-map" and self.application_map:
            return self.application_map.view()
        if kind == "goals" and self.goals:
            return self.goals.catalog()
        if kind == "connections" and self.connections:
            return self.connections.view()
        if kind == "network":
            return (
                self.network.view() if self.network else {"configured": False, "connected": False}
            )
        if kind == "native":
            return (
                self.native.view()
                if self.native
                else {"journals": [], "issues": [], "limited": False}
            )
        raise KeyError("Unsupported resource")

    def _require_write(self) -> None:
        if self.supervisor.readonly:
            raise PermissionError("Read-only")

    def update(self, kind: str, data: Document) -> Document:
        self._require_write()
        if kind == "connections" and self.connections:
            try:
                return self.connections.update(data)
            except PermissionError:
                raise Conflict(
                    "Settings changed or cannot be read. Refresh and review the connection."
                ) from None
            except (ValueError, TypeError):
                raise RequestError(
                    "Check the registered account, distinct model IDs, supported efforts and limits."
                ) from None
        if kind == "network" and self.network:
            return self.network.update(data)
        if kind == "goals/preview" and self.goals:
            fields(
                data, required=("goal",), optional=("target", "max_units", "reflect", "revision")
            )
            return self.goals.preview(data)
        raise PermissionError("This capability is unavailable")

    def _approve(self, payload: Document) -> Demo:
        if self.goals is None:
            raise PermissionError("No registered host")
        fields(
            payload,
            required=("root", "target", "goal"),
            optional=("max_units", "reflect", "revision"),
        )
        targets = self.goals
        request = deepcopy(payload)
        preview = targets.preview({k: v for k, v in request.items() if k != "root"})
        if not preview["ready"] or preview["root"] != request["root"]:
            raise Conflict(
                "The measurement plan changed or is unavailable. Preview the goal again."
            )
        return Demo(
            key="goal-" + preview["target"],
            title=preview["title"],
            summary="Registered comparison",
            capability="Goal investigation",
            objective=preview["objective"],
            method=preview["strategy"],
            constraints=tuple(preview["constraints"]),
            limits=preview["limits"],
            workload=preview["workload"],
            run=lambda ctx: targets.run(request, ctx),
        )

    def submit(self, data: Document) -> str:
        self._require_write()
        if "demo" in data:
            fields(data, required=("submission", "demo"))
            return self.supervisor.submit(
                demo(data["demo"]), submission=data["submission"], mode="demo"
            )

        key = "goal" if "goal" in data else "network"
        fields(data, required=("submission", key))
        if type(data[key]) is not dict:
            raise RequestError("Expected an approved request.")
        # The example classifier is the only built-in goal. Live registrations
        # cannot reuse its ID. Never persist raw prompts or the request body.
        payload = deepcopy(data[key])
        mode = "demo" if key == "goal" and payload.get("target") == "classifier" else "live"
        binding = {key: payload}
        submission = data["submission"]
        prior = self.supervisor.submitted(mode=mode, submission=submission, binding=binding)
        if prior is not None:
            return prior
        try:
            if key == "goal":
                job = self._approve(payload)
            elif self.network is not None:
                job = self.network.plan(payload)
            else:
                raise PermissionError("No registered network")
        except (ValueError, PermissionError):
            # A concurrent request can have claimed the fresh panel during
            # preview. Return that exact receipt, never a second authorization.
            prior = self.supervisor.submitted(mode=mode, submission=submission, binding=binding)
            if prior is not None:
                return prior
            raise
        return self.supervisor.submit(job, submission=submission, mode=mode, binding=binding)

    def control(self, run_id: str, payload: Document) -> Document:
        self._require_write()
        fields(payload, required=("action",))
        if run_id == RECORDING or run_id.startswith("native-"):
            raise Conflict("This record has no operational controls.")
        return self.supervisor.control(run_id, payload["action"])
