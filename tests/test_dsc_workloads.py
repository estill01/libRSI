"""Local execution and independent rejection controls, using development data only."""

from __future__ import annotations

from copy import deepcopy
from math import log, log1p
from time import perf_counter_ns

import numpy as np
import pytest

from benchmarks.discovery.applications import Completion, Predictive, Retrieval, relevance
from benchmarks.discovery.computation import Kernel, Software, build, equivalent
from benchmarks.discovery.evidence import Record, record
from benchmarks.discovery.measurements import verify_observation, verify_training
from benchmarks.discovery.protocol import DOMAINS, stream_seed
from benchmarks.discovery.research import Research
from benchmarks.discovery.scheduling import LIMIT, JobShop, check, solve
from benchmarks.discovery.sources import LOADERS
from librsi.identity import digest


def _development(name):
    source = LOADERS[name]()
    groups = source.panels(name)
    train = {k: source.records[k] for k in groups["training"]}
    return source, train, groups["development"]


def _measured(name, app, source, key, method):
    begin = perf_counter_ns()
    item = source.records[key]
    if name == "self":
        item = "reversal", item
    observed = app.evaluate(method, key, item, 7)
    value = observed.pop("score")
    row = record(
        "check",
        "development",
        method,
        perf_counter_ns() - begin,
        entity=key,
        seed=7,
        score=value,
        details={**observed, "stream_seed": 7},
    )
    verify_observation(name, row, source.records)
    return row


def test_dsc_070_retrieval():
    source, train, dev = _development("retrieval")
    app = Retrieval(train, source.shared)
    app.prepare("character")
    assert (
        app.preparation["corpus"] == "scipy.special"
        and "scifact" not in DOMAINS["retrieval"].source.lower()
    )
    assert app.preparation["character_index_ns"] > 0 and app.preparation["bm25_index_ns"] > 0
    assert all("See Also" not in text for text in source.shared.values())
    for method in app.methods:
        row = _measured("retrieval", app, source, dev[0], method)
        result = row["details"]
        assert result["judgments"] == source.records[dev[0]]
        assert (
            result["recall"]
            == len(set(result["ranking"]) & set(source.records[dev[0]])) / result["relevant"]
        )
        assert dev[0] not in result["ranking"] and result["query_ns"] > 0
    assert relevance([], ["B"])["no_hit"]
    assert relevance(["B", "C"], ["C"])["score"] == pytest.approx(0.63092975)
    with pytest.raises(ValueError):
        relevance(["A", "A"], ["A"])


def test_dsc_071_llm():
    source, train, dev = _development("llm")
    model = Completion(train, None)
    assert model.preparation["training_calls"] > 0 and model.preparation["fit_ns"] > 0
    contexts = [(syntax, words) for batch in source.records.values() for syntax, words, _ in batch]
    assert len(contexts) == len(set(contexts))
    assert not train.keys() & set(dev)
    for method in model.methods:
        row = _measured("llm", model, source, dev[0], method)
        info = row["details"]
        assert row["score"] == int(
            info["predicted"] == info["expected"] and not info["tool_failure"]
        )
        assert info["calls"] == 1 + int(info["escalated"]) and info["tokens"] >= 2
        assert info["latency_ns"] > 0
        info["provider"] = "replay"
        with pytest.raises(ValueError, match="requires model inference"):
            verify_observation("llm", row, {})
    assert len({stream_seed(phase, 7) for phase in ("qualification", "replication")}) == 2


def test_dsc_072_math():
    source, train, dev = _development("math")
    app = Kernel(train, None)
    assert app.preparation["compile_ns"] > 0
    for method in app.methods:
        result = _measured("math", app, source, dev[0], method)["details"]
        assert result["scalar_operations"] == 128 and len(result["samples_ns"]) >= 5
        assert result["ulp"] <= result["tolerance"]
    x = 1e-20
    with pytest.raises(ValueError, match="ULP"):
        equivalent(np.full(128, log(1 + x)), log1p(x), 2)
    with pytest.raises(ValueError):
        equivalent(np.full(128, np.inf), 1.0, 0)


