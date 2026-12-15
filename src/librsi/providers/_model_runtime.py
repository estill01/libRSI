"""Compile an authorized account menu into the native discovery router."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal, localcontext
from typing import Any, cast

from .._metering import ACCOUNTING
from ..discovery.routing import Decision, Expert, Reply, Request, RouteMonitor, Router, Runtime
from ..identity import FrozenMap, _read_json, digest
from ..reasoning import REASONING_KINDS, ReasoningRequest, ReasoningResult
from ..reasoning.prompt import reasoning_prompt, reasoning_result_from_text
from ..resources import Budget, BudgetExceeded, Cancelled, Ledger
from ._model_sources import EFFORTS, Completion, Inference, Provider, Row, _UsageConflict
from .connections import _ROLES, Connections

_SHAPE = "proposal-envelope-v1"
_OBSERVING: ContextVar[tuple[object, ReasoningRequest, Callable[[FrozenMap], None]] | None] = (
    ContextVar("observed_model_call", default=None)
)


def _charge(tokens: int, rate: float) -> float:
    """Round an invoice up if the public ledger's decimal form would undercharge."""
    with localcontext(ACCOUNTING):
        exact = Decimal(tokens) * Decimal(str(rate)) / 1_000_000
        value = float(exact)
        return math.nextafter(value, math.inf) if Decimal(str(value)) < exact else value


def _match(reply: Completion, call: Inference) -> bool:
    if reply.provider is not None and reply.provider != call.provider:
        return False
    # An API may return a dated ID instead of a requested alias. Accept
    # that different ID only when the caller explicitly named it.
    if reply.model and reply.model not in (call.model, call.revision):
        return False
    if call.revision and (reply.revision or reply.model) != call.revision:
        return False
    return call.effort == "default" or reply.effort is None or reply.effort == call.effort


def _expert(index: int, row: Row, identity: str, output: int) -> Expert:
    return Expert(
        f"model-{index}",
        kind="model",
        revision=digest([identity, row, output]),
        effort=1 + EFFORTS.index(row["effort"]),
        # The native router reserves each call and verification exactly once.
        # The binding reserves the variable token and monetary allowance.
        invoice={"model_calls": 1},
        checks=(_SHAPE,),
    )


def _order(row: Row, preference: str, complexity: float) -> tuple[float, ...]:
    quality = -(row["quality"] * row["reliability"])
    price = row["usd_per_million"]
    latency = row["latency_ms"]
    if preference == "latency":
        return latency, quality, price
    if preference == "quality" or preference != "economy" and complexity >= 0.5:
        return quality, price, latency
    return price, quality, latency


