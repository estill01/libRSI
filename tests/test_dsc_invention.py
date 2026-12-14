"""Invention is development work. An executable proposal carries no serving approval."""

import json
from dataclasses import replace
from typing import Any

import pytest

from librsi.discovery.invention import (
    Artifact,
    Authority,
    ChangeSpace,
    Graph,
    Reformulation,
    Sample,
    Step,
    compose,
    recommend_space,
    reformulate,
    synthesize,
)
from librsi.identity import digest
from librsi.representations import Environment, Procedure
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.symbolic import Expression, verify


def test_dsc_026_levels():
    spaces = (
        ChangeSpace("parameter", size=2, exit=0.2),
        ChangeSpace("implementation", entry=1),
        ChangeSpace("architecture", entry=1),
        ChangeSpace("reformulation", entry=0.1, requires=("solver",)),
    )
    permitted = tuple(s.level for s in spaces)
    observations = [dict(level="parameter", config={"temperature": x}) for x in (0, 0, 1)]
    assert recommend_space(spaces, permitted=permitted[:1])["choice"] == "parameter"
    closed = recommend_space(spaces, permitted=permitted[:1], history=observations)
    assert closed["choice"] is None and closed["trigger"] == "coverage"
    assert closed["coverage"]["parameter"]["tested"] == 2
    assert closed["exclusions"]["architecture"] == "permission"
    assert recommend_space(spaces, permitted=permitted, plateau=True)["choice"] == "implementation"
    skip = recommend_space(
        (*spaces[:2], replace(spaces[2], entry=0.1), spaces[3]),
        permitted=permitted,
        plateau=True,
        available=0.3,
        history=observations,
    )
    assert skip["choice"] == "architecture" and skip["costs"]["architecture"] == 0.3
    assert skip["history_root"] == digest(observations)
    assert skip["exclusions"] == {
        "implementation": "price",
        "reformulation": "capability",
        "parameter": "exhausted",
    }
    improved = (
        replace(spaces[0], version="2"),
        replace(spaces[1], gain=1),
        spaces[2],
        replace(spaces[3], gain=3),
    )
    advice = recommend_space(
        improved, permitted=permitted, capabilities=("solver",), history=observations
    )
    assert (
        advice["choice"] == "reformulation"
        and advice["exclusions"]["implementation"] == "no-positive-net"
    )
    assert advice["coverage"]["parameter"]["tested"] == 0
    with pytest.raises(ValueError):
        recommend_space(spaces, permitted=permitted, history=[dict(source="verification")])
    with pytest.raises(ValueError):
        recommend_space(spaces, permitted=("deploy",))
    with pytest.raises(ValueError):
        ChangeSpace("parameter", size=0)


X = {"x": "integer"}


def _operation(name, code):
    return Procedure(name, "algorithm", "expression", X, X, {"expressions": {"x": code}})


