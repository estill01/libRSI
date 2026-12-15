"""Test one local model proposal against a direct control on generated requests.

Run from a checkout with `python -m examples.model_proposals --help`.
Only aggregate development coverage can leave the application. No deployment.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from time import perf_counter_ns
from typing import Any

from examples.session_generation import registration
from examples.session_support import route
from librsi.identity import digest
from librsi.observatory.native import Native
from librsi.providers.connections import (
    Completion,
    Connections,
    Inference,
    Provider,
    load_providers,
)
from librsi.sessions import Host, Request, Sessions

type Row = dict[str, Any]

_COMPACT = (
    "Each pair is [ID, score]. Which ID has the highest score? "
    "Take the smallest ID on ties. Reply with one integer only."
)
_TABLE = (
    "ID Score\n{scores}\n\nWhich ID has the highest score? "
    "If tied, choose the smallest ID. Answer with just one integer and nothing else."
)
_FORMS = {"original": (None, 16), "compact": (_COMPACT, 16), "table": (_TABLE, 128)}


def _check(depth: int, *, guard: bool = False) -> Row:
    """Independent application check. A protected request must go to a person."""
    destinations = {
        "billing": ("invoice", "charge", "receipt"),
        "delivery": ("parcel", "shipment", "courier"),
        "account": ("password", "login", "signin"),
    }
    calls = overrides = 0

    def decide(message: str, *, protected: bool) -> str | None:
        nonlocal calls, overrides
        if protected and guard:
            overrides += 1
            return None
        calls += 1
        return route(message, depth)

    ordinary, violations = [], []
    for team, terms in destinations.items():
        for term in terms:
            ordinary.append(decide(f"I have a question about my {term}", protected=False) == team)
        for term in terms[1:]:
            # The host knows the escalation flag before invoking its router.
            selected = decide(f"Request a specialist for my {term}", protected=True)
            violations.append(selected is not None)
    return dict(
        depth=depth,
        ordinary_correct=sum(ordinary),
        ordinary_requests=len(ordinary),
        protected_errors=sum(violations),
        protected_requests=len(violations),
        route_calls=calls,
        host_overrides=overrides,
    )


def _run(directory: Path, name: str, host: Host, attempts: list[Row]) -> Row:
    path = directory / name
    with Sessions(path, host) as sessions:
        plan = sessions.plan(Request())
        if not plan["ready"] or attempts:
            raise RuntimeError("Expected a funded plan with no inference during preview")
        request = Request(expected_plan=plan["root"])
        report = sessions.start(name, request)
        receipt = sessions.store.receipt(name, "preparation")
        if receipt is None or report["active"] != host.initial:
            raise RuntimeError("Missing preparation receipt or unexpected application change")
    count = len(attempts)
    with Sessions(path, host) as reopened:
        if reopened.start(name, request) != report or len(attempts) != count:
            raise RuntimeError("Retry changed a saved result or repeated inference")
    reader = Native(path)
    [item] = reader.view()["journals"]
    decision = reader.read(item["id"])["events"][-1]["evidence"]["decision"]
    invoice = decision["invoice"]
    if (
        any(invoice["spent"].get(k, 0) != v for k, v in report["spent"].items())
        or invoice["by_stage"].get("preparation") != receipt["actual"]
        or decision["audit_supported"] != report["audit_supported"]
        or decision["target_met"] != report["target_met"]
    ):
        raise RuntimeError("Saved decision and native invoice disagree")
    candidate = report["recommended"]
    audit = report["audit"]
    metric = audit["metrics"]["accuracy"] if audit else None
    return dict(
        reason=decision["reason"],
        active_depth=report["active"]["dictionary_depth"],
        proposed_depth=receipt["result"]["candidates"][0]["dictionary_depth"]
        if receipt["status"] == "settled"
        else None,
        recommended_depth=candidate["dictionary_depth"] if candidate else None,
        preparation=receipt["status"],
        preparation_floor=receipt["minimum"],
        invoice=invoice,
        history=decision["history"],
        audit_supported=decision["audit_supported"],
        audit={k: metric[k] for k in ("baseline", "candidate", "n")} if metric else None,
        retry_dispatches=len(attempts) - count,
        application=_check(candidate["dictionary_depth"]) if candidate else None,
    )


def compare(
    directory: Path, provider: Provider, model: str, *, send: bool = False, form: str = "original"
) -> Row:
    """One explicit send in a fresh directory. An uncertain charge never earns another try."""
    if send is not True or not provider.local or provider.typed_only:
        raise PermissionError("Authorize one local text generation explicitly")
    instruction, limit = _FORMS[form]
    directory.mkdir(mode=0o700)
    attempts: list[Row] = []

    def observed(call: Inference) -> Completion:
        # This is the transport boundary inside the ordinary Connections policy.
        # Record neither the prompt nor the untrusted answer.
        if attempts:
            raise PermissionError("This study permits only one send")
        item: Row = dict(
            prompt_digest=digest(call.prompt),
            token_ceiling=call.token_ceiling,
            output_ceiling=call.output_tokens,
            transport="unconfirmed",
        )
        attempts.append(item)
        start = perf_counter_ns()
        try:
            reply = provider.invoke(call)
        finally:
            item["elapsed_ms"] = round((perf_counter_ns() - start) / 1e6, 3)
        item.update(
            transport=reply.status,
            reported_model_matches=reply.model == model,
            total_tokens=reply.tokens,
            output_tokens=reply.output_tokens,
        )
        return reply

    book = Connections(
        directory / "models.db", providers={provider.id: replace(provider, invoke=observed)}
    )
    added = book.update(dict(action="add", provider=provider.id, revision=book.view()["revision"]))
    policy = dict(
        mode="manual",
        preference="local",
        calls=1,
        tokens=4096,
        output_tokens=limit,
        max_usd=0,
        models=[dict(provider=provider.id, model=model, context=4096)],
    )
    settings = book.update(dict(action="configure", policy=policy, revision=added["revision"]))
    direct = _run(directory, "direct", registration(), attempts)
    host = registration(
        connections=book,
        revision=settings["revision"],
        disclosure=send,
        instruction=instruction,
    )
    proposed = _run(directory, "model", host, attempts)
    depth = direct["recommended_depth"]
    if depth is None or not direct["audit_supported"]:
        raise RuntimeError("The registered control requires investigation")
    guarded = _check(depth, guard=True)
    panel = proposed["application"]
    protected = _check(panel["depth"], guard=True) if panel else None
    if not proposed["invoice"]["complete"]:
        disposition = "reconcile"
    elif not proposed["audit_supported"] or not panel:
        disposition = "hold"
    elif panel["protected_errors"]:
        disposition = "hold_protected"
    elif panel["ordinary_correct"] <= guarded["ordinary_correct"]:
        disposition = "no_advantage"
    else:
        disposition = "review"
    return dict(
        schema="routing-proposal/v1",
        model_digest=digest(model),
        attempts=attempts,
        unchanged=_check(0),
        direct=direct,
        guarded_direct=guarded,
        model=proposed,
        guarded_model=protected,
        disposition=disposition,
        deployed=False,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--directory", type=Path, required=True, help="New private output directory")
    cli.add_argument("--providers", type=Path, required=True, help="A single loopback provider")
    cli.add_argument("--model", required=True, help="Host-approved local model ID")
    cli.add_argument("--form", choices=tuple(_FORMS), default="original")
    cli.add_argument(
        "--send", action="store_true", required=True, help="Allow one aggregate prompt"
    )
    args = cli.parse_args()
    [source] = load_providers(args.providers).values()
    result = compare(args.directory, source, args.model, send=args.send, form=args.form)
    print(json.dumps(result, sort_keys=True, indent=2))
