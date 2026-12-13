"""Bridge the search engine to the established proposal and reasoning ports."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from ..comparison import CandidateProposer, SearchProposal, SearchRequest
from ..identity import FrozenMap, digest
from ..interventions import CandidateSnapshot
from ..reasoning import ReasoningBackend, ReasoningRequest, ReasoningResult
from ..resources import Ledger
from .engine import Evaluate, search
from .records import Strategy
from .space import Space


class Abstained(RuntimeError):
    """A provider could not justify a nonempty native SearchProposal."""


@dataclass(frozen=True)
class SearchProposer:
    """Use a consumer's intervention builder without inventing supporting evidence."""

    evaluate: Evaluate
    build: Callable[[SearchRequest, FrozenMap], CandidateSnapshot]
    ledger: Ledger
    strategy: str | Sequence[str] = "adaptive"
    strategies: Mapping[str, Strategy] | None = None
    seed: int = 0
    max_trials: int | None = None
    directory: Path | None = None

    def propose(self, request: SearchRequest) -> SearchProposal:
        baseline = request.contract.baseline.snapshot
        result = search(
            Space.from_dict(request.search_space),
            self.evaluate,
            strategy=self.strategy,
            strategies=self.strategies,
            seed=self.seed,
            max_trials=self.max_trials,
            ledger=self.ledger.child(request.root),
            exclude=(baseline.state,),
            problem_id=request.root,
            checkpoint=None if self.directory is None else self.directory / f"{request.root}.json",
        )
        if not result.trials:
            raise Abstained(f"no development candidate ({result.stop_reason})")
        front = set(result.front)
        top = sorted(result.trials, key=lambda t: (t in front, t.scores), reverse=True)[
            : request.maximum_candidates
        ]
        candidates = []
        for trial in top:
            candidate = self.build(request, trial.config)
            if digest(candidate.snapshot.state) != digest(trial.config):
                raise ValueError("intervention changed the searched configuration")
            candidates.append(candidate)
        return SearchProposal.create(
            request=request,
            candidates=candidates,
            rationale=(
                f"Development search {result.root} produced {len(result.trials)} observations",
                "Independent comparison and approval remain required",
            ),
        )


@dataclass(frozen=True)
class ProposalBackend:
    """Adapt any exact CandidateProposer for use as AdaptiveLoop's reasoning backend."""

    proposer: CandidateProposer
    request_for: Callable[[ReasoningRequest], SearchRequest]
    reflection: ReasoningBackend | None = None

    def respond(self, request: ReasoningRequest) -> ReasoningResult:
        if request.kind == "reflection" and self.reflection is not None:
            return self.reflection.respond(request)
        if request.kind != "hypothesis-generation":
            raise ValueError("proposal backend requires hypothesis generation")
        search_request = self.request_for(request)
        if search_request.contract.baseline.snapshot != request.target_snapshot:
            raise ValueError("proposal contract has a different baseline")
        proposal = self.proposer.propose(search_request)
        if type(proposal) is not SearchProposal or proposal.request != search_request:
            raise ValueError("candidate proposer returned a different search request")
        if len(proposal.candidates) < 2:
            raise Abstained("adaptive investigation requires competing candidates")
        hypotheses = [
            {
                "statement": f"Test proposed revision {candidate.snapshot.root} against the baseline",
                "causal_model": {"configuration": candidate.snapshot.state},
                "predictions": [
                    {objective.metric.metric_id: objective.metric.direction}
                    for objective in search_request.contract.objectives
                ],
                "confidence": 0.5,
            }
            for candidate in proposal.candidates
        ]
        return ReasoningResult.propose(
            request=request,
            content={"hypotheses": hypotheses},
            metadata={"search_proposal": proposal.root, "search_request": search_request.root},
        )
