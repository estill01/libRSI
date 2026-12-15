"""One local dispatch exercise, with transport fixtures only. No model or server."""

import json
from pathlib import Path

import pytest

from docs.implementation.operations.generation import typed_study as study
from docs.implementation.operations.generation import typed_worker as worker
from librsi import LocalLearningStore
from librsi.providers.connections import Completion


def proposal(*counts):
    return json.dumps(
        {
            "content": {
                "hypotheses": [
                    dict(
                        statement="fixture-private",
                        causal_model=dict(configuration=dict(base=base, boost=boost)),
                        predictions=[{"loss": "decrease"}],
                        confidence=0.4,
                    )
                    for base, boost in counts
                ]
            }
        },
        separators=(",", ":"),
    )


def fixture(answer, **options):
    return Completion(
        answer, model=worker.MODEL, revision=worker.SHA256, tokens=150, output_tokens=75, **options
    )


def test_no_provider_or_unbound_dispatch(tmp_path):
    sent: list = []

    def deny(call):
        sent.append(call)
        raise AssertionError("Unapproved provider call")

    first = study.Study(tmp_path / "preview", deny)
    second = study.Study(tmp_path / "review", deny)
    assert first.identity == second.identity
    assert first.plan["limits"]["adapter_calls"] == 36
    assert first.ceiling == len(first.prompt.encode()) + 256 + worker.OUTPUT <= worker.CONTEXT
    assert first.plan["calls"] == 1 and first.plan["max_usd"] == 0
    assert not any(tag in first.prompt for tag in ("shadow-", "verification-", "empirical-v1"))
    assert [r["case"]["demand"] for r in first.arm.request.context["feedback"]] == [2, 4, 6, 8]
    for expect, grant in ((first.identity, False), ("different", True)):
        with pytest.raises(PermissionError):
            first.run_model(expect=expect, authorize=grant)
    assert not sent and not (first.path / "intent").exists()
    with pytest.raises(FileExistsError):
        study.Study(first.path, deny)


@pytest.mark.slow
def test_valid_pair_scores_both_alternatives_rechecks_cost_and_replays_without_new_work(tmp_path):
    calls = []

    def send(call):
        calls.append(call)
        return fixture(proposal((5, 0), (3, 4)))

    first = study.Study(tmp_path / "study", send)
    data = first.compare(expect=first.identity, authorize=True)
    model, direct = data["model"], data["direct"]
    assert len(calls) == 1 and calls[0].request == first.arm.request
    assert not data["deployed"] and "fixture-private" not in json.dumps(data)
    assert model["feedback_root"] == direct["feedback_root"]
    assert model["replay_new_sends"] == 0 and model["replay_new_evaluations"] == 0
    (receipt,) = model["receipts"]
    (route,) = receipt["attempts"]
    assert receipt["request_root"] == model["request_root"] and route["status"] == "proposed"
    assert route["tokens"] == 150 and receipt["usage"]["tokens"] == 150
    assert route["output_tokens"] == 75 and route["charged_usd"] == 0
    assert [p["configuration"] for p in model["proposals"]] == [
        dict(base=5, boost=0),
        dict(base=3, boost=4),
    ]
    assert [p["configuration"] for p in direct["proposals"]] == [
        dict(base=6, boost=0),
        dict(base=4, boost=4),
    ]
    assert [x["mean"] for x in model["training"]] == [8, 3, 1.5]
    assert [x["mean"] for x in direct["training"]] == [8, 2.5, 1]
    assert model["source"] == "offline-fixture"
    assert model["decision"] == "rolled-back" and model["verification"] == "rejected"
    assert model["rollback"] and model["active_simulation"] == study.BASE
    assert model["external"] == data["unchanged"] and not data["model_advantage"]
    assert model["gate_criteria"][-1]["effect_lower"] == pytest.approx(0.02958579004934)
    assert direct["decision"] == direct["verification"] == "verified"
    assert not direct["rollback"] and direct["active_simulation"] == dict(base=4, boost=4)
    assert data["comparison"]["ordinary"]["saved_vs_direct"] < 0
    for arm in (model, direct):
        assert arm["review"] == "accepted" and arm["review_calls"] == 1
        assert [x["stage"] for x in arm["gate_criteria"]] == [
            "training",
            "training",
            "historical",
            "forward-shadow",
            "verification",
        ]
        assert arm["gate_criteria"][-1]["candidate_root"] == arm["proposals"][1]["root"]
        assert arm["adapter_calls"] == 36 and arm["development"] == 4
        assert arm["proposals"][1]["external"]["ordinary"]["raw_overflows"] > 0
        assert arm["external"]["ordinary"]["guard_violations"] == 0
        assert arm["external_batches"] == 180
    with pytest.raises(FileExistsError):
        first.run_model(expect=first.identity, authorize=True)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "failure", ["structure", "values", "repeat", "refused", "truncated", "transport"]
)
def test_failed_send_or_rejected_payload_retains_charge_and_stops(tmp_path, failure):
    calls = []

    def send(call):
        calls.append(call)
        if failure == "transport":
            raise TimeoutError("fixture-private")
        return {
            "structure": fixture("fixture-private"),
            "repeat": fixture(proposal((3, 0), (3, 0))),
            "values": fixture(proposal((0, 0), (3, 2))),
            "refused": fixture("", status="refused"),
            "truncated": fixture('{"content":', status="incomplete"),
        }[failure]

    first = study.Study(tmp_path / "study", send)
    result = first.run_model(expect=first.identity, authorize=True)
    assert result["decision"] == "failed" and not result["proposals"]
    assert result["adapter_calls"] == 0 and not result["training"] and not result["gate_criteria"]
    assert result["active_simulation"] == study.BASE and not result["review_calls"]
    (receipt,) = result["receipts"]
    assert receipt["usage"]["tokens"] == (first.ceiling if failure == "transport" else 150)
    assert len(calls) == 1 and receipt["usage"]["model_calls"] == 1
    assert "fixture-private" not in json.dumps(result)
    with pytest.raises(FileExistsError):
        first.run_model(expect=first.identity, authorize=True)
    assert len(calls) == 1


