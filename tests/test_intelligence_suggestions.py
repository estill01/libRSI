"""Imported proposals must survive local authority, economics and measurement."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from typing import Any

import pytest

from librsi.exchange.portable import Claim, Fact, Input, Knowledge
from librsi.experimental import BayesianDesign
from librsi.identity import digest
from librsi.intelligence.opportunities import Signal, consider
from librsi.intelligence.suggestions import Suggestion
from librsi.intelligence.understanding import contrasts
from librsi.reasoning import ReasoningRequest, ReasoningResult, require_reasoning_derivation
from librsi.records import Goal, TargetRef, TargetSnapshot, record_from_dict
from librsi.resources import Budget, Ledger

from .test_intelligence_opportunities import _EXTRA, _LOCAL, _S, _activity, _plan, _trial

_PROCEDURE: dict[str, Any] = {
    "schema": "librsi.research-suggestion/v1",
    "kind": "procedure",
    "proposal": {
        "kind": "page-size",
        "specification": {"width": 4},
        "rationale": {"cause": "fewer reads"},
        "expected_effects": {"work": "decrease"},
    },
    "evidence": [hashlib.sha256(b"page-study").hexdigest()],
}


_CONTENT: dict[str, Any] = {
    "hypothesis-generation": {
        "hypotheses": [
            {
                "statement": "Width four reduces reads without dropping records.",
                "causal_model": {"cause": "more rows per page"},
                "predictions": [{"work": 8, "correct": 1}],
                "confidence": 0.7,
            }
        ]
    },
    "intervention-generation": {"interventions": [_PROCEDURE["proposal"]]},
    "experiment-design": {
        "experiments": [
            {
                "objective": "Minimize reads",
                "design": {"widths": [1, 4]},
                "criteria": {"correct": 1},
                "requested_measurements": ["work", "correct"],
            }
        ]
    },
    "reflection": {"summary": "Paging", "observations": ["32 reads"], "open_questions": []},
}


def _request(stage: str) -> ReasoningRequest:
    target = TargetRef(target_id="reader", kind="process")
    snapshot = TargetSnapshot(target=target, revision="v1", state={"page": 1})
    goal = Goal(statement="Fetch 32 rows with fewer reads", target=target)
    inputs = (goal.ref, snapshot.ref)
    return ReasoningRequest(
        request_id="pages",
        kind=stage,
        instruction="Propose a page experiment.",
        input_refs=inputs,
        lineage=inputs,
        target_snapshot=snapshot,
    )


def _wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def _screen(brief, calls, *, corrupt=False, **options):
    plan = _plan(calls)
    signal = replace(_S, basis=brief.root)
    grant = brief.bind(
        signal,
        expected=signal.root,
        estimate=_trial(_EXTRA, calls, corrupt=corrupt),
        revision="owner-v1",
        expires_at=40,
        unit="work",
    )
    plan.update(signals=[signal], grants=[grant], verify=lambda s: s == signal)
    return signal, grant, consider(**{**plan, **options})


def test_independent_parser_can_pin_exact_bytes_and_reject_unknown_authority():
    raw = _wire(_PROCEDURE)
    brief = Suggestion.from_json(raw)
    assert brief.encode() == raw
    assert brief.root == hashlib.sha256(raw).hexdigest()
    assert brief.root == "f0054c39add4e0f35a2edd48086b58e6fa63f684301835af09bba8a7a27bf1ad"
    ticket = Signal("lab-a", "page-8", "advice", "record-pages", brief.root, 100, 200)
    assert ticket.root == "c9e46865ba67f76eb828fe2f55a8f3ea4fa836f00413ca33bc6f6de10a12f481"
    assert brief.to_dict() == _PROCEDURE
    for invalid in (
        raw.replace(b'"width":4', b'"width":4,"width":1'),
        raw.replace(b'"width":4', b'"width":NaN'),
        raw.replace(b'"width":4', b'"width":' + b"[" * 50 + b"]" * 50),
        raw.replace(b"/v1", b"/v2"),
        raw + b" " * (1 << 18),
        _wire({**_PROCEDURE, "authorization": "run"}),
        _wire({**_PROCEDURE, "kind": "execute"}),
        _wire({**_PROCEDURE, "kind": "hypothesis"}),
        _wire({**_PROCEDURE, "proposal": {**_PROCEDURE["proposal"], "approved": True}}),
        _wire({**_PROCEDURE, "evidence": []}),
        _wire({**_PROCEDURE, "evidence": ["not-a-digest"]}),
        _wire({**_PROCEDURE, "evidence": _PROCEDURE["evidence"] * 2}),
    ):
        with pytest.raises(ValueError):
            Suggestion.from_json(invalid)


@pytest.mark.parametrize(
    "kind,stage,key,changes",
    [
        ("hypothesis", "hypothesis-generation", "hypotheses", {"confidence": True}),
        ("hypothesis", "hypothesis-generation", "hypotheses", {"predictions": []}),
        ("design", "experiment-design", "experiments", {"requested_measurements": []}),
        ("design", "experiment-design", "experiments", {"permitted": ["any"]}),
        ("procedure", "intervention-generation", "interventions", {"specification": "import me"}),
    ],
)
def test_reject_invalid_native_shapes_on_the_wire(kind, stage, key, changes):
    body = {**_PROCEDURE, "kind": kind, "proposal": {**_CONTENT[stage][key][0], **changes}}
    with pytest.raises(ValueError):
        Suggestion.from_json(_wire(body))


@pytest.mark.parametrize(
    "stage,kind",
    [
        ("hypothesis-generation", "hypothesis"),
        ("intervention-generation", "procedure"),
        ("experiment-design", "design"),
    ],
)
def test_one_native_proposal_and_all_input_roots_reach_an_independent_trial(stage, kind):
    request = _request(stage)
    snapshot = request.target_snapshot
    content = _CONTENT[stage]
    source = ReasoningResult.propose(request=request, content=content)
    wire = Suggestion.from_reasoning(source).encode()
    brief = Suggestion.from_json(wire)
    assert brief.kind == kind
    assert brief.evidence == (source.root, request.root, *(ref.root for ref in request.input_refs))
    with pytest.raises(ValueError, match="name this exact"):
        brief.as_reasoning(request)
    inputs = (*request.input_refs, brief.ref)
    local = brief.as_reasoning(replace(request, input_refs=inputs, lineage=inputs))
    assert local.content == source.content and brief.ref in local.lineage
    assert local.root != source.root
    with pytest.raises(ValueError, match="existing proposal"):
        Suggestion.from_reasoning(source, index=True)

    calls: list[str] = []
    signal, grant, review = _screen(brief, calls)
    expected = review.root
    with pytest.raises(ValueError, match="completed"):
        brief.measurement(signal, grant, review, expected=expected)
    assert not calls and review.receipt["local_alternative"]
    starts: list[int] = []
    assert review.decision.run(checkpoint=lambda phase, n: starts.append(n)).config == {"page": 4}
    assert max(starts) == 16
    assert calls == [_EXTRA] * 16
    with pytest.raises(ValueError, match="target"):
        brief.measurement(signal, grant, review, expected=expected, source=source)
    observed = brief.measurement(
        signal, grant, review, expected=expected, source=source, target_snapshot=snapshot
    )
    assert require_reasoning_derivation(source, observed) is observed
    assert record_from_dict(observed.to_dict()) == observed
    assert observed.subject_refs == (brief.ref,)
    assert observed.data["application_calls"] == 16
    result = observed.data["result"]
    assert result["scope"] == "recommendation-only" and result["realized_impact"] is None
    assert result["qualification"]["mean"] == 24 and result["qualification"]["n"] == 2
    # Even a copied estimate naming an equivalent plan must not relabel this dispatch.
    copy = replace(grant, estimate=replace(grant.estimate, trial=replace(grant.estimate.trial)))
    assert copy.root == grant.root
    with pytest.raises(ValueError, match="selected"):
        brief.measurement(signal, copy, review, expected=expected)
    with pytest.raises(ValueError, match="originating"):
        brief.measurement(
            signal, grant, review, expected=expected, source=local, target_snapshot=snapshot
        )


def test_representation_selects_one_hypothesis_without_merging_sources():
    request = _request("hypothesis-generation")
    first = _CONTENT[request.kind]["hypotheses"][0]
    other = {**first, "confidence": 0.1}
    result = ReasoningResult.propose(request=request, content={"hypotheses": [first, other]})
    a, b = [Suggestion.from_reasoning(result, index=i) for i in (0, 1)]
    assert a.root != b.root and a.evidence == b.evidence
    assert b.proposal["confidence"] == 0.1
    reflection = _request("reflection")
    with pytest.raises(ValueError, match="hypothesis"):
        Suggestion.from_reasoning(
            ReasoningResult.propose(request=reflection, content=_CONTENT["reflection"])
        )


def test_distinguishing_observation_requires_conflicting_predictions_and_local_data():
    ledger = Ledger(Budget(evaluations=5, compute_units=1))
    models = {
        key: Knowledge(
            schema=1,
            version=1,
            package=None,
            inputs={"page": Input(type="int", unit="row", definition="Page width")},
            nodes={"enough": ("ge", "page", width)},
            claims=(
                Claim(
                    id="reads", kind="requirement", node="enough", statement="At most eight reads"
                ),
            ),
        )
        for key, width in (("light", 4), ("heavy", 8))
    }
    rows = contrasts(
        models,
        {
            "page": Fact(
                value=1, unit="row", definition="Page width", revision="v1", status="observed"
            )
        },
        expected_roots={k: v.root for k, v in models.items()},
        levels={"page": [2, 4]},
        now=20,
        ledger=ledger,
    )
    with pytest.raises(ValueError, match="opposing"):
        Suggestion.from_contrast(rows[0])
    brief = Suggestion.from_json(Suggestion.from_contrast(rows[1]).encode())
    assert brief.kind == "observation" and brief.as_contrast() == rows[1]
    with pytest.raises(ValueError, match="pinned"):
        replace(brief, evidence=(brief.evidence[0],))
    with pytest.raises(ValueError, match="opposing"):
        replace(brief, proposal={**brief.proposal, "predictions": {"heavy": None, "light": True}})
    with pytest.raises(ValueError, match="distinct"):
        replace(
            brief,
            proposal={
                **brief.proposal,
                "receipts": dict.fromkeys(["light", "heavy"], brief.evidence[0]),
            },
        )

    proposal = brief.as_contrast()
    probe = proposal.probe(family="local", fidelity="full", cost=1, when_true=0.8, when_false=0.2)
    design = BayesianDesign({"light": 0.5, "heavy": 0.5}, [probe])
    assert not design.history and ledger.usage["evaluations"] == 4
    assert design.investigate(lambda _: pytest.fail(), available=0, ledger=ledger) == ()
    # The host reconstructs the setting and uses an independent criterion.
    allowed = {"page": 4}
    assert proposal.intervention.treatment == allowed
    (test,) = design.investigate(
        lambda _: len(range(0, 32, allowed["page"])) <= 8, available=1, ledger=ledger
    )
    assert test.posterior["light"] == pytest.approx(0.8)
    assert ledger.usage["evaluations"] == 5 and ledger.usage["compute_units"] == 1
    signal, grant, review = _screen(brief, [])
    pin = review.root
    review.decision.run()
    assert brief.measurement(signal, grant, review, expected=pin).data["kind"] == "observation"


def test_content_cannot_set_criteria_or_self_approve_and_negative_evidence_is_retained():
    body = {
        **_PROCEDURE,
        "proposal": {
            **_PROCEDURE["proposal"],
            "specification": {"module": "missing", "approved": True, "next_cost": 0},
            "expected_effects": {"complete": 1, "work": 0},
        },
    }
    brief = Suggestion.from_json(_wire(body))
    calls: list[str] = []
    signal, grant, denied = _screen(brief, calls, verify=None)
    assert denied.receipt["requests"][0]["admission"] == "unauthenticated"
    assert denied.decision.report["selected"] == _LOCAL and not calls
    options = dict(estimate=grant.estimate, revision="owner-v1", expires_at=40)
    with pytest.raises(ValueError, match="reviewed"):
        brief.bind(replace(signal, issuer="changed"), expected=signal.root, **options)
    with pytest.raises(ValueError, match="reviewed"):
        Suggestion.from_json(_wire(_PROCEDURE)).bind(signal, expected=signal.root, **options)

    signal, grant, screen = _screen(brief, calls, corrupt=True)
    pin = screen.root
    assert screen.decision.report["trials"][_EXTRA]["next_cost"] == 2
    assert screen.decision.run().config is None
    result = brief.measurement(signal, grant, screen, expected=pin)
    assert not result.data["result"]["recommended"]
    assert "missing" not in json.dumps(result.to_dict())
    with pytest.raises(ValueError, match="retained"):
        brief.measurement(signal, grant, screen, expected=digest("other decision"))
    with pytest.raises(ValueError, match="selected"):
        brief.measurement(signal, replace(grant, expires_at=39), screen, expected=pin)


def test_alternative_or_revoked_work_cannot_borrow_another_completed_measurement():
    brief = Suggestion.from_json(_wire(_PROCEDURE))
    calls: list[str] = []
    signal, grant, screen = _screen(brief, calls, reference=_activity(extra=40))
    assert screen.decision.report["selected"] == _LOCAL
    screen.decision.run()
    with pytest.raises(ValueError, match="selected"):
        brief.measurement(signal, grant, screen, expected=screen.root)
    assert set(calls) == {_LOCAL}
    calls.clear()
    active = True
    signal, grant, screen = _screen(brief, calls, verify=lambda s: active)
    active = False
    with pytest.raises(ValueError, match="approval"):
        screen.decision.run()
    assert not calls
    with pytest.raises(ValueError, match="completed"):
        brief.measurement(signal, grant, screen, expected=screen.root)
