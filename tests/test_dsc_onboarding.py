"""B36. A local grant can inspect a project without running or trusting it."""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.discovery.baseline import RegressionSuite
from librsi.discovery.bindings import Binding, conform
from librsi.discovery.contracts import DiscoverySpec
from librsi.discovery.isolation import CandidateFailure, IsolatedPython, IsolationUnavailable
from librsi.discovery.onboarding import DiscoveryTarget, blueprint, inspect_project
from librsi.discovery.tracing import Span, Trace
from librsi.identity import FrozenMap
from librsi.representations import Procedure
from librsi.sessions import Case, Cohort, Cohorts, Criterion, Host, Metric, Policy, Request, Scope


def test_dsc_011_inspect(tmp_path: Path) -> None:
    project = tmp_path / "app"
    project.mkdir()
    sentinel = tmp_path / "touched"
    (project / "app.py").write_text(
        f"open({str(sentinel)!r},'w')\ndef main(x):return x\ndef helper():pass\n"
    )
    (project / "pyproject.toml").write_text('[project.scripts]\ncli="app:main"\n')
    for name in (
        "uv.lock",
        "test_rules.py",
        "evaluate.py",
        "population-v2.json",
        "skip.py",
        "secrets.py",
        "credentials.txt",
        "hidden_labels.py",
        ".env",
    ):
        (project / name).write_text("")
    (project / "settings.py").write_text("API_KEY = 'DO-NOT-EXPORT'")
    external = tmp_path / "external"
    external.mkdir()
    (external / "sensitive.py").write_text("def confidential(): pass")
    (project / "escape").symlink_to(external, target_is_directory=True)
    (project / "hidden.py").symlink_to(external / "sensitive.py")
    os.link(external / "sensitive.py", project / "linked.py")
    draft = inspect_project(project, exclude=("skip*",))
    assert draft == inspect_project(project, exclude=["skip.py"])
    assert draft.entry_points == ("app:main",) and not draft.questions
    assert draft.components == ("app:helper", "app:main")
    assert (draft.locks, draft.evaluations, draft.tests, draft.resources) == (
        ("uv.lock",),
        ("evaluate.py",),
        ("test_rules.py",),
        ("population-v2.json",),
    )
    assert set(draft.files) == {
        "app.py",
        "pyproject.toml",
        "uv.lock",
        "test_rules.py",
        "evaluate.py",
        "population-v2.json",
    }
    assert "DO-NOT-EXPORT" not in json.dumps(draft.to_dict()) and not sentinel.exists()
    (project / "app.py").write_text("def a():pass\ndef b():pass")
    (project / "pyproject.toml").unlink()
    unresolved = inspect_project(project, exclude=("test_*", "eval*"))
    assert not unresolved.entry_points and unresolved.root != draft.root
    assert (
        "module:function" in unresolved.questions[0] and "trusted tests" in unresolved.questions[1]
    )
    (project / "app.py").write_text("invalid source !")
    (project / "pyproject.toml").write_text("not toml")
    assert len(inspect_project(project).questions) == 3
    with pytest.raises(ValueError):
        inspect_project(project / "escape")
    host = _host()
    with pytest.raises(ValueError, match="bound"):
        DiscoveryTarget(host, draft)
    assert host.discovery is not None
    granted = replace(host, discovery=replace(host.discovery, dependencies={"project": draft.root}))
    assert DiscoveryTarget(granted, draft).inspection == draft


def test_inspect_language_tokenization(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "def respond(text):\n    tokens=text.split()\n    return len(tokens)\n"
        "def normalize(text):\n    tokens = text.lower().split()\n    return tokens\n"
    )
    (tmp_path / "rules-v1.json").write_text('{"authorization_token":"private-value"}')
    (tmp_path / "catalog-v1.json").write_text('{"apiKey":"private-value"}')
    (tmp_path / "settings.py").write_text("tokens = ['private-value']")
    (tmp_path / "environment.py").write_text("auth_tokens = values.split()")
    (tmp_path / "account.py").write_text("token='private-value'")
    draft = inspect_project(tmp_path)
    assert draft.entry_points == ("app:respond",)
    assert set(draft.files) == {"app.py"}


