"""Authenticated, single-use snapshots of an independent discovery catalog.

Hosts pin a grant outside the wire protocol. The issuer authenticates the
requester and checks the current grant before answering. The recipient
authenticates the exact challenge and findings before admitting any of them.
"""

from __future__ import annotations

import re
import secrets
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..identity import _read_json, canonical_json, digest
from ._principles import Finding
from .records import label, labels, number

if TYPE_CHECKING:
    from .knowledge import Catalog

__all__ = ["Grant", "LiveIssuer", "respond"]

_GRANT = "librsi.discovery.grant/v1"
_CHALLENGE = "librsi.discovery.challenge/v1"
_SNAPSHOT = "librsi.discovery.snapshot/v1"
_WINDOW = 30
_MAX_BYTES = 8 * 1024 * 1024
_MAX_PROOF = 16384
_MAX_ROOTS = 4096

type Row = dict[str, Any]


def _id(value: str) -> str:
    if type(value) is not str or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("expected a SHA-256 identity or 32-byte nonce")
    return value


def _roots(values: Sequence[str]) -> tuple[str, ...]:
    if len(values) > _MAX_ROOTS:
        raise ValueError("too many roots in an issuer request")
    return tuple(_id(value) for value in labels(values))


def _encode(value: Row) -> bytes:
    raw = canonical_json(value).encode()
    if len(raw) > _MAX_BYTES:
        raise ValueError("issuer message too large")
    return raw


def _decode(raw: bytes) -> Row:
    if type(raw) is not bytes or len(raw) > _MAX_BYTES:
        raise ValueError("expected bounded UTF-8 bytes")
    value = _read_json(raw.decode("utf-8"))
    if type(value) is not dict or _encode(value) != raw:
        raise ValueError("expected canonical issuer object")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class Grant:
    """Trusted public scope, pinned independently by both hosts."""

    issuer: str
    destination: str
    revision: str
    expires_at: float
    roots: tuple[str, ...]
    purpose: str = "development"

    def __post_init__(self) -> None:
        for value in (self.issuer, self.destination, self.revision, self.purpose):
            if type(value) is not str or len(label(value)) > 256 or not value.isprintable():
                raise ValueError("use short public scope labels")
        if self.issuer == self.destination or not self.roots:
            raise ValueError("grant specific roots to a different profile")
        if not 0 < number(self.expires_at) <= 2**53 - 1:
            raise ValueError("supply an exclusive grant expiry in UTC seconds")
        object.__setattr__(self, "roots", _roots(self.roots))
        object.__setattr__(self, "expires_at", float(self.expires_at))

    def _scope(self) -> Row:
        return dict(
            issuer=self.issuer,
            destination=self.destination,
            purpose=self.purpose,
            revision=self.revision,
            expires_at=self.expires_at,
        )

    def to_dict(self) -> Row:
        return dict(schema=_GRANT, **self._scope(), roots=list(self.roots))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Grant:
        """Load an independently authenticated registration from trusted configuration."""
        values = dict(data)
        if values.pop("schema", None) != _GRANT or values.keys() != {
            "issuer",
            "destination",
            "revision",
            "expires_at",
            "roots",
            "purpose",
        }:
            raise ValueError("invalid grant schema or fields")
        return cls(**values)

    @property
    def root(self) -> str:
        return digest(self.to_dict())


def _challenge(
    grant: Grant, requested: Sequence[str], nonce: str, sent_at: float, independent: bool
) -> Row:
    roots = _roots(requested)
    start = number(sent_at, positive=True)
    if type(independent) is not bool or not roots or not set(roots) <= set(grant.roots):
        raise PermissionError("request outside the pinned grant")
    if start >= grant.expires_at:
        raise PermissionError("expired grant")
    return dict(
        schema=_CHALLENGE,
        **grant._scope(),
        grant=grant.root,
        requested=list(roots),
        nonce=_id(nonce),
        sent_at=start,
        valid_before=min(start + _WINDOW, grant.expires_at),
        independent=independent,
    )


def _current(request: Row, now: float) -> float:
    now = number(now, positive=True)
    if not request["sent_at"] <= now < request["valid_before"]:
        raise PermissionError("outside the challenge window")
    return now


def _proof(raw: bytes) -> bytes:
    if type(raw) is not bytes or not 0 < len(raw) <= _MAX_PROOF:
        raise ValueError("invalid issuer proof")
    return raw


def respond(
    owner: Catalog,
    raw: bytes,
    *,
    grant: Grant,
    sign: Callable[[bytes], bytes],
) -> bytes:
    """Answer a previously authenticated peer using the host's current grant.

    Never obtain the grant or signer from the request. The native catalog
    computes the admitted subset including every ancestor in one read.
    """

    def select(roots: Sequence[str], independent: bool) -> tuple[Finding, ...]:
        if independent:
            return owner.shared(roots, destination=grant.destination, require_independent=True)
        return owner.admitted(roots, destination=grant.destination)

    return _respond(owner, raw, grant=grant, sign=sign, select=select)


