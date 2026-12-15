"""Content-checked JAZ turn journals and per-invocation capability boundaries."""

from __future__ import annotations

import json
import sqlite3
from _thread import LockType
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
from contextvars import Context
from dataclasses import dataclass, field, replace
from importlib.metadata import version
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Any

from ...identity import FrozenMap, canonical_json, digest, thaw
from ...records import Observation
from ...representations import Procedure, arithmetic
from ..dspy import dspy_program
from ..inference import Model

if TYPE_CHECKING:
    from ...resources import Ledger

type Experiment = Callable[[Procedure, FrozenMap, Ledger], Mapping[str, Any]]

_CONTRACT = """Use a single JSON command per turn. Do not write Python.
{"op":"read","name":"key"} reads an allowed development record or saved artifact.
{"op":"artifact","name":"key","value":...} saves session-local analysis.
{"op":"calculate","expression":"...","variables":{"x":1}} computes bounded arithmetic.
{"op":"define","name":"p","kind":"algorithm","inputs":["x"],"expressions":{"y":"x+2"}} builds a reusable function.
For kind "strategy" the available inputs are seed, count, remaining, score, best_KEY and draw_KEY.
Arithmetic accepts numbers, variables, + - * / % //, powers **0 through **8, comparisons, ternary expressions, min max abs sqrt log exp round sin cos.
{"op":"define","name":"p","kind":"dspy","instructions":"...","demos":[{"task":"...","result":"..."}]} proposes a DSPy predictor.
{"op":"try","name":"p","inputs":{"x":2}} runs a defined arithmetic function.
{"op":"experiment","name":"p","case":"id"} measures against a development record when granted.
{"op":"finish","name":"p","proposal":...} returns your proposal. Omit name if there is no procedure.
All outputs are proposals. You have no qualification or application authority."""


@dataclass
class _Review:
    """Process-local authority. A copied observation alone cannot reinstate a review."""

    issued_for: str | None = None
    current: tuple[Observation, str] | None = None
    generation: int = 0
    applying: bool = False
    lock: LockType = field(default_factory=Lock, repr=False)

    def begin(self) -> int:
        with self.lock:
            if self.applying:
                raise RuntimeError("retry validation after the pending procedure application")
            self.generation += 1
            self.current = None
            return self.generation

    def finish(self, generation: int, receipt: Observation) -> None:
        with self.lock:
            if generation != self.generation:
                raise ValueError("a newer validation superseded this review")
            if receipt.value["passed"]:
                self.current = (receipt, receipt.root)

    def require_current(self, receipt: Observation) -> None:
        # Called under the lock. Only exact, locally issued observations qualify.
        if (
            type(receipt) is not Observation
            or not self.current
            or receipt is not self.current[0]
            or receipt.root != self.current[1]
            or digest(receipt.identity_payload()) != self.current[1]
        ):
            raise ValueError("require the latest successful independent review")

    @contextmanager
    def application(self, receipt: Observation) -> Iterator[None]:
        with self.lock:
            self.require_current(receipt)
            if self.applying:
                raise RuntimeError("another procedure application is in progress")
            self.applying = True
        try:
            # Never hold a lock across a user-supplied operation.
            yield
        finally:
            with self.lock:
                self.applying = False


