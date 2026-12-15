"""Optional tokenizer or one local GGUF completion behind the study's Provider."""

from __future__ import annotations

import hashlib
import json
import sys
import time
from contextlib import closing
from pathlib import Path

MODEL = "qwen3-0.6b-q4_k_m"
SHA256 = "ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a"
VERSION = "0.3.38"
CONTEXT = 8192
OUTPUT = 320
SEED = 1701
THREADS = 3
# The family fixes only whether the boost is zero. All admissible counts
# and all three directions remain possible. No measured winner is supplied.
GRAMMAR = r"""root ::= "{\"content\":{\"hypotheses\":[" start [2-9] ",\"boost\":0" end "," start [1-9] ",\"boost\":" [1-9] end "]}}"
start ::= "{\"statement\":\"" [A-Za-z] [a-zA-Z0-9 .,+-]{0,47} "\",\"causal_model\":{\"configuration\":{\"base\":"
end ::= "}},\"predictions\":[{\"loss\":\"" ("decrease" | "unchanged" | "increase") "\"}],\"confidence\":" ("0." [0-9] | "1.0") "}"
"""


def chatml(prompt):
    return (
        "<|im_start|>user\n" + prompt + "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
    )


def tokenize_only(api, path, prompt):
    """Exercise the grammar with synthetic tokens. No inference context or weights."""
    from llama_cpp._internals import LlamaModel

    params = api.llama_model_default_params()
    params.vocab_only = True
    model = LlamaModel(path_model=str(path), params=params, verbose=False)
    try:
        tokens = model.tokenize(prompt.encode(), add_bos=False, special=True)
        sampler = api.llama_sampler_init_grammar(model.vocab, GRAMMAR.encode(), b"root")
        if not sampler:
            raise ValueError("Grammar unavailable")
        try:
            # Extreme counts are intentional syntax fixtures, never prompt examples.
            sample = json.dumps(
                {
                    "content": {
                        "hypotheses": [
                            dict(
                                statement="Test",
                                causal_model=dict(configuration=dict(base=b, boost=k)),
                                predictions=[{"loss": "increase"}],
                                confidence=0.1,
                            )
                            for b, k in ((9, 0), (1, 9))
                        ]
                    }
                },
                separators=(",", ":"),
            )
            trial = model.tokenize(sample.encode(), add_bos=False, special=False)
            for token in [*trial, model.token_eos()]:
                api.llama_sampler_accept(sampler, token)
        finally:
            api.llama_sampler_free(sampler)
        return dict(prompt_tokens=len(tokens), fixture_tokens=len(trial), calls=0)
    finally:
        model.close()


def run(mode, path, request):
    import resource

    with path.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != SHA256:
            raise ValueError("Unexpected model")
    import llama_cpp as api

    if api.__version__ != VERSION:
        raise ValueError("Unexpected inference library")
    prompt = chatml(request["prompt"])
    ceiling = len(request["prompt"].encode()) + 256 + OUTPUT
    if ceiling > CONTEXT or request["ceiling"] != ceiling:
        raise ValueError("Invalid input allowance")
    if mode == "tokenize":
        return tokenize_only(api, path, prompt)
    if mode != "send" or request["permit"] != hashlib.sha256(prompt.encode()).hexdigest():
        raise PermissionError("Unbound model use")
    with closing(
        api.Llama(
            model_path=str(path),
            n_ctx=CONTEXT,
            n_threads=THREADS,
            n_threads_batch=THREADS,
            seed=SEED,
            n_gpu_layers=0,
            verbose=False,
        )
    ) as model:
        ids = model.tokenize(prompt.encode(), add_bos=False, special=True)
        if len(ids) + OUTPUT > ceiling:
            raise ValueError("Prompt exceeds reservation")
        start = time.monotonic_ns()
        response = model.create_completion(
            ids,
            temperature=0,
            seed=SEED,
            max_tokens=OUTPUT,
            stop=["<|im_end|>"],
            grammar=api.LlamaGrammar.from_string(GRAMMAR, verbose=False),
        )
        elapsed = time.monotonic_ns() - start
        (answer,) = response["choices"]
        usage = response["usage"]
        if (
            usage["prompt_tokens"] != len(ids)
            or usage["total_tokens"] != len(ids) + usage["completion_tokens"]
        ):
            raise ValueError("Mismatched worker counts")
    return dict(
        model=MODEL,
        revision=SHA256,
        text=answer["text"],
        reason=answer["finish_reason"],
        usage=usage,
        inference_elapsed_ns=elapsed,
        worker_cpu_ns=time.process_time_ns(),
        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    mode, filename = sys.argv[1:]
    print(json.dumps(run(mode, Path(filename), json.load(sys.stdin)), allow_nan=False))
