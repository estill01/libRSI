"""Design and panel reservation. Nothing in this module invokes a tested policy."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path
from typing import Any

from librsi.experimental import paired_power
from librsi.identity import digest

ARCHIVE = Path(__file__).resolve().parents[2] / "docs/benchmarks/discovery"
INPUTS = ARCHIVE / "inputs"
PANELS = ("qualification", "replication")
REGIMES = ("stable", "novel", "reversal")
ARMS = ("incumbent", "expert", "alternative", "adaptive", "grid", "discovery")
ABLATIONS = (
    "without_diagnosis",
    "without_invention",
    "without_information",
    "without_routing",
    "without_ceiling",
    "without_diagnosis_invention",
    "shuffled_diagnosis",
)
SELF = ("prior", "adaptive", "transfer", "frozen", "learner", "without_transfer")
REFERENCE = 173902
REGISTERED = "3f2ca9992514aa9f3b76b42bef794beabb09b90fdf83ea3a0d1052d4ecd582a6"
# Six application contrasts and three distinct demand regimes on two fresh panels.
FAMILY = (6 + len(REGIMES)) * len(PANELS)
# Two-sided error control over both panels. All additional contrasts are secondary.
ALPHA = 0.05
DEVELOPMENT = {"development": 8, "confirmation": 9, "verification": 9, "audit": 4}
CAPS = {"calls": 1024, "seconds": 180, "remote_calls": 0, "dollars": 0}
HORIZONS = (1, 32, 512)
DEFAULT_RULES = {
    "estimand": "paired mean retained quality at common cap, loss and verification included",
    "analysis": "collapse seeds within entity, paired Student intervals Bonferroni over 18 primary claims",
    "power": "normal paired test, design effect is distance beyond practical boundary",
    "look": "one fixed analysis per panel, no feedback or sample replacement",
    "censoring": "unsuccessful attempts charged, timeout or invalid held-out output scores zero",
    "failure": "retain incumbent on rejected change, miss if target unsupported",
    "utility": "one unit per point of quality, expense 0.01 units per second of elapsed work",
    "budget": "same wall and access ceilings, setup, trials, failures, checks and final inference metered",
    "checkpoint": "incumbent at entry and retained version at cap, no interpolation",
    "sampling": "seeded SHA-256 rank within source, whole entities, holdout labels unavailable to optimizers",
    "equivalence": "both interval ends strictly inside the predeclared practical margin",
    "gate": "8 development entities, 3 disjoint 3-entity confirmation/verification pairs, 4 audit entities. Each finite batch is a local gate only.",
    "comparison": "fixed comparator or tuning on development, current library adaptive and grid search, versus integrated discovery. Lock results before holdout.",
    "replicates": "for repeated seeds, same entity, model class and development access. Average within entity before inference.",
    "primary": "discovery minus expert, learner minus adaptive by regime for self",
}
METHODS = {
    "retrieval": "BM25 k1 and length tuning, char TF-IDF, optional lexical expansion, score fusion and query routing. One-at-a-time removals, paired diagnosis/invention removal and shuffled control.",
    "llm": "local conditional n-gram model trained on other modules. One call context selected per seed per unseen file. Compare receiver-only, tuned context and uncertainty-triggered second prompt. Exact attribute and compile check.",
    "math": "log1p, expm1, sin or tanh with finite 0<abs(x)<0.5. Warm, interleave, median of at least 5 repeated batches. Reject reference tolerance failures.",
    "software": "clean copies of packaging.utils, real lockfile names and independent invalid-name checks. Warm, interleave, median of at least 5 repeated batches. Reject semantic changes.",
    "operations": "event dispatch, static priority alternatives, bounded beam and conditional routing. Only resource-limited runs enter arm means. No unlimited solver scores.",
    "ml": "train preprocessing within disjoint training set. Tune regularized logistic and forest models on development. Same final access, distinct seeds within each entity.",
    "self": "6 images per stream, sequential decision under ordinary, attenuated or reversed contrast. Fixed training split only. Compare prior bounded library search, adaptive search, transfer, frozen method, learned method and learned policy without transfer. First and last steps reported.",
}
CONTROLS = {
    "plateau": "stop or request review",
    "delayed": "retain early costs before a late return",
    "misleading": "ignore proxy-only improvement",
    "confounding": "require independent intervention",
    "interaction": "check joint effects",
    "rare": "retain protected strata",
    "reversal": "report regression separately",
    "stale": "exclude incompatible memory",
    "infeasible": "retain incumbent",
    "null": "seed 84942, 10000 normal panels, 4 looks x 3 candidates, family alpha .05",
}


@dataclass(frozen=True)
class Design:
    domain: str
    source: str
    sampling_unit: str
    metric: str
    protection: str
    comparators: tuple[str, str]
    margin: float
    planned_sd: float
    target: float
    groups: int = 40
    seeds: tuple[int, ...] = (7,)

    @property
    def arms(self) -> tuple[str, ...]:
        if self.domain == "self":
            return SELF
        return ARMS + (ABLATIONS if self.domain == "retrieval" else ())

    @property
    def minimum(self) -> int:
        return self.groups * (len(REGIMES) if self.domain == "self" else 1)

    def power(self, groups: int) -> float:
        if groups < 2:
            return 0.0
        return paired_power(groups, effect=self.margin, sd=self.planned_sd, comparisons=FAMILY)


DESIGNS = (
    Design(
        "retrieval",
        "SciPy 1.18.1 special documentation, BSD-3-Clause",
        "source API with an independently authored See Also link, exclude self",
        "binary nDCG@10",
        "keep empty rankings, recall@10, query latency, index build",
        ("tuned BM25", "character TF-IDF"),
        0.13,
        0.20,
        0.5,
    ),
    Design(
        "llm",
        "scikit-learn 1.10.0 Python test modules, BSD-3-Clause",
        "source file with a masked attribute call, group duplicate task contexts",
        "exact callable restoration and compilation",
        "no source execution, escalation and token charges",
        ("context-tuned masked language model", "full-context model with syntax check"),
        0.33,
        0.50,
        0.65,
        seeds=(7, 43, 101),
    ),
    Design(
        "math",
        "NumPy 2.5.5 float64 validation vectors, BSD-3-Clause",
        "distinct finite validation input grouped by bit pattern",
        "5000 / (5000 + nanoseconds per 128 element vector)",
        "original domain, reference ULP tolerance, report compilation",
        ("NumPy vectorized", "reuse output allocation"),
        0.10,
        0.15,
        0.70,
    ),
    Design(
        "software",
        "packaging 26.4, Apache-2.0 or BSD-2-Clause, libRSI uv.lock",
        "independent distribution name in dependency manifest",
        "300 / (300 + nanoseconds per normalization)",
        "validation, name semantics and exceptions, latency, memory",
        ("released optimized implementation", "bounded memoization"),
        0.10,
        0.15,
        0.65,
    ),
    Design(
        "operations",
        "job-shop-lib 1.7.2 MIT, public benchmark_instances.json",
        "public job shop instance with at most 480 operations",
        "published lower bound / feasible makespan",
        "independent non-overlap, precedence, duration checks, 250 ms per schedule",
        ("bounded beam search", "most work remaining"),
        0.05,
        0.075,
        0.80,
    ),
    Design(
        "ml",
        "UCI Wine and Wisconsin Diagnostic via scikit-learn 1.10.0, CC BY 4.0",
        "distinct observation, equal numbers from each dataset per held-out panel",
        "one minus half squared probability error",
        "no entity overlap, fit on training only, subgroup errors and calibration",
        ("tuned regularized logistic regression", "random forest search"),
        0.10,
        0.15,
        0.95,
        seeds=(7, 43, 101),
    ),
    Design(
        "self",
        "UCI handwritten digits via scikit-learn 1.10.0, CC BY 4.0",
        "stream of disjoint digit images with separately held outcomes, no writer IDs",
        "mean accuracy of retained search decisions under contrast shift",
        "no held-out training, report reversals, failures and recovery",
        ("direct adaptive search", "frozen research policy"),
        0.20,
        0.25,
        0.8,
        groups=32,
        seeds=(7, 43),
    ),
)
DOMAINS = {d.domain: d for d in DESIGNS}


def stream_seed(phase: str, seed: int) -> int:
    """Registered replicate IDs spawn independent panel-specific random streams."""
    if phase not in PANELS:
        return seed
    return int(digest(["offline-v1", phase, seed])[:8], 16)


def assignment(
    design: Design, sources: Mapping[str, Sequence[str]], seed: int
) -> dict[str, list[str]]:
    """Assign whole source identities by rank. Sampling never reads a response."""
    counts = {**DEVELOPMENT, **dict.fromkeys(PANELS, design.minimum)}
    panels: dict[str, list[str]] = {name: [] for name in (*counts, "training")}
    if not sources or design.minimum % len(sources):
        raise ValueError("supply balanced source strata")
    for i, (source, items) in enumerate(sorted(sources.items())):
        units = sorted(items, key=lambda k: digest([seed, design.domain, source, k]))
        offset = 0
        for stage, size in counts.items():
            count = size // len(sources) + int(i < size % len(sources))
            panels[stage] += units[offset : offset + count]
            offset += count
        if len(units) < offset:
            raise ValueError(f"low power or insufficient unused groups for {source}")
        panels["training"] += units[offset:]
    flat = [k for members in panels.values() for k in members]
    if len(set(flat)) != len(flat):
        raise ValueError("duplicate entity across study partitions")
    return panels


def freeze(
    design: Design,
    panels: Mapping[str, Sequence[str]],
    *,
    seed: int,
    inputs: str,
    original: str | None = None,
) -> dict[str, Any]:
    """Any changed protocol or selected identity creates another study."""
    ids = [item for panel in panels.values() for item in panel]
    if len(set(ids)) != len(ids):
        raise ValueError("cannot reuse a protected panel")
    groups = min(len(panels[phase]) for phase in PANELS)
    independent = groups // (len(REGIMES) if design.domain == "self" else 1)
    power = design.power(independent)
    body = {
        "domain": asdict(design),
        "version": 1,
        "seed": seed,
        "panels": {k: {"n": len(v), "sha256": digest(v)} for k, v in panels.items()},
        "inputs": inputs,
        "arms": design.arms,
        "caps": CAPS,
        "rules": DEFAULT_RULES,
        "horizons": HORIZONS,
        "controls": CONTROLS,
        "method": METHODS[design.domain],
        "family": FAMILY,
        "alpha": ALPHA,
    }
    root = digest(body)
    return {
        **body,
        "root": root,
        "exploratory": original is not None and original != root,
        "power": round(power, 8),
        "low_power": power < 0.80 or independent < design.groups,
    }


def reserve(path: Path, assignments: Mapping[str, Sequence[str]]) -> None:
    """Use atomic per-unit markers, including across renewed protocol versions."""
    path.mkdir(parents=True, exist_ok=True)
    for phase in PANELS:
        for entity in assignments[phase]:
            try:
                (path / digest(entity)).touch(exist_ok=False)
            except FileExistsError as exc:
                raise ValueError("previously exposed assessment unit") from exc


def metadata(studies: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    if set(studies) != set(DOMAINS):
        raise ValueError("one frozen protocol needed for each domain")
    tree = {"schema": 1, "studies": studies}
    return {**tree, "root": digest(tree)}


def read_protocol(path: Path = ARCHIVE) -> dict[str, Any]:
    protocol = json.loads((path / "protocol.json").read_bytes())
    if protocol != metadata(protocol["studies"]):
        raise ValueError("altered study registration")
    if path.resolve() == ARCHIVE.resolve() and protocol["root"] != REGISTERED:
        raise ValueError("registered endpoints, seeds or source identities changed")
    for design in DESIGNS:
        study = protocol["studies"][design.domain]
        if not isfinite(study["power"]) or study["low_power"]:
            raise ValueError("insufficient independent groups")
    return protocol