def test_dsc_027_synthesize():
    baseline = _operation("forecast", "x")
    a, b = _operation("increment", "x+1"), _operation("double", "2*x")
    samples = [Sample(str(x), {"x": x}, {"x": 2 * (x + 1)}) for x in (0, 1, 4)]
    forbidden = replace(a, implementation="absent")
    incompatible = replace(a, inputs={"x": "number"})
    deploy = replace(b, implementation="new")
    native = replace(a, implementation="increment")
    synonym = replace(a, implementation="plus-one")

    def prepare(candidate, ledger):
        if candidate.stages and candidate.stages[0].implementation == "new":
            raise SyntaxError("compilation failed")

    def run_increment(_, row, ledger):
        return {"x": row["x"] + 1}

    def build(rows, ledger):
        assert rows == tuple(samples)
        return replace(a, name=baseline.name)

    def invalid(rows, ledger):
        raise TypeError("unsupported host proposal")

    authorized = Environment(
        bindings={
            "new": run_increment,
            "increment": run_increment,
            "plus-one": run_increment,
        }
    )
    ledger = Ledger(Budget(evaluations=60))
    synthesis = synthesize(
        baseline,
        [a, b, forbidden, incompatible, deploy, native, synonym],
        samples,
        goal="accuracy",
        environment_id="processor",
        ledger=ledger,
        builders=(build, invalid),
        aliases={"plus-one": "increment"},
        prepare=prepare,
        environment=authorized,
        limit=23,
    )
    assert synthesis.correct == synthesis.cases == 3 and synthesis.baseline_correct == 0
    assert synthesis.artifact and ledger.usage["evaluations"] == 1 + len(synthesis.attempts) == 24
    assert {"PermissionError", "TypeError", "SyntaxError", "ValueError"} <= {
        t["failure"] for t in synthesis.attempts if t["status"] == "invalid"
    }
    assert synthesis.attempts[8]["status"] == "duplicate"
    assert synthesis.attempts[8]["canonical"] == synthesis.attempts[7]["canonical"]
    proposal = synthesis.artifact
    assert set(proposal.parents) == {baseline.root, a.root, b.root}
    actual = Procedure.from_dict(
        proposal.apply(baseline.to_dict(), environment="processor", goal="accuracy")
    )
    assert actual.stages == (a, b)
    assert actual.run({"x": 7}, ledger=ledger) == {"x": 16}
    assert actual.root not in (a.root, b.root)

    # A single host adapter can dispatch distinct operations by stage name.
    def dispatch(stage, row, account):
        return {"x": row["x"] * (2 if stage.name == "double" else 1)}

    copy = Procedure("copy", "algorithm", "dispatch", X, X)
    named = synthesize(
        baseline,
        [copy, replace(copy, name="double")],
        [Sample("named", {"x": 3}, {"x": 6})],
        depth=1,
        goal="double",
        environment_id="processor",
        environment=Environment(bindings={"dispatch": dispatch}),
        ledger=Ledger(Budget(3)),
    )
    assert named.correct == 1 and named.artifact
    assert [t["status"] for t in named.attempts] == ["measured", "measured"]
    with pytest.raises(ValueError):
        Sample("secret", {}, {}, "confirmation")
    with pytest.raises(ValueError):
        synthesize(baseline, [a], samples * 2, goal="a", environment_id="processor", ledger=ledger)
    with pytest.raises(BudgetExceeded):
        synthesize(
            baseline,
            [forbidden],
            samples,
            goal="a",
            environment_id="processor",
            ledger=Ledger(Budget(1)),
        )

    point = {"top_k": 1, "source": "none"}

    def trial(method, source="development", **kwargs):
        return dict(
            method=method,
            config={**point, **kwargs},
            search=dict(source=source, gain=0.1, feasible=True),
        )

    trials = [trial("recall", top_k=2), trial("format", source="development")]
    trials[1]["config"]["source"] = "notes"
    trials.extend([trials[0], dict(search={"error": "bad"})])
    assert compose(point, trials, fields=tuple(point)) == ({"top_k": 2, "source": "notes"},)
    assert not compose(point, trials, fields=tuple(point), minimum_gain=0.2)
    with pytest.raises(ValueError):
        compose(point, [trial("recall", "audit")], fields=tuple(point))
    with pytest.raises(ValueError):
        compose(point, trials, fields=("absent",))