class _Menu:
    """Pure model and effort eligibility shared by preview and dispatch."""

    def __init__(
        self,
        catalog: Connections,
        state: Row,
        ledger: Ledger,
        monitor: RouteMonitor | None = None,
        allowed_choices: Sequence[int] | None = None,
    ):
        self._catalog = catalog
        self._connections = state["connections"]
        self._policy = policy = state["policy"]
        self._ledger = ledger
        self._monitor = monitor
        self._allowed = (
            tuple(range(len(policy["models"])))
            if allowed_choices is None
            else tuple(allowed_choices)
        )
        if not self._allowed or any(
            type(i) is not int or not 0 <= i < len(policy["models"]) for i in self._allowed
        ):
            raise PermissionError("select valid indexes in the reviewed policy")
        self.experts = tuple(
            _expert(i, m, self._connections[m["provider"]]["identity"], policy["output_tokens"])
            for i, m in enumerate(policy["models"])
        )

    def _eligible(self, provider: Provider | None, row: Row, tokens: int, typed: bool) -> str:
        entry = self._connections[row["provider"]]
        if (
            not entry["enabled"]
            or not provider
            or provider.root != entry["identity"]
            or not provider.ready
        ):
            return "unavailable"
        if provider.fixed_model is not None and row["model"] != provider.fixed_model:
            return "unsupported"
        if not typed and provider.typed_only:
            return "unsupported"
        if self._policy["preference"] == "local" and not provider.local:
            return "local only"
        if row["quality"] < self._policy["minimum_quality"]:
            return "quality floor"
        if tokens > row["context"]:
            return "context limit"
        if not provider.local and not row["usd_per_million"]:
            return "no price ceiling"
        ledger = self._ledger
        if (
            ledger.remaining_model_calls == 0
            or (ledger.remaining_tokens or 0) < tokens
            or (ledger.remaining_cost_usd or 0) < _charge(tokens, row["usd_per_million"])
        ):
            return "budget"
        return ""

    def route(
        self, role: str, tokens: int, typed: bool, features: Row
    ) -> tuple[Router, dict[str, tuple[Provider, Row]], str]:
        policy = self._policy
        pin = policy["roles"].get(role, 0 if policy["mode"] == "manual" else None)
        eligible = {}
        pool = []
        blocks = []
        for i, (expert, row) in enumerate(zip(self.experts, policy["models"], strict=True)):
            if pin is not None and i != pin:
                continue
            if i not in self._allowed:
                blocks.append("outside reviewed scope")
                continue
            provider = self._catalog.providers.get(row["provider"])
            reason = self._eligible(provider, row, tokens, typed)
            if pin is None and self._connections[row["provider"]]["health"] == "unavailable":
                reason = "unavailable"
            if reason or provider is None:
                blocks.append(reason)
                continue
            eligible[expert.root] = (provider, row)
            pool.append(expert)
        if not pool:
            if "budget" in blocks:
                raise BudgetExceeded("no eligible model fits the remaining allowance")
            raise PermissionError(
                "no eligible model for this role (" + ", ".join(sorted(set(blocks))) + ")"
            )
        if pin is None and self._monitor is not None:
            router = self._monitor.current
            if not {route.root for route in router.routes} <= eligible.keys():
                raise PermissionError("qualified policy requires unavailable or changed experts")
            if router.choose(features) != router.fallback and not policy["escalate"]:
                raise PermissionError("qualified policy requires separate fallback permission")
            return router, eligible, "qualified policy"
        preference = policy["preference"]
        pool.sort(key=lambda e: _order(eligible[e.root][1], preference, features["complexity"]))
        backup = pool[1] if len(pool) > 1 and policy["escalate"] else pool[0]
        basis = (
            "pinned role"
            if role in policy["roles"]
            else "manual"
            if pin is not None
            else preference
        )
        return Router(tuple(pool), (), pool[0].name, backup.name), eligible, basis


def _features(role: str, prompt: str, complexity: float, output: int) -> tuple[Row, int]:
    if (
        not isinstance(prompt, str)
        or not prompt.strip()
        or type(complexity) not in (int, float)
        or not 0 <= complexity <= 1
    ):
        raise ValueError("supply a prompt and complexity between zero and one")
    size = len(prompt.encode())
    features = {"role": role, "bytes": size, "complexity": complexity, "output_tokens": output}
    # One token per UTF-8 byte plus an envelope allowance. The provider
    # must independently enforce this bound and the declared rate.
    return features, size + 256 + output


def preview(catalog: Connections, state: Row, request: ReasoningRequest) -> Row:
    if not isinstance(request, ReasoningRequest):
        raise TypeError("preview_reasoning requires a ReasoningRequest")
    return preview_prompt(catalog, state, request.kind, reasoning_prompt(request), typed=True)


def preview_prompt(
    catalog: Connections,
    state: Row,
    role: str,
    prompt: str,
    *,
    typed: bool = False,
    complexity: float = 0,
) -> Row:
    """Preview a single request using the same model menu and features as dispatch."""
    if not isinstance(role, str) or role not in _ROLES or (role in REASONING_KINDS) != typed:
        raise PermissionError("select a supported role for this type of request")
    policy = state["policy"]
    if policy["mode"] == "off":
        raise PermissionError("model use is off")
    features, tokens = _features(role, prompt, complexity, policy["output_tokens"])
    menu = _Menu(
        catalog,
        state,
        Ledger(
            Budget(
                tokens=policy["tokens"], model_calls=policy["calls"], max_cost_usd=policy["max_usd"]
            )
        ),
    )
    router, eligible, basis = menu.route(role, tokens, typed, features)
    indexes = {expert.name: i for i, expert in enumerate(menu.experts)}
    selected = router.choose(features)
    return dict(
        selection=basis,
        token_ceiling=tokens,
        primary=indexes[selected],
        fallback=indexes[router.fallback]
        if router.fallback != selected and policy["calls"] > 1
        else None,
        choices=[i for i, expert in enumerate(menu.experts) if expert.root in eligible],
    )


