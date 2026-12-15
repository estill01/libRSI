"""Verify the two onboarding examples independently of a fresh timing result."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from docs.implementation.audit import onboarding as guides


def test_guide_change_stops_before_application_code_is_materialized(tmp_path: Path) -> None:
    pins = guides.checked_build()["inputs"]
    demo, auto, known = guides.examples(guides.DOCS, pins)
    assert b"def highest(" in demo and b"modules=[orders]" in auto
    assert b'Objective(minimize="bytes"' in known
    for name in ("tuning-modules.md", "tuning.md"):
        (tmp_path / name).write_bytes((guides.DOCS / name).read_bytes())
    with (tmp_path / "tuning.md").open("ab") as f:
        f.write(b"changed")
    with pytest.raises(ValueError, match=r"changed guide tuning\.md"):
        guides.examples(tmp_path, pins)
    assert not list(tmp_path.glob("*.py"))


def test_three_base_installations_keep_workloads_and_recommendations_separate() -> None:
    raw = (guides.HERE / "evidence/guides-b28c087.json").read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "b9d0dce64c27f1f9ddede44ee58e5c126b6c04dd42d41bfbbd0d66f3f9f18ff3"
    )
    report = json.loads(raw)
    assert report["script_sha256"] == hashlib.sha256(Path(guides.__file__).read_bytes()).hexdigest()
    build = guides.checked_build()
    runs = report["observations"]
    assert [r["python"] for r in runs] == ["3.12.14", "3.13.5", "3.14.10"]
    assert {r["automatic"]["decision"] for r in runs} == {"qualified", "rejected"}
    for row in runs:
        assert row["files"] == build["members"] == 393
        assert row["revision"] == build["revision"] and row["target"] == "orders:highest"
        auto, known = row["automatic"], row["explicit"]
        assert auto["original"] == {"method": "sort"}
        assert auto["choice"] == {"method": "scan" if auto["decision"] == "qualified" else "sort"}
        assert known["original"] == {"level": 0} and known["choice"] == {"level": 6}
        assert known["decision"] == "qualified"
        for attempt, metric, train, fresh, choices, repeats in [
            (auto, "elapsed_ns", 4, 2, 2, 3),
            (known, "bytes", 6, 4, 4, 1),
        ]:
            assert attempt["metric"] == metric
            assert attempt["splits"] == dict(
                development=train, qualification=fresh, validation=0, verification=0
            )
            cost = attempt["charged"]
            assert (
                cost["compute_units"]
                == attempt["maximum_calls"]
                == repeats * (train * choices + 2 * fresh)
            )
            assert cost["evaluations"] == choices + 2
            assert cost["cost_usd"] == cost["tokens"] == cost["model_calls"] == 0


def test_guide_check_rejects_new_work_hidden_spend_and_wrong_choice() -> None:
    charge = dict(compute_units=36, model_calls=0, tokens=0, cost_usd=0)
    answer = SimpleNamespace(
        config=None,
        fallback={"method": "sort"},
        result=SimpleNamespace(resource_usage=charge, disposition="rejected"),
    )
    run = SimpleNamespace(
        available=False,
        run=lambda: answer,
        choice=lambda: answer.fallback,
        plan=dict(groups=6, maximum_calls=36, objective=dict(minimize=("elapsed_ns",)), splits={}),
    )

    def check() -> guides.Row:
        return guides.outcome({"trial": run, "answer": answer}, "answer", "elapsed_ns", 6, 36)

    assert check()["decision"] == "rejected"
    run.available = True
    with pytest.raises(ValueError, match="completed trial"):
        check()
    run.available = False
    charge["tokens"] = 1
    with pytest.raises(ValueError, match="provider work"):
        check()
    charge["tokens"] = 0
    charge["compute_units"] = 37
    with pytest.raises(ValueError, match="charge outside"):
        check()
    charge["compute_units"] = 36
    run.choice = lambda: {"method": "scan"}
    with pytest.raises(ValueError, match="unexpected resolution"):
        check()