def test_dsc_028_graphs():
    a = Step(_operation("model_a", "x+1"), {"x": "$.x"}, pure=True)
    b = replace(a, program=replace(a.program, name="model_b"))
    combine = Step(
        Procedure(
            "combine",
            "algorithm",
            "expression",
            {"a": "integer", "b": "integer"},
            X,
            {"expressions": {"x": "a+b"}},
        ),
        {"a": "model_a.x", "b": "model_b.x"},
        pure=True,
    )
    check = Step(
        Procedure(
            "check", "verify", "expression", X, {"ok": "boolean"}, {"expressions": {"ok": "x>=0"}}
        ),
        {"x": "combine.x"},
    )
    graph = Graph(
        (combine, check, a, b),
        X,
        {"answer": "combine.x"},
        mandatory=("check",),
        dependencies={"index": "1"},
    )
    env = Environment(dependencies={"index": "1"})
    retrieve = Step(
        replace(_operation("retrieve", "x*2"), kind="retrieval", dependencies={"index": "1"}),
        {"x": "$.x"},
    )
    richer = graph.insert(retrieve, rewire={"$.x": "retrieve.x"})
    assert richer.layers == (("retrieve",), ("model_a", "model_b"), ("combine",), ("check",))
    smaller = richer.simplify()
    assert len(smaller.steps) == 4
    for candidate, answer, cost in ((graph, 6, 4), (richer, 10, 5), (smaller, 10, 4)):
        account = Ledger(Budget())
        value = Graph.from_dict(candidate.to_dict()).run(
            {"x": 2}, ledger=account, workers=2, environment=env
        )
        assert value == {"answer": answer} and account.usage["compute_units"] == cost
    unused = Step(_operation("extra", "x"), {"x": "$.x"}, pure=True)
    assert smaller.insert(unused, rewire={}).simplify() == smaller
    cache = Step(
        replace(_operation("cache", "x"), kind="cache"), {"x": "$.x"}, cache=("index", "1")
    )
    cached = smaller.insert(cache, rewire={"$.x": "cache.x"})
    with pytest.raises(PermissionError):
        cached.run(
            {"x": 1}, ledger=Ledger(Budget()), environment=Environment(dependencies={"index": "2"})
        )
    with pytest.raises(ValueError, match="stale cache"):
        smaller.insert(replace(cache, cache=("index", "2")), rewire={})
    with pytest.raises(ValueError):
        replace(cache, cache=None)
    with pytest.raises(ValueError, match="cycle"):
        graph.edit(rewire={"$.x": "combine.x"})
    with pytest.raises(ValueError, match="incompatible"):
        graph.insert(
            replace(unused, program=replace(unused.program, inputs={"x": "number"})), rewire={}
        )
    with pytest.raises(ValueError, match="mandatory"):
        graph.edit(remove=("check",))
    equality = Step(
        Procedure(
            "original",
            "verify",
            "expression",
            {"actual": "integer", "reference": "integer"},
            {"ok": "boolean"},
            {"expressions": {"ok": "actual==reference"}},
        ),
        {"actual": "model_a.x", "reference": "$.x"},
    )
    checked = Graph((a, equality), X, {"value": "model_a.x"}, mandatory=("original",))
    transformed = Step(_operation("zero", "0"), {"x": "$.x"})
    with pytest.raises(ValueError, match="bypasses"):
        checked.insert(transformed, rewire={"$.x": "zero.x"})
    # Also bind the complete dataflow when the independent reference is computed.
    source = Step(_operation("source", "x+1"), {"x": "$.x"}, pure=True)
    reference = Step(_operation("reference", "x"), {"x": "source.x"}, pure=True)
    computed = replace(equality, ports={"actual": "model_a.x", "reference": "reference.x"})
    guarded = Graph(
        (a, source, reference, computed), X, {"value": "model_a.x"}, mandatory=("original",)
    )
    assert guarded.simplify() == guarded
    assert guarded.run({"x": 8}, ledger=Ledger(Budget())) == {"value": 9}
    replacements = tuple(Step(_operation(k, "0"), {"x": "$.x"}) for k in ("model_a", "source"))
    with pytest.raises(ValueError, match="reference"):
        guarded.edit(remove=("model_a", "source"), add=replacements)
    with pytest.raises(ValueError, match="reference"):
        Artifact.create(
            "graph",
            guarded.to_dict(),
            replace(guarded, steps=(*replacements, reference, computed)).to_dict(),
            environment="local",
            goal="answer",
        )
    with pytest.raises(ValueError, match="independent reference"):
        guarded.edit(remove=("model_a",), rewire={"model_a.x": "reference.x"})
    with pytest.raises(PermissionError, match="unauthorized"):
        guarded.validate_replacement(replace(guarded, capabilities=("extra",)))
    with pytest.raises(ValueError, match="mandatory"):
        richer.run({"x": -3}, ledger=Ledger(Budget()), environment=env)
    with pytest.raises(ValueError, match="mandatory"):
        replace(graph, outputs={"answer": "model_b.x"})
    with pytest.raises(ValueError):
        graph.edit(rewire={"model_b.x": "unused.y"})
    with pytest.raises(ValueError):
        replace(a, program=replace(a.program, capabilities=("external",)))
    with pytest.raises(PermissionError):
        graph.insert(
            replace(
                unused, pure=False, program=replace(unused.program, capabilities=("external",))
            ),
            rewire={},
        )
    with pytest.raises(ValueError):
        replace(graph, steps=(*graph.steps, a))
    with pytest.raises(ValueError):
        smaller.run({"x": 1}, environment=env, ledger=Ledger(Budget()), workers=0)
    artifact = Artifact.create(
        "graph", graph.to_dict(), smaller.to_dict(), environment="local", goal="answer"
    )
    assert artifact.candidate_root == smaller.root
    with pytest.raises(ValueError, match="mandatory"):
        Artifact.create(
            "graph",
            graph.to_dict(),
            replace(smaller, mandatory=()).to_dict(),
            environment="local",
            goal="answer",
        )


