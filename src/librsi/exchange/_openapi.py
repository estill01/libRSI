"""Publish the bounds enforced by our dependency-free wire records."""

from __future__ import annotations

from .contracts import (
    BASES,
    DESTINATION,
    FINGERPRINT,
    MAX_REPORTS,
    MAX_TIME,
    SLUG,
    STAGES,
    SYMBOL,
    TERMS,
    Row,
)
from .portable._language import LIMIT, OPS
from .portable._records import KINDS, MAX_CLAIMS, MAX_INPUTS, MAX_NODES


def _pattern(value: str) -> Row:
    return {"type": "string", "pattern": "^" + value + "$"}


def _allow_list(elements: Row) -> Row:
    return {"type": "array", "uniqueItems": True, "items": elements, "maxItems": 128}


def _graph(maximum: int, entry: Row) -> Row:
    return dict(
        type="object",
        minProperties=1,
        maxProperties=maximum,
        propertyNames=_pattern(SYMBOL),
        additionalProperties=entry,
    )


def _operation() -> Row:
    operand = dict(
        anyOf=[
            _pattern(SYMBOL),
            dict(type="integer", minimum=-LIMIT, maximum=LIMIT),
            dict(type="boolean"),
        ]
    )
    return dict(
        oneOf=[
            dict(
                type="array",
                minItems=size,
                maxItems=size,
                prefixItems=[dict(type="string", enum=names)],
                items=operand,
            )
            for size, names in ((2, ["not"]), (3, sorted(set(OPS) - {"if", "not"})), (4, ["if"]))
        ]
    )


