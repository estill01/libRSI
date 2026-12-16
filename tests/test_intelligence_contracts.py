"""Cross the public boundary without importing the library on the answering side."""

import hashlib
import json
from dataclasses import replace
from typing import Any

import pytest

from librsi.identity import digest
from librsi.intelligence.contracts import MAX_BYTES, STAGES, Question, Reply, adapter
from librsi.reasoning import REASONING_KINDS


def prompt() -> Question:
    return Question(
        operation=digest("task"),
        stage="reflection",
        sources=("local:v2",),
        contract="postmortem/v1",
        terms=digest({"fee": 0.1}),
        maximum={"cost_usd": 0.1, "tokens": 100},
        fields={"counts": [2, 1], "label": "Δ"},
        expires_at=123,
    )


def independent(request: bytes) -> bytes:
    data = json.loads(request)
    assert data["schema"] == "librsi.intelligence.question/v1"
    assert data["fields"] == {"counts": [2, 1], "label": "Δ"}
    assert data["contract"] == "postmortem/v1"
    normalized = json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    return json.dumps(
        {
            "schema": "librsi.intelligence.reply/v1",
            "request_root": hashlib.sha256(normalized).hexdigest(),
            "content": {
                "summary": "Decline",
                "observations": ["Fewer calls"],
                "open_questions": [],
            },
            "status": "answered",
            "expires_at": 120,
            "actual": {"cost_usd": 0.04, "tokens": 45},
        }
    ).encode()


def test_independent_wire_preserves_only_projected_fields_and_the_exact_charge():
    question = prompt()
    raw = question.encode()
    assert raw == Question.from_json(raw).encode()
    answer = Reply.from_json(independent(raw))
    answer.validate(question)
    assert answer.actual["tokens"] == 45 and answer.actual["cost_usd"] == 0.04
    assert Reply.from_json(adapter(lambda q: answer)(raw)) == answer
    assert answer.root == digest(answer.to_dict())
    for edited in (
        replace(question, operation=digest("other")),
        replace(question, terms=digest("other")),
        replace(question, contract="postmortem/v2"),
        replace(question, maximum={"cost_usd": 0.2, "tokens": 100}),
        replace(question, fields={"counts": [2, 1], "label": "other"}),
        replace(question, stage="explanation"),
        replace(question, sources=("local:v3",)),
        replace(question, expires_at=124),
    ):
        with pytest.raises(ValueError, match="another question"):
            answer.bind(edited)
    with pytest.raises(ValueError, match="invoice"):
        replace(answer, actual={"cost_usd": 0}).bind(question)
    with pytest.raises(ValueError, match="lifetime"):
        replace(answer, expires_at=130).validate(question)


def test_untrusted_content_cannot_replace_host_policy():
    q = prompt()
    a = Reply.from_json(independent(q.encode()))
    with pytest.raises(ValueError, match="unsupported fields"):
        replace(a, content={**a.content, "approval": True}).validate(q)
    with pytest.raises(ValueError, match="only an answer"):
        replace(a, status="denied").validate(q)
    with pytest.raises(ValueError, match="unknown reply"):
        replace(a, status="adopted")
    with pytest.raises(ValueError, match="failed local"):
        a.validate(q, check=lambda _: False)
    assert REASONING_KINDS <= STAGES
    for stage in STAGES - REASONING_KINDS:
        custom = replace(q, stage=stage)
        result = replace(a, request_root=custom.root, content={"reference": "item"})
        with pytest.raises(ValueError, match="local validator"):
            result.validate(custom)
        result.validate(custom, check=lambda body: body == {"reference": "item"})


def test_unsupported_ambiguous_and_unbounded_input_is_refused():
    q = prompt()
    for data in (
        q.encode().replace(b'"expires_at":', b'"expires_at":122,"expires_at":'),
        q.encode().replace(b"v1", b"v9"),
        q.encode().replace(b"0.1", b"Infinity"),
        q.encode().replace(b'"tokens":100', b'"tokens":true'),
        q.encode().replace(b'"cost_usd":0.1,', b""),
        q.encode().replace(b'"fields":', b'"authorize":true,"fields":'),
        q.encode().replace(b'"cost_usd":0.1', b'"cost_usd":-2'),
        q.encode().replace(b'"reflection"', b'"deployment"'),
        q.encode().replace(b'"counts":[2,1]', b'"counts":' + b"[" * 55 + b"]" * 55),
        b" " * MAX_BYTES + b"{}",
        b"\xff",
    ):
        with pytest.raises(ValueError):
            Question.from_json(data)
    large = replace(q, fields={"label": "a" * MAX_BYTES})
    with pytest.raises(ValueError, match="size limit"):
        large.encode()
    nested: dict[str, Any] = {"x": []}
    frozen = replace(q, fields=nested)
    nested["x"].append("secret")
    assert frozen.fields["x"] == ()
    nested["self"] = nested
    with pytest.raises(ValueError, match="structure limits"):
        replace(q, fields=nested)