@pytest.mark.parametrize("reference", ["$.expected", "pair.expected"])
def test_graph_keeps_independent_reference_ports_private(reference):
    # The two outputs share a stage. Only one is available to the answer.
    pair = Step(
        Procedure(
            "pair",
            "algorithm",
            "expression",
            X,
            {"x": "integer", "expected": "integer"},
            {"expressions": {"x": "x+1", "expected": "2*x"}},
        ),
        {"x": "$.x"},
        pure=True,
    )
    check = Step(
        Procedure(
            "verify",
            "verify",
            "expression",
            {"actual": "integer", "expected": "integer"},
            {"ok": "boolean"},
            {"expressions": {"ok": "actual==expected"}},
        ),
        {"actual": "pair.x", "expected": reference},
    )
    graph = Graph((pair, check), {**X, "expected": "integer"}, {"answer": "pair.x"}, ("verify",))
    with pytest.raises(ValueError, match="mandatory verification failed"):
        graph.run({"x": 3, "expected": 6}, ledger=Ledger(Budget()))
    with pytest.raises(ValueError, match="independent reference"):
        graph.edit(rewire={"pair.x": reference})

    # Reconstructing a graph directly, or inserting a pass-through, must
    # enforce the same boundary. A legitimate use of the shared input works.
    copy = Step(_operation("copy", "x"), {"x": reference})
    with pytest.raises(ValueError, match="independent reference"):
        graph.insert(copy, rewire={"pair.x": "copy.x"})
    leaked = replace(
        graph,
        steps=(pair, replace(check, ports={"actual": reference, "expected": reference})),
        outputs={"answer": reference},
    )
    with pytest.raises(ValueError, match="independent reference"):
        Artifact.create(
            "graph", graph.to_dict(), leaked.to_dict(), environment="local", goal="exact"
        )
    solution = Step(_operation("twice", "2*x"), {"x": "$.x"})
    valid = graph.insert(solution, rewire={"pair.x": "twice.x"})
    assert valid.run({"x": 3, "expected": 6}, ledger=Ledger(Budget())) == {"answer": 6}


