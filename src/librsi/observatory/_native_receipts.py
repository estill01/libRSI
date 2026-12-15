"""Rebuild model evidence from a fixed vocabulary, never from provider prose."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from ..runtime import ActionResult
from ._native_records import _meters
from .contracts import Document, require

_STATUS = {
    "interrupted",
    "limit",
    "revoked",
    "cancelled",
    "unconfirmed",
    "failed",
    "inconsistent usage",
    "identity mismatch",
    "missing identity",
    "overrun",
    "invalid proposal",
    "validation error",
    "proposed",
    "answer",
    "abstain",
    "abstained",
    "escalated",
    "truncated",
    "refused",
    "filtered",
    "error",
    "unavailable",
    "deferred",
    "unresolved",
    "malformed",
    "failed-check",
    "missing-check",
    "stale",
    "clarification",
    "incomplete",
}
_BASIS = {
    "qualified policy",
    "pinned role",
    "manual",
    "balanced",
    "economy",
    "quality",
    "latency",
    "local",
}


def _quantity(value: Any) -> float | None:
    if value is not None:
        require(type(value) in (float, int) and value >= 0, "Invalid usage")
    return value


def _hash(value: str | None) -> str | None:
    if value is not None:
        require(re.fullmatch(r"[a-f0-9]{64}", value), "Unrecognized model identity")
    return value


def _identity(identity: Mapping[str, Any] | None) -> Document | None:
    if identity is None:
        return None
    effort = identity.get("effort")
    return dict(
        provider=_hash(identity.get("provider")),
        provider_revision=_hash(identity.get("provider_revision")),
        model=_hash(identity.get("model")),
        revision=_hash(identity.get("revision")),
        effort=effort if effort in {"default", "low", "medium", "high"} else None,
    )


def _source(value: str) -> str:
    return value if value in {"measured", "estimated"} else "unknown"


def _status(value: str) -> str:
    return value if value in _STATUS else "unknown"


def receipt(operation: ActionResult, role: str) -> Document | None:
    """The facade has already checked the role, request and digest bindings."""
    raw = operation.metadata.get("model_receipt")
    if raw is None:
        return None
    require(raw["role"] == role and raw["identity_format"] == "sha256", "Unbound receipt")
    usage = _meters(raw["usage"] or {})
    attempts = [
        dict(
            requested=_identity(row["requested"]),
            reported=_identity(row["reported"]),
            tokens=_quantity(row.get("tokens")),
            output_tokens=_quantity(row.get("output_tokens")),
            cost_usd=_quantity(row.get("cost_usd")),
            charged_tokens=_quantity(row["charged_tokens"]),
            charged_usd=_quantity(row["charged_usd"]),
            token_source=_source(row["token_source"]),
            cost_source=_source(row["cost_source"]),
            status=_status(row["status"]),
        )
        for row in raw["attempts"]
    ]
    return dict(
        schema="librsi.model-use/v1",
        role=role,
        status=_status(raw["status"]),
        selection=raw["selection"] if raw["selection"] in _BASIS else "unknown",
        publication="validated by host" if operation.disposition == "succeeded" else "withheld",
        identity_format="sha256",
        request_root=_hash(raw["request_root"]),
        policy=_hash(raw["policy"]),
        receipt_root=_hash(operation.metadata["model_receipt_root"]),
        eligibility={"eligible": _quantity(raw["eligibility"]["eligible"])},
        attempts=attempts,
        usage=usage,
    )
