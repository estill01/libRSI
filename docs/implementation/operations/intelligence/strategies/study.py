"""Generate the frozen matched ledger with an installed libRSI. No network or deployment."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from librsi.discovery.knowledge import Catalog
from librsi.discovery.learning import ResearchMemory
from librsi.identity import canonical_json, digest
from librsi.intelligence.selection import Offer, Selection, choose
from librsi.reasoning.prompt import reasoning_prompt

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE))
from proposal import request  # noqa: E402
from routes import Sources, check, clock  # noqa: E402


@dataclass(frozen=True)
class Task:
    window: str
    hint: int
    index: int

    @property
    def key(self) -> str:
        return f"{self.window}/{self.hint}/{self.index}"

    def panel(self, design: dict, name: str, count: int) -> list[int]:
        if self.window == "development":
            center = self.hint + (-23, -5, 5, 14)[self.index]
        else:
            center = self.hint + design["biases"][self.index]
            if self.window == "later":
                center += design["later_shift"][self.index]
        prefix = f"{design['seed']}/{self.key}/{name}/"
        return [
            center + sha256(f"{prefix}{i}".encode()).digest()[0] % 41 - 20 for i in range(count)
        ]

    def context(self, design: dict) -> dict:
        idx = -1 if self.window == "development" else self.index
        return {
            "hint": self.hint,
            "direct": 10000 if idx in design["volume_rate"] else 12000,
            "share": idx not in design["no_disclosure"],
            "setup": design["costly_setup" if idx in design["high_setup"] else "ordinary_setup"],
        }


@dataclass(frozen=True)
class History:
    root: str
    gains: dict[tuple[int, str], list[int]]


def selection(design: dict, host: dict, arm: str, history: History | None) -> Selection:
    """No family bias, probe, future panel, phase or matched rival result is an input."""
    if (arm == "automatic") != (history is not None):
        raise ValueError("Only automatic selection uses development")
    ceiling = design["uses"] * (host["direct"] - 3000 - 12 * min(design["cutoffs"]))
    offers = []
    for name, source in design["routes"].items():
        if history is None and arm != name:
            continue
        benefit, width = ceiling, 0
        if history is not None:
            gains = history.gains[host["hint"], name]
            check(len(gains) == design["development"], "Incomplete evidence")
            discount = (12000 - host["direct"]) * design["uses"]
            benefit = min(ceiling, sum(gains) // len(gains) - discount)
            width = (max(gains) - min(gains)) // 4
        blocked = not host["share"] and name in ("model", "delegate")
        offers.append(
            Offer(
                name,
                source["kind"],
                (f"metered/{name}/v1",),
                benefit=benefit,
                uncertainty=width,
                cost=source["fee"],
                delay=source["seconds"],
                verification=design["verification_cost"],
                implementation=host["setup"] + design["uses"] * design["overhead"],
                blocked=("disclosure",) if blocked else (),
            )
        )
    plan = choose(
        offers,
        context=host,
        available=design["cash_limit"],
        delay_price=design["delay_price"],
        binding=history.root if history else None,
    )
    return Selection.verify(plan.to_dict(), expected=plan.root)


def observe(sources: Sources, task: Task, arm: str, plan: Selection) -> dict:
    design = sources.design
    dispatched = plan.choice
    choice = dispatched or "stop"
    host = task.context(design)
    row: dict = {
        "task": task.key,
        "arm": arm,
        "choice": choice,
        "selection": plan.root,
        "training": plan.binding,
        "reason": plan.reason,
        "quotes": {
            key: {
                "benefit": item["offer"]["benefit"],
                "width": item["offer"]["uncertainty"],
                "cash": int(item["total"]),
                "net": int(item["net"]),
                "reasons": list(item["reasons"]),
            }
            for key, item in plan.estimates.items()
        },
        "cutoff": None,
        "probes": [],
        "evaluations": 0,
        "verify": [],
        "outcome": [],
        "status": "stop",
        "seconds": 0,
        "fee": 0,
        "verification": 0,
        "implementation": 0,
        "gross": 0,
        "uses": 0,
    }
    if dispatched is not None:
        check(plan.estimates[choice]["eligible"], "Ineligible dispatch")
        source = design["routes"][choice]
        samples = task.panel(design, "probe", {"local": 1, "delegate": 8}.get(choice, 0))
        k = sources.acquire(choice, task.hint, samples, f"{task.key}/{arm}")
        menu = design["cutoffs"]
        if choice in ("local", "compute"):
            work = len(menu) if k is None else menu.index(k) + 1
        elif choice == "delegate":
            work = len(samples) * len(menu)
        else:
            work = 1
        row.update(
            status="withheld",
            cutoff=k,
            probes=samples,
            evaluations=work,
            seconds=source["seconds"],
            fee=source["fee"],
        )
        if k is not None:
            check(k in menu, "Invalid proposal")
            gain = design["uses"] * (host["direct"] - 3000 - 12 * k)
            quoted = row["quotes"][choice]["cash"] + row["seconds"] * design["delay_price"]
            scores = [
                1000 - max(0, d - k)
                for d in task.panel(design, "verify", design["verification_batches"])
            ]
            row.update(verification=design["verification_cost"], verify=scores)
            if min(scores) < design["floor"]:
                row["status"] = "quality_veto"
            elif gain <= quoted:
                row["status"] = "cost_veto"
            else:
                outcomes = [
                    1000 - max(0, d - k)
                    for d in task.panel(design, "outcome", design["outcome_batches"])
                ]
                failed = min(outcomes) < design["floor"]
                row.update(
                    status="breach" if failed else "saved",
                    outcome=outcomes,
                    implementation=host["setup"] + design["uses"] * design["overhead"],
                    uses=design["uses"],
                    gross=-design["breach_loss"] if failed else gain,
                )
    cash = row["fee"] + row["verification"] + row["implementation"]
    delay = row["seconds"] * design["delay_price"]
    check(cash <= design["cash_limit"], "Exceeded cap")
    return dict(row, cash=cash, delay_cost=delay, net=row["gross"] - cash - delay)


def develop(directory: Path, sources: Sources) -> tuple[list[dict], History]:
    """Read the learner's observations only after closing and reopening its development store."""
    db = directory / "development.db"
    entries = []
    identities = {}
    design = sources.design
    with ResearchMemory(db, profile="host", clock=clock) as memory:
        for hint in design["hints"]:
            for index in range(design["development"]):
                task = Task("development", hint, index)
                for arm in design["routes"]:
                    plan = selection(design, task.context(design), arm, None)
                    row = observe(sources, task, arm, plan)
                    check(plan.choice == arm, "Every development offer must be measured")
                    episode = plan.episode(
                        run_id=f"{task.key}/{arm}",
                        lineage=(task.key,),
                        before=0,
                        after=row["gross"],
                        elapsed=row["seconds"],
                        cost=row["cash"],
                    )
                    check(plan.realized(episode)["outcomes"] == {arm: row["net"]}, "Accounting")
                    root = memory.record(episode)
                    entries.append(dict(row, episode=root))
                    identities[episode.run_id] = (hint, arm, root)
    observations = defaultdict(list)
    with ResearchMemory(db, profile="host", clock=clock) as replay:
        episodes = replay.episodes()
        for sample in episodes:
            hint, arm, root = identities.pop(sample.run_id)
            check(
                sample.root == root and sample.choice == arm and sample.status == "observed",
                "Changed episode",
            )
            observations[hint, arm].append(sample.observation["after"])
    check(not identities, "Missing development evidence")
    return entries, History(digest(sorted(record.root for record in episodes)), dict(observations))


def run() -> list[dict]:
    design = json.loads((HERE / "design-v1.json").read_bytes())
    model = json.loads((HERE / "model-v1.json").read_bytes())
    check(
        model["source"] == "predeclared-stand-in"
        and model["forwarded"] == design["fallback_model"]
        and model["prompt_sha256"]
        == sha256(reasoning_prompt(request(design)).encode()).hexdigest(),
        "Changed model basis",
    )
    with TemporaryDirectory() as tmp, Catalog(profile="original", clock=clock) as owner:
        directory = Path(tmp)
        sources = Sources(directory, design, model["forwarded"], owner)
        ledger, history = develop(directory, sources)
        for window in ("assessment", "later"):
            for hint in design["hints"]:
                for index in range(design["families"]):
                    task = Task(window, hint, index)
                    for arm in (*design["routes"], "automatic"):
                        plan = selection(
                            design,
                            task.context(design),
                            arm,
                            history if arm == "automatic" else None,
                        )
                        ledger.append(observe(sources, task, arm, plan))
    return ledger


if __name__ == "__main__":
    for result in run():
        print(canonical_json(result))