def _respond(
    owner: Catalog,
    raw: bytes,
    *,
    grant: Grant,
    sign: Callable[[bytes], bytes],
    select: Callable[[Sequence[str], bool], tuple[Finding, ...]],
) -> bytes:
    """Validate the exact challenge before asking the relevant owner for fresh rows."""
    from .knowledge import Catalog

    if (
        not isinstance(owner, Catalog)
        or type(grant) is not Grant
        or grant.issuer != owner.profile
        or not callable(sign)
    ):
        raise PermissionError("missing current authority for the issuer")
    try:
        wire = _decode(raw)
        request = _challenge(
            grant, wire["requested"], wire["nonce"], wire["sent_at"], wire["independent"]
        )
        if _encode(request) != raw:
            raise ValueError("mismatched challenge")
        _current(request, owner.clock())
    except Exception:
        raise PermissionError("invalid or stale discovery challenge") from None

    roots = request["requested"]
    rows = select(roots, request["independent"])
    now = _current(request, owner.clock())
    rows = tuple(row for row in rows if row.expires_at is not None and now < row.expires_at)
    if request["independent"] and len(rows) != len(roots):
        raise PermissionError("independent share no longer current")
    snapshot = dict(
        schema=_SNAPSHOT,
        request=request,
        issued_at=now,
        admitted=[row.root for row in rows],
        records=[row.to_dict() for row in rows],
    )
    proof = _proof(sign(_encode(snapshot)))
    _current(request, owner.clock())
    return _encode(dict(snapshot=snapshot, proof=proof.hex()))


def _verified(
    raw: bytes, request: Row, verify: Callable[[bytes, bytes], bool]
) -> tuple[tuple[Finding, ...], float]:
    from .knowledge import Catalog

    envelope = _decode(raw)
    if envelope.keys() != {"snapshot", "proof"}:
        raise ValueError("invalid issuer envelope")
    snapshot, proof = envelope["snapshot"], envelope["proof"]
    if type(proof) is not str or len(proof) > 2 * _MAX_PROOF:
        raise ValueError("invalid proof encoding")
    signature = _proof(bytes.fromhex(proof))
    if signature.hex() != proof or verify(_encode(snapshot), signature) is not True:
        raise PermissionError("unauthenticated issuer")
    if (
        type(snapshot) is not dict
        or snapshot.keys() != {"schema", "request", "issued_at", "admitted", "records"}
        or snapshot["schema"] != _SNAPSHOT
        or _encode(snapshot["request"]) != _encode(request)
    ):
        raise ValueError("unexpected snapshot or challenge")
    issued = _current(request, snapshot["issued_at"])
    admitted = snapshot["admitted"]
    records = snapshot["records"]
    if (
        type(admitted) is not list
        or admitted != list(_roots(admitted))
        or not set(admitted) <= set(request["requested"])
        or (request["independent"] and admitted != request["requested"])
        or type(records) is not list
        or len(records) != len(admitted)
    ):
        raise ValueError("invalid admitted roots")
    rows = []
    for root, record in zip(admitted, records, strict=True):
        item = Finding.from_dict(record)
        if (
            item.root != root
            or item.discovery.context != request["issuer"]
            or request["destination"] not in item.discovery.share_with
            or item.expires_at is None
            or item.expires_at <= issued
            or canonical_json(item.to_dict()) != canonical_json(record)
        ):
            raise ValueError("finding does not match the grant")
        Catalog._curated(item)
        rows.append(item)
    return tuple(rows), issued


@dataclass(frozen=True, slots=True)
class LiveIssuer:
    """A pinned recipient binding to an independent live issuer.

    Each invocation obtains a fresh snapshot. No previous successful reply
    can establish current authority. Transport deadlines and peer identity
    belong to the host.
    """

    grant: Grant
    send: Callable[[bytes], bytes] = field(repr=False, kw_only=True)
    verify: Callable[[bytes, bytes], bool] = field(repr=False, kw_only=True)
    clock: Callable[[], float] = field(default=time.time, repr=False, kw_only=True)

    def __post_init__(self) -> None:
        if type(self.grant) is not Grant or not all(
            callable(fn) for fn in (self.send, self.verify, self.clock)
        ):
            raise TypeError("pin a grant, host transport, verifier and clock")

    @property
    def profile(self) -> str:
        return self.grant.issuer

    def _read(
        self, keys: tuple[str, ...], destination: str, independent: bool
    ) -> tuple[Finding, ...]:
        if label(destination) != self.grant.destination:
            raise PermissionError("wrong grant destination")
        if not keys:
            return ()
        try:
            request = _challenge(self.grant, keys, secrets.token_hex(32), self.clock(), independent)
            rows, issued = _verified(self.send(_encode(request)), request, self.verify)
            now = _current(request, self.clock())
            if issued > now:
                raise ValueError("future snapshot")
            return tuple(row for row in rows if row.expires_at is not None and now < row.expires_at)
        except Exception:
            # Do not propagate transport diagnostics or let one outage grant
            # access via the last accepted snapshot.
            raise PermissionError("no fresh authenticated discovery snapshot") from None

    def admitted(self, roots: Sequence[str], *, destination: str) -> tuple[Finding, ...]:
        """Return the currently permitted subset in canonical order."""
        return self._read(_roots(roots), destination, False)

    def shared(
        self, roots: Sequence[str], *, destination: str, require_independent: bool = False
    ) -> tuple[Finding, ...]:
        """Require all roots, optionally checking independence at the issuer."""
        keys = _roots(roots)
        rows = self._read(keys, destination, require_independent)
        if len(rows) != len(keys):
            raise PermissionError("absent, expired or revoked discovery share")
        return rows

    def export(self, roots: Sequence[str], *, destination: str) -> str:
        """Return a canonical manifest. Import still requires its own live check."""
        from .knowledge import _manifest

        return _manifest(self.profile, destination, self.shared(roots, destination=destination))
