"""Development-data diagnosis, costed sampling and versioned stress cohorts."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, replace
from typing import Any

from ..experimental import paired_effect, sample_balance
from ..identity import FrozenMap, digest
from ..resources import Ledger
from ..sessions.curation import CaseSource, _previous, exposure_manifest, generate_stress
from ..sessions.inputs import Case, Cohort, Cohorts
from .economics import information
from .lineage import exclusions, partitions
from .records import label, labels, number

type Data = dict[str, Any]


def gaps(
    cohorts: Cohorts,
    *,
    annotations: Mapping[str, Sequence[str]],
    predictions: Mapping[str, str],
    required: Sequence[str],
    expected: Mapping[str, float],
    as_of: int,
    max_age: int,
) -> Data:
    """Describe suspected errors by independent entity, never by label count.

    The coverage intervals assume randomly sampled independent entities.
    They do not correct a biased recruitment process. Requests are hypotheses
    for controlled tests, not credit for an unobserved gain.
    """
    if (
        type(as_of) is not int
        or type(max_age) is not int
        or max_age < 0
        or cohorts.as_of is None
        or as_of < cohorts.as_of
    ):
        raise ValueError("specify a development cutoff and a nonnegative freshness window")
    fields = labels(required)
    groups: dict[str, list[Case]] = defaultdict(list)
    identities = set()
    for case in cohorts.development.cases:
        groups[case.group].append(case)
        identities.add(case.case_id)
    if (annotations.keys() | predictions.keys()) - identities:
        raise PermissionError("only development case labels and predictions are eligible")
    reasons: dict[str, set[str]] = defaultdict(set)
    strata = []
    for entity, cases in groups.items():
        if len({case.stratum for case in cases}) != 1:
            raise ValueError("assign one sampling stratum to each entity")
        strata.append(cases[0].stratum)
        for case in cases:
            key = case.case_id
            for name in fields:
                if not isinstance(case.payload, Mapping) or case.payload.get(name) in (None, ""):
                    reasons["missing:" + name].add(entity)
            if as_of - case.time > max_age:
                reasons["stale"].add(entity)
            votes = annotations.get(key, ())
            if isinstance(votes, str):
                raise TypeError("supply separate judgments")
            unique = {label(v) for v in votes}
            if not unique:
                reasons["unlabeled"].add(entity)
            elif len(unique) > 1:
                reasons["contradiction"].add(entity)
            elif key not in predictions:
                reasons["no_prediction"].add(entity)
            elif label(predictions[key]) not in unique:
                reasons["model_error"].add(entity)
    balance = sample_balance(strata, expected)
    requests = []
    tests = {
        "stale": "Replay with a current snapshot and the original source.",
        "unlabeled": "Request a blinded label for an independent case.",
        "contradiction": "Obtain independent adjudication before assigning model error.",
        "model_error": "Contrast component replacements on agreed cases.",
        "no_prediction": "Investigate missing outputs and count nonresponses.",
    }
    for kind, affected in sorted(reasons.items()):
        requests.append(
            dict(
                kind=kind,
                entities=len(affected),
                test=tests.get(kind, "Compare matched cases with and without this field."),
            )
        )
    coverage = {}
    counts = Counter(strata)
    for group in sorted(expected.keys() | counts.keys()):
        interval = paired_effect(
            [int(s == group) for s in strata],
            method="hoeffding",
            bounds=(0, 1),
            comparisons=len(expected.keys() | counts.keys()),
        )
        coverage[group] = dict(
            n=counts[group],
            observed=interval.mean,
            expected=expected.get(group, 0),
            interval=[interval.lower, interval.upper],
        )
        if group in balance.underrepresented:
            requests.append(
                dict(
                    kind="coverage",
                    stratum=group,
                    entities=counts[group],
                    test="Recruit fresh independent entities from this stratum and check the conditional error rate.",
                )
            )
    return dict(
        schema=1,
        cohort=cohorts.development.root,
        entities=len(groups),
        duplicates=len(identities) - len(groups),
        counts={k: len(v) for k, v in reasons.items()},
        requests=requests,
        coverage=coverage,
        selection_distance=balance.total_variation,
        missing=list(balance.missing),
        interval_method="simultaneous Hoeffding, independent entities",
        scope="development",
    )


@dataclass(frozen=True)
class Opportunity:
    """One comparison in a common monetary horizon.

    'value' is incremental downstream value conditional on a useful result.
    'probability' is the chance that the result changes the chosen action.
    Repeated entity and stratum samples use explicit diminishing-value priors.
    """

    name: str
    kind: str
    value: float
    probability: float
    price: float
    _: KW_ONLY
    entity: str | None = None
    stratum: str | None = None
    wait: float = 0
    risk: float = 0

    def __post_init__(self) -> None:
        if label(self.name) == "stop" or self.kind not in {
            "label",
            "adjudicate",
            "source",
            "clarify",
            "optimize",
        }:
            raise ValueError("unknown information alternative")
        for key in (self.entity, self.stratum):
            if key is not None:
                label(key)
        for n in (self.price, self.value, self.wait):
            number(n, positive=True)
        if not all(0 <= number(n) <= 1 for n in (self.risk, self.probability)):
            raise ValueError("risk and probability must be fractions")


def sample(
    options: Sequence[Opportunity],
    *,
    budget: float,
    wait_price: float = 0,
    prior_entities: Sequence[str] = (),
    coverage: Mapping[str, Mapping[str, float]] = FrozenMap(),
) -> Data:
    """Quote one next observation. Recompute the comparison after each answer."""
    number(budget, positive=True)
    number(wait_price, positive=True)
    labels([o.name for o in options])
    counts = Counter(label(k) for k in prior_entities)
    log = []
    for o in options:
        repeats = counts[o.entity] if o.entity is not None else 0
        # Discount oversampled strata, retaining the stated value for rare
        # or missing ones. Never inflate an expected benefit above its quote.
        weight = 1.0
        if o.stratum is not None and o.stratum in coverage:
            row = coverage[o.stratum]
            expected = number(row["expected"], positive=True)
            observed = number(row["observed"], positive=True)
            if max(expected, observed) > 1:
                raise ValueError("invalid sample coverage")
            weight = min(1, expected / observed) if observed else 1
        probability = o.probability * weight / (1 + repeats)
        economics = information(
            0,
            {"change": o.value, "unchanged": 0},
            probabilities={"change": probability, "unchanged": 1 - probability},
            cost=o.price,
            delay_cost=o.wait * wait_price,
            risk=o.risk,
        )
        log.append(
            dict(
                name=o.name,
                kind=o.kind,
                price=o.price,
                stratum=o.stratum,
                repeats=repeats,
                decision_probability=probability,
                gross=economics["gross"],
                net=economics["net"],
                wait_cost=o.wait * wait_price,
                eligible=o.price <= budget and economics["buy"],
            )
        )
    candidates = [item for item in log if item["eligible"]]
    best = min(candidates, key=lambda x: (-x["net"], x["price"], x["name"])) if candidates else None
    choice = best["name"] if best else "stop"
    for item in log:
        item["selection_probability"] = int(item["name"] == choice)
    return dict(
        choice=choice,
        log=log,
        policy="deterministic_marginal_value",
        root=digest([budget, log]),
        scope="development",
        representative=False,
    )


def stress(
    cohorts: Cohorts,
    *,
    failures: Sequence[str],
    mutations: Mapping[str, Callable[[Any], Any]],
    version: str,
    ledger: Ledger,
    seed: int = 0,
) -> Cohort:
    """Cross selected development failures with registered boundary mutations."""
    source = {case.case_id: case for case in cohorts.development.cases}
    names = labels(failures)
    if not names or not mutations or set(names) - source.keys():
        raise ValueError("select development failures and bounded perturbations")
    operators = labels(tuple(mutations))

    def create(random_seed: int, index: int) -> Case:
        original = source[names[index // len(operators)]]
        op = operators[index % len(operators)]
        identity = digest([cohorts.development.root, version, original.root, op, random_seed])
        value = mutations[op](original.payload)
        if digest(value) == digest(original.payload):
            raise ValueError("a perturbation must change its source")
        return Case(
            identity,
            value,
            entity=original.group,
            ancestors=(*original.ancestors, original.case_id),
            time=original.time,
            synthetic=True,
            stratum=original.stratum,
        )

    return generate_stress(
        label(version), create, count=len(names) * len(mutations), seed=seed, ledger=ledger
    )


def refresh(
    previous: Cohorts,
    source: CaseSource,
    *,
    generated: Sequence[Cohort] = (),
    development: int,
    confirmations: Sequence[int],
    verifications: Sequence[int],
    audits: Sequence[int],
    seed: int = 0,
) -> Cohorts:
    """Obtain new *independent* entities, excluding all prior and generated aliases."""
    manifest = exposure_manifest(previous)
    # Derived stress cases deliberately share parentage with development.
    # Add the extra identity exclusions to the private flattened prior.
    marks = {mark for batch in generated for case in batch.cases for mark in case._marks()}
    groups = {digest(case.group) for batch in generated for case in batch.cases}
    if any(not c.synthetic or not c.ancestors for b in generated for c in b.cases):
        raise ValueError("generated cases need declared synthetic provenance")
    prior_marks, prior_groups = _previous((manifest,))
    blocked, families = exclusions(marks | prior_marks, groups | prior_groups)
    manifest["inherited"] = {"marks": sorted(blocked), "families": sorted(families)}
    manifest.pop("root")
    manifest["root"] = digest(manifest)
    revised = source.curate(
        development=development,
        confirmations=confirmations,
        verifications=verifications,
        audits=audits,
        seed=seed,
        previous=(manifest,),
    )
    partitions(revised)
    return replace(
        revised,
        provenance={
            **revised.provenance,
            "previous": previous.root,
            "stress": [batch.root for batch in generated],
            "new_scope": source.version,
        },
    )
