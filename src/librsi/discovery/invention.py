"""Development-only candidate synthesis under an explicit search scope."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import combinations, product
from typing import Any

from ..identity import FrozenMap, digest
from ..representations import Environment, Procedure
from ..resources import Ledger
from ._architecture import Graph, Step
from ._artifact import Artifact
from ._spaces import Authority, ChangeSpace, recommend_space
from .records import label, labels, number

__all__ = [
    "Artifact",
    "Authority",
    "Graph",
    "Step",
    "ChangeSpace",
    "recommend_space",
    "compose",
    "Sample",
    "Synthesis",
    "synthesize",
    "Reformulation",
    "reformulate",
]

type Row = Mapping[str, Any]


def compose(
    baseline: Row,
    history: Sequence[Row],
    *,
    fields: Sequence[str],
    limit: int = 8,
    minimum_gain: float = 0,
) -> tuple[FrozenMap, ...]:
    """Combine measured, non-overlapping edits without running a provider."""
    allowed = set(labels(fields))
    if not allowed or not allowed <= baseline.keys() or type(limit) is not int or limit < 1:
        raise ValueError("supply known editable fields and a positive proposal limit")
    floor = number(minimum_gain)
    seen = {digest(baseline)}
    edits = []
    for trial in history:
        report = trial["search"]
        if report.get("error"):
            continue
        if report.get("source") != "development" or report.get("look") is not None:
            raise ValueError("only development trials may inform synthesis")
        config = trial["config"]
        seen.add(digest(config))
        if not report["feasible"] or number(report["gain"]) < floor:
            continue
        changes = {
            key: config[key]
            for key in allowed
            if key in config and digest(config[key]) != digest(baseline[key])
        }
        if changes:
            edits.append((label(trial["method"]), changes))
    result = []
    for (a, left), (b, right) in combinations(edits, 2):
        if a == b or left.keys() & right.keys():
            continue
        point = FrozenMap({**baseline, **left, **right})
        key = digest(point)
        if key not in seen:
            seen.add(key)
            result.append(point)
            if len(result) >= limit:
                break
    return tuple(result)


@dataclass(frozen=True, slots=True)
class Sample:
    """Development input and expected original output, never an assessment row."""

    case: str
    inputs: Mapping[str, Any]
    expected: Mapping[str, Any]
    role: str = "development"

    def __post_init__(self) -> None:
        label(self.case)
        if self.role != "development":
            raise ValueError("only development samples may be used for synthesis")
        object.__setattr__(self, "inputs", FrozenMap(self.inputs))
        object.__setattr__(self, "expected", FrozenMap(self.expected))


@dataclass(frozen=True, slots=True)
class Synthesis:
    artifact: Artifact | None
    attempts: tuple[FrozenMap, ...]
    baseline_correct: int
    correct: int
    cases: int
    development_root: str


type Builder = Callable[[tuple[Sample, ...], Ledger], Procedure]


def _pipeline(original: Procedure, operators: Sequence[Procedure]) -> Procedure:
    # A host implementation may use its name for routing. Only rename repeated
    # built-in expressions, whose semantics are independent of the label.
    names = set()
    stages = []
    for i, op in enumerate(operators):
        if op.name in names and op.implementation == "expression":
            op = replace(op, name=f"step-{i}-{op.name}")
        names.add(op.name)
        stages.append(op)
    return original.substitute(replace(original, implementation="pipeline", stages=tuple(stages)))


def synthesize(
    baseline: Procedure,
    operators: Sequence[Procedure],
    development: Sequence[Sample],
    *,
    goal: str,
    environment_id: str,
    ledger: Ledger,
    environment: Environment | None = None,
    builders: Sequence[Builder] = (),
    aliases: Mapping[str, str] | None = None,
    prepare: Callable[[Procedure, Ledger], None] | None = None,
    depth: int = 2,
    limit: int = 64,
) -> Synthesis:
    """Bounded enumerative composition with optional trusted preparation hooks.

    Every attempted construction consumes one evaluation and one compute unit,
    even if parsing or preparation fails. Stage execution uses the same ledger.
    """
    if type(depth) is not int or not 1 <= depth <= 8 or type(limit) is not int or limit < 1:
        raise ValueError("bound synthesis by a positive limit and depth up to eight")
    samples = tuple(development)
    if (
        not samples
        or any(not isinstance(x, Sample) for x in samples)
        or len({s.case for s in samples}) != len(samples)
    ):
        raise ValueError("supply distinct development samples")
    label(goal)
    label(environment_id)
    env = environment or Environment()
    equivalences = {label(k): label(v) for k, v in (aliases or {}).items()}

    def fingerprint(program: Procedure) -> str:
        # Alias declarations concern whole approved implementations. Include
        # configuration and signature so a rewrite cannot erase a parameter.
        snapshot = program.to_dict()
        # A host binding receives the complete Procedure and can dispatch by
        # stage name or parent. Only the built-ins treat these as metadata.
        if program.implementation in ("expression", "pipeline"):
            del snapshot["name"], snapshot["parent"]
        snapshot["implementation"] = equivalences.get(
            program.implementation, program.implementation
        )
        snapshot["stages"] = [fingerprint(p) for p in program.stages]
        return digest(snapshot)

    def measure(program: Procedure) -> int:
        return sum(
            digest(program.run(sample.inputs, ledger=ledger, environment=env))
            == digest(sample.expected)
            for sample in samples
        )

    ledger.charge(evaluations=1)
    best = original = measure(baseline)
    evidence_root = digest([(row.case, row.inputs, row.expected) for row in samples])
    seen = {fingerprint(baseline)}
    winner = None
    attempts: list[FrozenMap] = []

    def proposals():
        for builder in builders:
            yield builder, ()
        for length in range(1, depth + 1):
            for stages in product(operators, repeat=length):
                yield None, stages

    for builder, stages in proposals():
        if len(attempts) >= limit:
            break
        ledger.charge(evaluations=1, compute_units=1)
        attempt: dict[str, Any] = {"attempt": len(attempts) + 1}
        try:
            if builder is None:
                proposal = _pipeline(baseline, stages)
            else:
                supplied = builder(samples, ledger)
                if not isinstance(supplied, Procedure):
                    raise TypeError("builders must return an inert typed procedure")
                proposal = baseline.substitute(supplied)
            proposal._authorize(env)
            key = fingerprint(proposal)
            attempt.update(root=proposal.root, canonical=key)
            if key in seen:
                attempt["status"] = "duplicate"
            else:
                artifact = Artifact.create(
                    "procedure",
                    baseline.to_dict(),
                    proposal.to_dict(),
                    environment=environment_id,
                    goal=goal,
                    dependencies=env.dependencies,
                    parents=tuple(sorted({baseline.root, *(stage.root for stage in stages)})),
                    capabilities=tuple(sorted(set(proposal.capabilities))),
                    checks=("original-interface", "development-output"),
                )
                reconstructed = Procedure.from_dict(
                    artifact.apply(
                        baseline.to_dict(),
                        environment=environment_id,
                        goal=goal,
                        dependencies=env.dependencies,
                    )
                )
                if prepare:
                    prepare(reconstructed, ledger)
                correct = measure(reconstructed)
                seen.add(key)
                attempt.update(status="measured", correct=correct, artifact=artifact.root)
                if correct > best:
                    winner, best = artifact, correct
        except (SyntaxError, ValueError, TypeError, PermissionError, ArithmeticError) as exc:
            attempt.update(status="invalid", failure=type(exc).__name__)
        attempts.append(FrozenMap(attempt))
    return Synthesis(winner, tuple(attempts), original, best, len(samples), evidence_root)


@dataclass(frozen=True, slots=True)
class Reformulation:
    """A typed reduction with an explicit decoder and a host-owned original-domain check."""

    original: Procedure
    encoder: Procedure
    solver: Procedure
    decoder: Procedure
    assumptions: tuple[str, ...]
    goal: str
    verifier: str
    approximation: float | None = None

    def __post_init__(self) -> None:
        label(self.goal)
        label(self.verifier)
        if not self.assumptions:
            raise ValueError("state the domain and arithmetic assumptions")
        object.__setattr__(self, "assumptions", labels(self.assumptions))
        if self.approximation is not None:
            number(self.approximation, positive=True)
        _ = self.procedure  # Validate the complete reduction, including output ports.

    @property
    def procedure(self) -> Procedure:
        return _pipeline(self.original, (self.encoder, self.solver, self.decoder))

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return dict(
            schema=1,
            original=self.original.to_dict(),
            encoder=self.encoder.to_dict(),
            solver=self.solver.to_dict(),
            decoder=self.decoder.to_dict(),
            assumptions=list(self.assumptions),
            goal=self.goal,
            verifier=self.verifier,
            approximation=self.approximation,
            claim="checked-cases-only",
        )

    @classmethod
    def from_dict(cls, doc: Row) -> Reformulation:
        values = dict(doc)
        for key in ("original", "encoder", "solver", "decoder"):
            values[key] = Procedure.from_dict(values[key])
        values.pop("schema", None)
        values.pop("claim", None)
        result = cls(**values)
        if result.root != digest(doc):
            raise ValueError("unknown reformulation claim or version")
        return result

    def run(
        self,
        inputs: Row,
        *,
        ledger: Ledger,
        goal: str,
        check: Procedure,
        environment: Environment | None = None,
    ) -> FrozenMap:
        if (
            goal != self.goal
            or check.root != self.verifier
            or check.inputs != {"inputs": "object", "outputs": "object"}
            or check.outputs != {"ok": "boolean"}
        ):
            raise ValueError("the independent checker or original goal changed")
        check._authorize(environment or Environment())
        result = self.procedure.run(inputs, ledger=ledger, environment=environment)
        verified = check.run(
            {"inputs": inputs, "outputs": result}, ledger=ledger, environment=environment
        )
        if verified["ok"] is not True:
            raise ValueError("decoded result violates the original domain")
        return result


def reformulate(
    original: Procedure,
    *,
    encoders: Sequence[Procedure],
    solvers: Sequence[Procedure],
    decoders: Sequence[Procedure],
    goal: str,
    check: Procedure,
    assumptions: Sequence[str],
    limit: int = 32,
    approximation: float | None = None,
) -> tuple[Reformulation, ...]:
    """Join compatible factorizations before execution. The original verifier is mandatory."""
    if type(limit) is not int or limit <= 0:
        raise ValueError("bound the reduction search")
    if check.inputs != {"inputs": "object", "outputs": "object"} or check.outputs != {
        "ok": "boolean"
    }:
        raise ValueError("expected an original-domain checker")
    results = {}
    for encoder, solver, decoder in product(encoders, solvers, decoders):
        if (
            encoder.inputs != original.inputs
            or encoder.outputs != solver.inputs
            or solver.outputs != decoder.inputs
            or decoder.outputs != original.outputs
        ):
            continue
        candidate = Reformulation(
            original, encoder, solver, decoder, tuple(assumptions), goal, check.root, approximation
        )
        results[candidate.root] = candidate
        if len(results) == limit:
            break
    return tuple(results.values())
