"""Integer-indexed records stay local, stable across restarts and distinct from text."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI
from librsi.tuning import Case, capture, prepare, prepare_operation
from librsi.tuning._cases import _canonical


def totals(order: dict[Any, Any], *, compact: Literal[0, 1] = 0) -> dict[Any, Any]:
    return {sku: [sum(detail)] for sku, detail in order.items()}


def order(n: int) -> dict[Any, Any]:
    return {1: [n, 3], "1": [n, 4], -1000: [n, 5], "order": [n]}


def test_indexed_answers_survive_capture_qualification_and_private_replay(tmp_path: Path) -> None:
    seen = []

    def shipping(lines: dict[Any, Any], *, compact: Literal[0, 1] = 0) -> dict[Any, Any]:
        seen.append(compact)
        return totals(lines)

    window = capture(shipping)
    for n in range(8):
        payload = order(n)
        actual = window(payload)
        payload[1].clear()
        actual["1"].clear()
    assert window.summary()["accepted"] == 8
    assert window(order(1)) == {1: [4], "1": [5], -1000: [6], "order": [1]}
    assert window.summary()["duplicates"] == 1

    def price(value: Any, case: Case) -> dict[str, int]:
        assert list(value) == [1, "1", -1000, "order"]
        assert value[1][0] + 1 == value["1"][0]
        return {"lookups": 1 if seen[-1] else 20}

    assert window.prepare(measure=price, objective="minimize lookups").run().config == {
        "compact": 1
    }
    rows = [Case(order(n), totals(order(n))) for n in range(101, 109)]
    options: dict[str, Any] = dict(
        profile=RSI.open(tmp_path),
        case_key=b"i" * 32,
        version="one",
        run_id="freight",
        measure=price,
        objective="minimize lookups",
    )
    first = prepare(shipping, rows, **options).run()
    assert first.config == {"compact": 1}
    assert "-1000" not in json.dumps(first.result.to_dict())
    seen.clear()
    assert prepare(shipping, rows, **options).run().result == first.result
    assert not seen
    last = order(108)
    reordered = dict(reversed(list(last.items())))
    with pytest.raises(ValueError, match="different"):
        prepare(shipping, [*rows[:-1], Case(reordered, totals(reordered))], **options).run()
    assert not seen


def test_input_exposure_ignores_order_preserving_preexisting_text_commitments() -> None:
    assert _canonical({"z": True, "a": [1.0]}) == (
        "map",
        (("a", ("items", ((1, 1),))), ("z", (1, 1))),
    )
    rows = [Case(order(i), totals(order(i))) for i in range(6)]
    reordered = dict(reversed(list(order(0).items())))
    with pytest.raises(ValueError, match="repeated"):
        prepare(totals, [*rows, Case(reordered, totals(reordered))])
    assert _canonical({1: 0}) != _canonical({"1": 0})
    window = capture(totals)
    window(order(0))
    window(reordered)
    assert window.summary()["state"] == "conflict" and window.summary()["retained"] == 0


@pytest.mark.parametrize("key", [1.0, True, b"1", (1,), 1 << 1024])
def test_no_implicit_key_coercion_on_capture_or_native_cases(key: Any) -> None:
    window = capture(totals)
    for i in range(6):
        assert window({key: [i]}) == {key: [i]}
    assert window.summary()["unsupported"] == 6 and not window.summary()["retained"]
    with pytest.raises(ValueError, match="keys"):
        prepare(totals, [Case({key: [i]}, {key: [i]}) for i in range(6)])


def test_equivalent_numeric_keys_are_wrong_answers_and_cannot_cross_json() -> None:
    def compact(lines: dict[Any, Any]) -> dict[Any, Any]:
        return {True: [lines[1][0]]}

    rows = [Case({1: [i]}, {1: [i]}) for i in range(6)]
    report = prepare(
        totals,
        rows,
        alternatives={"json": compact},
        objective="minimize lookups",
        measure=lambda answer, case: {"lookups": int(type(next(iter(answer))) is int)},
    ).run()
    assert report.config is None
    with pytest.raises(TypeError, match="string keys"):
        prepare_operation(
            "invoice",
            rows,
            version="1",
            initial={"compact": 0},
            space={"compact": [0, 1]},
            invoke=lambda _: pytest.fail("private payload"),
        )
