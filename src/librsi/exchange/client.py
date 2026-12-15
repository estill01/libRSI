"""Small synchronous v1 client. No redirects, cookies, proxies or implicit writes."""

from __future__ import annotations

from collections.abc import Callable
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from typing import Any
from urllib.parse import urlencode, urlsplit

from ..identity import canonical_json
from ._database import ExchangeError, Unavailable
from .contracts import (
    Evidence,
    Package,
    Record,
    Release,
    Row,
    decode,
    fingerprint,
    identifier,
    integer,
    number,
    timestamp,
)
from .portable import Knowledge, Publication
from .registry import Batch, Identity, Page, Receipt

_MAX_REPLY = 2_097_152


def _parsed[T: Record](kind: type[T], data: Row) -> T:
    try:
        return kind.from_dict(data)
    except (ValueError, TypeError) as exc:
        raise Unavailable() from exc


class Client:
    """Bind a server origin, credential and audience explicitly for each instance.

    The first successful identity lookup pins this client when a destination
    wasn't supplied at construction. Reuse persisted pins across processes.
    A host may supply before_request to check local authority before each
    HTTP request, including nested identity lookups. Raise to stop dispatch.
    Requests already in progress can still finish.
    """

    def __init__(
        self,
        origin: str,
        *,
        token: str | None = None,
        destination: str | None = None,
        timeout: float = 5.0,
        before_request: Callable[[], None] | None = None,
    ) -> None:
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or parsed.scheme == "http"
            and parsed.hostname not in ("127.0.0.1", "::1")
        ):
            raise ValueError("use an HTTPS origin or literal loopback HTTP address")
        if token is not None and (not token.isascii() or not token.isprintable() or not token):
            raise ValueError("invalid exchange credential")
        if destination is not None:
            self._check_pin(destination)
        if before_request is not None and not callable(before_request):
            raise TypeError("expected a request guard")
        self._before_request = before_request
        self._endpoint = parsed
        self._token = token
        self._destination = destination
        self._timeout = number(timeout, 0.05, 120)

    @staticmethod
    def _check_pin(destination: str) -> None:
        parts = destination.split(".")
        if len(parts) != 3 or parts[0] != "exchange" or parts[1] not in ("private", "public"):
            raise ValueError("invalid destination")
        fingerprint(parts[2])

    @property
    def destination(self) -> str:
        if self._destination is None:
            return self.identity().registry.destination
        return self._destination

    def _request(self, path: str, *, query: Row | None = None, data: Row | None = None) -> Row:
        base = self._endpoint
        assert base.hostname
        transport = HTTPSConnection if base.scheme == "https" else HTTPConnection
        headers = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if path != "/v1/registry":
            headers["X-LibRSI-Destination"] = self.destination
        if query:
            path += "?" + urlencode({k: v for k, v in query.items() if v is not None and v != ""})
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = canonical_json(data).encode()
        if self._before_request is not None:
            self._before_request()
        connection = transport(base.hostname, base.port, timeout=self._timeout)
        try:
            connection.request(
                "POST" if data is not None else "GET", path, body=body, headers=headers
            )
            response = connection.getresponse()
            if response.headers.get_content_type() != "application/json":
                raise Unavailable()
            raw = response.read(_MAX_REPLY + 1)
            if len(raw) > _MAX_REPLY:
                raise Unavailable()
            result = decode(raw)
            if response.status != 200:
                detail = result.get("error")
                if (
                    400 <= response.status <= 599
                    and isinstance(detail, str)
                    and detail.isprintable()
                    and len(detail) <= 400
                ):
                    raise ExchangeError(response.status, detail)
                raise Unavailable()
            return result
        except (OSError, HTTPException, ValueError) as exc:
            raise Unavailable() from exc
        finally:
            connection.close()

    def identity(self) -> Identity:
        identity = _parsed(Identity, self._request("/v1/registry"))
        audience = identity.registry.destination
        if self._destination and self._destination != audience:
            raise ExchangeError(409, "The registry identity changed.")
        self._destination = audience
        return identity

    def browse(
        self,
        *,
        q: str = "",
        family: str = "",
        publisher: str = "",
        view: str = "published",
        before: int | None = None,
        limit: int = 20,
    ) -> Page:
        page = _parsed(
            Page,
            self._request(
                "/v1/packages",
                query=dict(
                    q=q,
                    family=family,
                    publisher=publisher,
                    view=view,
                    before=before,
                    limit=limit,
                ),
            ),
        )
        if (
            len(page.items) > limit
            or page.before is not None
            and before is not None
            and page.before >= before
            or any(
                item.package.destination != self.destination
                or family
                and item.package.workload.family != family
                or publisher
                and item.publisher != publisher
                or view != "mine"
                and view != item.state
                for item in page.items
            )
        ):
            raise Unavailable()
        return page

    def get(self, root: str) -> Release:
        result = _parsed(Release, self._request(f"/v1/packages/{fingerprint(root)}"))
        if result.root != root or result.package.destination != self.destination:
            raise Unavailable()
        return result

    def knowledge(
        self, package: str, *, expected_root: str | None = None, pending: bool = False
    ) -> Publication:
        """Resolve one graph and verify the pin locally, without sending local facts."""
        if type(pending) is not bool:
            raise ValueError("specify pending as a Boolean")
        if expected_root is not None:
            fingerprint(expected_root)
        result = _parsed(
            Publication,
            self._request(
                f"/v1/packages/{fingerprint(package)}/knowledge", query={"pending": pending}
            ),
        )
        if (
            result.registry.destination != self.destination
            or result.release.root != package
            or result.state != ("pending" if pending else "published")
        ):
            raise Unavailable()
        if expected_root is not None and result.root != expected_root:
            raise ExchangeError(409, "The portable graph changed.")
        return result

    def evidence(self, family: str, *, before: int | None = None, limit: int = 12) -> Batch:
        page = _parsed(
            Batch,
            self._request("/v1/evidence", query=dict(family=family, before=before, limit=limit)),
        )
        if (
            len(page.items) > limit
            or (page.before is not None and before is not None and page.before >= before)
            or any(
                r.package.destination != self.destination or r.package.workload.family != family
                for r in page.items
            )
        ):
            raise Unavailable()
        return page

    def versions(
        self,
        publisher: str,
        name: str,
        *,
        before: int | None = None,
        limit: int = 50,
    ) -> list[Row]:
        result = self._request(
            f"/v1/versions/{identifier(publisher)}/{identifier(name)}",
            query=dict(before=before, limit=limit),
        )
        items = result.get("items")
        if set(result) != {"items"} or not isinstance(items, list) or len(items) > limit:
            raise Unavailable()
        seen = set()
        cutoff = before if before is not None else 10**9 + 1
        for item in items:
            if not isinstance(item, dict) or set(item) != {
                "root",
                "version",
                "state",
                "submitted_at",
            }:
                raise Unavailable()
            try:
                integer(item["version"], 1)
                timestamp(item["submitted_at"])
                row = Receipt(item["root"], item["state"])
                if (
                    row.state in ("replicated", "retracted")
                    or row.root in seen
                    or item["version"] >= cutoff
                ):
                    raise Unavailable()
                seen.add(row.root)
                cutoff = item["version"]
            except ValueError as exc:
                raise Unavailable() from exc
        return items

    def _change(
        self,
        root: str,
        action: str,
        *,
        receipt_root: str | None = None,
        states: tuple[str, ...] = (),
        **params: Any,
    ) -> Receipt:
        path = "/v1/packages"
        if action:
            path += f"/{fingerprint(root)}/{action}"
        receipt = _parsed(Receipt, self._request(path, data=params))
        if receipt.root != (root if receipt_root is None else receipt_root) or (
            states and receipt.state not in states
        ):
            raise Unavailable()
        return receipt

    def submit_knowledge(self, knowledge: Knowledge, *, disclose: bool) -> Receipt:
        if disclose is not True or knowledge.package is None:
            raise ValueError("confirm distribution rights and bind to a published package")
        identity = self.identity()
        who = identity.member
        if identity.registry.sample or not who or who.role != "contributor":
            raise ExchangeError(403, "Requires a contributor on a non-sample registry.")
        release = self.get(knowledge.package)
        if release.publisher != who.actor or release.state != "published":
            raise ExchangeError(403, "Requires the publisher of a current release.")
        return self._change(
            knowledge.package,
            "knowledge",
            receipt_root=knowledge.root,
            states=("pending", "published", "rejected", "superseded", "withdrawn"),
            knowledge=knowledge.to_dict(),
            disclose=True,
        )

    def review_knowledge(self, package: str, root: str, *, approve: bool, reason: str) -> Receipt:
        return self._change(
            package,
            f"knowledge/{fingerprint(root)}/review",
            receipt_root=root,
            states=("published" if approve else "rejected",),
            approve=approve,
            reason=reason,
        )

    def withdraw_knowledge(self, package: str, root: str, *, reason: str) -> Receipt:
        return self._change(
            package,
            f"knowledge/{fingerprint(root)}/withdraw",
            receipt_root=root,
            states=("withdrawn",),
            reason=reason,
        )

    def submit(self, package: Package, *, disclose: bool) -> Receipt:
        if disclose is not True or package.destination != self.destination:
            raise ValueError("confirm distribution rights and destination before upload")
        identity = self.identity()
        if identity.member is None or identity.member.role != "contributor":
            raise ExchangeError(403, "Requires the contributor role.")
        return self._change(
            package.root(identity.member.actor), "", package=package.to_dict(), disclose=True
        )

    def review(self, root: str, *, approve: bool, reason: str) -> Receipt:
        return self._change(root, "review", approve=approve, reason=reason)

    def withdraw(self, root: str, *, reason: str) -> Receipt:
        return self._change(root, "withdraw", reason=reason)

    def replicate(self, root: str, evidence: Evidence, *, disclose: bool) -> Receipt:
        if disclose is not True:
            raise ValueError("confirm distribution rights before upload")
        return self._change(root, "replications", evidence=evidence.to_dict(), disclose=True)

    def retract(self, root: str, *, actor: str, reason: str) -> Receipt:
        return self._change(root, "retract", actor=actor, reason=reason)
