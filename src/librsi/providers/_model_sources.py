"""Host-owned model bindings. No endpoint or credential values in the settings protocol."""

from __future__ import annotations

import math
import os
import re
import stat
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from ..identity import _read_json, canonical_json, digest
from ..reasoning import ReasoningBackend, ReasoningRequest, ReasoningResult

type Row = dict[str, Any]
EFFORTS = ("default", "low", "medium", "high")
MAX_MODELS = 512


class _UsageConflict(ValueError):
    """Contradictory counters cannot justify a refund."""

    def __init__(self, largest: int):
        self.largest = largest
        super().__init__("inconsistent token usage")


def identifier(value: object) -> str:
    # IDs can become public in an authorized usage receipt. Reject arbitrary prose.
    if (
        type(value) is not str
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:+/-]{0,127}", value)
        or value.lower().startswith(("sk-", "bearer:"))
    ):
        raise ValueError("expected a model or provider identifier")
    return value


def model_list(values: Sequence[str]) -> list[str]:
    if isinstance(values, str) or not isinstance(values, Sequence) or len(values) > MAX_MODELS:
        raise ValueError("expected a bounded list of model names")
    return list(dict.fromkeys(identifier(x) for x in values))


@dataclass(frozen=True, slots=True)
class Inference:
    """Private input to a single, bounded invocation of the registered provider."""

    provider: str
    model: str
    revision: str
    effort: str
    prompt: str = field(repr=False)
    request: ReasoningRequest | None = field(repr=False)
    output_tokens: int
    token_ceiling: int
    cost_ceiling_usd: float
    timeout_seconds: float


@dataclass(frozen=True, slots=True)
class Completion:
    """Only provide usage and identities the provider actually reported."""

    text: str = field(repr=False)
    model: str | None = None
    revision: str | None = None
    effort: str | None = None
    provider: str | None = None
    tokens: int | None = None
    cost_usd: float | None = None
    status: str = "completed"
    output_tokens: int | None = None

    def __post_init__(self) -> None:
        if self.status not in ("completed", "incomplete", "refused", "error"):
            raise ValueError("invalid completion status")
        if type(self.text) is not str or len(self.text.encode()) > 2 * 1024 * 1024:
            raise ValueError("invalid response text")
        for item in (self.provider, self.model, self.revision, self.effort):
            if item is not None:
                identifier(item)
        for count in (self.tokens, self.output_tokens):
            if count is not None and (type(count) is not int or not 0 <= count <= 2**53):
                raise ValueError("invalid response token count")
        if self.tokens is not None and (self.output_tokens or 0) > self.tokens:
            raise _UsageConflict(self.output_tokens or 0)
        if self.cost_usd is not None and (
            type(self.cost_usd) not in (int, float)
            or not math.isfinite(self.cost_usd)
            or self.cost_usd < 0
        ):
            raise ValueError("invalid response charge")


@dataclass(frozen=True, slots=True)
class Provider:
    """Host-authorized implementation, identified account and optional catalog."""

    id: str
    label: str
    invoke: Callable[[Inference], Completion] = field(repr=False)
    discover: Callable[[], Sequence[str]] | None = field(default=None, repr=False)
    revision: str = "1"
    local: bool = False
    ready: bool = True
    source: str = "host"
    efforts: tuple[str, ...] = ("default",)
    typed_only: bool = False
    fixed_model: str | None = None

    def __post_init__(self) -> None:
        identifier(self.id)
        identifier(self.revision)
        identifier(self.source)
        if self.fixed_model is not None:
            identifier(self.fixed_model)
        if not isinstance(self.label, str) or not self.label.strip() or len(self.label) > 100:
            raise ValueError("invalid provider label")
        if not callable(self.invoke) or (self.discover is not None and not callable(self.discover)):
            raise TypeError("provider needs callable bindings")
        if any(type(v) is not bool for v in (self.local, self.ready, self.typed_only)):
            raise TypeError("invalid connection flags")
        if (
            not isinstance(self.efforts, tuple)
            or not self.efforts
            or not set(self.efforts) <= set(EFFORTS)
        ):
            raise ValueError("unsupported reasoning effort")

    def public(self) -> Row:
        return dict(
            id=self.id,
            label=self.label,
            local=self.local,
            source=self.source,
            ready=self.ready,
            discovery=self.discover is not None,
            efforts=list(self.efforts),
        )

    @property
    def root(self) -> str:
        profile = self.public()
        profile.pop("ready")
        return digest(
            dict(
                profile,
                revision=self.revision,
                typed_only=self.typed_only,
                fixed_model=self.fixed_model,
            )
        )


