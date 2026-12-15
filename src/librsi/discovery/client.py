"""A short Python projection onto the same approved discovery operations as the service."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Self

from ..identity import digest
from ..service.autonomous import _identifier
from ..service.discovery import RegisteredDiscovery, _arguments
from ..sessions import Goal, Host, Request
from .onboarding import DiscoveryTarget, Inspection
from .project import project_target

type Data = dict[str, Any]
type Intent = Request | Goal | str


def _request(value: Intent) -> Data:
    return (value if isinstance(value, Request) else Request(value)).to_dict()


class Discovery:
    """Local Python owner. Registration grants come from trusted startup code only."""

    def __init__(
        self,
        directory: str | Path,
        targets: Mapping[str, Host | DiscoveryTarget | Inspection],
        *,
        role: str = "apply",
    ):
        if not targets or role not in ("apply", "mutate", "read"):
            raise ValueError("supply a nonempty discovery profile and caller role")
        self._incomplete = {
            _identifier(k): v for k, v in targets.items() if isinstance(v, Inspection)
        }
        resolved = {k: v for k, v in targets.items() if not isinstance(v, Inspection)}
        self._registry = RegisteredDiscovery(directory, resolved) if resolved else None
        self._role = role

    @classmethod
    def project(
        cls, directory: str | Path, path: str | Path, *, exclude: Sequence[str] = ()
    ) -> Self:
        """Inspect a local selector without importing or executing project code."""
        path = Path(path).expanduser()
        storage = (Path(directory).expanduser() / "discovery").resolve()
        if storage.is_relative_to(path.resolve()):
            raise ValueError("keep discovery state outside the project source")
        return cls(directory, {"project": project_target(path, exclude=exclude)})

    def _call(self, op: str, name: str, **data: Any) -> Data:
        if name in self._incomplete and op in ("preview", "run"):
            _arguments(op, data)
            request = Request.from_dict(data["request"])
            if (
                (op == "run" and self._role == "read")
                or request.mode != "recommend"
                or any(v is not None for v in (request.target, request.evaluator, request.cases))
            ):
                raise PermissionError("request exceeds registered authority")
            inspection = self._incomplete[name]
            root = digest([inspection.root, {**data["request"], "expected_plan": None}])
            if request.expected_plan not in (None, root) or data.get("plan_root", root) != root:
                raise ValueError("the approved discovery plan is stale")
            # Parser diagnostics can name local files. Only the owner receives
            # the inventory and detailed questions, just as for a complete host.
            owner = self._role == "apply"
            questions = (
                inspection.questions
                if owner
                else ("Ask the owner to finish project registration.",)
            )
            return {
                "schema_version": 1,
                "ready": False,
                "status": "needs-information",
                "questions": list(questions),
                "summary": " ".join(questions),
                "inventory_root": inspection.root,
                **({"inventory": inspection.to_dict()} if owner else {}),
                "root": root,
            }
        if self._registry is None:
            raise KeyError("unknown or incomplete discovery registration")
        return self._registry._dispatch(op, name, data, role=self._role, local=True)["data"]

    def preview(self, name: str, request: Intent) -> Data:
        return self._call("preview", name, request=_request(request))

    def run(self, name: str, request: Intent, *, request_id: str, plan_root: str) -> Data:
        return self._call(
            "run", name, request=_request(request), request_id=request_id, plan_root=plan_root
        )

    def status(self, name: str, request_id: str) -> Data:
        return self._call("status", name, request_id=request_id)

    def report(self, name: str, request_id: str) -> Data:
        return self._call("report", name, request_id=request_id)

    def replay(self, name: str, request_id: str) -> Data:
        return self._call("replay", name, request_id=request_id)

    def export(self, name: str, request_id: str) -> Data:
        return self._call("export", name, request_id=request_id)

    def cancel(self, name: str, request_id: str) -> Data:
        return self._call("cancel", name, request_id=request_id)

    def pause(self, name: str, request_id: str) -> Data:
        return self._call("pause", name, request_id=request_id)

    def monitor(self, name: str, request_id: str) -> Data:
        return self._call("monitor", name, request_id=request_id)

    def trigger(self, name: str, request_id: str, *, trigger_id: str) -> Data:
        """Register a durable event for an authorized scheduled investigation."""
        return self._call("trigger", name, request_id=request_id, trigger_id=trigger_id)

    def run_due(self, name: str, request_id: str, *, worker: str) -> Data:
        """Claim at most one eligible slot under the registered schedule."""
        return self._call("run_due", name, request_id=request_id, worker=worker)

    def resume(
        self,
        name: str,
        request_id: str,
        *,
        checkpoint: str,
        approval_id: str,
        amount: float | Mapping[str, float],
    ) -> Data:
        return self._call(
            "resume",
            name,
            request_id=request_id,
            checkpoint=checkpoint,
            approval_id=approval_id,
            amount=amount,
        )

    def decline(self, name: str, request_id: str, *, checkpoint: str) -> Data:
        return self._call("decline", name, request_id=request_id, checkpoint=checkpoint)

    def review_scope(
        self,
        name: str,
        request_id: str,
        *,
        checkpoint: str,
        plan: str,
        approval_id: str,
        accept: bool,
    ) -> Data:
        """Decide a pinned change to the permitted search space under the existing cap."""
        return self._call(
            "review_scope",
            name,
            request_id=request_id,
            checkpoint=checkpoint,
            plan=plan,
            approval_id=approval_id,
            accept=accept,
        )

    def reconcile(
        self, name: str, request_id: str, *, action_id: str, actual: Mapping[str, float]
    ) -> Data:
        return self._call(
            "reconcile", name, request_id=request_id, action_id=action_id, actual=actual
        )

    def answer(
        self,
        name: str,
        request_id: str,
        *,
        question_id: str,
        source: str,
        version: str,
        respondent: str,
        reference: str | None,
        actual: Mapping[str, float],
        disposition: str = "accepted",
    ) -> Data:
        return self._call(
            "answer",
            name,
            request_id=request_id,
            question_id=question_id,
            source=source,
            version=version,
            respondent=respondent,
            reference=reference,
            actual=actual,
            disposition=disposition,
        )

    def apply(
        self, name: str, request_id: str, *, artifact_root: str, target_root: str, approval_id: str
    ) -> Data:
        return self._call(
            "apply",
            name,
            request_id=request_id,
            artifact_root=artifact_root,
            target_root=target_root,
            approval_id=approval_id,
        )

    def rollback(self, name: str, request_id: str, *, artifact_root: str, approval_id: str) -> Data:
        return self._call(
            "rollback",
            name,
            request_id=request_id,
            artifact_root=artifact_root,
            approval_id=approval_id,
        )
