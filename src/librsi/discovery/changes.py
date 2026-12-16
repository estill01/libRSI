"""Scoped change hints from an independently authenticated issuer.

Hosts own the authoritative sequence, authentication, storage and full
rescan. A notice never substitutes for a fresh grant or a catalog read.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any, Self

from ..identity import digest
from .issuer import _MAX_PROOF, _WINDOW, _current, _decode, _encode, _id, _proof
from .records import label, number

__all__ = ["Subscription", "Notice", "Cursor", "Batch", "respond", "refresh"]

_PAGE = 64
_LIMIT = 4096
_QUERY = "librsi.discovery.changes-query/v1"
_REPLY = "librsi.discovery.changes/v1"
type Row = dict[str, Any]
type Clock = Callable[[], float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Subscription:
    """Trusted, opaque scope for a query, including when it has no matches."""

    issuer: str
    destination: str
    purpose: str
    selection: str
    authority: str
    expires_at: int

    def __post_init__(self) -> None:
        for key in (self.issuer, self.destination, self.purpose):
            if len(label(key)) > 256 or not key.isprintable():
                raise ValueError("short public identifiers required")
        _id(self.selection)
        _id(self.authority)
        if (
            self.issuer == self.destination
            or type(self.expires_at) is not int
            or not 0 < self.expires_at < 2**53
        ):
            raise ValueError("require a separate recipient and exclusive expiry")

    @property
    def root(self) -> str:
        return digest(["librsi.discovery.subscription/v1", asdict(self)])


@dataclass(frozen=True, slots=True)
class Notice:
    """Only approved revision handles belong in the change channel."""

    subject: str
    action: str
    before: str | None
    after: str | None

    def __post_init__(self) -> None:
        _id(self.subject)
        for pin in (self.before, self.after):
            if pin is not None:
                _id(pin)
        if (
            self.action not in ("admit", "correct", "withdraw", "revoke")
            or (self.action == "admit") != (self.before is None)
            or (self.action in ("withdraw", "revoke")) != (self.after is None)
            or self.before == self.after
        ):
            raise ValueError("change type and revisions disagree")


@dataclass(frozen=True, slots=True)
class Cursor:
    """Commit with the recipient's applied work. An untrusted cursor grants nothing."""

    subscription: str
    position: int
    tip: str

    def __post_init__(self) -> None:
        _id(self.subscription)
        _id(self.tip)
        if type(self.position) is not int or not 0 <= self.position <= _LIMIT:
            raise ValueError("invalid issuer cursor")

    @classmethod
    def initial(cls, scope: Subscription) -> Self:
        return cls(scope.root, 0, digest([_REPLY, scope.root]))

    def advance(self, notice: Notice) -> Cursor:
        return Cursor(
            self.subscription, self.position + 1, digest([_REPLY, asdict(self), asdict(notice)])
        )


@dataclass(frozen=True, slots=True)
class Batch:
    """Apply all changes or none. Event IDs are stable across transport retries."""

    head: Cursor
    events: tuple[tuple[str, Notice], ...]

    def reconcile(
        self,
        after: Cursor,
        previous: Mapping[str, str],
        current: Mapping[str, str],
    ) -> None:
        """Check a complete transition against independently read revision handles.

        Supply the same subscription's last committed cursor and authorized
        subject-to-revision map, then a complete fresh map. Use an initial
        cursor and empty prior map for a new subscription. A changed catalog
        or missed transition requires a fresh read before committing either.
        """
        if not after.position and (previous or after.tip != digest([_REPLY, after.subscription])):
            raise ValueError("expected an empty initial snapshot")
        if len(previous) > after.position or len(current) > self.head.position:
            raise ValueError("more revisions than events")
        revisions = {_id(k): _id(v) for k, v in previous.items()}
        cursor = after
        for event, notice in self.events:
            cursor = cursor.advance(notice)
            if cursor.tip != event or revisions.get(notice.subject) != notice.before:
                raise ValueError("change does not extend the accepted snapshot")
            if notice.after is None:
                del revisions[notice.subject]
            else:
                revisions[notice.subject] = notice.after
        if cursor != self.head or revisions != {_id(k): _id(v) for k, v in current.items()}:
            raise ValueError("current snapshot disagrees with the authenticated changes")