def _operator_receipt(receipt: FrozenMap) -> FrozenMap:
    """Keep binding and usage, without persisting host aliases in learning history."""
    data = receipt.to_dict()
    data["identity_format"] = "sha256"
    for attempt in data["attempts"]:
        for field in ("requested", "reported"):
            identity = attempt[field]
            if identity is None:
                continue
            for key in ("provider", "provider_revision", "model", "revision"):
                if identity.get(key) is not None:
                    identity[key] = digest(identity[key])
            if identity.get("effort") not in EFFORTS:
                identity["effort"] = None
    return FrozenMap(data)


class Session:
    """One scoped ReasoningBackend. Host-provided outcomes stay independent."""

    def __init__(
        self,
        connections: Connections,
        ledger: Ledger,
        *,
        revision: str,
        roles: Sequence[str],
        disclosure: bool,
        before_send: Callable[[], None] | None,
        monitor: RouteMonitor | None,
        allowed_choices: Sequence[int] | None = None,
    ) -> None:
        if (
            type(disclosure) is not bool
            or not disclosure
            or isinstance(roles, str)
            or not roles
            or not set(roles) <= _ROLES
        ):
            raise PermissionError("explicit disclosure and supported roles are required")
        state = connections._pinned(revision)
        policy = state["policy"]
        if policy["mode"] == "off":
            raise PermissionError("model use is off")
        self._catalog = connections
        self._revision = revision
        self._roles = frozenset(roles)
        self._before_send = before_send
        self._monitor = monitor
        self._policy = policy
        self._investigation = ledger
        self._ledger = ledger.child(
            "reasoning-" + revision,
            Budget(
                model_calls=policy["calls"], tokens=policy["tokens"], max_cost_usd=policy["max_usd"]
            ),
        )
        self._menu = _Menu(connections, state, self._ledger, monitor, allowed_choices)
        self._receipts: list[FrozenMap] = []
        self._records: list[tuple[Request, Decision]] = []

    @property
    def receipts(self) -> tuple[Row, ...]:
        """Safe projections, without prompts, completions, hosts or exception text."""
        return tuple(row.to_dict() for row in self._receipts)

    @property
    def records(self) -> tuple[tuple[Request, Decision], ...]:
        """Private native records for host-supplied monitoring and qualification."""
        return tuple(self._records)

    @property
    def experts(self) -> tuple[Expert, ...]:
        """Expert roots to bind when learning and qualifying a policy."""
        return self._menu.experts

    def _gate(self) -> None:
        self._ledger.check()
        if self._before_send is not None:
            self._before_send()
        self._catalog._pinned(self._revision)
        self._ledger.check()

    @contextmanager
    def _capture_model_receipt(
        self, request: ReasoningRequest, receive: Callable[[FrozenMap], None]
    ) -> Iterator[None]:
        """Observe one exact call without bypassing a host's respond method."""
        token = _OBSERVING.set((self, request, receive))
        try:
            yield
        finally:
            _OBSERVING.reset(token)

    def respond(
        self,
        request: ReasoningRequest,
        *,
        complexity: float = 0,
        missing_evidence: bool = False,
        group: str = "unknown",
        cluster: str | None = None,
    ) -> ReasoningResult:
        """Return only a validated native proposal with the original lineage."""
        capture = _OBSERVING.get()
        receive = None
        if capture and capture[0] is self and capture[1] is request:
            # Consume before any host checkpoint can enter another operation.
            _OBSERVING.set(None)
            receive = capture[2]

        def parse(text: str) -> ReasoningResult:
            _read_json(text)
            return reasoning_result_from_text(request, text)

        result = self._run(
            request.kind,
            reasoning_prompt(request),
            parse,
            request,
            complexity,
            missing_evidence,
            group,
            cluster,
            receive,
        )
        return cast(ReasoningResult, result)

    def complete(
        self,
        role: str,
        prompt: str,
        *,
        validate: Callable[[str], bool],
        complexity: float = 0,
        missing_evidence: bool = False,
        group: str = "unknown",
        cluster: str | None = None,
    ) -> str:
        """Run a separate text proposal task requiring a host acceptance check."""

        if role in REASONING_KINDS:
            raise PermissionError("use respond for a structured reasoning role")
        if not callable(validate):
            raise TypeError("supply an independent acceptance check")

        def parse(text: str) -> str:
            if not text or validate(text) is not True:
                raise ValueError("unacceptable proposal")
            return text

        result = self._run(role, prompt, parse, None, complexity, missing_evidence, group, cluster)
        return cast(str, result)

    def _run(
        self,
        role: str,
        prompt: str,
        parse: Callable[[str], Any],
        request: ReasoningRequest | None,
        complexity: float,
        missing: bool,
        group: str,
        cluster: str | None,
        receive: Callable[[FrozenMap], None] | None = None,
    ) -> Any:
        if role not in self._roles or missing is not False:
            raise PermissionError("role not authorized or independent evidence missing")
        output = self._policy["output_tokens"]
        features, tokens = _features(role, prompt, complexity, output)
        self._ledger.check()
        router, eligible, basis = self._menu.route(role, tokens, request is not None, features)
        req = Request(
            request.root if request else digest([role, prompt]),
            features,
            {"prompt": digest(prompt)},
            group=group,
            cluster=cluster,
        )
        attempts: list[Row] = []
        proposed = None

        def check_policy() -> None:
            if basis == "qualified policy" and (
                self._monitor is None or self._monitor.current.root != router.root
            ):
                raise PermissionError("monitored selection changed, review the current policy")

        # A Runtime executes these attempts sequentially. The pre-dispatch
        # context and its settlement callback belong to this one request.
        settle: Callable[..., None] | None = None

        @contextmanager
        def admission(expert: Expert, account: Ledger) -> Iterator[None]:
            nonlocal settle
            try:
                if attempts:
                    self._gate()
                else:
                    self._catalog._pinned(self._revision)
                check_policy()
            except BudgetExceeded:
                raise
            except Exception:
                # A failed authorization check must never trigger a fallback.
                raise Cancelled("model authorization unavailable") from None
            cost = _charge(tokens, eligible[expert.root][1]["usd_per_million"])
            with account.reserve(tokens=tokens, cost_usd=cost) as bill:
                settle = bill.settle
                try:
                    yield
                finally:
                    settle = None

        def binding(expert: Expert, payload: FrozenMap, account: Ledger) -> Reply:
            nonlocal proposed
            if settle is None:
                raise RuntimeError("missing model reservation")
            source, row = eligible[expert.root]
            cost = _charge(tokens, row["usd_per_million"])
            call = Inference(
                source.id,
                row["model"],
                row["revision"],
                row["effort"],
                prompt,
                request,
                output,
                tokens,
                cost,
                min(30.0, account.remaining_seconds or 30.0),
            )
            log: Row = dict(
                route=expert.name,
                requested=dict(
                    provider=source.id,
                    provider_revision=source.revision,
                    model=call.model,
                    revision=call.revision or None,
                    effort=call.effort,
                ),
                priors=dict(
                    quality=row["quality"],
                    reliability=row["reliability"],
                    latency_ms=row["latency_ms"],
                    usd_per_million=row["usd_per_million"],
                ),
                reported=None,
                tokens=None,
                charged_tokens=tokens,
                charged_usd=cost,
                cost_usd=None,
                token_source="unknown",
                cost_source="unknown",
                status="interrupted",
            )
            attempts.append(log)
            try:
                reply = source.invoke(call)
                if type(reply) is not Completion:
                    raise TypeError("invalid completion")
            except BudgetExceeded:
                raise
            except _UsageConflict as conflict:
                count = max(tokens, conflict.largest)
                paid = _charge(count, row["usd_per_million"])
                log.update(status="inconsistent usage", charged_tokens=count, charged_usd=paid)
                settle(tokens=count, cost_usd=paid)
                return Reply(False)
            except Exception:
                # A failed transport may have incurred cost. Keep the full
                # reservation and stop rather than replay an ambiguous call.
                log["status"] = "unconfirmed"
                return Reply(False)
            count = (
                reply.tokens if reply.tokens is not None else max(tokens, reply.output_tokens or 0)
            )
            paid = (
                reply.cost_usd
                if reply.cost_usd is not None
                else _charge(count, row["usd_per_million"])
            )
            log.update(
                reported=dict(
                    provider=reply.provider,
                    model=reply.model,
                    revision=reply.revision,
                    effort=reply.effort,
                ),
                completion_status=reply.status,
                tokens=reply.tokens,
                output_tokens=reply.output_tokens,
                cost_usd=reply.cost_usd,
                token_source="measured" if reply.tokens is not None else "unknown",
                cost_source="measured"
                if reply.cost_usd is not None
                else "estimated"
                if reply.tokens is not None
                else "unknown",
                charged_tokens=count,
                charged_usd=paid,
                status="overrun",
            )
            settle(tokens=count, cost_usd=paid)
            if reply.output_tokens is not None and reply.output_tokens > output:
                self._investigation.cancel()
                raise BudgetExceeded("model exceeded the authorized output limit")
            log["status"] = "interrupted"
            account.check()
            if not _match(reply, call):
                log["status"] = "identity mismatch"
                return Reply(False)
            if reply.status != "completed":
                log["status"] = reply.status
                return Reply(False)
            if reply.model is None and source.source != "host":
                log["status"] = "missing identity"
                return Reply(False)
            # Reconcile already incurred work even when permission changed in
            # flight. Withhold the answer from the host's validation callback.
            try:
                self._catalog._pinned(self._revision)
                check_policy()
            except Exception:
                log["status"] = "revoked"
                return Reply(False)
            try:
                proposed = parse(reply.text)
            except (ValueError, TypeError, RecursionError):
                log["status"] = "invalid proposal"
                return Reply(None)
            except BudgetExceeded:
                raise
            except Exception:
                log["status"] = "validation error"
                return Reply(False)
            log["status"] = "proposed"
            # The decision and its monitoring record need no answer body.
            return Reply(digest(reply.text))

        runtime = Runtime(
            self._ledger,
            {k: binding for k in eligible},
            checks={
                _SHAPE: lambda payload, value, account: proposed is not None and value is not False
            },
            admission=admission,
        )
        # Refusal at the first checkpoint consumes no provider allowance.
        self._gate()
        check_policy()
        receipt: Row = dict(
            schema="librsi.model-use/v1",
            role=role,
            revision=self._revision,
            selection=basis,
            eligibility=dict(complexity=complexity, eligible=len(eligible), token_ceiling=tokens),
            policy=router.root,
            attempts=attempts,
            status="interrupted",
            usage=None,
        )
        if request is not None:
            receipt["request_root"] = request.root
        try:
            decision = runtime.run(router, req)
            receipt.update(status=decision.status, usage=decision.usage)
            if not decision.served:
                self._records.append((req, decision))
            if decision.status == "cancelled":
                raise Cancelled("model operation cancelled")
            if decision.status == "limit":
                raise BudgetExceeded("model operation exceeded its reservation")
            try:
                self._catalog._pinned(self._revision)
                check_policy()
            except Exception:
                receipt["status"] = "revoked"
                raise
            if not decision.served or proposed is None:
                raise RuntimeError("model did not produce an admissible proposal")
            # A host validator can itself revoke authority. Only publish
            # successful native observations after the final check.
            self._records.append((req, decision))
            return proposed
        finally:
            frozen = FrozenMap(receipt)
            self._receipts.append(frozen)
            if receive is not None:
                receive(_operator_receipt(frozen))
