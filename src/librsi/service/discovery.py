"""One versioned admission and projection boundary for discovery clients."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ..errors import RSICapabilityError
from ..identity import digest
from ..protocol import response_document
from .autonomous import _identifier
from .sessions import _summary

if TYPE_CHECKING:
    from ..discovery.onboarding import DiscoveryTarget as DiscoveryTarget
    from ..sessions import Host, Sessions

_READ = {"preview", "status", "report", "export", "replay"}
_OWNER = {"reconcile", "answer", "apply", "rollback", "trigger", "run_due", "review_scope"}
_FIELDS = {
    "preview": {"request"},
    "run": {"request", "plan_root"},
    "report": set(),
    "status": set(),
    "replay": set(),
    "export": set(),
    "cancel": set(),
    "pause": set(),
    "monitor": set(),
    "trigger": {"trigger_id"},
    "run_due": {"worker"},
    "resume": {"checkpoint", "amount", "approval_id"},
    "review_scope": {"checkpoint", "plan", "approval_id", "accept"},
    "decline": {"checkpoint"},
    "reconcile": {"action_id", "actual"},
    "apply": {"artifact_root", "target_root", "approval_id"},
    "rollback": {"artifact_root", "approval_id"},
    "answer": {
        "question_id",
        "source",
        "version",
        "respondent",
        "reference",
        "actual",
        "disposition",
    },
}
DISCOVERY_OPERATIONS = tuple(_FIELDS)


def _arguments(operation: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    from ..sessions.controller import continuation_amount
    from ..sessions.host import amounts

    if operation not in _FIELDS or not isinstance(payload, Mapping):
        raise ValueError("unknown discovery operation or invalid payload")
    data = dict(payload)
    version = data.pop("schema_version", 1)
    if type(version) is not int or version != 1:
        raise ValueError("unsupported discovery request version")
    if operation == "answer":
        data.setdefault("disposition", "accepted")
    expected = _FIELDS[operation] | (set() if operation == "preview" else {"request_id"})
    if set(data) != expected:
        raise ValueError(f"expected discovery fields {', '.join(sorted(expected))}")
    for key, value in data.items():
        if key == "amount":
            continuation_amount(value)
        elif key == "accept":
            if type(value) is not bool:
                raise ValueError("scope consent must be an explicit boolean")
        elif key == "actual":
            if not isinstance(value, Mapping):
                raise ValueError("expected an itemized invoice")
            amounts(value)
        elif key != "request" and not (key == "reference" and value is None):
            _identifier(value)
    return data


def _execute(
    controller: Sessions, operation: str, sid: str, data: dict[str, Any], role: str
) -> dict[str, Any]:
    if (
        operation in ("resume", "monitor")
        and role != "apply"
        and controller.status(sid)["mode"] != "recommend"
    ):
        raise PermissionError("this operation requires application authority")
    if operation in ("report", "export"):
        report = controller.report(sid)
        if operation == "export" and report.get("recommended") is not None:
            from ..discovery.acquisition import export_grant

            binding = export_grant(controller, sid, report)
            if binding is not None:
                report["required_source"] = binding
        return report
    if operation == "replay":
        return controller.replay(sid)
    if operation == "decline":
        return controller.decline(sid, **data)
    if operation == "resume":
        return controller.resume(sid, **data)
    if operation == "review_scope":
        return controller.review_scope(sid, **data)
    if operation == "pause":
        return controller.pause(sid)
    if operation == "monitor":
        return controller.monitor(sid)
    if operation == "trigger":
        return controller.trigger(sid, **data)
    if operation == "run_due":
        return controller.run_due(sid, **data)
    if operation == "cancel":
        return controller.cancel(sid)
    if operation == "apply":
        return controller.apply(sid, **data)
    if operation == "rollback":
        return controller.rollback(sid, **data)
    if operation == "answer":
        return controller.answer(sid, **data)
    if operation == "reconcile":
        return controller.reconcile(sid, **data)
    return controller.status(sid)


class RegisteredDiscovery:
    """Each name maps to exactly one operator-selected actor, profile and host."""

    def __init__(self, directory: str | Path, targets: Mapping[str, Host | DiscoveryTarget]):
        from ..discovery.onboarding import DiscoveryTarget
        from ..sessions import Host

        if not targets:
            raise TypeError("register at least one discovery host")
        bindings = {}
        for key, value in targets.items():
            target = DiscoveryTarget(value) if type(value) is Host else value
            if type(target) is not DiscoveryTarget:
                raise TypeError("register a trusted discovery binding")
            bindings[_identifier(key)] = target
        self._targets = MappingProxyType(bindings)
        self._directory = Path(directory).expanduser() / "discovery"

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._targets))

    def request(
        self,
        operation: str,
        name: str,
        payload: Mapping[str, Any],
        *,
        role: str = "read",
    ) -> dict[str, Any]:
        """Service calls always return shareable projections, even with apply authority."""
        return self._dispatch(operation, name, payload, role=role, local=False)

    def _dispatch(
        self,
        operation: str,
        name: str,
        payload: Mapping[str, Any],
        *,
        role: str,
        local: bool,
    ) -> dict[str, Any]:
        from ..discovery.handoff import handoff
        from ..discovery.onboarding import blueprint
        from ..discovery.reporting import decision_card, explain, public
        from ..sessions import Request, Sessions

        local = local and role == "apply"
        data = _arguments(operation, payload)
        if (
            role not in ("read", "mutate", "apply")
            or role == "read"
            and operation not in _READ
            or role != "apply"
            and operation in _OWNER
        ):
            raise PermissionError("insufficient discovery authority")
        if _identifier(name) not in self._targets:
            raise KeyError("unknown discovery registration")
        target = self._targets[name]
        host = target.host
        spec = host.discovery
        assert spec is not None
        # An alias is a request and export namespace, never a new evidence
        # boundary. All targets of one principal share durable split claims.
        profile = self._directory / digest([spec.actor, spec.profile])
        namespace = digest([name, spec.actor, spec.profile])
        if operation in ("rollback", "apply") and not host.allow_adoption:
            raise PermissionError("application is outside this grant")
        if operation in ("trigger", "run_due") and host.schedule is None:
            raise PermissionError("scheduled work is outside this grant")
        if operation == "monitor" and host.allow_adoption and role != "apply":
            raise PermissionError(
                "monitoring an application-enabled profile requires owner authority"
            )
        sid = data.pop("request_id", None)
        request = None
        if "request" in data:
            try:
                request = Request.from_dict(data["request"])
            except Exception as error:
                raise ValueError("invalid discovery request") from error
            if (
                any(k not in host.caps or v > host.caps[k] for k, v in (request.caps or {}).items())
                or (request.policy is not None and request.policy != host.policy)
                or request.mode != "recommend"
                or any(
                    chosen is not None and chosen != actual
                    for chosen, actual in (
                        (request.target, host.target_id),
                        (request.evaluator, host.evaluator_id),
                        (request.cases, host.cases_id),
                    )
                )
            ):
                raise PermissionError("request exceeds registered authority")
            preview = blueprint(host, request)
            if (
                request.expected_plan not in (None, preview.root)
                or data.get("plan_root", preview.root) != preview.root
            ):
                raise ValueError("the approved discovery plan is stale")
            if operation == "run" and preview.ready:
                request = replace(request, expected_plan=preview.root)
            else:
                result = preview.to_dict()
                if target.inspection:
                    result["inventory_root"] = target.inspection.root
                    if local:
                        result["inventory"] = target.inspection.to_dict()
                return _response(operation, sid, public(result, role, local=local))
        assert sid is not None
        internal_id = digest([name, sid])
        try:
            if target.recheck is not None and operation in (
                "run",
                "resume",
                "apply",
                "answer",
                "monitor",
                "trigger",
                "run_due",
                "review_scope",
                "export",
            ):
                target.recheck()
            with Sessions(profile, host) as controller:
                if operation == "run":
                    assert request is not None
                    result = controller.start(internal_id, request)
                else:
                    result = _execute(controller, operation, internal_id, data, role)
            if "session_id" in result:
                result["session_id"] = sid
            if operation == "export":
                result = handoff(target, result, namespace=namespace, local=local)
            else:
                result.pop("preparation", None)
                if "receipts" in result and "plan" in result:
                    result["review"] = decision_card(result)
                result = public(result, role, local=local)
            response = _response(operation, sid, result)
            if "review" in result:
                response["data"]["summary"] += "\n" + explain(result["review"])
            return response
        except Exception as error:
            # Internal failures may embed paths, credentials or direct labels.
            raise RSICapabilityError(
                "discovery operation failed, inspect the registered profile"
            ) from error


def _response(operation: str, sid: str | None, data: dict[str, Any]) -> dict[str, Any]:
    if operation == "export":
        summary = " ".join(data.get("blockers", []) + data.get("next_steps", [])) or (
            f"Qualified artifact {data['artifact_ref']}. {data['replay']} {data['rollback']}"
        )
    else:
        summary = _summary(data)
    return response_document(
        "discovery." + operation, run_id=sid, data={**data, "summary": summary, "schema_version": 1}
    )
