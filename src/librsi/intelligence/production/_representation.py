"""A rights-checked view of a richer interpretation. The native product stays intact."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import copy
from dataclasses import dataclass, field

from ...exchange.contracts import Data, Record, fingerprint, symbol
from ...exchange.portable import Knowledge, scoped
from ...identity import FrozenMap, digest
from ..contracts import _payload
from ..dispatch import Advisor, Consent, Consultation, Response, Route
from ..understanding import Projection
from ..understanding._review import Document
from ._product import Product

REPRESENTATION = "librsi.intelligence.representation/v1"
_FIELDS = {"document", "workload", "metric", "explanation", "method", "claims"}


@dataclass(frozen=True, slots=True, kw_only=True)
class Representation(Record):
    """An inert external document under a host-pinned mapping contract."""

    source: str
    schema: str
    mapping: str
    omissions: tuple[str, ...]
    data: Data = field(default=FrozenMap(), repr=False)
    reference: str | None = None
    document: str | None = None

    def __post_init__(self) -> None:
        fingerprint(self.source)
        symbol(self.schema)
        fingerprint(self.mapping)
        if self.document is not None:
            fingerprint(self.document)
        if not isinstance(self.omissions, (list, tuple)) or len(self.omissions) > 64:
            raise ValueError("declare any additional representation losses")
        names = tuple(symbol(name) for name in self.omissions)
        if len(set(names)) != len(names):
            raise ValueError("duplicate omission")
        object.__setattr__(self, "omissions", names)
        if self.reference is not None:
            fingerprint(self.reference)
        if not self.data and self.reference is None:
            raise ValueError("require a representation body or an opaque content pin")
        object.__setattr__(self, "data", _payload(self.data))

    @property
    def root(self) -> str:
        return digest([REPRESENTATION, self.to_dict()])


@dataclass(frozen=True, slots=True)
class Enrichment:
    """Read the external view only while both live grants still hold."""

    original: Product
    _response: Response = field(repr=False)
    _omissions: tuple[str, ...]

    @property
    def receipt(self) -> Consultation:
        return self._response.receipt

    def read(self) -> Representation:
        result = Representation.from_dict(self._response.read())
        if result.source != self.original.root:
            raise ValueError("the response belongs to a different source")
        return result

    def projection(self, document: Document) -> Projection:
        """Pin a provider's proposed native subset. Opaque semantics remain unresolved."""
        external = self.read()
        if not isinstance(document, (Knowledge, scoped.Claim)):
            raise ValueError("require a separately checked native document")
        root = document.root if isinstance(document, Knowledge) else document.id
        if external.document != root:
            raise ValueError("the provider did not bind this native projection")
        return Projection(
            schema=external.schema,
            source=external.root,
            mapping=external.mapping,
            document=root,
            omissions=tuple(sorted(set(self._omissions).union(external.omissions))),
        )


def _fields(product: Product, include: Sequence[str]) -> FrozenMap:
    if (
        not isinstance(include, (tuple, list))
        or len(include) > len(_FIELDS)
        or any(not isinstance(name, str) or name not in _FIELDS for name in include)
        or len(set(include)) != len(include)
    ):
        raise ValueError("choose a permitted subset of representation fields")
    fields = {}
    for name in include:
        if name == "method":
            fields[name] = product.finding.discovery.procedure.to_dict()
        else:
            value = getattr(product, name)
            if value is None:
                raise ValueError("requested descriptor is unavailable")
            fields[name] = value.to_dict()
    return FrozenMap(fields)


def enrich(
    product: Product,
    advisor: Advisor,
    *,
    required: str,
    operation_id: str,
    context: Mapping[str, object],
    schema: str,
    mapping: str,
    include: Sequence[str] = (),
    authorized: Callable[[Product], bool],
) -> Enrichment:
    """Ask one registered route for interpretation under its ordinary cost and consent checks."""
    if (
        not isinstance(product, Product)
        or not isinstance(advisor, Advisor)
        or not callable(authorized)
    ):
        raise TypeError("supply a verified product, advisor and live record permission")
    if not isinstance(required, str) or not required:
        raise ValueError("name the intended recipient")
    fields = _fields(product, include)
    omitted = tuple(
        sorted(
            {
                "external-semantics",
                "raw-evidence",
                *(product.report.omissions if product.report is not None else ()),
                *("withheld." + key for key in _FIELDS - fields.keys()),
            }
        )
    )
    if len(omitted) > 64:
        raise ValueError("too many omissions to represent conservatively")
    request = dict(
        source=product.root,
        schema=symbol(schema),
        mapping=fingerprint(mapping),
        omissions=omitted,
        fields=fields,
    )

    def permit(route: Route, stage: str) -> Consent | None:
        if (
            route.offer.name != required
            or route.contract != REPRESENTATION
            or route.fields != ("representation",)
            or stage != "representation"
        ):
            return None
        grant = advisor.authorize(route, stage)
        return grant if grant is not None and authorized(product) is True else None

    def check(data: Data) -> bool:
        value = Representation.from_dict(data)
        return (
            value.source == product.root
            and value.schema == schema
            and value.mapping == mapping
            and len(set(omitted).union(value.omissions)) <= 64
        )

    # Keep the same policy, meters, admission journal and cancellation state. A
    # scoped authority callback also runs at dispatch and at each subsequent read.
    scoped_advisor = copy(advisor)
    scoped_advisor.authorize = permit
    response = scoped_advisor.consult(
        "representation",
        {"representation": request},
        operation_id=operation_id,
        context=context,
        required=required,
        check=check,
    )
    return Enrichment(product, response, omitted)