def backend_provider(
    id: str,
    label: str,
    backend: ReasoningBackend,
    *,
    model: str,
    revision: str,
    local: bool = False,
) -> Provider:
    """Register one fixed structured backend without claiming detailed usage."""
    if not isinstance(backend, ReasoningBackend):
        raise TypeError("expected a ReasoningBackend")
    identifier(model)

    def invoke(call: Inference) -> Completion:
        if call.model != model or call.request is None:
            raise PermissionError("unbound model or request")
        result = backend.respond(call.request)
        if type(result) is not ReasoningResult or result.request != call.request:
            raise ValueError("backend answered a different request")
        return Completion(
            canonical_json({"content": result.content, "narration": result.narration})
        )

    return Provider(
        id,
        label,
        invoke,
        lambda: [model],
        revision=revision,
        local=local,
        typed_only=True,
        fixed_model=model,
    )


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _fetch(
    url: str,
    headers: dict[str, str],
    timeout: float,
    *,
    body: Row | None = None,
    local: bool = False,
) -> Row:
    """One attempt to the exact configured URL. Do not forward auth across redirects."""
    opener = build_opener(_NoRedirect(), *([ProxyHandler({})] if local else []))
    data = None if body is None else canonical_json(body).encode()
    req = Request(url, data=data, headers=headers)
    with opener.open(req, timeout=timeout) as response:
        raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("response too large")
        result = _read_json(raw)
    if type(result) is not dict:
        raise ValueError("invalid provider document")
    return result


def _tokens(data: Row, family: str) -> tuple[int | None, int | None]:
    """Read the total and output meters independently, including cache traffic."""
    usage = data.get("usage") or {}
    if not isinstance(usage, dict):
        raise ValueError("invalid usage document")
    inputs, outputs = (
        ("prompt_tokens", "completion_tokens")
        if family == "compatible"
        else ("input_tokens", "output_tokens")
    )
    keys: tuple[str, ...] = (inputs, outputs)
    if family == "anthropic":
        keys += ("cache_creation_input_tokens", "cache_read_input_tokens")
    for key in (*keys, "total_tokens"):
        if key in usage and (type(usage[key]) is not int or not 0 <= usage[key] <= 2**53):
            raise ValueError("invalid reported token count")
    subtotal = sum(usage.get(k, 0) for k in keys)
    total = usage.get("total_tokens")
    complete = inputs in usage and outputs in usage
    if total is not None and (subtotal > total or (complete and subtotal != total)):
        raise _UsageConflict(max(total, subtotal))
    if total is None and complete:
        total = subtotal
    return total, usage.get(outputs)


def _answer(data: Row, family: str) -> Completion:
    """A refusal or truncation can still carry a measured token invoice."""
    effort = (
        (data.get("reasoning") or {}).get("effort")
        if family == "openai"
        else data.get("reasoning_effort")
    )

    def result(text: str = "", status: str = "completed") -> Completion:
        total, output = _tokens(data, family)
        return Completion(
            text,
            provider=data.get("provider"),
            model=data.get("model"),
            revision=data.get("model_revision"),
            effort=effort,
            tokens=total,
            status=status,
            output_tokens=output,
        )

    if data.get("error"):
        return result(status="error")
    if family == "openai":
        if data.get("status") != "completed" or data.get("incomplete_details") is not None:
            return result(status="incomplete")
        if any(
            item.get("type") not in {"reasoning", "message"}
            or item.get("status") not in (None, "completed")
            for item in data["output"]
        ):
            return result(status="incomplete")
        outputs = [
            piece for msg in data["output"] if msg["type"] == "message" for piece in msg["content"]
        ]
        if any(piece["type"] == "refusal" for piece in outputs):
            return result(status="refused")
        if not outputs or any(piece["type"] != "output_text" for piece in outputs):
            return result(status="incomplete")
        return result("".join(piece["text"] for piece in outputs))
    if family == "anthropic":
        if data.get("stop_reason") == "refusal":
            return result(status="refused")
        if (
            data.get("stop_reason") not in {"end_turn", "stop_sequence"}
            or not data["content"]
            or any(piece["type"] != "text" for piece in data["content"])
        ):
            return result(status="incomplete")
        return result("".join(piece["text"] for piece in data["content"]))
    (choice,) = data["choices"]
    if choice.get("finish_reason") == "content_filter" or choice["message"].get("refusal"):
        return result(status="refused")
    if (
        choice.get("finish_reason") != "stop"
        or choice["message"].get("tool_calls")
        or choice["message"].get("function_call")
    ):
        return result(status="incomplete")
    return result(choice["message"]["content"])