def test_dsc_029_reformulate():
    import z3  # type: ignore[import-untyped]

    jobs = {"jobs": "array"}
    schedule = {"starts": "array"}
    lengths = {"durations": "array"}
    result = {"solution": "array"}
    original = Procedure("scheduler", "algorithm", "greedy", jobs, schedule)
    encode = Procedure("translate", "encoder", "encode", jobs, lengths)
    optimize = Procedure("solve", "solver", "optimize", lengths, result)
    relaxed = replace(optimize, implementation="relaxed")
    decode = Procedure("translate-back", "decoder", "decode", result, schedule)
    checker = Procedure(
        "check", "verify", "feasible", {"inputs": "object", "outputs": "object"}, {"ok": "boolean"}
    )
    candidates = reformulate(
        original,
        encoders=(_operation("no", "x"), encode),
        solvers=(optimize, relaxed),
        decoders=(decode,),
        goal="makespan",
        check=checker,
        assumptions=("two positive jobs, one machine, integer time",),
    )
    good, bad = candidates

    def solve(program, values, ledger):
        a, b = z3.Ints("a b")
        time_a, time_b = values["durations"]
        optimizer = z3.Optimize()
        finish = z3.Int("finish")
        optimizer.add(a >= 0, b >= 0, finish >= a + time_a, finish >= b + time_b)
        if program.implementation == "optimize":
            optimizer.add(z3.Or(a + time_a <= b, b + time_b <= a))
        optimizer.minimize(finish)
        assert optimizer.check() == z3.sat
        return {"solution": [optimizer.model()[t].as_long() for t in (a, b)]}

    def verify_schedule(p, values, ledger):
        a, b = values["outputs"]["starts"]
        length_a, length_b = values["inputs"]["jobs"]
        return {
            "ok": min(a, b) >= 0
            and (a + length_a <= b or b + length_b <= a)
            and max(a + length_a, b + length_b) <= length_a + length_b
        }

    env = Environment(
        bindings={
            "encode": lambda p, x, account: {"durations": x["jobs"]},
            "decode": lambda p, x, account: {"starts": x["solution"]},
            "optimize": solve,
            "relaxed": solve,
            "feasible": verify_schedule,
        }
    )
    artifact = Artifact.create(
        "reformulation", original.to_dict(), good.to_dict(), goal="makespan", environment="solver"
    )
    proposal = Reformulation.from_dict(
        artifact.apply(original.to_dict(), goal="makespan", environment="solver")
    )
    ledger = Ledger(Budget())
    options: dict[str, Any] = dict(ledger=ledger, goal="makespan", check=checker, environment=env)
    assert proposal.run({"jobs": [3, 2]}, **options)["starts"] in ((0, 3), (2, 0))
    with pytest.raises(ValueError, match="violates"):
        bad.run({"jobs": [3, 2]}, **options)
    with pytest.raises(ValueError, match="changed"):
        good.run({"jobs": [3, 2]}, **{**options, "goal": "easy"})
    with pytest.raises(ValueError):
        replace(good, assumptions=())
    with pytest.raises(ValueError):
        Reformulation.from_dict({**good.to_dict(), "claim": "universal"})
    with pytest.raises(ValueError):
        Artifact.create(
            "reformulation", original.to_dict(), good.to_dict(), goal="other", environment="solver"
        )
    proof = verify(Expression("(x+1)*(x+1)"), Expression("x*x+2*x+1"), ledger=ledger)
    assert proof.status == "verified" and proof.record.root


