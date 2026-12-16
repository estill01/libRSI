"""Synthetic host policy and measurement shared by the two installed processes."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from librsi.discovery.issuer import Grant as IssuerGrant
from librsi.discovery.issuer import LiveIssuer
from librsi.discovery.knowledge import Catalog
from librsi.exchange.portable import Receipt
from librsi.identity import digest
from librsi.intelligence.composition import Grant, Library, Member, Pack, Relation, Request
from librsi.intelligence.production import Comparison, Explanation, Pair, Product, produce
from librsi.intelligence.understanding import review
from librsi.resources import Budget, Ledger

# Import the reviewed control by location, never the checkout's src/ or tests/.
sys.path.append(str(Path(__file__).resolve().parents[1] / "metered"))
import reference as meter  # noqa: E402

SOURCES = ("original", "replication")
PEER = "recipient"
PURPOSE = "metered-trial"
NOW = meter.NOW
EXPIRES = meter.EXPIRES
WORK = meter.WORKLOAD
WHY = Explanation(
    hypothesis="A first pass can lower the full-call bill.",
    reasoning=("Avoiding more than 250 full calls offsets the 1000 first passes.",),
    assumptions=("Linear per-call fees without a minimum.",),
    constraints=("At least 950 correct final answers per 1000 requests.",),
    limitations=("Finite generated batches with an exact-match audit.",),
    verification=("Recheck the local tariff, batch mix, audit and cost of switching.",),
)


def check(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def clock() -> int:
    return NOW


def assess(name: str):
    graph = meter.graph()
    return review(
        graph,
        meter.facts(name),
        expected_root=graph.root,
        now=NOW,
        dependencies=WORK.dependencies,
    )


def measure(name: str, *, forwarded: int, correct: int, size: int) -> Comparison:
    pairs = []
    allowance = size * meter.PAIR_COST / meter.MICRO
    ledger = Ledger(Budget(evaluations=2 * size, max_cost_usd=allowance))
    for case in meter.panel(name, forwarded=forwarded, correct=correct, size=size).cases:
        check(
            ledger.charge(
                evaluations=2, cost_usd=meter.PAIR_COST / meter.MICRO, operation_id=case.root
            ),
            "Duplicate batch",
        )
        before = meter.measure({"method": "direct"}, case)
        after = meter.measure({"method": "cascade"}, case)
        pairs.append(
            Pair(
                case=case.root,
                family=digest(case.group),
                baseline=before.value,
                candidate=after.value,
                breach=after.breach or before.breach,
            )
        )
    check(
        ledger.usage["evaluations"] == 2 * size and ledger.usage["cost_usd"] == allowance,
        "Incomplete trial bill",
    )
    return Comparison(
        workload=WORK,
        stage="generation",
        method="cascade",
        pairs=tuple(pairs),
        measured_at=NOW,
        basis="generated",
        cost=ledger.usage["cost_usd"],
        extra_cost=meter.OVERHEAD / meter.MICRO,
        uncertainty=0,
        uncertainty_method="Census of this panel only. No forecast guarantee.",
        protocol=digest(["metered/v1", meter.VECTORS_SHA256, WHY.to_dict()]),
    )


def capture(
    owner: Catalog,
    trial: Comparison,
    *,
    parents: tuple[str, ...] = (),
    audience: tuple[str, ...] | None = None,
) -> Product:
    """Bind every input at capture. A new observation does not free the parents."""
    source = owner.profile in SOURCES
    name = "source" if source else "recipient"
    # Price each source against its own separately audited probe. Reusing a single
    # report would give both findings a common parent in the discovery catalog.
    facts = meter.facts(name)
    probe = meter.Case(
        owner.profile + "-probe",
        {
            "seed": owner.profile + "-probe",
            "cutoff": facts["forwarded"].value,
            "correct": facts["correct"].value,
        },
    )
    _, forwarded, correct = meter._run_batch("cascade", probe)
    for key, value in (("forwarded", forwarded), ("correct", correct)):
        facts[key] = replace(facts[key], value=value, revision=probe.root)
    graph = meter.graph()
    report = review(graph, facts, expected_root=graph.root, now=NOW, dependencies=WORK.dependencies)
    check(
        report.verdict == "supported"
        and isinstance(report.receipt, Receipt)
        and trial.gain == report.receipt.findings[-1].value,
        "Observation disagrees with the conditional calculation",
    )
    finding = trial.capture(
        owner,
        report,
        run_id=owner.profile,
        operations=("first-pass", "forward", "audit-labels"),
        parents=parents,
        share_with=(PEER if source else "downstream",) if audience is None else audience,
        expires_at=EXPIRES,
        disclose=True,
        contribute=True,
    )
    return produce(
        finding,
        report,
        comparison=trial,
        explanation=WHY,
        observations=facts,
        metric=meter.METRIC,
        dependencies=parents,
    )


def combine(products: dict[str, Product]) -> Pack:
    first, second = (products[name] for name in SOURCES)
    check(
        all(
            p.workload == WORK
            and p.comparison.method == "cascade"
            and p.comparison.protocol == first.comparison.protocol
            and p.explanation == WHY
            for p in (first, second)
        ),
        "No approved equivalence for these methods",
    )
    return Pack(
        members=tuple(Member.product(name, products[name]) for name in SOURCES),
        relations=(Relation(first.root, second.root, "equivalent", digest(WHY.to_dict())),),
    )


def policy(
    actor: str, approved: set[str], *, recipient: str = PEER
) -> Callable[[Request], Grant | None]:
    """Synthetic preapproval for this exact set of manifests and actions only."""

    def resolve(q: Request) -> Grant | None:
        if q.actor != actor or q.purpose != PURPOSE or q.pack not in approved:
            return None
        local = q.destination == actor and q.action in {"inspect", "evaluate", "compose"}
        delivery = (
            actor in SOURCES
            and q.destination == recipient
            and q.origin == actor
            and q.target == q.member
            and q.action in {"inspect", "evaluate", "disclose", "contribute", "deliver"}
        )
        if local or delivery:
            return Grant(q.root, "trial-v1", NOW - 1, EXPIRES)
        return None

    return resolve


def deliver(owner: Catalog, product: Product, *, destination: str = PEER) -> bytes:
    pack = Pack(members=(Member.product(owner.profile, product),))
    resolve = policy(owner.profile, {pack.root}, recipient=destination)
    with Library(
        profile=owner.profile,
        catalogs=(owner,),
        owner=resolve,
        sources={owner.profile: resolve},
        clock=clock,
    ) as lib:
        lib.register(
            pack, expected_root=pack.root, purpose=PURPOSE, products={product.root: product}
        )
        return lib.deliver(
            pack.root, product, catalog=owner, purpose=PURPOSE, destination=destination
        )


def connect(name: str, hello: dict, *, destination: str, finding: str) -> LiveIssuer:
    public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(hello["verification_key"]))
    grant = IssuerGrant(
        issuer=name,
        destination=destination,
        purpose=PURPOSE,
        revision="v1",
        expires_at=EXPIRES,
        roots=(finding,),
    )

    def send(raw: bytes) -> bytes:
        print(json.dumps([name, raw.decode()]), flush=True)
        return sys.stdin.buffer.readline().rstrip(b"\n")

    def verify(raw: bytes, signature: bytes) -> bool:
        public.verify(signature, raw)
        return True

    return LiveIssuer(grant, send=send, verify=verify, clock=clock)