@dataclass(frozen=True)
class Discovery:
    session_id: str
    model_id: str
    turns: tuple[FrozenMap, ...]
    root: str
    _review: _Review = field(default_factory=_Review, init=False, repr=False, compare=False)

    def _fingerprint(self) -> str:
        return digest((self.session_id, self.model_id, self.root, self.turns))

    def _check_source(self) -> None:
        if self._review.issued_for != self._fingerprint():
            raise ValueError("use the unchanged discovery returned by Explorer.explore")

    @property
    def proposal(self) -> Any:
        return thaw(self.turns[-1]["observation"]["proposal"])

    @property
    def procedures(self) -> dict[str, Procedure]:
        programs = {}
        for turn in self.turns:
            observation = turn["observation"]
            if "procedure" not in observation:
                continue
            program = Procedure.from_dict(observation["procedure"])
            if program.root != observation["root"]:
                raise ValueError("the discovery contains a changed procedure")
            if program.jaz_origin is None:
                # Older journals still describe generated code. Do not let a
                # missing provenance field turn it into an operator registration.
                program = replace(
                    program, jaz_origin=digest(("legacy-jaz", self.session_id, self.model_id))
                )
            programs[program.name] = program
        return programs

    @property
    def candidate(self) -> Procedure | None:
        name = self.turns[-1]["observation"].get("name")
        return self.procedures[name] if name else None

    @property
    def artifacts(self) -> FrozenMap:
        return FrozenMap(
            {o["artifact"]: o["value"] for t in self.turns if "artifact" in (o := t["observation"])}
        )

    def validate(
        self, *, reviewer_id: str, evaluate: Callable[[Procedure, Ledger], bool], ledger: Ledger
    ) -> Observation:
        """Replace the current review. Native governance still decides activation."""
        generation = self._review.begin()
        self._check_source()
        program = self.candidate
        if (
            not program
            or not isinstance(reviewer_id, str)
            or not reviewer_id.strip()
            or reviewer_id.strip() != reviewer_id
            or reviewer_id == self.model_id
        ):
            raise ValueError("supply a candidate and independent evaluator")
        sub = ledger.child("validation")
        sub.charge(evaluations=1)
        snapshot = program.snapshot
        passed = evaluate(program, sub)
        if type(passed) is not bool:
            raise ValueError("independent validation requires a boolean")
        sub.check()
        self._check_source()
        if snapshot != program.snapshot:
            raise ValueError("a reviewer cannot modify the procedure it reviews")
        receipt = Observation(
            kind="procedure.validation",
            target_snapshot=snapshot,
            value={"reviewer_id": reviewer_id, "discovery_root": self.root, "passed": passed},
            source_refs=(snapshot.ref,),
        )
        self._review.finish(generation, receipt)
        return receipt

    def _reviewed(self, receipt: Observation) -> Procedure:
        """Resolve the exact final revision through the latest live successful review."""
        self._check_source()
        with self._review.lock:
            self._review.require_current(receipt)
        program = self.candidate
        if (
            not program
            or not program.jaz_origin
            or not receipt.valid
            or receipt.kind != "procedure.validation"
            or receipt.value["passed"] is not True
            or receipt.value["discovery_root"] != self.root
            or receipt.value["reviewer_id"] == self.model_id
            or receipt.target_snapshot != program.snapshot
            or receipt.source_refs != (program.snapshot.ref,)
        ):
            raise ValueError("the review does not match the generated procedure")
        return program

    def distill(self, instructions: str, *, model_id: str | None = None) -> Procedure:
        """Translate actual successful development executions into DSPy examples."""
        program = self.candidate
        revisions = set()
        if program:
            revisions.add(program.root)
            # A journal from before origin tagging records the old final
            # program root on the try command. Never include an earlier revision.
            for turn in reversed(self.turns):
                observation = turn["observation"]
                if observation.get("procedure", {}).get("name") == program.name:
                    revisions.add(observation["root"])
                    break
        demos = [
            {
                "task": canonical_json(json.loads(turn["command"])["inputs"]),
                "result": canonical_json(o["outputs"]),
            }
            for turn in self.turns
            if "outputs" in (o := turn["observation"]) and o["root"] in revisions
        ]
        if not program or not demos:
            raise ValueError("distillation requires observed executions of the final revision")
        return replace(
            dspy_program(program.name, instructions, demos=demos, model_id=model_id),
            parent=program.root,
            jaz_origin=program.jaz_origin,
        )


