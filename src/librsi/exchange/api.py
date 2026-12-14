"""Optional HTTP and static web interface. Same rights as the local registry."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ._openapi import describe
from .contracts import Evidence, Package, Release, Row, decode
from .portable import Knowledge, Publication
from .registry import Access, Batch, ExchangeError, Identity, Page, Receipt, Registry
from .scoring import Assessment, Profile, assess

MAX_REQUEST = 65_536


@dataclass
class Version:
    root: str
    version: int
    state: str
    submitted_at: int


@dataclass
class Versions:
    items: list[Version]


class _ResponseHeaders:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def protected(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"].extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
                        (
                            b"content-security-policy",
                            b"default-src 'none'; script-src 'self'; style-src 'self'; "
                            b"img-src 'self' data:; connect-src 'self'; "
                            b"base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
                        ),
                    ]
                )
            await send(message)

        await self.app(scope, receive, protected)


def _access(request: Request) -> Access:
    registry: Registry = request.app.state.registry
    auth = request.headers.getlist("authorization")
    if len(auth) > 1 or auth and not auth[0].startswith("Bearer "):
        raise ExchangeError(401, "Use a single bearer key.")
    if len(request.query_params.multi_items()) != len(request.query_params):
        raise ValueError("duplicate query parameter")
    if (
        request.headers.get("x-librsi-destination", registry.info.destination)
        != registry.info.destination
    ):
        raise ExchangeError(409, "Wrong exchange destination.")
    return registry.connect(auth[0][7:] if auth else None)


async def _body(request: Request) -> Row:
    if (
        request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json"
        or "content-encoding" in request.headers
    ):
        raise ExchangeError(415, "Submit uncompressed JSON.")
    size = request.headers.get("content-length")
    if size is not None and (not size.isdecimal() or int(size) > MAX_REQUEST):
        raise ExchangeError(413, "Request exceeds the size limit.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_REQUEST:
            raise ExchangeError(413, "Request exceeds the size limit.")
        raw.extend(chunk)
    return decode(bytes(raw))


def _expect(data: Row, *keys: str) -> None:
    if set(data) != set(keys):
        raise ValueError(f"expected exactly {', '.join(keys)}")


def _input(**properties: Any) -> Row:
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": {
            k: (
                {"type": v}
                if isinstance(v, str)
                else {"$ref": f"#/components/schemas/{v.__name__}"}
            )
            for k, v in properties.items()
        },
    }
    return {"requestBody": {"required": True, "content": {"application/json": {"schema": schema}}}}


Connection = Annotated[Access, Depends(_access)]
Body = Annotated[Row, Depends(_body)]


def _result(record: Any) -> JSONResponse:
    # No model coercion on the wire. Both incoming and outgoing values are
    # validated by the same constructors as the embedded API.
    return JSONResponse(record.to_dict())


def create_app(registry: Registry) -> FastAPI:
    """Build a registry for a single audience. Never expose admin keys in the UI."""
    app = FastAPI(
        title="libRSI Exchange",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        description="Exchange reviewed development evidence. Registry access cannot deploy code.",
        redirect_slashes=False,
    )
    app.state.registry = registry
    app.add_middleware(_ResponseHeaders)

    @app.exception_handler(ExchangeError)
    async def exchange_error(request: Request, exc: ExchangeError) -> JSONResponse:
        return JSONResponse(
            {"error": str(exc)},
            status_code=exc.status,
            headers={"WWW-Authenticate": "Bearer"} if exc.status == 401 else None,
        )

    @app.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse({"error": str(exc)}, status_code=422)

    @app.exception_handler(RequestValidationError)
    async def invalid_parameters(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"error": "Invalid request parameters."}, status_code=422)

    @app.get("/health", include_in_schema=False)
    def health() -> Row:
        return {"ok": True}

    @app.get("/ready", include_in_schema=False)
    def ready() -> Row:
        with registry._transaction() as (db, _):
            db.execute("SELECT seq FROM packages LIMIT 1").fetchone()
        return {"ok": True}

    @app.get("/v1/registry", response_model=Identity)
    def identity(access: Connection) -> JSONResponse:
        """Find the stable sharing audience and caller's role."""
        return _result(access.identity())

    @app.get("/v1/packages", response_model=Page)
    def browse(
        access: Connection,
        q: str = "",
        family: str = "",
        publisher: str = "",
        view: str = "published",
        limit: int = 20,
        before: int | None = None,
    ) -> JSONResponse:
        """Browse published, pending or mine. Pass the previous page's before value."""
        return _result(
            access.browse(
                q=q, family=family, publisher=publisher, view=view, limit=limit, before=before
            )
        )

    @app.get("/v1/evidence", response_model=Batch)
    def evidence(
        access: Connection, family: str, before: int | None = None, limit: int = 12
    ) -> JSONResponse:
        """Stream a family's current evidence to a host for private ranking."""
        return _result(access.evidence(family, before=before, limit=limit))

    @app.get("/v1/packages/{root}", response_model=Release)
    def get(root: str, access: Connection) -> JSONResponse:
        """Inspect a pinned version and the separate observations made against it."""
        return _result(access.get(root))

    @app.get("/v1/packages/{root}/knowledge", response_model=Publication)
    def knowledge(
        root: str, access: Connection, pending: bool = False, expected_root: str | None = None
    ) -> JSONResponse:
        """Fetch the current graph and release. Pending requires its publisher or a curator."""
        return _result(access.knowledge(root, pending=pending, expected_root=expected_root))

    @app.post(
        "/v1/packages/{root}/knowledge",
        response_model=Receipt,
        openapi_extra=_input(knowledge=Knowledge, disclose="boolean"),
    )
    def submit_knowledge(root: str, access: Connection, body: Body) -> JSONResponse:
        """Offer a portable graph for independent review under the same terms."""
        _expect(body, "knowledge", "disclose")
        item = Knowledge.from_dict(body["knowledge"])
        if item.package != root:
            raise ValueError("portable graph must name the exact package")
        return _result(access.submit_knowledge(item, disclose=body["disclose"]))

    @app.post(
        "/v1/packages/{root}/knowledge/{pin}/review",
        response_model=Receipt,
        openapi_extra=_input(approve="boolean", reason="string"),
    )
    def review_knowledge(root: str, pin: str, access: Connection, body: Body) -> JSONResponse:
        _expect(body, "approve", "reason")
        return _result(
            access.review_knowledge(root, pin, approve=body["approve"], reason=body["reason"])
        )

    @app.post(
        "/v1/packages/{root}/knowledge/{pin}/withdraw",
        response_model=Receipt,
        openapi_extra=_input(reason="string"),
    )
    def withdraw_knowledge(root: str, pin: str, access: Connection, body: Body) -> JSONResponse:
        _expect(body, "reason")
        return _result(access.withdraw_knowledge(root, pin, reason=body["reason"]))

    @app.get("/v1/versions/{publisher}/{name}", response_model=Versions)
    def versions(
        publisher: str, name: str, access: Connection, before: int | None = None, limit: int = 50
    ) -> Row:
        return {"items": access.versions(publisher, name, before=before, limit=limit)}

    @app.post(
        "/v1/packages",
        response_model=Receipt,
        openapi_extra=_input(package=Package, disclose="boolean"),
    )
    def submit(access: Connection, body: Body) -> JSONResponse:
        """Confirm distribution rights and submit for curator review."""
        _expect(body, "package", "disclose")
        return _result(access.submit(Package.from_dict(body["package"]), disclose=body["disclose"]))

    @app.post(
        "/v1/packages/{root}/review",
        response_model=Receipt,
        openapi_extra=_input(approve="boolean", reason="string"),
    )
    def review(root: str, access: Connection, body: Body) -> JSONResponse:
        _expect(body, "approve", "reason")
        return _result(access.review(root, approve=body["approve"], reason=body["reason"]))

    @app.post(
        "/v1/packages/{root}/withdraw",
        response_model=Receipt,
        openapi_extra=_input(reason="string"),
    )
    def withdraw(root: str, access: Connection, body: Body) -> JSONResponse:
        _expect(body, "reason")
        return _result(access.withdraw(root, reason=body["reason"]))

    @app.post(
        "/v1/packages/{root}/replications",
        response_model=Receipt,
        openapi_extra=_input(evidence=Evidence, disclose="boolean"),
    )
    def replicate(root: str, access: Connection, body: Body) -> JSONResponse:
        """Report only an exact comparison on fresh groups. Include every adverse result."""
        _expect(body, "evidence", "disclose")
        return _result(
            access.replicate(root, Evidence.from_dict(body["evidence"]), disclose=body["disclose"])
        )

    @app.post(
        "/v1/packages/{root}/retract",
        response_model=Receipt,
        openapi_extra=_input(actor="string", reason="string"),
    )
    def retract(root: str, access: Connection, body: Body) -> JSONResponse:
        _expect(body, "actor", "reason")
        return _result(access.retract(root, actor=body["actor"], reason=body["reason"]))

    @app.post(
        "/v1/packages/{root}/assess",
        response_model=Assessment,
        openapi_extra=_input(profile=Profile),
    )
    def evaluate(root: str, access: Connection, body: Body) -> JSONResponse:
        """Optional server-side scenario. Prefer local Python assessment for sensitive values."""
        _expect(body, "profile")
        return _result(
            assess(access.get(root), Profile.from_dict(body["profile"]), now=int(registry.clock()))
        )

    def asset(name: str, mime: str) -> Response:
        return Response(
            files("librsi.exchange").joinpath("static", name).read_bytes(), media_type=mime
        )

    @app.get("/", include_in_schema=False)
    def home() -> Response:
        return asset("index.html", "text/html")

    @app.get("/app.css", include_in_schema=False)
    def styles() -> Response:
        return asset("app.css", "text/css")

    @app.get("/app.js", include_in_schema=False)
    def script() -> Response:
        return asset("app.js", "text/javascript")

    # The request reader rejects ambiguous JSON and numeric coercions *before*
    # model construction. Supply the same dataclass descriptions to OpenAPI.
    spec = app.openapi()
    components = spec["components"]
    for kind in (Package, Evidence, Profile, Knowledge):
        schema = TypeAdapter(kind).json_schema(ref_template="#/components/schemas/{model}")
        for key, description in schema.pop("$defs", {}).items():
            components["schemas"].setdefault(key, description)
        components["schemas"].setdefault(kind.__name__, schema)
    components["securitySchemes"] = {"bearer": {"type": "http", "scheme": "bearer"}}
    components["schemas"]["ExchangeError"] = {
        "type": "object",
        "required": ["error"],
        "properties": {"error": {"type": "string"}},
    }
    for path, methods in spec["paths"].items():
        for operation in methods.values():
            operation["security"] = [{"bearer": []}]
            for code, description in {
                401: "Authentication required",
                403: "Insufficient privileges",
                404: "Missing or hidden",
                409: "Conflicting state",
                410: "Version retired",
                413: "Body too large",
                415: "Expected uncompressed JSON",
                422: "Invalid request",
                503: "Unavailable",
            }.items():
                operation["responses"][str(code)] = dict(
                    description=description,
                    content={
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/ExchangeError"}
                        }
                    },
                )
            if registry.info.visibility == "public" and (
                "post" not in methods or path.endswith("/assess") or operation is methods.get("get")
            ):
                operation["security"].append({})
    describe(spec, max_request=MAX_REQUEST)
    return app