def describe(spec: Row, *, max_request: int) -> None:
    """Document simple typed constraints. Cross-record checks still run at admission."""
    schemas = spec["components"]["schemas"]
    text = _pattern(SYMBOL)
    opaque = _pattern(FINGERPRINT)
    audience = _pattern(DESTINATION)
    instant = dict(
        type="integer",
        minimum=1,
        maximum=MAX_TIME,
        description="UTC Unix timestamp in whole seconds.",
    )
    scalar = dict(type="number", minimum=-(10**12), maximum=10**12)
    positive = {**scalar, "minimum": 0}
    count = dict(type="integer", minimum=0, maximum=10**9)
    choices = dict(type="string", enum=list(STAGES))
    terms = dict(type="string", enum=list(TERMS))
    basis = dict(
        type="string",
        enum=list(BASES),
        description="Executed on recorded or generated cases, or simulated outcomes. Contributor declaration.",
    )
    fields: dict[str, Row] = {
        "Publication": dict(
            state=dict(enum=["pending", "published"]),
            submitted_at=instant,
        ),
        "Knowledge": dict(
            schema=dict(const=1),
            version=dict(minimum=1, maximum=10**9),
            package=opaque,
            inputs=_graph(
                MAX_INPUTS,
                dict(
                    type="object",
                    additionalProperties=False,
                    properties=dict(
                        type=dict(type="string", enum=["bool", "int"]),
                        unit=dict(type="string", minLength=1, maxLength=65),
                        definition=dict(type="string", minLength=1, maxLength=256),
                    ),
                    required=["type", "unit", "definition"],
                ),
            ),
            nodes=_graph(MAX_NODES, _operation()),
            claims=dict(minItems=1, maxItems=MAX_CLAIMS),
        ),
        "Claim": dict(
            id=text,
            node=text,
            kind=dict(enum=list(KINDS)),
            statement=dict(minLength=1, maxLength=512),
        ),
        "Evidence": dict(
            basis=basis,
            cohort=opaque,
            measured_at=instant,
            groups=count,
            failures=count,
            breaches=dict(type="integer", minimum=0, maximum=2 * 10**9),
            gain={
                **scalar,
                "description": "Mean paired gain. Positive always favors the proposed method.",
            },
            uncertainty={**positive, "description": "Additional absolute error in metric units."},
            cost={**positive, "description": "Total development study spend in USD."},
            extra_cost={**scalar, "description": "Change in operating USD per use."},
            latency_ms={**scalar, "description": "Change in mean latency per use in milliseconds."},
        ),
        "Workload": dict(
            family=text,
            metric=text,
            baseline=text,
            definition=opaque,
            unit=dict(minLength=1, maxLength=32),
            direction=dict(enum=["maximize", "minimize"]),
            minimum=scalar,
            maximum=scalar,
            dependencies=dict(
                type="object",
                minProperties=1,
                maxProperties=24,
                propertyNames=text,
                additionalProperties=text,
            ),
            features=dict(
                type="object",
                maxProperties=24,
                propertyNames=text,
                additionalProperties=dict(anyOf=[text, scalar, dict(type="boolean")]),
                description="Public pre-decision context only. Exclude protected and outcome fields.",
            ),
        ),
        "Package": dict(
            schema=dict(const=1),
            destination=audience,
            method=text,
            stage=choices,
            name=_pattern(SLUG),
            version=dict(minimum=1, maximum=10**9),
            title=dict(minLength=1, maxLength=96),
            summary=dict(minLength=1, maxLength=768),
            limitations=dict(minLength=1, maxLength=512),
            terms=terms,
            expires_at=instant,
        ),
        "Profile": dict(
            stage=choices,
            methods=_allow_list(text),
            publishers=_allow_list(_pattern(SLUG)),
            terms=_allow_list(terms),
            bases=_allow_list(basis),
            uses=dict(minimum=1, maximum=10**12),
            min_groups=dict(minimum=1, maximum=10**9),
            min_replications=dict(
                minimum=0,
                maximum=MAX_REPORTS,
                description="Minimum reports from distinct organizations outside the publisher.",
            ),
            max_age_days=dict(minimum=1, maximum=3650),
            trial_cost=positive,
            min_gain=positive,
            value_per_unit=positive,
            max_extra_cost=scalar,
            max_latency_ms=scalar,
        ),
    }
    for kind, properties in fields.items():
        schema = schemas[kind]
        schema["additionalProperties"] = False
        for name, extra in properties.items():
            original = schema["properties"][name]
            if "$ref" in original:
                original.clear()
            original.update(extra)
    pin = dict(
        name="X-LibRSI-Destination",
        schema=audience,
        required=False,
        description="Pin the expected registry as exchange.<visibility>.<id>.",
        **{"in": "header"},
    )
    for path, methods in spec["paths"].items():
        for operation in methods.values():
            params = operation.setdefault("parameters", [])
            for param in params:
                name = param["name"]
                if name == "limit":
                    maximum = (
                        12
                        if path == "/v1/evidence"
                        else 100
                        if path.startswith("/v1/versions/")
                        else 48
                    )
                    param["schema"].update(minimum=1, maximum=maximum)
                elif name == "view":
                    param["schema"].update(enum=["published", "mine", "pending"])
                elif name == "q":
                    param["schema"].update(maxLength=120)
                elif name in ("root", "pin", "expected_root"):
                    param["schema"].update(opaque)
                elif name in ("name", "publisher", "family"):
                    pattern = SYMBOL if name == "family" else SLUG
                    param["schema"].update(
                        _pattern(pattern if param["required"] else f"({pattern})?")
                    )
            params.append(pin)
            if "requestBody" in operation:
                request = operation["requestBody"]
                request["description"] = (
                    f"Uncompressed UTF-8 JSON, maximum {max_request} bytes. Fields must be unique."
                )
                body = request["content"]["application/json"]["schema"]["properties"]
                if "disclose" in body:
                    body["disclose"].update(
                        const=True,
                        description="Affirm rights to distribute this material to this audience.",
                    )
                if "reason" in body:
                    body["reason"].update(minLength=1, maxLength=256)
                if "actor" in body:
                    body["actor"].update(_pattern(SLUG))