@dataclass(frozen=True)
class Explorer:
    """A JAZ agent with a JSON command REPL and a host-supplied model.

    The supplied knowledge is an explicit read grant. An optional experiment
    callback must be pure, bounded, and restricted to the supplied development
    records. It cannot see the qualification cohort through this interface.
    """

    model: Model
    path: Path | str = ":memory:"
    knowledge: Mapping[str, Mapping[str, Any]] = field(default_factory=FrozenMap)
    experiment: Experiment | None = None
    experiment_id: str | None = None
    max_turns: int = 8

    def __post_init__(self) -> None:
        if type(self.max_turns) is not int or not 1 <= self.max_turns <= 128:
            raise ValueError("provide a turn limit in [1,128]")
        if self.experiment is None and self.experiment_id is not None:
            raise ValueError("cannot identify an absent experiment")
        if self.experiment is not None and (
            not self.experiment_id or not self.experiment_id.strip()
        ):
            raise ValueError("version the experiment grant")
        if any(
            not isinstance(v, Mapping)
            or v.get("stage", "development") not in ("development", "training")
            for v in self.knowledge.values()
        ):
            raise ValueError("only development records may enter the exploratory environment")
        object.__setattr__(self, "knowledge", FrozenMap(self.knowledge))

    def explore(
        self, session_id: str, task: str, *, ledger: Ledger, recover: bool = False
    ) -> Discovery:
        """Resume only exact sessions. Ambiguous interrupted calls need reconciliation."""
        from .driver import invoke

        if type(recover) is not bool:
            raise TypeError("recover must be an explicit boolean")
        if not session_id.strip() or not task.strip():
            raise ValueError("expected a session identity and task")
        local = ledger.child(session_id)
        local.check()
        identity = digest(
            (
                session_id,
                task,
                self.knowledge,
                self.model.model_id,
                self.experiment_id,
                self.max_turns,
                _CONTRACT,
                version("jaz-lang"),
            )
        )
        with closing(sqlite3.connect(self.path)) as db:
            session = _Session(self, db, local, session_id, identity)
            session.load(recover)
            if not session.finished:
                Context().run(invoke, session, task, _CONTRACT)
            if not session.finished:
                raise RuntimeError("JAZ returned without a final proposal")
            # The journal checksums include timing. Logical discovery identity excludes it.
            root = digest(
                (identity, [(t["command"], t["observation"], t["done"]) for t in session.turns])
            )
            result = Discovery(session_id, self.model.model_id, tuple(session.turns), root)
            result._review.issued_for = result._fingerprint()
            return result