def test_dsc_030_package(tmp_path):
    baseline = {"compute.py": "def solve(x): return x*2\n"}
    candidate = {"compute.py": "def solve(x): return x+x\n"}
    bound: dict[str, Any] = dict(
        goal="preserve-output",
        environment="isolated",
        source_root="source",
        dependencies={"python": "3"},
    )
    artifact = Artifact.create("code", baseline, candidate, **bound)
    revision = Artifact.from_dict(json.loads(json.dumps(artifact.to_dict())))
    working = tmp_path / "compute.py"
    working.write_text(baseline["compute.py"])

    def copy():
        return {"compute.py": working.read_text()}

    changed = revision.apply(copy(), **bound)
    assert copy() == baseline
    working.write_text(changed["compute.py"])
    assert digest(copy()) == revision.candidate_root == digest(candidate)
    working.write_text(revision.undo(copy(), **bound)["compute.py"])
    assert digest(copy()) == revision.baseline_root
    with pytest.raises(ValueError):
        revision.apply({"compute.py": "stale"}, **bound)
    with pytest.raises(ValueError):
        revision.apply(baseline, **{**bound, "source_root": "current"})
    with pytest.raises(ValueError):
        revision.undo(candidate, **{**bound, "environment": "deployment"})
    with pytest.raises(ValueError):
        Artifact.from_dict({**revision.to_dict(), "checks": ["tampered"]})
    for change in ({"../escape": "x"}, {"/absolute": "x"}, {"compute.py": "return x"}, baseline):
        with pytest.raises(ValueError):
            Artifact.create("code", baseline, change, **bound)
    with pytest.raises(ValueError):
        Artifact.create("binary", baseline, candidate, **bound)
    assert Artifact.create("config", {"temperature": 1}, {"temperature": 0}, **bound).checks == ()


def test_dsc_031_scope():
    budget = Ledger(Budget(10))
    budget.charge(evaluations=3)
    state = Authority(
        "plan",
        "accuracy",
        "score",
        "checkpoint",
        digest(budget.checkpoint()),
        incumbent="qualified",
        protected=("accuracy", "time"),
    )
    request = state.request(
        ChangeSpace("architecture", entry=5, exit=2),
        risks=("cache staleness",),
        checks=("fresh index",),
    )
    assert request["alternatives"] == ("retain-incumbent",)
    assert request["space"]["entry"] == 5 and request["space"]["exit"] == 2
    options = dict(approval_id="consent", plan=request["plan"])
    denied = state.decide(request, accept=False, **options)
    assert denied.permitted == state.permitted and denied.incumbent == state.incumbent
    granted = state.decide(request, accept=True, **options)
    assert set(granted.permitted) == {"parameter", "architecture"}
    recovered = Authority.from_dict(granted.to_dict())
    broad = ChangeSpace("architecture", entry=5, exit=2)
    assert recovered.allows(broad)
    assert not recovered.allows(replace(broad, version="2"))
    advice = recommend_space((ChangeSpace("parameter"), broad), permitted=recovered, plateau=True)
    assert advice["choice"] == "architecture" and advice["return_costs"]["architecture"] == 2
    rejected = recommend_space(
        (ChangeSpace("parameter"), replace(broad, entry=6)), permitted=recovered, plateau=True
    )
    assert rejected["choice"] is None and rejected["exclusions"]["architecture"] == "changed-space"
    # The price for leaving an approved space is pinned just like the entry price.
    back: dict[str, Any] = dict(
        permitted=recovered, current="architecture", plateau=True, available=1
    )
    retreat = recommend_space((ChangeSpace("parameter"), broad), **back)
    assert retreat["choice"] is None and retreat["exclusions"]["parameter"] == "price"
    with pytest.raises(ValueError, match="approved current space"):
        recommend_space((ChangeSpace("parameter"), replace(broad, exit=0)), **back)
    assert recovered.decide(request, accept=True, **options) == granted
    assert (recovered.protected, recovered.ledger_root) == (state.protected, state.ledger_root)
    assert budget.remaining_evaluations == 7
    with pytest.raises(ValueError):
        recovered.decide(request, accept=False, **options)
    with pytest.raises(ValueError):
        state.decide(request, accept=True, approval_id="consent", plan="different")
    for identity in ("goal", "evaluator", "ledger_root", "checkpoint"):
        update: dict[str, Any] = {identity: "new"}
        with pytest.raises(ValueError):
            replace(state, **update).decide(request, accept=True, **options)
        with pytest.raises(ValueError):
            replace(granted, **update).decide(request, accept=True, **options)
    with pytest.raises(ValueError):
        state.decide({**request, "checks": ()}, accept=True, **options)
