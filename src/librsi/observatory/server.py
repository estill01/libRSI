"""Optional local HTTP projection. GET never authorizes application work."""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from collections.abc import Callable
from importlib.resources import files
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response

from .contracts import Document, canonical
from .journal import Conflict, CorruptHistory
from .reports import report
from .service import RequestError, Service

LIMIT = 32768
ASSETS = {
    "network.js": "text/javascript",
    "models.js": "text/javascript",
    "workspace.js": "text/javascript",
    "reuse.json": "application/json",
    "lessons.js": "text/javascript",
    "retrieval.json": "application/json",
    "studies.js": "text/javascript",
    "trace.js": "text/javascript",
    "learning.js": "text/javascript",
    "controllers.js": "text/javascript",
    "runtime.js": "text/javascript",
    "trials.js": "text/javascript",
    "followup.js": "text/javascript",
    "project.js": "text/javascript",
    "workers.js": "text/javascript",
    "workers.json": "application/json",
    "targets.js": "text/javascript",
    "contrasts.js": "text/javascript",
    "panels.js": "text/javascript",
    "economics.js": "text/javascript",
    "intelligence.js": "text/javascript",
    "history.js": "text/javascript",
    "goals.js": "text/javascript",
    "index.html": "text/html",
    "app.js": "text/javascript",
    "app.css": "text/css",
}


def _unique(pairs: list[tuple[str, Any]]) -> Document:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise RequestError("Repeated field.")
    return data


def _snapshot(run: Document, *, download: bool = False) -> Response:
    """Bind the download to this exact read. A later host poll may see more work."""
    data = canonical(run)
    exported = data
    if "event_count" in run:
        # Only the browser's timeline needs the length of the full journal.
        exported = canonical({k: v for k, v in run.items() if k != "event_count"})
    headers = {"X-libRSI-Export-SHA256": hashlib.sha256(exported).hexdigest()}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{run["id"]}-{run["seq"]}.json"'
    return Response(data, media_type="application/json", headers=headers)


def _error(text: str, status: int = 400) -> Response:
    return JSONResponse({"error": text}, status_code=status)


async def _body(request: Request) -> Document:
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise RequestError("Use a JSON object.")
    data = bytearray()
    async for block in request.stream():
        if len(data) + len(block) > LIMIT:
            raise RequestError("Request exceeds 32 KiB.")
        data.extend(block)
    try:
        result = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
        if not isinstance(result, dict):
            raise RequestError("Use a JSON object.")
        canonical(result)
        return result
    except (ValueError, TypeError, RecursionError) as exc:
        raise RequestError("Use a valid JSON object with unique fields.") from exc


