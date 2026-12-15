"""Deterministic ask/tell search with bounded parallel batches and durable progress."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile
from typing import Any, Literal
from uuid import uuid4

from ..identity import FrozenMap, canonical_json, digest
from ..resources import Ledger
from .history import _check_names, _Shortlist
from .portfolio import Portfolio, reward
from .records import Proposal, SearchContext, SearchResult, Strategy, Trial, scores
from .space import Dimension, Space, _decode_dimensions
from .strategies import BUILTINS, ConstraintStrategy, Grid, OrderedProbe

type Config = Mapping[str, Any]
type InputSpace = Space | Mapping[str, Dimension | Sequence[Any]]
type Evaluate = Callable[[FrozenMap], Sequence[float]]
type Meter = Literal["evaluations", "compute_units"]


@dataclass(frozen=True)
class Ticket:
    """One charged candidate. Return scores to the issuing session in ask order."""

    config: FrozenMap
    strategy: str
    seed: int
    forecast: FrozenMap
    dimensions: FrozenMap
    provenance: FrozenMap
    operation_id: str | None

    @classmethod
    def restore(cls, row: Config) -> Ticket:
        return cls(
            FrozenMap(row["config"]),
            row["strategy"],
            row["seed"],
            FrozenMap(row["forecast"]),
            FrozenMap(row["dimensions"]),
            FrozenMap(row["provenance"]),
            row.get("operation_id"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "config": self.config.to_dict(),
            "strategy": self.strategy,
            "seed": self.seed,
            "forecast": self.forecast.to_dict(),
            "dimensions": self.dimensions.to_dict(),
            "provenance": self.provenance.to_dict(),
            "operation_id": self.operation_id,
        }


class SearchSession:
    """Single coordinator. Workers can evaluate issued immutable tickets in parallel."""

    def __init__(
        self,
        space: InputSpace,
        *,
        ledger: Ledger,
        strategy: str | Sequence[str] = "adaptive",
        seed: int = 0,
        max_trials: int | None = None,
        selector: Config | None = None,
        checkpoint: str | Path | None = None,
        problem_id: str = "",
        family: str = "",
        strategies: Mapping[str, Strategy] | None = None,
        baseline: Sequence[float] | None = None,
        exclude: Sequence[Config] = (),
        feasible: Callable[[FrozenMap], bool] | None = None,
        equivalent: Callable[[FrozenMap], Any] | None = None,
        allow_discovery: bool = False,
        evaluation_meter: Meter = "evaluations",
    ):
        if type(seed) is not int or (
            max_trials is not None and (type(max_trials) is not int or max_trials < 0)
        ):
            raise ValueError("expected an integer seed and nonnegative trial limit")
        if type(allow_discovery) is not bool:
            raise ValueError("dimension discovery requires an explicit boolean")
        if evaluation_meter not in ("evaluations", "compute_units") or (
            evaluation_meter == "compute_units" and max_trials is None
        ):
            raise ValueError(
                "use evaluations or explicitly bound nested compute_units with max_trials"
            )
        if checkpoint is not None and (not isinstance(problem_id, str) or not problem_id.strip()):
            raise ValueError(
                "checkpoint requires versioned problem_id including the evaluator and constraints"
            )
        self.space = space if isinstance(space, Space) else Space(space)
        self.ledger = ledger
        self._seed = seed
        self._max = max_trials
        self._meter = evaluation_meter
        self._allow = allow_discovery
        self._feasible = feasible
        self._equivalent = equivalent

        def normalize_exclusion(item: Config) -> FrozenMap:
            try:
                return self.space.validate(item)
            except ValueError:
                # An incumbent can lie outside the proposed replacement space.
                return FrozenMap(item)

        self._excluded = tuple(normalize_exclusion(item) for item in exclude)
        self._seen = {self._key(item) for item in self._excluded}
        self._trials: list[Trial] = []
        self._pending: list[Ticket] = []
        self._queue: list[Ticket] = []
        self._answers: dict[str, tuple[float, ...]] = {}
        self._resume_end = 0
        self._legacy_catalog_trials = 0
        self._best = scores(baseline) if baseline is not None else None
        self._stop = "paused"
        self._path = Path(checkpoint) if checkpoint is not None else None
        custom = dict(strategies or {})
        _check_names(custom)
        self._portfolio = Portfolio(self.space, strategy, custom, selector, family)
        self._identity = digest(
            {
                "schema": 2,
                "space": self.space.root,
                "strategy": strategy,
                "seed": seed,
                "problem": problem_id,
                "family": family,
                "selector": self._portfolio.config,
                "baseline": self._best,
                "exclude": self._excluded,
                "custom": list(custom),
                "discovery": allow_discovery,
                "meter": self._meter,
                "filters": [feasible is not None, equivalent is not None],
            }
        )
        if self._path and self._path.exists():
            document = json.loads(self._path.read_text(encoding="utf-8"))
            data = document["data"]
            if digest(data) != document["root"] or data["request"] != self._identity:
                raise ValueError("search checkpoint content or request identity mismatch")
            self._restore(data)

    def _restore(self, data: Config) -> None:
        """Replay feedback in the order it was available to each proposal.

        A parallel batch can issue several tickets before observing its first
        result. Reconstruct forecasts without calling the proposers or evaluator.
        """
        policy = self._portfolio
        methods = data["methods"]
        if (
            not methods
            or not set(methods) <= policy.available.keys() | data["selector"]["programs"].keys()
        ):
            raise ValueError("checkpoint has unavailable search methods")
        completed = data["trials"]
        # Old checkpoints suppressed rediscovered trees from any family.
        # Validate every previously issued ticket under its original rule,
        # including paid work still outstanding. New asks use today's rule.
        count = len(completed) + len(data["outstanding"])
        legacy = data.get("legacy_catalog_trials", count)
        if type(legacy) is not int or not 0 <= legacy <= count:
            raise ValueError("invalid legacy catalog trial count")
        issued: list[Ticket] = []
        operations: set[str] = set()

        def advance(count: int) -> None:
            if type(count) is not int or not len(self._trials) <= count <= min(
                len(completed), len(issued)
            ):
                raise ValueError("invalid observation order")
            while len(self._trials) < count:
                index = len(self._trials)
                row = completed[index]
                trial = self._observe(issued[index], scores(row["scores"]))
                if digest(trial.to_dict()) != digest(row):
                    raise ValueError("invalid saved search observation")

        for index, row in enumerate((*completed, *data["outstanding"])):
            ticket = Ticket.restore(row)
            advance(ticket.forecast["observations"])
            pending = issued[len(self._trials) :]
            rng = Random(f"{self._seed}:{index}")
            rankings = dict(
                policy.ranking(
                    self._trials,
                    rng.getrandbits(32),
                    [t.strategy for t in pending],
                    legacy_catalog=index < legacy,
                )
            )
            expanded = self._expand(_decode_dimensions(ticket.dimensions))
            if (
                digest(expanded.validate(ticket.config)) != digest(ticket.config)
                or not self._eligible(ticket.config)
                or ticket.strategy not in methods
                or digest(rankings.get(ticket.strategy)) != digest(ticket.forecast)
                or (pending and ticket.dimensions)
                or any(t.dimensions for t in pending)
            ):
                raise ValueError("invalid saved search proposal or forecast")
            if index >= len(completed):
                op = ticket.operation_id
                if not isinstance(op, str) or len(op) != 32 or op in operations:
                    raise ValueError("invalid outstanding evaluation identity")
                operations.add(op)
                if "answer" in row:
                    answer = row["answer"]
                    if not isinstance(answer, dict) or not isinstance(answer.get("scores"), list):
                        raise ValueError("invalid buffered answer")
                    values = scores(answer["scores"])
                    if self._receipt(ticket, values) != answer:
                        raise ValueError("buffered answer does not match its ticket")
                    self._answers[op] = values
            self._seen.add(self._key(ticket.config))
            issued.append(ticket)
        advance(len(completed))
        if policy.names != methods or digest(policy.config) != digest(data["selector"]):
            raise ValueError("selector state differs from recorded search observations")
        self._legacy_catalog_trials = legacy
        self._queue = issued[len(completed) :]
        self._resume_end = len(issued)

    def _receipt(self, ticket: Ticket, values: tuple[float, ...]) -> dict[str, Any]:
        root = digest(["search.answer.v1", self._identity, ticket.to_dict(), values])
        return {"scores": list(values), "root": root}

    def _outstanding(self, ticket: Ticket) -> dict[str, Any]:
        row = ticket.to_dict()
        key = ticket.operation_id
        if key is not None and key in self._answers:
            row["answer"] = self._receipt(ticket, self._answers[key])
        return row

    def _save(self) -> None:
        if not self._path:
            return
        data = {
            "request": self._identity,
            "trials": [t.to_dict() for t in self._trials],
            "outstanding": [self._outstanding(ticket) for ticket in (*self._pending, *self._queue)],
            "selector": self._portfolio.config,
            "methods": self._portfolio.names,
            "legacy_catalog_trials": self._legacy_catalog_trials,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            "w", encoding="utf-8", dir=self._path.parent, delete_on_close=False
        ) as stream:
            # Keep the exact canonical envelope while encoding the history once.
            body = canonical_json(data)
            root = hashlib.sha256(body.encode("utf-8")).hexdigest()
            stream.write('{"data":' + body + ',"root":"' + root + '"}')
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(stream.name, self._path)
        if os.name == "posix":
            directory = os.open(self._path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)

    def _expand(self, dims: Mapping[str, Dimension]) -> Space:
        if not dims:
            return self.space
        if not self._allow:
            raise ValueError("dimension discovery is disabled")
        return self.space.extend(dims)

    def _key(self, config: FrozenMap) -> str:
        return digest(self._equivalent(config) if self._equivalent else config)

    def _eligible(self, config: FrozenMap) -> bool:
        return self._key(config) not in self._seen and (
            self._feasible is None or self._feasible(config)
        )

    def _issue(self) -> Ticket:
        # Persist the operation identity before charging. The caller may have
        # checkpointed the parent ledger midway through a multi-case evaluation.
        ticket = self._queue[0]
        account = self.ledger.child(ticket.strategy)
        charged = account.charge(
            evaluations=int(self._meter == "evaluations"),
            compute_units=int(self._meter == "compute_units"),
            operation_id=ticket.operation_id,
        )
        if not charged and ticket.operation_id not in self._answers:
            # A duplicate invoice confirms payment only. The branch may have
            # been stopped since the interrupted ticket was first issued.
            account.check()
        self._pending.append(self._queue.pop(0))
        return ticket

    def _completed(self, ticket: Ticket, result: Sequence[float]) -> tuple[float, ...]:
        """Check the billed branch when the fresh answer is ready, before saving it."""
        observed = scores(result)
        self.ledger.child(ticket.strategy).check()
        return observed

    def _observe(self, ticket: Ticket, observed: tuple[float, ...]) -> Trial:
        if self._best is not None and len(self._best) != len(observed):
            raise ValueError("development score dimension changed")
        expanded = self._expand(_decode_dimensions(ticket.dimensions))
        gain = reward(observed, self._best)
        if self._best is None or observed > self._best:
            self._best = observed
        trial = Trial(
            ticket.config,
            observed,
            ticket.strategy,
            ticket.seed,
            gain,
            ticket.forecast,
            ticket.dimensions,
            ticket.provenance,
        )
        self._trials.append(trial)
        self._portfolio.record(trial)
        self.space = expanded
        return trial

    def ask(self) -> Ticket | None:
        """Reserve and issue one new evaluation. Abstention consumes no evaluation."""
        self.ledger.check()
        while self._queue:
            if self._max is not None and self._max < self._resume_end:
                raise ValueError("trial limit excludes outstanding search work")
            key = self._queue[0].operation_id
            if key is None or key not in self._answers:
                return self._issue()
            if self._pending:
                return None  # Apply this result only after its predecessors.
            # Use the original invoice. A resumed ledger recognizes a charge
            # already paid, while a new ledger must cover the pending batch.
            ticket = self._issue()
            values = self._answers.pop(key)
            try:
                # The buffered result was completed before the interruption.
                self._accept(ticket, values)
            except ValueError:
                # A recovered first score can reveal a later shape error.
                self._save()
                raise
            self.ledger.check()
        if len(self._trials) < self._resume_end:
            return None  # Finish the interrupted batch before proposing more.
        index = len(self._trials) + len(self._pending)
        remaining = (
            self.ledger.remaining_evaluations if self._meter == "evaluations" else self._max or 0
        )
        if self._max is not None:
            remaining = min(remaining, self._max - index)
        policy = self._portfolio
        if remaining <= 0:
            self._stop = "limit" if self._max is not None and index >= self._max else "budget"
            return None
        if policy.adaptive and policy.plateau >= 2 * policy.config["patience"]:
            self._stop = "stagnation"
            return None
        if any(ticket.dimensions for ticket in self._pending):
            return None
        rng = Random(f"{self._seed}:{index}")
        ranking = policy.ranking(
            self._trials, rng.getrandbits(32), [t.strategy for t in self._pending]
        )
        for name, forecast in ranking:
            method = policy.available[name]
            account = self.ledger.child(name)
            # Provider proposals may consume money. Only inexpensive native methods retry
            # collisions automatically. Exhaustive enumeration streams past exclusions.
            attempts = 32 if name in BUILTINS or name in policy.programs else 1
            # Only the native implementation is known to filter locally. A
            # provider subclass can charge for, or override, a single proposal.
            solver = type(method) is ConstraintStrategy
            if isinstance(method, Grid) or solver:
                attempts = 1
            for retry in range(attempts):
                account.check()
                context = SearchContext(
                    self.space,
                    tuple(self._trials),
                    rng.getrandbits(32),
                    account,
                    remaining,
                    self._excluded + tuple(t.config for t in self._pending),
                    retry,
                )
                point: Mapping[str, Any] | Proposal | None
                if type(method) is ConstraintStrategy or isinstance(
                    method, Grid | OrderedProbe | _Shortlist
                ):
                    # Stream candidates through the host filter inside each
                    # enumerator. The integer solver has its own model cap.
                    point = method.first_eligible(context, self._eligible)
                else:
                    point = method.propose(context)
                if point is None:
                    break
                proposal = point if isinstance(point, Proposal) else Proposal(point)
                if proposal.dimensions and self._pending:
                    break
                expanded = self._expand(proposal.dimensions)
                config = expanded.validate(proposal.config)
                if not solver and not self._eligible(config):
                    continue
                dims = FrozenMap({k: d.to_dict() for k, d in proposal.dimensions.items()})
                ticket = Ticket(
                    config,
                    name,
                    context.seed,
                    forecast,
                    dims,
                    FrozenMap(proposal.provenance),
                    uuid4().hex if self._path else None,
                )
                self._queue.append(ticket)
                self._seen.add(self._key(config))
                self._stop = "paused"
                self._save()
                return self._issue()
        self._stop = (
            "exhausted"
            if all(isinstance(policy.available[name], Grid) for name in policy.names)
            else "abstained"
        )
        return None

    def tell(self, ticket: Ticket, result: Sequence[float]) -> Trial:
        if not self._pending or self._pending[0] is not ticket:
            raise ValueError("observation must match the next outstanding ticket")
        return self._accept(ticket, self._completed(ticket, result))

    def _accept(self, ticket: Ticket, values: tuple[float, ...]) -> Trial:
        trial = self._observe(ticket, values)
        self._pending.pop(0)
        self._save()
        return trial

    def _batch(self, pool: ThreadPoolExecutor, evaluate: Evaluate, tickets: list[Ticket]) -> None:
        """Save completed work in completion order. Learn only in issue order."""

        def run(ticket: Ticket) -> tuple[float, ...]:
            self.ledger.child(ticket.strategy).check()
            return self._completed(ticket, evaluate(ticket.config))

        if not self._path:
            results = pool.map(run, tickets)
            for ticket, result in zip(tickets, results, strict=True):
                self._accept(ticket, result)
            return
        futures = {pool.submit(run, ticket): ticket for ticket in tickets}
        errors: dict[str, BaseException] = {}
        for future in as_completed(futures):
            done = futures[future]
            key = done.operation_id
            assert key is not None
            error = future.exception()
            if error is not None:
                errors[key] = error
                continue
            self._answers[key] = future.result()
            while self._pending:
                ticket = self._pending[0]
                op = ticket.operation_id
                assert op is not None
                if op not in self._answers:
                    break
                values = self._answers.pop(op)
                try:
                    self._observe(ticket, values)
                except ValueError as exc:
                    errors[op] = exc
                    break
                self._pending.pop(0)
            self._save()
        # Do not cancel successful peers when the first callback raises.
        # Keep deterministic exception selection independent of scheduling.
        for ticket in tickets:
            if ticket.operation_id is not None and ticket.operation_id in errors:
                raise errors[ticket.operation_id]

    def result(self) -> SearchResult:
        return SearchResult(tuple(self._trials), self._portfolio.config, self._stop, self.space)


def search(
    space: InputSpace,
    evaluate: Evaluate,
    *,
    ledger: Ledger,
    strategy: str | Sequence[str] = "adaptive",
    seed: int = 0,
    max_trials: int | None = None,
    selector: Config | None = None,
    checkpoint: str | Path | None = None,
    problem_id: str = "",
    family: str = "",
    workers: int = 1,
    strategies: Mapping[str, Strategy] | None = None,
    baseline: Sequence[float] | None = None,
    exclude: Sequence[Config] = (),
    feasible: Callable[[FrozenMap], bool] | None = None,
    equivalent: Callable[[FrozenMap], Any] | None = None,
    allow_discovery: bool = False,
    evaluation_meter: Meter = "evaluations",
) -> SearchResult:
    """Optimize development scores only, under one shared, caller-owned ledger."""
    if type(workers) is not int or workers <= 0:
        raise ValueError("workers must be a positive integer")
    session = SearchSession(
        space,
        ledger=ledger,
        strategy=strategy,
        seed=seed,
        max_trials=max_trials,
        selector=selector,
        checkpoint=checkpoint,
        problem_id=problem_id,
        family=family,
        strategies=strategies,
        baseline=baseline,
        exclude=exclude,
        feasible=feasible,
        equivalent=equivalent,
        allow_discovery=allow_discovery,
        evaluation_meter=evaluation_meter,
    )
    if workers == 1:
        while ticket := session.ask():
            session.tell(ticket, evaluate(ticket.config))
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while True:
                tickets = []
                for _ in range(workers):
                    ticket = session.ask()
                    if ticket is None:
                        break
                    tickets.append(ticket)
                if not tickets:
                    break
                session._batch(pool, evaluate, tickets)
    return session.result()
