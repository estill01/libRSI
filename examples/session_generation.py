"""Compare a metered candidate-generation call with a direct routing heuristic.

Run as `python -m examples.session_generation --directory /tmp/route-study`.
The built-in provider is deterministic and local. Its token and dollar values
are simulated invoices. No model service, live tickets or deployment is used.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from examples.session_support import registration as support
from examples.session_support import route
from librsi.identity import canonical_json, digest
from librsi.providers.connections import Completion, Connections, Inference, Provider
from librsi.resources import Ledger
from librsi.sessions import Criterion, Goal, Host, Policy, Request, Sessions, UncertainCharge

_ROLE = "candidate-generation"
_FIXTURE = "routing-fixture"
_INSTRUCTION = (
    "Choose the smallest dictionary depth with the most routed development messages. "
    "Return only the depth as a decimal integer. Each row is [depth, routed count]."
)


def _fixture(call: Inference) -> Completion:
    # A transparent protocol fixture. Hosts can instead register a reviewed
    # provider with the same text contract and separate disclosure authority.
    pairs = json.loads(call.prompt.split("\n")[-1])
    chosen = min(pairs, key=lambda pair: (-pair[1], pair[0]))
    return Completion(
        str(chosen[0]), provider=call.provider, model=call.model, tokens=128, cost_usd=0.000128
    )


def local_fixture(
    directory: Path, *, invoke: Callable[[Inference], Completion] = _fixture
) -> tuple[Connections, str]:
    """Explicit fixture setup, separate from planning. Never enable a different provider."""
    source = Provider(_FIXTURE, "Local routing fixture", invoke, local=True)
    book = Connections(directory / "fixture.sqlite", providers={source.id: source})
    view = book.view()
    if not view["connections"]:
        added = book.update(dict(action="add", provider=source.id, revision=view["revision"]))
        view = book.update(
            dict(
                action="configure",
                revision=added["revision"],
                policy=dict(
                    mode="manual",
                    models=[dict(provider=source.id, model="counts-v1", usd_per_million=1)],
                    tokens=4096,
                    output_tokens=16,
                    calls=1,
                    max_usd=0.01,
                ),
            )
        )
    models = view["policy"]["models"]
    if len(models) != 1 or models[0]["provider"] != _FIXTURE:
        raise PermissionError("this demonstration requires its own local fixture catalog")
    return book, view["revision"]


def registration(
    *,
    connections: Connections | None = None,
    revision: str | None = None,
    disclosure: bool = False,
    before_send: Callable[[], None] | None = None,
    instruction: str | None = None,
) -> Host:
    """Use one bounded preparation action. Any alternate instruction is host-owned.

    The default appends JSON pairs. An explicit {scores} in the instruction
    positions a two-column table of the same aggregate data instead.
    """
    if (connections is None) != (revision is None):
        raise ValueError("supply a provider catalog and its reviewed revision together")
    if instruction is not None and (
        connections is None
        or not isinstance(instruction, str)
        or not instruction.strip()
        or instruction.count("{scores}") > 1
    ):
        raise ValueError("an alternate instruction needs text and a provider registration")
    base = support(accuracy=True)
    version = digest([base.version, "generation-v1", revision, disclosure])
    if instruction is not None:
        # Existing profiles retain their original binding. A change of instruction
        # always requires a new review, including with the same model and policy.
        version = digest([version, instruction])
    depths = tuple(point["dictionary_depth"] for point in base.candidates)
    cases = base.cohorts.development.cases
    units = len(cases) * len(depths)
    quote: dict[str, float] = {"compute_units": units}
    if connections is not None:
        quote.update(model_calls=1, tokens=4096, dollars=0.01, compute_units=units + 2)

    def prepare(*, ledger: Ledger) -> dict[str, Any]:
        # Count coverage, without labels or held-out tickets. Accuracy remains
        # unknown until the host evaluator runs on independent panels.
        ledger.charge(compute_units=units)
        pairs = [
            (depth, sum(route(row.payload["message"], depth) is not None for row in cases))
            for depth in depths
        ]
        if connections is None:
            depth = max(pairs, key=lambda pair: pair[1])[0]
            notes = "Direct control picked the shallowest depth with maximum coverage."
        else:
            assert revision is not None
            if instruction and "{scores}" in instruction:
                table = "\n".join(f"{depth} {count}" for depth, count in pairs)
                prompt = instruction.replace("{scores}", table)
            else:
                prompt = (instruction or _INSTRUCTION) + "\n" + canonical_json(pairs)
            preview = connections.preview_completion(_ROLE, prompt, revision=revision)
            session = connections.session(
                ledger,
                revision=revision,
                roles=(_ROLE,),
                allowed_choices=preview["choices"],
                disclosure=disclosure,
                before_send=before_send,
            )
            allowed = {str(n) for n in depths}

            def missing_invoice() -> bool:
                return any(
                    "unknown" in (row["token_source"], row["cost_source"])
                    for receipt in session.receipts
                    for row in receipt["attempts"]
                )

            try:
                text = session.complete(_ROLE, prompt, validate=allowed.__contains__)
            except Exception:
                if missing_invoice():
                    raise UncertainCharge("unconfirmed candidate-generation send") from None
                raise
            if missing_invoice():
                raise UncertainCharge("incomplete candidate-generation invoice")
            (receipt,) = session.receipts
            (attempt,) = receipt["attempts"]
            depth = int(text)
            source = (
                "Simulated provider" if attempt["requested"]["provider"] == _FIXTURE else "Provider"
            )
            notes = (
                f"{source} chose depth {depth} using aggregate coverage. "
                f"Tokens {attempt['charged_tokens']} ({attempt['token_source']}). "
                f"USD {attempt['charged_usd']} ({attempt['cost_source']}). "
                f"Routing policy {receipt['policy']}."
            )
        return {"candidates": [{"dictionary_depth": depth}], "notes": notes}

    return replace(
        base,
        version=version,
        goal=Goal((Criterion(base.metrics["accuracy"], kind="relative", target=0.10),)),
        policy=Policy(),
        candidates=(),
        prepare=prepare,
        preparation_meter="ledger",
        costs={**base.costs, "preparation": quote},
        caps={**base.caps, "compute_units": units + 2, "model_calls": 1, "tokens": 4096},
    )


def demonstrate(directory: Path) -> dict[str, Any]:
    """Compare the same simulated population and objective under separate budgets."""
    book, revision = local_fixture(directory)
    result = {}
    for key, host in (
        ("direct", registration()),
        ("provider", registration(connections=book, revision=revision, disclosure=True)),
    ):
        with Sessions(directory / key, host) as sessions:
            plan = sessions.plan(Request())
            result[key] = sessions.start(key, Request(expected_plan=plan["root"]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    results = demonstrate(parser.parse_args().directory)
    print("Finite support simulator with a deterministic provider and simulated USD.")
    for name, report in results.items():
        print(name, report["preparation"])
        print("Active", report["active"], "recommended", report["recommended"])
        print("Spent", report["spent"])
        if report["audit"]:
            score = report["audit"]["metrics"]["accuracy"]
            print("Audited accuracy", score["baseline"], "to", score["candidate"], "n", score["n"])