def _require_runner() -> None:
    if sys.platform != "linux" or not IsolatedPython().available():
        pytest.skip("requires working Linux seccomp and libseccomp.so.2")


def test_dsc_012_adapters() -> None:
    scope = Scope({"bias": [1, 2]})
    adapter = Binding("counter", {"bias": 1}, scope, lambda c, x: x + c["bias"], "1")
    traces: list[Trace] = []
    pipeline = Binding.workflow(
        "lookup",
        {"bias": 1},
        scope,
        {
            "retrieve": lambda c, x: {"a": 4}[x],
            "rank": lambda c, x: x + c["bias"],
        },
        version="1",
        record=traces.append,
    )
    program = Procedure(
        "line",
        "math",
        "expression",
        {"x": "integer"},
        {"y": "integer"},
        config={"bias": 1, "expressions": {"y": "x+bias"}},
        parameters={"bias": {"kind": "choice", "values": [1, 2]}},
    )
    for binding, payload in ((adapter, 4), (pipeline, "a"), (Binding.procedure(program), {"x": 4})):
        result = conform(
            binding,
            {"bias": 2},
            payload,
            lambda output: output["y"] if isinstance(output, dict) else output,
            goal="higher",
        )
        assert result["baseline"] == 5 and result["candidate"] == 6 and result["conforms"]
        assert result["artifact"]["baseline_root"] == result["restored"]
        with pytest.raises(ValueError):
            binding.run({"bias": 8}, payload)
    assert traces[0].to_dict()["critical_path"] == ["0", "1"]
    if tool := shutil.which("sort"):
        external = Binding.external(Path(tool), {"lex": (), "numeric": ("-n",)}, initial="lex")
        args = ({"mode": "numeric"}, "10\n2\n", lambda output: int(output.splitlines()[0]))
        assert conform(external, *args, goal="lowest")["missing"] == ["trusted-tool"]
        with pytest.raises(PermissionError):
            external.run({"mode": "lex"}, "")
        result = conform(replace(external, capabilities=("trusted-tool",)), *args, goal="lowest")
        assert (result["baseline"], result["candidate"]) == (10, 2)
    _require_runner()
    code = Binding.python(
        {"base": "def main(v): return v", "new": "def main(v): return v + 1"}, initial="base"
    )
    assert conform(code, {"implementation": "new"}, 1, float, goal="higher")["candidate"] == 2


_TEXT = (
    "Here is my application. Increase accuracy by at least 10% relative to the current version. "
    "Preserve existing behavior, per-request operating cost and p95 latency. "
    "Keep investigating after the target until sustained diminishing returns. "
    "Explain what another round could buy and wait for my decision."
)


def _host() -> Host:
    def group(k: str) -> Cohort:
        return Cohort(k, [Case(k, k)])

    def forbidden(*args: object) -> list[dict]:
        pytest.fail("preview must never invoke registered code")

    metrics = {
        key: Metric(
            key,
            unit,
            direction,
            "direct",
            "registered population",
            "ref-v1",
            "independent source",
            aggregation=agg,
            bounds=(0.0, 1.0) if agg == "mean" else None,
        )
        for key, unit, direction, agg in (
            ("accuracy", "fraction", "maximize", "rate"),
            ("behavior", "fraction", "maximize", "rate"),
            ("operating_cost", "USD/request", "minimize", "mean"),
            ("p95_latency", "ms", "minimize", "p95"),
        )
    }
    return Host(
        "support",
        {"v": 1},
        Scope({"v": [1, 2]}),
        Cohorts(group("dev"), [group("con")], [group("ver")], [group("audit")]),
        forbidden,
        metrics,
        {"dollars": 50},
        {k: {"dollars": 1} for k in ("search", "confirmation", "verification", "audit")},
        policy=Policy(increment=5, min_gain=0.02),
        discovery=DiscoverySpec("demo", "operator"),
    )