@dataclass
class _Session:
    explorer: Explorer
    db: sqlite3.Connection
    ledger: Ledger
    key: str
    head: str
    turns: list[FrozenMap] = field(default_factory=list)
    pending: bool = False

    @property
    def finished(self) -> bool:
        return bool(self.turns and self.turns[-1]["done"])

    def load(self, recover: bool) -> None:
        self.db.execute("""CREATE TABLE IF NOT EXISTS jaz_turns (
            session TEXT, idx INTEGER, parent TEXT NOT NULL, content TEXT, root TEXT,
            PRIMARY KEY(session,idx))""")
        rows = self.db.execute(
            "SELECT idx,parent,content,root FROM jaz_turns WHERE session=? ORDER BY idx",
            (self.key,),
        )
        for idx, parent, raw, root in rows:
            if parent != self.head or idx != len(self.turns) or self.finished or self.pending:
                raise ValueError("JAZ request drift or invalid journal chain")
            if raw is None and root is None:
                self.pending = True
                continue
            item = FrozenMap(json.loads(raw))
            if digest((parent, item)) != root:
                raise ValueError("corrupt JAZ journal")
            self.turns.append(item)
            self.head = root
        if self.pending:
            if not recover:
                raise RuntimeError(
                    "interrupted model or experiment call, reconcile usage before recover=True"
                )
            self.save("", {"error": "interrupted, outcome unknown"}, done=False)

    def begin(self) -> None:
        if len(self.turns) >= self.explorer.max_turns:
            raise RuntimeError("JAZ turn limit reached")
        self.ledger.check()
        # Commit intent first. A second worker cannot issue the same turn.
        with self.db:
            self.db.execute(
                "INSERT INTO jaz_turns VALUES (?,?,?,NULL,NULL)",
                (self.key, len(self.turns), self.head),
            )
        self.pending = True

    def save(self, command: str, observation: Mapping[str, Any], *, done: bool) -> None:
        row = FrozenMap(
            {
                "command": command,
                "observation": observation,
                "done": done,
                "usage": self.ledger.usage,
            }
        )
        head = digest((self.head, row))
        with self.db:
            result = self.db.execute(
                "UPDATE jaz_turns SET content=?,root=? WHERE session=? AND idx=? AND content IS NULL",
                (canonical_json(row), head, self.key, len(self.turns)),
            )
            if result.rowcount != 1:
                raise RuntimeError("JAZ turn already reconciled")
        self.pending = False
        self.turns.append(row)
        self.head = head

    def execute(self, command: str) -> tuple[bool, Mapping[str, Any]]:
        self.ledger.charge(compute_units=1)
        try:
            value = json.loads(command)
            if not isinstance(value, dict):
                raise ValueError("expected a JSON command")
            cmd = FrozenMap(value)
            observation = self._execute(cmd)
            if len(canonical_json(observation).encode()) > 256 * 1024:
                raise ValueError("observation exceeds size limit")
            done = cmd["op"] == "finish"
        except (KeyError, TypeError, ValueError, RecursionError) as exc:
            # Never forward exception messages from an external adapter.
            observation = {
                "error": type(exc).__name__,
                "guidance": "Check the command and available grants",
            }
            done = False
        self.ledger.check()
        self.save(command, observation, done=done)
        return done, observation

    def _execute(self, cmd: FrozenMap) -> Mapping[str, Any]:
        prior = Discovery(self.key, self.explorer.model.model_id, tuple(self.turns), self.head)
        name = cmd.get("name")
        op = cmd["op"]
        if op == "calculate":
            return {"value": arithmetic(cmd["expression"], cmd.get("variables", {}))}
        if op == "finish" and (name is None or name in prior.procedures):
            return {"proposal": cmd["proposal"], "name": name}
        if not isinstance(name, str) or not name.strip():
            raise ValueError("expected a command name")
        if op == "read":
            return {
                "value": prior.artifacts[name]
                if name in prior.artifacts
                else self.explorer.knowledge[name]
            }
        if op == "artifact" and name not in self.explorer.knowledge:
            return {"artifact": name, "value": cmd["value"]}
        if op == "define":
            for field_name in ("inputs", "outputs"):
                if field_name in cmd:
                    names = cmd[field_name]
                    if not isinstance(names, tuple) or len(set(names)) != len(names):
                        raise ValueError("expected an array of distinct field names")
            if cmd["kind"] == "dspy":
                program = dspy_program(
                    name,
                    cmd["instructions"],
                    inputs=cmd.get("inputs", ("task",)),
                    outputs=cmd.get("outputs", ("result",)),
                    demos=cmd.get("demos", ()),
                )
            elif cmd["kind"] in ("algorithm", "strategy"):
                program = Procedure(
                    name,
                    cmd["kind"],
                    "expression",
                    {k: "number" for k in cmd["inputs"]},
                    {k: "number" for k in cmd["expressions"]},
                    {"expressions": cmd["expressions"]},
                )
            else:
                raise ValueError("unsupported procedure kind")
            origin = digest(
                ("jaz.v1", self.key, self.explorer.model.model_id, len(self.turns), cmd)
            )
            program = replace(program, jaz_origin=origin)
            if name in prior.procedures:
                program = prior.procedures[name].substitute(program)
            return {"procedure": program.to_dict(), "root": program.root}
        if op == "try":
            program = prior.procedures[name]
            if program.implementation != "expression":
                raise ValueError("try requires an arithmetic function")
            self.ledger.charge(evaluations=1)
            return {"root": program.root, "outputs": program.run(cmd["inputs"], ledger=self.ledger)}
        if op == "experiment" and self.explorer.experiment is not None:
            program = prior.procedures[name]
            case = FrozenMap(self.explorer.knowledge[cmd["case"]])
            self.ledger.charge(evaluations=1)
            scores = self.explorer.experiment(program, case, self.ledger.child("experiment"))
            return {"root": program.root, "scores": FrozenMap(scores)}
        raise ValueError("unsupported or unauthorized command")
