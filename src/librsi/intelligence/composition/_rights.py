"""Owner and origin checks for each action on an exact dependency manifest."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from ...discovery import issuer
from ...discovery._journal import Journal
from ...discovery.issuer import LiveIssuer
from ...discovery.knowledge import Catalog, Finding, _pack_mark
from ...exchange.contracts import (
    BASES,
    Record,
    Workload,
    fingerprint,
    integer,
    one_of,
    symbol,
    timestamp,
)
from ...exchange.portable import scoped
from ...identity import FrozenMap, canonical_json, digest
from ...resources import Ledger
from ..production import Product
from ..understanding import Understanding
from ._pack import Holder, Member, Pack
from ._review import ACTIONS, RETIRED, PackReview, assess

_PACK = "knowledge-pack/v1"
_MEMBER = "knowledge-member/v1"
_RETIRED = "knowledge-retired/v1"
_REVOKED = "knowledge-grant-revoked/v1"
_REVIEW = "knowledge-review/v1"


@dataclass(frozen=True, slots=True, kw_only=True)
class Request(Record):
    """What a trusted rights resolver must independently authenticate and bind."""

    authority: str
    actor: str
    action: str
    purpose: str
    destination: str
    pack: str
    member: str
    origin: str
    subject: str
    terms: str
    target: str | None

    def __post_init__(self) -> None:
        for k in (self.authority, self.actor, self.purpose, self.destination, self.origin):
            symbol(k)
        one_of(self.action, ACTIONS)
        for h in (self.pack, self.member, self.subject, self.terms):
            fingerprint(h)
        if self.target is not None:
            fingerprint(self.target)

    @property
    def root(self) -> str:
        return digest(["librsi.intelligence.permission-request/v1", self.to_dict()])


@dataclass(frozen=True, slots=True)
class Grant(Record):
    """An independently resolved permission. Never extract one from a pack."""

    request: str
    revision: str
    issued_at: int
    expires_at: int

    def __post_init__(self) -> None:
        fingerprint(self.request)
        symbol(self.revision)
        if timestamp(self.issued_at) >= timestamp(self.expires_at):
            raise ValueError("invalid grant lifetime")

    @property
    def root(self) -> str:
        return digest(["librsi.intelligence.grant/v1", self.to_dict()])


type Resolve = Callable[[Request], Grant | None]


def _requirements(action: str, size: int) -> tuple[str, ...]:
    permissions = ["inspect"]
    if action in ("compose", "evaluate", "adapt", "derive", "contribute", "train"):
        permissions.append("evaluate")
        if size > 1:
            permissions.append("compose")
    if action in ("derive", "contribute"):
        permissions.extend(("adapt", "derive"))
    if action in ("enrich", "contribute", "deliver"):
        permissions.append("disclose")
    if action == "deliver":
        permissions.append("contribute")
    return tuple(dict.fromkeys((*permissions, action)))


class Library(Journal):
    """Small profile journal of pinned manifests, digests and durable invalidations.

    Configure independent resolvers again on restart. No stored decision authorizes
    a later use. A local Catalog adds its own live veto for registered findings.
    """

    def __init__(
        self,
        path: str | Path = ":memory:",
        *,
        profile: str,
        owner: Resolve,
        sources: Mapping[str, Resolve],
        catalogs: tuple[Catalog | LiveIssuer, ...] = (),
        clock: Callable[[], float] = time.time,
    ):
        super().__init__(path, profile=symbol(profile), clock=clock)
        if not callable(owner) or not callable(clock):
            raise TypeError("provide a local authority and clock")
        self._owner = owner
        self._issuers = {symbol(name): fn for name, fn in sources.items()}
        self._catalogs = {symbol(c.profile): c for c in catalogs}
        if len(self._catalogs) != len(catalogs) or not all(
            callable(fn) for fn in self._issuers.values()
        ):
            raise ValueError("supply one current resolver per authority")

    def _identity(self, m: Member) -> str | None:
        binding = self._catalogs.get(m.owner)
        if m.finding is None or binding is None:
            return None
        if isinstance(binding, LiveIssuer):
            return binding.grant.root
        return digest(["native.catalog/v1", binding.profile])

    def _refresh(self, pack: Pack, access: dict[str, str], purpose: str) -> None:
        """Ask each issuer for an authenticated snapshot of all its permitted roots."""
        for origin, binding in self._catalogs.items():
            batch = [
                m
                for m in pack.members
                if m.owner == origin and m.finding and access[m.root] == "permitted"
            ]
            if not batch:
                continue
            keys = tuple(sorted({m.finding for m in batch if m.finding}))
            try:
                if isinstance(binding, LiveIssuer) and binding.grant.purpose != purpose:
                    raise PermissionError("issuer purpose differs")
                if isinstance(binding, Catalog) and origin == self.profile:
                    parent_pins = {
                        m.finding: _pack_mark(m.parents) for m in batch if m.finding and m.parents
                    }
                    _, eligible = binding._snapshot(pack_inputs=parent_pins)
                    rows = tuple(eligible.values())
                else:
                    rows = binding.admitted(keys, destination=self.profile)
                current = {item.root: digest(item.to_dict()) for item in rows}
            except PermissionError:
                current = {}
            for m in batch:
                if not m.finding or current.get(m.finding) != m.finding_pin:
                    access[m.root] = "not_current"

    def _read(self, root: str) -> Pack:
        fingerprint(root)
        with self._db() as db:
            row = self._read_stream(
                db, _PACK, lambda key, body, _: body if key == root else None
            ).get(root)
        if row is None:
            raise KeyError("no registered manifest")
        return Pack.from_bytes(row.encode(), expected_root=root)

    def _resolve(
        self, pack: Pack, *, action: str, purpose: str, destination: str, target: str | None
    ) -> tuple[dict[str, str], dict[str, tuple[str, ...]], int]:
        before = timestamp(int(self._now()))
        permits: dict[str, list[Grant]] = {m.root: [] for m in pack.members}
        access: dict[str, str] = {}
        pack_root = pack.root
        for m in pack.members:
            access[m.root] = "permitted"
            for op in _requirements(action, len(pack.members)):
                for holder in (Holder(m.owner, m.root, m.terms), *m.holders):
                    for authority, resolve in (
                        ("local", self._owner),
                        ("source", self._issuers.get(holder.owner)),
                    ):
                        req = Request(
                            authority=authority,
                            actor=self.profile,
                            action=op,
                            purpose=purpose,
                            destination=destination,
                            pack=pack_root,
                            member=m.root,
                            origin=holder.owner,
                            subject=holder.subject,
                            terms=holder.terms,
                            target=target,
                        )
                        try:
                            grant = resolve(req) if resolve is not None else None
                        except Exception:
                            grant = None
                        if type(grant) is not Grant or grant.request != req.root:
                            access[m.root] = "no_permission"
                            break
                        permits[m.root].append(grant)
                    if access[m.root] != "permitted":
                        break
                if access[m.root] != "permitted":
                    break
        self._refresh(pack, access, purpose)
        # Invoke no resolver while holding a transaction. Catch local withdrawals
        # and expiries that occurred during the batch, including through ancestors.
        with self._db() as db:
            retired = self._rows(db, _RETIRED)
            revoked = self._rows(db, _REVOKED)
            registered = self._rows(db, _MEMBER)
        instant = self._now()
        now = timestamp(int(instant))
        if before > now:
            raise ValueError("clock moved backwards")
        grants = {}
        for m in pack.members:
            registration = registered.get(m.root)
            if registration and registration["catalog"] != self._identity(m):
                access[m.root] = "not_current"
            origin = self._catalogs.get(m.owner)
            if m.finding and isinstance(origin, LiveIssuer) and instant >= origin.grant.expires_at:
                access[m.root] = "expired"
            if m.expires_at is not None and instant >= m.expires_at:
                access[m.root] = "expired"
            rows = permits[m.root]
            grants[m.root] = tuple(g.root for g in rows)
            if any(g.root in revoked for g in rows):
                access[m.root] = "no_permission"
            if any(g.issued_at > before or now >= g.expires_at for g in rows):
                access[m.root] = "expired"
            for pin in (
                target,
                pack_root,
                *m.pins,
                *(r.basis for r in pack.relations if m.root in (r.left, r.right)),
            ):
                if pin is not None and pin in retired:
                    access[m.root] = retired[pin]["reason"]
                    break
        for _ in pack.members:
            changed = False
            for m in pack.members:
                if access[m.root] == "permitted" and any(
                    p in access and access[p] != "permitted" for p in m.parents
                ):
                    access[m.root] = "not_current"
                    changed = True
            if not changed:
                break
        return access, grants, now

    def register(
        self,
        pack: Pack,
        *,
        expected_root: str,
        products: Mapping[str, Product] | None = None,
        purpose: str = "investigation",
        ledger: Ledger | None = None,
    ) -> str:
        """Admit a pinned manifest. Replay bodies and keep only the verified index."""
        if type(pack) is not Pack or pack.root != fingerprint(expected_root):
            raise ValueError("trusted manifest pin required")

        def verify_rights() -> dict[str, tuple[str, ...]]:
            access, grants, _ = self._resolve(
                pack, action="inspect", purpose=purpose, destination=self.profile, target=None
            )
            if any(a != "permitted" for a in access.values()):
                raise PermissionError("current permission required for every member")
            return grants

        first = verify_rights()
        items = {} if products is None else products
        pack.verify(items, ledger=ledger)
        for m in pack.members:
            if m.finding:
                f = items[m.root].finding
                if self.profile != m.owner and (
                    self.profile not in f.discovery.share_with or self._identity(m) is None
                ):
                    raise PermissionError("shared findings require the intended live issuer")
        if first != verify_rights():
            raise PermissionError("grants changed during replay")
        with self._db(write=True) as db:
            # A root cannot silently acquire new authorities, rights or dependencies.
            for m in pack.members:
                self._append(
                    db,
                    _MEMBER,
                    m.root,
                    dict(
                        binding=digest(m.to_dict()),
                        terms=m.terms,
                        holders=[h.to_dict() for h in m.holders],
                        catalog=self._identity(m),
                    ),
                )
            self._append(db, _PACK, pack.root, pack.to_dict())
        return pack.root

    def retire(self, member: str, *, reason: str, replacement: str | None = None) -> None:
        """Record an authenticated terminal notice. A correction never rewrites history."""
        fingerprint(member)
        one_of(reason, RETIRED)
        if reason != "withdrawn" and replacement is None:
            raise ValueError("identify the new revision separately")
        if replacement is not None and fingerprint(replacement) == member:
            raise ValueError("a replacement needs a different identity")
        with self._db(write=True) as db:
            self._append(db, _RETIRED, member, dict(reason=reason, replacement=replacement))

    def revoke(self, grant_root: str) -> None:
        """Withdraw one exact permission locally, including across restarts."""
        with self._db(write=True) as db:
            self._append(db, _REVOKED, fingerprint(grant_root), dict(withdrawn=True))

    def check(
        self,
        root: str,
        *,
        action: str,
        purpose: str,
        destination: str | None = None,
        target: str | None = None,
        reviews: Mapping[str, Understanding | Workload] | None = None,
        bases: tuple[str, ...] = BASES,
        minimum: int = 0,
        max_age: int = 0,
        previous: PackReview | None = None,
        retain: bool = False,
    ) -> PackReview:
        """Compute current eligibility and optionally retain the historical assessment."""
        if type(retain) is not bool:
            raise TypeError("retention requires explicit consent")
        one_of(action, ACTIONS)
        symbol(purpose)
        integer(max_age)
        if type(bases) is not tuple or len(bases) > len(BASES) or len(set(bases)) != len(bases):
            raise ValueError("select distinct measurement bases")
        for basis in bases:
            one_of(basis, BASES)
        pack = self._read(root)
        if action in ("derive", "contribute", "adapt", "deliver") and target is None:
            raise ValueError("bind the exact proposed derivative")
        if action in ("disclose", "contribute", "enrich", "deliver") and destination is None:
            raise ValueError("specify the intended audience")
        dest = self.profile if destination is None else symbol(destination)
        access, grants, now = self._resolve(
            pack, action=action, purpose=purpose, destination=dest, target=target
        )
        with self._db() as db:
            registrations = self._rows(db, _MEMBER)
        for m in pack.members:
            registration = registrations.get(m.root)
            if not registration or registration["binding"] != digest(m.to_dict()):
                raise ValueError("unregistered member or inconsistent source binding")
        result = assess(
            pack,
            action=action,
            purpose=purpose,
            destination=dest,
            target=target,
            actor=self.profile,
            access=access,
            grants=grants,
            reviews={} if reviews is None else reviews,
            bases=tuple(sorted(bases)),
            minimum=minimum,
            now=now,
            max_age=max_age,
            previous=previous,
        )
        if retain:
            with self._db(write=True) as db:
                self._append(db, _REVIEW, result.root, result.to_dict())
        return result

    def recall(self, review: str) -> PackReview:
        """Read a historical assessment by owner pin. Never refresh or authorize effects."""
        fingerprint(review)
        with self._db() as db:
            row = self._rows(db, _REVIEW).get(review)
        if row is None:
            raise KeyError("no retained review for this owner")
        saved = row.pop("root")
        result = PackReview(
            _record=FrozenMap({k: v for k, v in row.items() if k != "bindings"}),
            _bindings=FrozenMap(row["bindings"]),
        )
        if (
            result.root != review
            or saved != review
            or result._bindings["actor"] != self.profile
            or result._record["schema"] != PackReview.schema
        ):
            raise ValueError("review binding mismatch")
        return result

    def affected(self, pin: str) -> dict[str, tuple[str, ...]]:
        """Owner-only index of registered packs and members to recheck after a notice.

        This includes grants recorded by retained reviews. It performs no live query.
        """
        fingerprint(pin)
        with self._db() as db:
            packs = self._rows(db, _PACK)
            reviews = self._rows(db, _REVIEW)
        revoked: dict[str, set[str]] = {}
        for row in reviews.values():
            for member, grants in row["bindings"]["grants"].items():
                if pin in grants:
                    revoked.setdefault(row["pack_root"], set()).add(member)
        out = {}
        for root, raw in packs.items():
            pack = Pack.from_bytes(canonical_json(raw).encode(), expected_root=root)
            members = set(pack.affected(pin))
            for member in revoked.get(root, ()):
                members.update(pack.affected(member))
            if members:
                out[root] = tuple(sorted(members))
        return out

    def _permission(
        self,
        root: str,
        *,
        action: str,
        purpose: str,
        destination: str | None = None,
        target: str | None = None,
    ) -> FrozenMap:
        result = self.check(
            root, action=action, purpose=purpose, destination=destination, target=target
        )
        if result.state != "permitted":
            raise PermissionError("current permission required for every affected member")
        return FrozenMap(result._bindings["grants"])

    def disclose(self, root: str, *, purpose: str, destination: str) -> bytes:
        """Expose a provenance manifest only, never member bodies or rights."""
        before = self._permission(root, action="disclose", purpose=purpose, destination=destination)
        data = self._read(root).to_bytes()
        if before != self._permission(
            root, action="disclose", purpose=purpose, destination=destination
        ):
            raise PermissionError("disclosure authorization changed")
        return data

    def disclose_review(self, review: str, *, purpose: str, destination: str) -> bytes:
        """Release one authorized historical summary, excluding grants and owner bindings."""
        result = self.recall(review)
        if purpose != result._bindings["purpose"]:
            raise PermissionError("assessment purpose differs")
        before = self._permission(
            result.pack_root,
            action="disclose",
            purpose=purpose,
            destination=destination,
            target=review,
        )
        raw = canonical_json(result.summary()).encode()
        if before != self._permission(
            result.pack_root,
            action="disclose",
            purpose=purpose,
            destination=destination,
            target=review,
        ):
            raise PermissionError("assessment disclosure authorization changed")
        return raw

    def read(
        self,
        root: str,
        member: str,
        *,
        purpose: str,
        fetch: Callable[[str], bytes],
        namespace: str = scoped.DEFAULT_NAMESPACE,
        ledger: Ledger | None = None,
    ) -> Product:
        """Reopen a registered original through a host-owned, bounded body store."""
        pin = fingerprint(member)
        entry = next((m for m in self._read(root).members if m.root == pin and m.finding), None)
        if entry is None:
            raise ValueError("expected a measured member of this manifest")
        before = self._permission(root, action="inspect", purpose=purpose)
        item = Product.from_bytes(fetch(pin), expected_root=pin, namespace=namespace, ledger=ledger)
        if Member.product(entry.owner, item, terms=entry.terms, holders=entry.holders) != entry:
            raise ValueError("stored product differs from the registered member")
        if before != self._permission(root, action="inspect", purpose=purpose):
            raise PermissionError("permission changed during retrieval")
        return item

    def _local(self, product: Product, catalog: Catalog, destination: str) -> Member:
        if (
            type(product) is not Product
            or product.finding.discovery.context != self.profile
            or destination == self.profile
        ):
            raise ValueError("supply a local product and a distinct recipient")
        if not isinstance(catalog, Catalog) or catalog is not self._catalogs.get(self.profile):
            raise PermissionError("use the configured current local catalog")
        with self._db() as db:
            registration = self._rows(db, _MEMBER).get(product.root)
        if registration is None:
            raise PermissionError("register the exact local product and additional holders")
        member = Member.product(
            self.profile,
            product,
            terms=registration["terms"],
            holders=tuple(Holder.from_dict(h) for h in registration["holders"]),
        )
        if digest(member.to_dict()) != registration["binding"]:
            raise ValueError("different output binding")
        return member

    def _emit(
        self,
        roots: tuple[str, ...],
        product: Product,
        *,
        action: str,
        catalog: Catalog,
        purpose: str,
        destination: str,
        ledger: Ledger | None,
    ) -> bytes:
        def admit() -> tuple[FrozenMap, ...]:
            approvals = tuple(
                self._permission(
                    root,
                    action=action,
                    purpose=purpose,
                    destination=destination,
                    target=product.root,
                )
                for root in roots
            )
            if product.dependencies:
                allowed = {product.finding.root: _pack_mark(product.dependencies)}
                native = catalog._shared(
                    (product.finding.root,), destination, strict=True, pack_inputs=allowed
                )[product.finding.root]
            else:
                (native,) = catalog.shared((product.finding.root,), destination=destination)
            if native != product.finding:
                raise PermissionError("independently authorize the exact local finding")
            return approvals

        before = admit()
        if not product.replay(ledger=ledger):
            raise ValueError("failed local replay")
        payload = product.to_bytes()
        if before != admit():
            raise PermissionError("authorization changed while preparing product")
        return payload

    def deliver(
        self,
        root: str,
        product: Product,
        *,
        catalog: Catalog,
        purpose: str,
        destination: str,
        ledger: Ledger | None = None,
    ) -> bytes:
        """Issue an independent local original to an explicitly authorized destination."""
        entry = self._local(product, catalog, destination)
        if entry.parents or entry not in self._read(root).members:
            raise ValueError("deliver only an original from the registered manifest")
        return self._emit(
            (root,),
            product,
            action="deliver",
            catalog=catalog,
            purpose=purpose,
            destination=destination,
            ledger=ledger,
        )

    def contribute(
        self,
        root: str,
        product: Product,
        *,
        catalog: Catalog,
        purpose: str,
        destination: str,
        ledger: Ledger | None = None,
    ) -> bytes:
        """Release a new, separately measured local derivative to a named recipient.

        Register the input manifest and its extension with the new product first.
        Each origin, including the output's additional holders, has a live veto.
        No earlier observation frames or permissions are forwarded.
        """
        pack = self._read(root)
        if (
            type(product) is not Product
            or product.previous is not None
            or set(product.dependencies) != {m.root for m in pack.members}
            or product.root in product.dependencies
            or product.finding.root in {m.finding for m in pack.members}
        ):
            raise ValueError("bind a new local product to the complete input manifest")
        ids = set(product.evidence_ids)
        if any(not ids.isdisjoint(m.evidence) for m in pack.members):
            raise ValueError("a derivative needs separate local cases")
        member = self._local(product, catalog, destination)
        output = Pack(members=(*pack.members, member), relations=pack.relations)
        try:
            self._read(output.root)
        except KeyError as exc:
            raise PermissionError("register the complete derivative manifest") from exc
        return self._emit(
            (root, output.root),
            product,
            action="contribute",
            catalog=catalog,
            purpose=purpose,
            destination=destination,
            ledger=ledger,
        )

    def respond_derivative(
        self,
        root: str,
        product: Product,
        raw: bytes,
        *,
        catalog: Catalog,
        grant: issuer.Grant,
        sign: Callable[[bytes], bytes],
        ledger: Ledger | None = None,
    ) -> bytes:
        """Answer one fresh issuer query after reauthorizing the exact derivative.

        Bind the input pack, issued product, signing function, grant and peer
        independently of the request. This issues only the native finding.
        The new reader must separately acquire each required input.
        """
        if type(grant) is not issuer.Grant or grant.roots != (product.finding.root,):
            raise PermissionError("scope one live grant to this derivative")

        def select(roots: Sequence[str], independent: bool) -> tuple[Finding, ...]:
            if tuple(roots) != grant.roots:
                raise PermissionError("a derivative needs an exact single-member request")
            self.contribute(
                root,
                product,
                catalog=catalog,
                destination=grant.destination,
                purpose=grant.purpose,
                ledger=ledger,
            )
            return (product.finding,)

        return issuer._respond(catalog, raw, grant=grant, sign=sign, select=select)