def test_dsc_013_blueprint() -> None:
    host = _host()
    p = blueprint(host, Request(_TEXT))
    assert p.ready and p.goal is not None and p.discovery is not None
    assert p.goal.criteria[0].kind == "relative" and p.goal.criteria[0].target == 0.1
    assert {c.metric.key: c.scope for c in p.goal.criteria if c.role == "constraint"} == {
        "behavior": "case",
        "operating_cost": "aggregate",
        "p95_latency": "aggregate",
    }
    assert p.policy.increment == 5 and p.policy.on_target == "continue"
    assert p.discovery["roles"]["verification"][0]["size"] == 1
    assert p.projected_cost["minimum"]["dollars"] == 4
    assert set(p.sources) == {"cases", "evaluator", "objective", "target", "budget"}
    unknown = blueprint(replace(host, metrics={}), Request(_TEXT))
    assert not unknown.ready and "accuracy" in unknown.questions[0]
    ambiguous = blueprint(host, Request("Increase accuracy by 10%."))
    assert not ambiguous.ready and "percentage points" in ambiguous.questions[0]
    latency = replace(host.metrics["p95_latency"], aggregation="mean")
    assert not blueprint(
        replace(host, metrics={**host.metrics, "p95_latency": latency}), Request(_TEXT)
    ).ready
    price = replace(host.metrics["operating_cost"], direction="maximize")
    ambiguous_price = blueprint(
        replace(host, metrics={**host.metrics, "operating_cost": price}), Request(_TEXT)
    )
    assert not ambiguous_price.ready and "per request" in ambiguous_price.questions[0]
    assert not blueprint(
        host, Request(_TEXT, criteria=(Criterion(host.metrics["accuracy"], target=0.2),))
    ).ready
    assert not blueprint(host, Request(_TEXT, cases="foreign", caps={"dollars": 51})).ready


def test_dsc_014_isolation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _require_runner()
    runner = IsolatedPython()
    labels = tmp_path / "hidden"
    labels.write_text("PRIVATE")
    monkeypatch.setenv("HOST_SECRET", "PRIVATE")
    candidate = """
def main(path):
    import os,socket
    attempts=[lambda:open(path),lambda:open(path,"w"),lambda:open("output","w"),
              lambda:socket.socket().connect(("127.0.0.1",1)),
              lambda:os.fork()]
    result=[]
    for f in attempts:
        try:
            f()
        except PermissionError:
            result.append("denied")
    return [result,os.environ.get("HOST_SECRET")]
"""
    assert runner.run(candidate, str(labels)) == [["denied"] * 5, None]
    assert labels.read_text() == "PRIVATE" and list(tmp_path.iterdir()) == [labels]
    with pytest.raises(TimeoutError):
        replace(runner, timeout=0.2).run("def main(x):\n while True: pass", None)
    cancelled = threading.Event()
    timer = threading.Timer(0.1, cancelled.set)
    timer.start()
    with pytest.raises(CandidateFailure, match="cancel"):
        runner.run("def main(x):\n while True: pass", None, cancel=cancelled)
    timer.join()
    with pytest.raises(CandidateFailure, match="cancel"):
        runner.run("bad", None, cancel=cancelled)
    with pytest.raises(CandidateFailure):
        replace(runner, output_bytes=50).run("def main(v):return v*10000", "d")
    with pytest.raises(CandidateFailure):
        runner.run("def main(v):print(v)", None)
    with pytest.raises(ValueError):
        runner.run("bad", "z" * 1048576)
    disabled = replace(runner, dependencies=FrozenMap({"boundary": "none"}))
    assert not disabled.available()
    with pytest.raises(IsolationUnavailable):
        disabled.run(candidate, str(labels))
    monkeypatch.setattr(sys, "platform", "unknown")
    assert not runner.available()