def _query(scope: Subscription, cursor: Cursor, nonce: str, sent_at: float) -> Row:
    start = number(sent_at, positive=True)
    if cursor.subscription != scope.root or start >= scope.expires_at:
        raise PermissionError("expired or different subscription")
    return dict(
        schema=_QUERY,
        after=asdict(cursor),
        nonce=_id(nonce),
        sent_at=start,
        valid_before=min(start + _WINDOW, scope.expires_at),
    )


def respond(
    raw: bytes,
    *,
    scope: Subscription,
    history: Sequence[Notice],
    sign: Callable[[bytes], bytes],
    clock: Clock = time.time,
) -> bytes:
    """Sign one page from an authorized snapshot after peer authentication.

    The issuer supplies the scope and its complete, append-only history in
    one consistent read. Rotate authority and rescan before compaction.
    """
    try:
        wire = _decode(raw)
        after = Cursor(**wire["after"])
        query = _query(scope, after, wire["nonce"], wire["sent_at"])
        if _encode(query) != raw:
            raise ValueError("unexpected request")
        _current(query, clock())
    except Exception:
        raise PermissionError("invalid or stale change request") from None
    rows = tuple(history)
    if len(rows) > _LIMIT or after.position > len(rows):
        raise ValueError("reconcile subscription history")
    cursor = Cursor.initial(scope)
    current: dict[str, str | None] = {}
    for entry in rows:
        if type(entry) is not Notice or current.get(entry.subject) != entry.before:
            raise ValueError("non-contiguous issuer history")
        if cursor.position == after.position and cursor != after:
            raise ValueError("issuer history diverged")
        current[entry.subject] = entry.after
        cursor = cursor.advance(entry)
    if cursor.position == after.position and cursor != after:
        raise ValueError("issuer history diverged")
    page = rows[after.position : after.position + _PAGE]
    body = dict(
        schema=_REPLY,
        request=query,
        issued_at=_current(query, clock()),
        head=asdict(cursor),
        entries=[asdict(item) for item in page],
    )
    proof = _proof(sign(_encode(body)))
    _current(query, clock())
    return _encode(dict(body=body, proof=proof.hex()))


def _page(
    raw: bytes, query: Row, verify: Callable[[bytes, bytes], bool]
) -> tuple[Cursor, list[Notice]]:
    wire = _decode(raw)
    body, proof = wire["body"], wire["proof"]
    if wire.keys() != {"body", "proof"} or type(proof) is not str or len(proof) > 2 * _MAX_PROOF:
        raise ValueError("unexpected signature")
    signature = _proof(bytes.fromhex(proof))
    if signature.hex() != proof or verify(_encode(body), signature) is not True:
        raise PermissionError("unauthenticated issuer")
    if (
        body.keys() != {"schema", "request", "issued_at", "head", "entries"}
        or body["schema"] != _REPLY
        or _encode(body["request"]) != _encode(query)
    ):
        raise ValueError("wrong reply")
    _current(query, body["issued_at"])
    head = Cursor(**body["head"])
    size = head.position - query["after"]["position"]
    entries = body["entries"]
    if type(entries) is not list or len(entries) != min(size, _PAGE):
        raise ValueError("incomplete page")
    return head, [Notice(**entry) for entry in entries]


def refresh(
    scope: Subscription,
    *,
    after: Cursor | None = None,
    current: Callable[[Subscription], bool],
    exchange: Callable[[bytes], bytes],
    verify: Callable[[bytes, bytes], bool],
    clock: Clock = time.time,
) -> Batch:
    """Challenge for a current head and catch up without committing partial progress.

    Authenticate the peer and pin the verification key independently. An
    outage, changed grant, moving head or missed page withholds the entire
    refresh. Retry from the last durably applied cursor.
    """
    try:
        cursor = after if after is not None else Cursor.initial(scope)
        expected = None
        events = []
        while True:
            if current(scope) is not True:
                raise PermissionError
            query = _query(scope, cursor, secrets.token_hex(32), clock())
            head, entries = _page(exchange(_encode(query)), query, verify)
            if head.subscription != scope.root or (expected is not None and head != expected):
                raise ValueError("inconsistent head")
            expected = head
            for entry in entries:
                cursor = cursor.advance(entry)
                events.append((cursor.tip, entry))
            if current(scope) is not True:
                raise PermissionError
            _current(query, clock())
            if cursor.position == head.position:
                if cursor != head:
                    raise ValueError("incomplete history")
                return Batch(head, tuple(events))
    except Exception:
        raise PermissionError("no complete authenticated issuer revision") from None
