"""Reconstruct the local experiment with offline transport fixtures. Never load a model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from examples.model_proposals import compare
from examples.session_generation import local_fixture, registration
from examples.session_support import registration as support
from librsi.identity import digest
from librsi.observatory.native import Native
from librsi.providers.connections import Completion, Inference, Provider
from librsi.sessions import Request, Sessions

_EVIDENCE = Path(__file__).parents[1] / "docs/implementation/operations/generation"


@pytest.mark.parametrize(
    ("form", "status", "total", "output"),
    [
        ("original", "incomplete", 122, 16),
        ("compact", "incomplete", 120, 16),
        ("table", "completed", 222, 120),
    ],
)
def test_failure_receipt_reconstruction(tmp_path, form, status, total, output):
    calls = []

    def invoke(call: Inference) -> Completion:
        calls.append(call)
        return Completion(
            "private invalid text",
            model=call.model,
            status=status,
            tokens=total,
            output_tokens=output,
        )

    source = Provider("offline", "Fixture", invoke, local=True)
    result = compare(tmp_path / "study", source, "qwen3-0.6b-q4_k_m", form=form, send=True)
    [sent] = calls
    assert sent.request is None and sent.token_ceiling <= 4096
    for secret in ("Please help", "specialist", "audit-", "verify-", "trial-", "accuracy"):
        assert secret not in sent.prompt
    assert "private invalid" not in json.dumps(result)
    assert result["model"]["history"] == [] and result["model"]["audit"] is None
    assert result["disposition"] == "hold" and not result["deployed"]
    saved = json.loads((_EVIDENCE / (form + ".json")).read_text())
    assert saved["attempts"][0].pop("elapsed_ms") > 0
    result["attempts"][0].pop("elapsed_ms")
    assert result == saved  # Invoices, prompts, counts and gates, not the LLM's text.


@pytest.mark.parametrize(("answer", "score", "errors"), [("2", 0.9, 6), ("1", 0.88, 3)])
def test_accepted_answer_runs_independent_checks_and_keeps_the_operational_veto(
    tmp_path, answer, score, errors
):
    def valid(call: Inference) -> Completion:
        return Completion(answer, model=call.model, tokens=31, output_tokens=1)

    directory = tmp_path / "app"
    result = compare(directory, Provider("fixture", "Bound", valid, local=True), "local", send=True)
    arm = result["model"]
    assert arm["proposed_depth"] == arm["recommended_depth"] == int(answer)
    assert arm["retry_dispatches"] == 0 and arm["audit_supported"] and arm["active_depth"] == 0
    assert arm["audit"] == dict(baseline=0.8, candidate=score, n=50)
    assert arm["application"]["protected_errors"] == errors
    assert result["guarded_model"]["protected_errors"] == 0
    assert (
        result["guarded_model"]["ordinary_correct"] <= result["guarded_direct"]["ordinary_correct"]
    )
    assert result["disposition"] == "hold_protected" and not result["deployed"]
    reader = Native(directory / "model")
    [session] = reader.view()["journals"]
    decision = reader.read(session["id"])["events"][-1]["evidence"]["decision"]
    assert decision["selected"]["origin"] == "preparation"
    assert decision["invoice"]["spent"] == dict(
        tokens=31, model_calls=1, compute_units=602, dollars=13
    )


def test_permission_and_unconfirmed_send_do_not_allow_a_second_inference(tmp_path):
    calls = []

    def unknown(call: Inference) -> Completion:
        calls.append(call)
        raise TimeoutError("private")

    path = tmp_path / "app"
    source = Provider("fixture", "Offline", unknown, local=True)
    with pytest.raises(PermissionError):
        compare(path, source, "local")
    with pytest.raises(PermissionError):
        compare(path, Provider("outside", "Other", unknown), "other", send=True)
    assert not path.exists() and not calls
    result = compare(path, source, "local", send=True)
    assert result["disposition"] == "reconcile" and len(calls) == 1
    assert result["model"]["preparation_floor"]["tokens"] == calls[0].token_ceiling
    assert result["model"]["invoice"]["pending"] == 1
    assert result["model"]["application"] is None and "private" not in json.dumps(result)
    with pytest.raises(FileExistsError):
        compare(path, source, "local", send=True)
    assert len(calls) == 1


def test_custom_instruction_requires_a_new_plan_but_default_keeps_its_binding(tmp_path):
    sent = []

    def complete(call: Inference) -> Completion:
        sent.append(call)
        return Completion("2", model=call.model, tokens=12)

    book, revision = local_fixture(tmp_path, invoke=complete)
    initial = registration(connections=book, revision=revision, disclosure=True)
    assert initial.version == digest(
        [support(accuracy=True).version, "generation-v1", revision, True]
    )
    with Sessions(tmp_path / "first", initial) as first:
        root = first.plan(Request())["root"]
    changed = registration(
        connections=book, revision=revision, disclosure=True, instruction="Scores\n{scores}\nID?"
    )
    with Sessions(tmp_path / "changed", changed) as sessions:
        updated = sessions.plan(Request())
        assert updated["root"] != root
        with pytest.raises(ValueError, match="fresh plan"):
            sessions.start("study", Request(expected_plan=root))
        assert not sent
        sessions.start("study", Request(expected_plan=updated["root"]))
    [call] = sent
    assert call.prompt.startswith("Scores\n1 44\n2 45\n") and call.prompt.endswith("12 45\nID?")