def test_dsc_015_traces() -> None:
    shared = Span("1", "lookup", 0, 2, receipt="a", costs={"dollars": 1})
    branch = Span("2", "prompt", 2, 2, parents=("1",), receipt="a", costs={"dollars": 1})
    failure = Span(
        "3",
        "fetch",
        2,
        1,
        parents=("1",),
        result="failure",
        category="rate",
        condition="remote",
        artifacts=("ref_7",),
        receipt="b",
        costs={"dollars": 2},
    )
    retry = Span("4", "fetch", 3, 4, retry_of="3", receipt="c", costs={"dollars": 3})
    final = Span(
        "5",
        "route",
        7,
        1,
        parents=("2", "4"),
        inferred=("3",),
        features={"eligible": True, "label": "PRIVATE", "late": "PRIVATE", "untimed": "PRIVATE"},
        available_at={"eligible": 6, "label": 6, "late": 8},
    )
    trace = Trace(
        (final, branch, shared, retry, failure), allowed_features=("eligible", "late", "untimed")
    )
    doc = trace.to_dict()
    assert doc["critical_path"] == ["1", "3", "4", "5"] and doc["duration"] == 8
    assert doc["costs"] == {"dollars": 6} and len(doc["receipts"]) == 3
    assert doc["spans"][-1]["features"] == {"eligible": True}
    assert doc["spans"][-1]["inferred"] == ["3"] and "PRIVATE" not in json.dumps(doc)
    with pytest.raises(ValueError, match="private"):
        replace(trace, allowed_features=("label",))
    with pytest.raises(ValueError, match="scalar"):
        Trace((replace(final, features={"eligible": {"message": "PRIVATE"}}),), ("eligible",))
    assert not replace(trace, role="verification").to_dict()["spans"][-1]["features"]
    assert trace.root == replace(trace, spans=list(reversed(trace.spans))).root
    partial = Trace((final, branch, shared, retry)).to_dict()
    assert partial["missing"] == ["3"] and partial["uncertainty"] and not partial["complete"]
    with pytest.raises(ValueError, match="receipt"):
        Trace((shared, replace(branch, costs={"dollars": 2})))
    with pytest.raises(ValueError, match="prerequisite"):
        Trace((shared, replace(branch, start=0)))
    with pytest.raises(ValueError):
        Trace((replace(shared, parents=("2",)), branch))
    with pytest.raises(ValueError):
        Span("x", "private texts", 0, 0)
    with pytest.raises(ValueError):
        Span("x", "k", 0, -1)
    with pytest.raises(ValueError):
        Span("x", "k", 0, 1, costs={"tokens": 1})


def test_dsc_016_baseline() -> None:
    host = _host()
    goal = blueprint(host, Request(_TEXT)).goal
    assert goal
    suite = RegressionSuite(
        goal,
        {"test": lambda: True},
        lambda: True,
        lambda: {"python": "1"},
        {"python": "1"},
        ["behavior"],
    )
    samples = iter((0.10, 0.12, 0.11))

    def observe() -> list[dict]:
        return [
            {
                "accuracy": True,
                "behavior": True,
                "operating_cost": next(samples, 0.11),
                "p95_latency": 10,
            }
        ]

    result = suite.run(host, observe)
    assert result["ready"] and result["target_root"] == host.target_root
    interval = result["metrics"]["operating_cost"]
    assert interval["lower"] < 0.11 < interval["upper"] and interval["n"] == 3
    assert not replace(suite, reference=lambda: False).run(host, observe)["ready"]
    moved = iter(("1", "1", "2"))
    assert not replace(suite, environment=lambda: {"python": next(moved)}).run(host, observe)[
        "ready"
    ]
    assert not replace(suite, protected=["missing"]).run(host, observe)["ready"]
    exploratory = suite.run(replace(host, exploratory=True), observe)
    assert not exploratory["ready"] and exploratory["metrics"] and exploratory["limitations"]
    tests = iter((True, False, True))
    assert (
        "flaky"
        in replace(suite, tests={"regression": lambda: next(tests)}).run(host, observe)[
            "limitations"
        ][0]
    )
    assert not suite.run(host, lambda: [{}])["ready"]
    with pytest.raises(ValueError):
        replace(host.cohorts, verifications=host.cohorts.confirmations)
