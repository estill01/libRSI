"""Optional, versioned provider settings for local tools and trusted hosts.

A settings update, model catalog and proposal are distinct authorities.
Only a host can install an endpoint and pair it with a credential source.
"""

from __future__ import annotations

import os
import sqlite3
import stat
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ..identity import _read_json, canonical_json, digest
from ..reasoning import REASONING_KINDS
from ..resources import Ledger
from ._model_sources import (
    EFFORTS,
    Completion,
    Inference,
    Provider,
    Row,
    backend_provider,
    defaults,
    identifier,
    load_providers,
    model_list,
)

if TYPE_CHECKING:
    from ..discovery.routing import RouteMonitor
    from ..reasoning import ReasoningRequest
    from ._model_runtime import Session

__all__ = [
    "Completion",
    "Connections",
    "Inference",
    "Provider",
    "backend_provider",
    "load_providers",
]

_POLICY: Row = dict(
    mode="off",
    preference="balanced",
    models=[],
    calls=1,
    tokens=8192,
    max_usd=0,
    output_tokens=512,
    escalate=False,
    roles={},
    minimum_quality=0,
)
_MODEL: Row = dict(
    effort="default",
    revision="",
    quality=0.5,
    reliability=1,
    latency_ms=1000,
    context=8192,
    usd_per_million=0,
)
_ROLES = REASONING_KINDS | {
    "planning",
    "candidate-generation",
    "evaluation",
    "independent-review",
    "repair",
    "strategy-selection",
}
_SCHEMA = "librsi.connections/v1"


def _limit(value: Any, maximum: int, *, count: bool = False) -> None:
    if (
        type(value) not in (int, float)
        or not 0 <= value <= maximum
        or (count and (type(value) is not int or not value))
    ):
        raise ValueError("invalid model or budget limit")


def _policy(data: Row, connections: Row, providers: Mapping[str, Provider] | None = None) -> Row:
    if type(data) is not dict or not data.keys() <= _POLICY.keys():
        raise ValueError("unknown routing settings")
    value = _POLICY | data
    if (
        value["mode"] not in ("off", "manual", "auto")
        or value["preference"] not in ("balanced", "economy", "quality", "latency", "local")
        or type(value["escalate"]) is not bool
    ):
        raise ValueError("invalid model mode or preference")
    for meter, maximum in (("calls", 128), ("tokens", 100_000_000), ("output_tokens", 65536)):
        _limit(value[meter], maximum, count=True)
    _limit(value["max_usd"], 1_000_000)
    _limit(value["minimum_quality"], 1)
    raw = value["models"]
    if type(raw) is not list or len(raw) > 32 or (not raw and value["mode"] != "off"):
        raise ValueError("select up to 32 models")
    models = []
    seen = set()
    for row in raw:
        keys = {"provider", "model"}
        if type(row) is not dict or not keys <= row.keys() <= keys | _MODEL.keys():
            raise ValueError("invalid model settings")
        model = _MODEL | row
        name = identifier(model["provider"])
        key = (name, identifier(model["model"]), identifier(model["effort"]))
        if key in seen:
            raise ValueError("duplicate model and effort")
        seen.add(key)
        if model["revision"] != "":
            identifier(model["revision"])
        if name not in connections or model["effort"] not in EFFORTS:
            raise ValueError("unregistered source or unsupported effort")
        if providers is not None:
            provider = providers.get(name)
            if (
                not provider
                or provider.root != connections[name]["identity"]
                or model["effort"] not in provider.efforts
                or (provider.fixed_model is not None and provider.fixed_model != model["model"])
            ):
                raise ValueError("unregistered source or unsupported model or effort")
        _limit(model["latency_ms"], 3_600_000)
        _limit(model["context"], 10_000_000, count=True)
        _limit(model["usd_per_million"], 1_000_000)
        for k in ("quality", "reliability"):
            _limit(model[k], 1)
        models.append(model)
    roles = value["roles"]
    if type(roles) is not dict or any(
        role not in _ROLES or type(n) is not int or not 0 <= n < len(models)
        for role, n in roles.items()
    ):
        raise ValueError("role pins must name an eligible model index")
    return dict(value, models=models, roles=dict(roles))