def test_dsc_073_software():
    source, train, dev = _development("software")
    app = Software(train, None)
    for method in app.methods:
        app.prepare(method)
        output = _measured("software", app, source, dev[0], method)["details"]
        assert (
            output["peak_python_bytes"] >= 0 and output["throughput"] > 0 and output["cold_ns"] > 0
        )
        assert len(output["samples_ns"]) >= 5
    builds = app.preparation["builds"]
    assert len({b["source"] for b in builds.values()}) == 1
    assert len({b["artifact"] for b in builds.values()}) == len(builds)
    with pytest.raises(ValueError):
        build("broken")
    # No earlier edit can affect a clean build.
    assert build("base")[1]["artifact"] == builds["base"]["source"]


def test_dsc_074_operations():
    source, train, dev = _development("operations")
    key = min(dev, key=lambda x: len(source.records[x]["duration_matrix"]))
    app = JobShop(train, None)
    for method in app.methods:
        row = _measured("operations", app, source, key, method)
        assert 0 < row["score"] <= 1
        result = row["details"]
        assert result["solution_ns"] <= LIMIT and result["relative_gap"] >= 0
        assert check(source.records[key], result["schedule"]) == result["objective"]
        with pytest.raises(ValueError, match="omitted"):
            check(source.records[key], result["schedule"][:-1])
        result["schedule"][0] = (0, 0, 0, 0)
        with pytest.raises(ValueError):
            verify_observation("operations", row, source.records)
    with pytest.raises(TimeoutError):
        solve(source.records[key], "work", perf_counter_ns() - LIMIT)


def test_dsc_075_ml():
    source, train, dev = _development("ml")
    app = Predictive(train, None)
    seen = set()
    for method in ("balanced", "route", "forest"):
        app.prepare(method, [7])
        for key in dev:
            row = _measured("ml", app, source, key, method)
            measures = row["details"]
            assert sum(measures["probabilities"]) == pytest.approx(1.0)
            assert row["score"] == pytest.approx(1 - measures["squared_error"])
            seen.add(measures["subgroup"])
    assert seen == {"wine", "diagnostic"}
    actor: Record = dict(
        name="control",
        preparation=deepcopy(app.preparation),
        attempts=[{"details": {"training": digest(list(train))}}],
    )
    verify_training("ml", actor, list(train), source.strata)
    next(iter(actor["preparation"]["fits"].values()))["root"] = digest([*train, *dev])
    with pytest.raises(ValueError, match="pipeline"):
        verify_training("ml", actor, list(train), source.strata)
    with pytest.raises(ValueError, match="overlaps"):
        app.evaluate("balanced", next(iter(train)), source.records[dev[0]], 7)
    with pytest.raises(ValueError, match="duplicate"):
        type(source)(source.records, {"a": list(train), "b": list(train)}, source.root).panels("ml")


def test_dsc_076_self():
    source, train, dev = _development("self")
    history = {key for key in train}
    assert not set(dev) & history
    for arm in ("adaptive", "frozen", "transfer", "learner", "without_transfer"):
        app = Research(train, None, arm=arm)
        outcome = _measured("self", app, source, dev[0], arm)
        generations = outcome["details"]["generations"]
        assert all(g["ns"] >= g["gate_ns"] > 0 and len(g["attempts"]) == 2 for g in generations)
        assert all(g["passed"] or g["retained"] == "identity" for g in generations)
        if arm != "adaptive":
            trials = app.preparation["history"]
            assert {r["run_id"] for r in trials} == set(list(train)[53:])
            assert len(trials) == 4 * (len(train) - 53)
            assert all(r["usage"]["elapsed_ns"] > 0 for r in trials)
        if arm == "without_transfer":
            assert all(
                g["decision"] == "insufficient_overlap" and g["policy"] == "identity"
                for g in generations
            )