def create_app(service: Service, *, port: int, origin: str | None = None) -> FastAPI:
    """Create an app for the explicit local port. No permissive CORS or proxy trust."""
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    nonce = secrets.token_hex(32)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {"http://" + item for item in hosts}
    if origin:
        from urllib.parse import urlsplit

        domain = urlsplit(origin)
        if (
            domain.scheme != "https"
            or origin != "https://" + domain.netloc
            or not domain.hostname
            or domain.username
        ):
            raise ValueError("Use an exact HTTPS preview origin")
        hosts.add(domain.netloc)
        origins.add(origin)

    @app.middleware("http")
    async def local_requests(request: Request, call_next: Callable[..., Any]) -> Response:
        response: Response
        source = request.headers.get("origin")
        if (
            len(request.headers.getlist("host")) != 1
            or request.headers["host"] not in hosts
            or (
                source is not None
                and (source not in origins or len(request.headers.getlist("origin")) != 1)
            )
            or request.headers.get("sec-fetch-site") == "cross-site"
            and request.url.path != "/"
        ):
            return _error("Use the local Observatory address.", 403)
        if request.method != "GET":
            if request.method != "POST":
                return _error("Unsupported method.", 405)
            if service.supervisor.readonly:
                return _error("Read-only monitoring is enabled.", 403)
            if not secrets.compare_digest(
                request.headers.get("x-observatory", "").encode(), nonce.encode()
            ):
                return _error("Refresh Observatory before issuing another command.", 403)
        try:
            response = await call_next(request)
        except RequestError as exc:
            response = _error(str(exc))
        except KeyError:
            response = _error("That item is unavailable. Refresh the workspace.", 404)
        except Conflict as exc:
            response = _error(str(exc), 409)
        except (CorruptHistory, sqlite3.Error):
            response = _error(
                "Local history is unavailable or inconsistent. Check the workspace.", 409
            )
        except PermissionError:
            response = _error("The current host policy does not authorize this operation.", 403)
        except (TypeError, ValueError, OverflowError):
            response = _error(
                "Invalid request or changed scope. Check the configuration and preview again."
            )
        except Exception:
            response = _error("The operation failed. Inspect local evidence before retrying.", 500)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            }
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> Response:
        return _error("Check the requested pagination or replay position.", 422)

    @app.get("/")
    def home() -> Response:
        return asset("index.html")

    @app.get("/assets/{name}")
    def asset(name: str) -> Response:
        if name not in ASSETS:
            return _error("No such asset.", 404)
        return Response(
            files(__package__).joinpath("static", name).read_bytes(), media_type=ASSETS[name]
        )

    @app.get("/api/status")
    def info() -> Document:
        return {**service.info(), "action_key": None if service.supervisor.readonly else nonce}

    @app.get("/api/runs")
    def history(mode: str | None = None, before: int | None = None, limit: int = 100) -> Document:
        return {"runs": service.supervisor.history(mode=mode, before=before, limit=limit)}

    @app.get("/api/runs/{run_id}")
    def read(
        run_id: str,
        through: int | None = None,
        revision: str | None = None,
        include_count: bool = False,
    ) -> Response:
        return _snapshot(
            service.read(run_id, through=through, revision=revision, include_count=include_count)
        )

    @app.get("/api/runs/{run_id}/report")
    def export(
        run_id: str, style: str = "text", through: int | None = None, revision: str | None = None
    ) -> Response:
        if style == "html":
            if through is None or revision is None:
                raise RequestError("Supply the selected step and revision.")
            html = service.viewer(run_id, through=through, revision=revision)
            return Response(
                html,
                media_type="text/html",
                headers={
                    "Content-Disposition": f'attachment; filename="{run_id}-{through}.html"',
                    "X-libRSI-Export-SHA256": hashlib.sha256(html).hexdigest(),
                },
            )
        run = service.read(run_id, through=through, revision=revision)
        if style not in ("text", "json"):
            raise RequestError("Choose text, JSON or an interactive HTML copy.")
        if style == "json":
            return _snapshot(run, download=True)
        return Response(
            report(run),
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{run_id}-{run["seq"]}.txt"'},
        )

    @app.post("/api/runs")
    async def launch(request: Request) -> Document:
        run_id = await run_in_threadpool(service.submit, await _body(request))
        return {"id": run_id}

    @app.post("/api/runs/{run_id}/control")
    async def control(run_id: str, request: Request) -> Response:
        payload = await _body(request)
        return await run_in_threadpool(lambda: _snapshot(service.control(run_id, payload)))

    @app.get("/api/{kind}")
    def resource(kind: str, request: Request) -> Document:
        if kind == "application-map" and (
            request.scope["query_string"]
            or "transfer-encoding" in request.headers
            or any(value != "0" for value in request.headers.getlist("content-length"))
        ):
            raise RequestError("The operator selects this map at startup. Supply no arguments.")
        return service.resources(kind)

    @app.post("/api/{kind:path}")
    async def configure(request: Request, kind: str) -> Document:
        if kind not in {"network", "connections", "goals/preview"}:
            raise KeyError("Unknown operation")
        return await run_in_threadpool(service.update, kind, await _body(request))

    return app
