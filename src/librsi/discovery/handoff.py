"""Approved-scope exports. Candidate material is available only on the trusted host."""

from __future__ import annotations

import difflib
from collections.abc import Mapping
from typing import Any

from ..identity import digest
from .invention import Artifact
from .onboarding import DiscoveryTarget


def _patch(artifact: Artifact, reverse: bool = False) -> str:
    before, after = (
        (artifact.candidate, artifact.baseline)
        if reverse
        else (artifact.baseline, artifact.candidate)
    )

    def lines(text: str) -> list[str]:
        return text.splitlines(keepends=True)

    return "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
        for path in sorted(before.keys() | after.keys())
        for line in difflib.unified_diff(
            lines(before.get(path, "")),
            lines(after.get(path, "")),
            fromfile="a/" + path if path in before else "/dev/null",
            tofile="b/" + path if path in after else "/dev/null",
        )
    )


def handoff(
    target: DiscoveryTarget, report: Mapping[str, Any], *, namespace: str, local: bool
) -> dict[str, Any]:
    """Freeze the verified result and replay pins independently of serving status."""
    spec = target.host.discovery
    assert spec is not None
    candidate = report["recommended"]
    manifest = {
        "schema": "discovery.handoff.v1",
        "request_id": report["session_id"],
        "status": "no-change",
        "plan_root": report["plan_root"],
        "goal_root": report["goal_root"],
        "environment": spec.environment,
        "dependency_root": digest(spec.dependencies),
        "source_version": report["baseline_version"],
        "active_version": report["active_version"],
        "recommended_version": report["recommended_version"],
        "outcome_root": report["outcome_root"],
        "verification_root": digest(report["best"]),
        "audit_root": digest(report["audit"]),
        "receipts_root": digest(report["receipts"]),
        "spent": report["spent"],
        "target_root": report["active_version"],
        "applied": candidate is not None and candidate == report["active"],
        "approval": (report.get("discovery", {}).get("application") or {}).get(
            "status", "recommendation"
        ),
    }
    missing = []
    if "required_source" in report:
        manifest["required_source"] = report["required_source"]
        if not report["required_source"]["available"]:
            missing.append(
                "Renew the required source rights and verify the revised artifact independently."
            )
    if report["active_version"] != report["baseline_version"] and not report.get(
        "discovery", {}
    ).get("application_current"):
        missing.append("The active target changed since the independent comparison.")
    if candidate is None:
        missing.append("No candidate passed the registered independent checks.")
    if not report["audit_supported"]:
        missing.append("An independent final audit has not established the requested improvement.")
    if report["recommendation_current"] is False:
        missing.append("Monitoring withdrew support for the earlier recommendation.")
    if manifest["approval"] == "rolled_back":
        missing.append("The earlier local application has been withdrawn.")
    if any(r["status"] in ("dispatched", "reserved") for r in report["receipts"]):
        missing.append("Resolve outstanding operations and invoices before export.")
    contents: dict[str, Any] = {}
    if missing:
        manifest.update(
            blockers=missing,
            decision=report["reason"],
            next_steps=[
                "Keep the active version.",
                "Review the evidence gaps and authorize fresh independent cases before another claim.",
            ],
        )
    else:
        goal = report["goal_root"]
        artifact = (
            target.exporter(candidate, goal)
            if target.exporter
            else Artifact.create(
                "config",
                report["baseline"],
                candidate,
                environment=spec.environment,
                goal=goal,
                dependencies=spec.dependencies,
                checks=("confirmation", "verification", "audit"),
            )
        )
        if (
            artifact.environment != spec.environment
            or artifact.goal != goal
            or artifact.dependencies != spec.dependencies
        ):
            raise ValueError(
                "the candidate is outside the registered environment or measurement contract"
            )
        manifest.update(
            status="qualified",
            content_root=artifact.root,
            artifact_root=digest(candidate),
            artifact_ref=digest(
                [namespace, report["session_id"], report["plan_root"], artifact.root]
            ),
            kind=artifact.kind,
            source_root=artifact.source_root,
            candidate_root=artifact.candidate_root,
            checks_root=digest(artifact.checks),
            replay="Apply the artifact to the pinned baseline in a disposable host. Repeat the registered independent checks.",
            rollback="Use Artifact.undo with the exact candidate, goal, environment and dependency pins.",
        )
        if artifact.kind == "code":
            manifest.update(
                replay="python -m librsi.discovery.consumer verify bundle.json ORIGINAL NEW_COPY --root ROOT",
                rollback="python -m librsi.discovery.consumer undo bundle.json NEW_COPY RESTORED_COPY --root ROOT",
            )
        if local:
            contents.update(artifact=artifact.to_dict(), configuration=candidate)
            if artifact.kind == "code":
                contents.update(patch=_patch(artifact), inverse_patch=_patch(artifact, True))
    # Scope references are portable. Source code and executable configuration
    # never cross the remote boundary, even for application-capable clients.
    return {**manifest, "root": digest(manifest), **contents}


def open_handoff(document: Mapping[str, Any], *, expected_root: str) -> Artifact:
    """Validate against an independently retained manifest ID before materializing."""
    excluded = {
        "root",
        "artifact",
        "configuration",
        "patch",
        "inverse_patch",
        "summary",
        "schema_version",
    }
    manifest = {k: v for k, v in document.items() if k not in excluded}
    if document.get("root") != expected_root or digest(manifest) != expected_root:
        raise ValueError("handoff manifest mismatch")
    if manifest["status"] != "qualified" or "artifact" not in document:
        raise ValueError("retrieve qualified candidate material from its registered host")
    artifact = Artifact.from_dict(document["artifact"])
    if (
        artifact.root != manifest["content_root"]
        or digest(document["configuration"]) != manifest["artifact_root"]
    ):
        raise ValueError("wrong artifact for this record")
    if artifact.kind == "code" and (
        document.get("patch") != _patch(artifact)
        or document.get("inverse_patch") != _patch(artifact, True)
    ):
        raise ValueError("project patch does not match the verified snapshot")
    return artifact