def _empty() -> Row:
    return dict(schema=_SCHEMA, sequence=0, connections={}, policy=_policy({}, {}))


def _state(raw: str, identity: str) -> Row:
    state = _read_json(raw)
    if (
        type(state) is not dict
        or digest(state) != identity
        or set(state) != {"connections", "schema", "policy", "sequence"}
        or state["schema"] != _SCHEMA
        or type(state["sequence"]) is not int
        or state["sequence"] < 1
        or type(state["connections"]) is not dict
    ):
        raise ValueError("unreadable connection settings")
    for name, row in state["connections"].items():
        identifier(name)
        if (
            type(row) is not dict
            or set(row) != {"identity", "enabled", "health", "checked", "models"}
            or type(row["enabled"]) is not bool
            or row["health"] not in ("unchecked", "unavailable", "manual", "available", "empty")
            or row["models"] != model_list(row["models"])
        ):
            raise ValueError("inconsistent connection entry")
    if canonical_json(_policy(state["policy"], state["connections"])) != canonical_json(
        state["policy"]
    ):
        raise ValueError("inconsistent policy")
    return state


class Connections:
    """One local account catalog. Reads make no requests and create no files."""

    def __init__(
        self, path: str | Path, *, providers: Mapping[str, Provider] | None = None
    ) -> None:
        self.path = Path(path).absolute()
        registry = defaults()
        for key, p in (providers or {}).items():
            if type(p) is not Provider or key != p.id or key in registry:
                raise ValueError("use distinct registered account identifiers")
            registry[key] = p
        self.providers = MappingProxyType(registry)

    def _open(self, *, write: bool) -> sqlite3.Connection:
        if write:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
        info = self.path.lstat()
        if not stat.S_ISREG(info.st_mode) or (
            os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077)
        ):
            raise PermissionError("connection settings require a private regular file")
        return sqlite3.connect(self.path.as_uri() + ("?mode=rw" if write else "?mode=ro"), uri=True)

    @staticmethod
    def _read(db: sqlite3.Connection) -> Row:
        if not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            # Another process may have opened a first catalog just before its
            # initial CREATE TABLE commits. Its writer must still win the CAS.
            return _empty()
        rows = db.execute("SELECT settings,identity FROM model_catalog").fetchall()
        if not rows:
            return _empty()
        if len(rows) != 1:
            raise ValueError("invalid model catalog")
        return _state(*rows[0])

    def _load(self) -> Row:
        try:
            db = self._open(write=False)
        except FileNotFoundError:
            return _empty()
        with closing(db):
            return self._read(db)

    def _revision(self, state: Row) -> str:
        return digest([state, {k: p.root for k, p in self.providers.items()}])

    def _project(self, state: Row) -> Row:
        rows = []
        for name, item in sorted(state["connections"].items()):
            p = self.providers.get(name)
            ready = p is not None and p.root == item["identity"]
            rows.append(
                dict(
                    provider=name,
                    enabled=item["enabled"],
                    health=item["health"] if ready else "changed",
                    checked=item["checked"],
                    models=item["models"] if ready else [],
                )
            )
        return dict(
            revision=self._revision(state),
            providers=[
                dict(p.public(), fixed_model=p.fixed_model, typed_only=p.typed_only)
                for p in self.providers.values()
            ],
            roles=sorted(_ROLES),
            typed_roles=sorted(REASONING_KINDS),
            connections=rows,
            policy=state["policy"],
        )

    def view(self) -> Row:
        return self._project(self._load())

    def _pinned(self, revision: str) -> Row:
        state = self._load()
        if self._revision(state) != revision:
            raise PermissionError("connection settings changed, refresh and review")
        return state

    def update(self, payload: Row) -> Row:
        if type(payload) is not dict or "revision" not in payload:
            raise ValueError("supply the current settings revision")
        state = self._pinned(payload["revision"])
        directory = state["connections"]
        action = payload.get("action")
        keys = {"action", "revision"}
        if action != "off":
            keys.add("policy" if action == "configure" else "provider")
        if payload.keys() != keys:
            raise ValueError("unexpected connection fields")
        if action == "off":
            # Revocation must remain possible even after a registration has
            # disappeared. Enabling again always requires fresh validation.
            state["policy"]["mode"] = "off"
        elif action == "configure":
            state["policy"] = _policy(payload["policy"], directory, self.providers)
        else:
            name = identifier(payload["provider"])
            provider = self.providers.get(name)
            entry = directory.get(name)
            if action == "add" and provider and not entry:
                directory[name] = dict(
                    identity=provider.root,
                    enabled=True,
                    health="unchecked",
                    checked=None,
                    models=[],
                )
            elif entry and action == "remove":
                del directory[name]
                if any(m["provider"] == name for m in state["policy"]["models"]):
                    # Never silently reinterpret a selected model or shift role pins.
                    state["policy"] = _policy({}, directory)
            elif entry and action == "disable":
                entry["enabled"] = False
            elif entry and provider and entry["identity"] == provider.root:
                if action == "enable":
                    entry["enabled"] = True
                elif action == "check" and entry["enabled"]:
                    health = "unavailable"
                    models = []
                    if provider.ready:
                        if provider.discover is None:
                            health = "manual"
                        else:
                            try:
                                models = model_list(provider.discover())
                                health = "available" if models else "empty"
                            except Exception:
                                # Transport errors may include headers and private addresses.
                                health = "unavailable"
                    entry.update(
                        health=health, checked=datetime.now(UTC).isoformat(), models=models
                    )
                else:
                    raise ValueError("invalid action for this connection")
            else:
                raise ValueError("no matching provider or connection")
        state["sequence"] += 1
        with closing(self._open(write=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE IF NOT EXISTS model_catalog(id INTEGER PRIMARY KEY CHECK(id=1), settings TEXT NOT NULL,identity TEXT NOT NULL)"
            )
            if self._revision(self._read(db)) != payload["revision"]:
                raise PermissionError("connection settings changed, refresh and review")
            db.execute(
                "INSERT OR REPLACE INTO model_catalog VALUES (1,?,?)",
                (canonical_json(state), digest(state)),
            )
        return self._project(state)

    def preview_reasoning(self, request: ReasoningRequest, *, revision: str) -> Row:
        """Check initial eligibility for one typed task. No session, grant or dispatch.

        Choice indexes refer to the pinned policy. This uses its full initial
        budget and default complexity. The actual request, parent ledger and
        settings must still pass admission at dispatch.
        """
        from ._model_runtime import preview

        return preview(self, self._pinned(revision), request)

    def preview_completion(
        self, role: str, prompt: str, *, revision: str, complexity: float = 0
    ) -> Row:
        """Preview eligibility for an untyped text task without sending the prompt.

        Indexes refer to this exact policy and its full initial budget. This
        does not reserve funds or authorize disclosure. A later completion
        needs a scoped session and its own acceptance check.
        """
        from ._model_runtime import preview_prompt

        return preview_prompt(self, self._pinned(revision), role, prompt, complexity=complexity)

    def session(
        self,
        ledger: Ledger,
        *,
        revision: str,
        roles: Sequence[str],
        disclosure: bool = False,
        before_send: Callable[[], None] | None = None,
        monitor: RouteMonitor | None = None,
        allowed_choices: Sequence[int] | None = None,
    ) -> Session:
        """Bind exact settings and separately authorized roles to one investigation ledger."""
        from ._model_runtime import Session

        return Session(
            self,
            ledger,
            revision=revision,
            roles=roles,
            disclosure=disclosure,
            before_send=before_send,
            monitor=monitor,
            allowed_choices=allowed_choices,
        )
