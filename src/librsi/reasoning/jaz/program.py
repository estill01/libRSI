"""JAZ as a reasoning backend, executable procedure and interactive search method."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from importlib.metadata import version
from typing import TYPE_CHECKING, Any

from ...identity import FrozenMap, canonical_json, digest
from ...representations import Environment, Procedure
from ..inference import search_prompt, search_proposal
from ..prompt import reasoning_prompt, reasoning_result_from_text
from ..records import ReasoningRequest, ReasoningResult
from .session import Explorer

if TYPE_CHECKING:
    from ...resources import Ledger
    from ...search import Proposal, SearchContext


@dataclass(frozen=True)
class JAZBackend:
    explorer: Explorer
    ledger: Ledger

    def respond(self, request: ReasoningRequest) -> ReasoningResult:
        result = self.explorer.explore(request.root, reasoning_prompt(request), ledger=self.ledger)
        proposed = reasoning_result_from_text(request, canonical_json(result.proposal))
        return replace(
            proposed, metadata={"discovery_root": result.root, "model_id": result.model_id}
        )


@dataclass(frozen=True)
class JAZProposer:
    explorer: Explorer

    def propose(self, context: SearchContext) -> Proposal | None:
        prompt = search_prompt(context)
        result = self.explorer.explore(digest(prompt), prompt, ledger=context.ledger)
        return search_proposal(
            result.proposal,
            context,
            {
                "discovery_root": result.root,
                "model_id": result.model_id,
                "session_id": result.session_id,
            },
        )


@dataclass(frozen=True)
class DiscoveredStrategy:
    """Run a versioned numeric strategy from the REPL under search supervision."""

    procedure: Procedure

    def propose(self, context: SearchContext) -> Mapping[str, Any] | None:
        if self.procedure.kind != "strategy":
            raise ValueError("expected a strategy procedure")
        values: dict[str, Any] = {
            "count": len(context.trials),
            "remaining": context.remaining,
            "seed": context.seed,
        }
        values.update({"draw_" + k: v for k, v in context.space.sample(context.seed).items()})
        if context.best:
            values["score"] = context.best.scores[0]
            values.update({"best_" + k: v for k, v in context.best.config.items()})
        if not values.keys() >= self.procedure.inputs.keys():
            return None
        config = self.procedure.run(
            {k: values[k] for k in self.procedure.inputs}, ledger=context.ledger
        )
        return context.space.validate(config)


def jaz_program(
    name: str, instructions: str, *, model_id: str, parameters: Mapping[str, Any] | None = None
) -> Procedure:
    return Procedure(
        name,
        "jaz",
        "jaz.invoke",
        {"task": "text"},
        {"result": "text"},
        {"instructions": instructions},
        parameters or {},
        capabilities=("investigate",),
        dependencies={"jaz-lang": version("jaz-lang"), "model": model_id},
    )


def jaz_environment(explorer: Explorer) -> Environment:
    def investigate(program: Procedure, inputs: FrozenMap, ledger: Ledger) -> Mapping[str, Any]:
        if "investigate" not in program.capabilities:
            raise PermissionError("undeclared JAZ capability")
        task = canonical_json(
            {"instructions": program.config["instructions"], "task": inputs["task"]}
        )
        result = explorer.explore(digest((program.root, inputs)), task, ledger=ledger)
        return {"result": canonical_json(result.proposal)}

    return Environment(
        {"jaz.invoke": investigate},
        frozenset({"investigate"}),
        {"jaz-lang": version("jaz-lang"), "model": explorer.model.model_id},
    )