def _http_provider(
    id: str,
    label: str,
    family: str,
    base_url: str,
    source: str | None,
    *,
    revision: str = "1",
    efforts: tuple[str, ...] = ("default",),
) -> Provider:
    if type(base_url) is not str or not re.fullmatch(r"[A-Za-z0-9:/._\[\]-]+", base_url):
        raise ValueError("invalid provider base URL")
    origin = urlsplit(base_url)
    local = origin.hostname in {"127.0.0.1", "::1"}
    if (
        origin.scheme not in ({"http", "https"} if local else {"https"})
        or not origin.hostname
        or origin.username is not None
        or origin.password is not None
        or origin.fragment
        or origin.query
        or origin.port == 0
        or not re.fullmatch(r"[/A-Za-z0-9_.-]*", origin.path)
        or (not local and not source)
    ):
        raise ValueError("use an approved HTTPS origin or an exact loopback address")
    if source is not None and (
        type(source) is not str
        or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,89}_(?:API_KEY|TOKEN)", source)
    ):
        raise ValueError("expected a host-selected credential source")
    identifier(revision)
    secret = os.environ.get(source, "") if source else ""
    base = base_url.rstrip("/")
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if family == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        headers["x-api-key"] = secret
    elif source:
        headers["Authorization"] = "Bearer " + secret

    def fetch(path: str, timeout: float, body: Row | None = None) -> Row:
        if source and not secret:
            raise PermissionError("credential source unavailable")
        result = _fetch(base + path, headers, timeout, body=body, local=local)
        if secret and secret in canonical_json(result):
            raise ValueError("unsafe provider output")
        return result

    def discover() -> Sequence[str]:
        page = fetch("/models", 8)
        return model_list([item["id"] for item in page["data"][:MAX_MODELS]])

    def invoke(call: Inference) -> Completion:
        payload: Row = {"model": call.model}
        if family == "openai":
            route = "/responses"
            payload.update(input=call.prompt, max_output_tokens=call.output_tokens, store=False)
            if call.effort != "default":
                payload["reasoning"] = {"effort": call.effort}
        else:
            route = "/messages" if family == "anthropic" else "/chat/completions"
            payload.update(
                messages=[{"role": "user", "content": call.prompt}], max_tokens=call.output_tokens
            )
            if call.effort != "default":
                payload["reasoning_effort"] = call.effort
        return _answer(fetch(route, call.timeout_seconds, payload), family)

    return Provider(
        id,
        label,
        invoke,
        discover,
        revision=digest((family, base, revision)),
        local=local,
        ready=not source or bool(secret),
        source=source or "none",
        efforts=efforts,
    )


def defaults() -> dict[str, Provider]:
    return {
        p.id: p
        for p in (
            _http_provider(
                "openai",
                "OpenAI",
                "openai",
                "https://api.openai.com/v1",
                "OPENAI_API_KEY",
                efforts=EFFORTS,
            ),
            _http_provider(
                "anthropic",
                "Anthropic",
                "anthropic",
                "https://api.anthropic.com/v1",
                "ANTHROPIC_API_KEY",
            ),
            _http_provider("ollama", "Ollama", "compatible", "http://127.0.0.1:11434/v1", None),
            _http_provider("lmstudio", "LM Studio", "compatible", "http://127.0.0.1:1234/v1", None),
        )
    }


def load_providers(path: str | Path) -> dict[str, Provider]:
    """Read an operator-owned compatibility registry once, only at trusted startup."""
    file = Path(path)
    info = file.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_size > 64 * 1024
        or (os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o022))
    ):
        raise ValueError("use a small regular file owned and writable only by its operator")
    config = _read_json(file.read_bytes())
    if (
        type(config) is not dict
        or set(config) != {"schema", "providers"}
        or config["schema"] != "librsi.providers/v1"
        or type(config["providers"]) is not list
        or not 1 <= len(config["providers"]) <= 32
    ):
        raise ValueError("expected librsi.providers/v1")
    providers = {}
    for item in config["providers"]:
        required = {"id", "label", "base_url", "revision"}
        if type(item) is not dict or not required <= item.keys() <= required | {
            "credential",
            "efforts",
        }:
            raise ValueError("invalid compatible provider registration")
        efforts = item.get("efforts", ["default"])
        if type(efforts) is not list or not all(type(v) is str for v in efforts):
            raise ValueError("invalid reasoning efforts")
        provider = _http_provider(
            item["id"],
            item["label"],
            "compatible",
            item["base_url"],
            item.get("credential"),
            revision=item["revision"],
            efforts=tuple(efforts),
        )
        if provider.id in providers:
            raise ValueError("duplicate provider identifier")
        providers[provider.id] = provider
    return providers
