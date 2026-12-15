"""Two local catalog choices for browser protocol checks. Never calls a service."""

from librsi.providers.connections import Completion, Inference, Provider


def answer(call: Inference) -> Completion:
    return Completion(
        '{"content":{"summary":"broaden-cases","observations":["model-only-text"],'
        '"open_questions":[]}}',
        provider=call.provider,
        model=call.model,
        effort=call.effort,
        revision=call.model + "-1",
        tokens=42 if call.model != "unknown" else None,
        cost_usd=0 if call.model == "alpha" else None,
    )


def register() -> Provider:
    return Provider(
        "fixture",
        "Local fixture",
        answer,
        lambda: ["alpha", "beta", "unknown"],
        local=True,
        efforts=("default", "low", "high"),
    )