def test_keyboard_interrupt_leaves_durable_intent_and_no_resend(tmp_path: Path):
    calls = []

    def stop(call):
        calls.append(call)
        raise KeyboardInterrupt

    first = study.Study(tmp_path / "study", stop)
    with pytest.raises(KeyboardInterrupt):
        first.run_model(expect=first.identity, authorize=True)
    with pytest.raises(FileExistsError):
        first.run_model(expect=first.identity, authorize=True)
    assert (first.path / "intent").read_text() == first.identity and len(calls) == 1
    with LocalLearningStore(first.path / "model", profile_id=study.PROFILE) as store:
        assert dict(store.active.state) == study.BASE
        assert store.pending_pass == study.PASS


def test_host_guard_independent_enumeration_and_change_in_demand_signal():
    assert study.independent(study.BASE)["ordinary"] == dict(
        batches=30, raw_overflows=0, guard_violations=0, missed=120, idle=0, loss=240
    )
    high = study.independent(dict(base=9, boost=9))
    assert high["ordinary"]["raw_overflows"] == 25
    assert high["shifted"]["guard_violations"] == 0
    controlled = study.independent(dict(base=4, boost=4))
    assert controlled["ordinary"]["loss"] < controlled["shifted"]["loss"]


def test_optional_worker_contract_without_loading_a_model(tmp_path, monkeypatch):
    """The optional 0.3.38 binding exposes close(), without context-manager methods."""
    import sys
    from types import SimpleNamespace

    used = []

    class FakeModel:
        def __init__(self, **options):
            assert options["n_ctx"] == 8192 and options["n_gpu_layers"] == 0

        def tokenize(self, text, *, add_bos, special):
            assert text == worker.chatml("synthetic").encode() and special and not add_bos
            return [7, 8]

        def create_completion(self, ids, **options):
            used.append(ids)
            assert options["temperature"] == 0 and options["max_tokens"] == 320
            assert options["grammar"] == worker.GRAMMAR
            return dict(
                choices=[dict(text="test", finish_reason="stop")],
                usage=dict(prompt_tokens=2, completion_tokens=1, total_tokens=3),
            )

        def close(self):
            used.append("closed")

    model = tmp_path / "fixture.bin"
    model.write_text("synthetic")
    monkeypatch.setattr(worker, "SHA256", study.sha("synthetic"))
    monkeypatch.setitem(
        sys.modules,
        "llama_cpp",
        SimpleNamespace(
            __version__=worker.VERSION,
            Llama=FakeModel,
            LlamaGrammar=SimpleNamespace(from_string=lambda text, verbose: text),
        ),
    )
    options = dict(prompt="synthetic", ceiling=9 + 256 + worker.OUTPUT, permit="denied")
    with pytest.raises(PermissionError):
        worker.run("send", model, options)
    assert not used
    options["permit"] = study.sha(worker.chatml("synthetic"))
    result = worker.run("send", model, options)
    assert used == [[7, 8], "closed"] and result["usage"]["total_tokens"] == 3
