"""Measure locally, then reopen with new authority on each use. Synthetic data only."""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from librsi.discovery.issuer import Grant, LiveIssuer
from librsi.discovery.knowledge import Catalog
from librsi.intelligence.composition import Library, Member, Pack
from librsi.intelligence.production import Product

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE))
from decision import alternatives, timeline  # noqa: E402
from experiment import (  # noqa: E402
    EXPIRES,
    PEER,
    PURPOSE,
    SOURCES,
    assess,
    capture,
    check,
    clock,
    combine,
    measure,
    meter,
    policy,
)

PINS = json.loads((HERE / "pins-v1.json").read_bytes())
PACK = PINS["pack"]


def connect(name: str, hello: dict) -> LiveIssuer:
    public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(hello["verification_key"]))
    grant = Grant(
        issuer=name,
        destination=PEER,
        purpose=PURPOSE,
        revision="v1",
        expires_at=EXPIRES,
        roots=(PINS[name]["finding"],),
    )

    def send(raw: bytes) -> bytes:
        print(json.dumps([name, raw.decode()]), flush=True)
        return sys.stdin.buffer.readline().rstrip(b"\n")

    def verify(raw: bytes, signature: bytes) -> bool:
        public.verify(signature, raw)
        return True

    return LiveIssuer(grant, send=send, verify=verify, clock=clock)


def refusal_checks(first: LiveIssuer, other: LiveIssuer) -> dict:
    """One bad registration, signature, connection or cached proof cannot hide the other."""
    responses = []

    def save(raw: bytes) -> bytes:
        reply = first.send(raw)
        responses.append(reply)
        return reply

    def offline(raw: bytes) -> bytes:
        raise ConnectionError("disconnected")

    replace(first, send=save).shared(first.grant.roots, destination=PEER)
    cases = {
        "expired": replace(first, clock=lambda: EXPIRES),
        "purpose": replace(first, grant=replace(first.grant, purpose="training")),
        "destination": replace(first, grant=replace(first.grant, destination="another")),
        "revision": replace(first, grant=replace(first.grant, revision="v2")),
        "disconnected": replace(first, send=offline),
        "wrong_key": replace(first, verify=other.verify),
        "replay": replace(first, send=lambda raw: responses[0]),
    }
    result = {}
    for label, invalid in cases.items():
        try:
            invalid.shared(invalid.grant.roots, destination=invalid.grant.destination)
        except PermissionError:
            pass
        else:
            raise ValueError(f"Unexpected issuer approval for {label}")
        with Catalog("reader.db", profile=PEER, owners=(invalid, other), clock=clock) as peer:
            visible = [row.root for row in peer.history()]
            check(visible == list(other.grant.roots), f"Grant isolation failed for {label}")
            result[label] = visible
    return result


def check_pack(lib: Library, case: str, **kwargs):
    report = assess(case)
    return lib.check(
        PACK,
        action="compose",
        purpose=PURPOSE,
        minimum=2,
        reviews={PINS[name]["product"]: report for name in SOURCES},
        **kwargs,
    )


def receive(peer, lib, hello, issuers):
    products = {}
    for link in issuers:
        name = link.profile
        body = hello[name]
        pins = PINS[name]
        product = Product.from_bytes(body["body"].encode(), expected_root=pins["product"])
        check(product.finding.root == pins["finding"], "Unregistered finding")
        admitted = peer.import_bundle(
            body["manifest"], owner=link, expected_digest=pins["manifest"]
        )
        check(admitted == link.grant.roots, "Changed manifest")
        products[name] = product
    pack = combine(products)
    lib.register(
        pack, expected_root=PACK, purpose=PURPOSE, products={p.root: p for p in products.values()}
    )
    return pack, products


def investigate(peer, lib, hello, issuers, approved):
    pack, products = receive(peer, lib, hello, issuers)
    screens = {
        case: check_pack(lib, case).state
        for case in (
            "missing_quality",
            "changed_audit",
            "minimum_charge",
            "quality_breach",
            "falsifying_fees",
        )
    }
    check(
        screens
        == {
            "missing_quality": "incomplete",
            "changed_audit": "incomplete",
            "minimum_charge": "incomplete",
            "quality_breach": "refuted",
            "falsifying_fees": "refuted",
        },
        "Unsafe condition screen",
    )
    before = check_pack(lib, "recipient", retain=True)
    check(before.ready and before.summary()["support"] == 2, "No authority for local trial")
    # The host independently admits one finite replication and a shifted control.
    local = measure("fresh", forwarded=620, correct=955, size=meter.GROUPS)
    check(check_pack(lib, "recipient").ready, "No grant for shifted trial")
    shifted = measure("shifted", forwarded=620, correct=949, size=meter.GROUPS)
    check(shifted.gain is None and all(p.breach for p in shifted.pairs), "Missed quality veto")
    check(check_pack(lib, "recipient").root == before.root, "Changed trial eligibility")
    child = capture(peer, local, parents=tuple(p.root for p in products.values()))
    Path("local.json").write_bytes(child.to_bytes())
    extended = Pack(members=(*pack.members, Member.product(PEER, child)), relations=pack.relations)
    approved.add(extended.root)
    lib.register(
        extended,
        expected_root=extended.root,
        purpose=PURPOSE,
        products={p.root: p for p in (*products.values(), child)},
    )
    try:
        lib.contribute(PACK, child, catalog=peer, purpose=PURPOSE, destination="downstream")
    except PermissionError:
        pass
    else:
        raise ValueError("Released without all origin grants")
    for key in (child.finding.root, PINS[SOURCES[0]]["finding"]):
        try:
            peer.export((key,), destination="downstream")
        except PermissionError:
            continue
        raise ValueError("Ordinary export allowed an unauthorized derivative or imported finding")
    choices = alternatives(local, before)
    check(check_pack(lib, "recipient").ready, "Expired before local activation")
    # The only effect permitted here is selection for a fresh generated sandbox batch.
    method = choices["standard"]["choice"]
    observation = meter.measure({"method": method}, meter.panel("sandbox", size=1).cases[0])
    check(not observation.breach and observation.value < 12000, "Sandbox audit failed")
    return dict(
        screens=screens,
        review=before.root,
        support=before.summary()["support"],
        local=child.root,
        extended=extended.root,
        comparison=local.root,
        measured_gain=local.gain,
        choices=choices,
        sandbox=method,
        sandbox_fees=observation.value,
        derivative="refused",
        shifted=dict(breaches=len(shifted.pairs), comparison=shifted.root, status=shifted.verdict),
        study_cost_usd=local.cost + shifted.cost,
        evaluations=2 * (len(local.pairs) + len(shifted.pairs)),
        deployment=False,
    )


def reconsider(phase, peer, lib, issuers, approved):
    prior = json.loads(Path("investigate.json").read_bytes())
    approved.add(prior["extended"])
    before = lib.recall(prior["review"])
    child = Product.from_bytes(Path("local.json").read_bytes(), expected_root=prior["local"])
    current = check_pack(lib, "recipient", previous=before, retain=True)
    active = {row.root for row in peer.history()}
    expected = {"reopen": SOURCES, "withdraw": SOURCES[1:], "revoke": ()}[phase]
    check(active == {PINS[name]["finding"] for name in expected}, "Wrong surviving authorities")
    check(before.ready and current.ready == (phase == "reopen"), "Unexpected current approval")
    access = lib.check(prior["extended"], action="inspect", purpose=PURPOSE)
    check(
        access.summary()["blocked"] == {"reopen": 0, "withdraw": 2, "revoke": 3}[phase],
        "Incorrect transitive invalidation",
    )
    check(
        child.replay() and child.comparison.root == prior["comparison"],
        "Changed historical measurement",
    )
    # Recompute the original advice from private evidence. Never use that replay
    # alone to re-enable the trial, even if it still looks attractive.
    decisions = alternatives(child.comparison, before)
    check(decisions == prior["choices"], "Host contract or recorded decision changed")
    check(
        prior["extended"] in lib.affected(PINS[SOURCES[0]]["finding"]),
        "Missing dependency in retained index",
    )
    method = decisions["standard"]["choice"] if current.ready else "direct"
    confirmation = meter.measure({"method": method}, meter.panel(phase, size=1).cases[0])
    check(not confirmation.breach, "Local fallback breached the quality floor")
    return dict(
        available=sorted(expected),
        current=current.state,
        blocked=access.summary()["blocked"],
        sandbox=method,
        sandbox_fees=confirmation.value,
        history=timeline(child.comparison, before, current),
        refusals=refusal_checks(*issuers) if phase == "reopen" else {},
    )


def main(phase: str) -> None:
    hello = json.loads(sys.stdin.buffer.readline())
    issuers = tuple(connect(name, hello[name]) for name in SOURCES)
    approved = {PACK}
    resolve = policy(PEER, approved)
    with (
        Catalog("reader.db", profile=PEER, owners=issuers, clock=clock) as peer,
        Library(
            "authority.db",
            profile=PEER,
            owner=resolve,
            clock=clock,
            catalogs=(*issuers, peer),
            sources={name: resolve for name in (*SOURCES, PEER)},
        ) as lib,
    ):
        result = (
            investigate(peer, lib, hello, issuers, approved)
            if phase == "investigate"
            else reconsider(phase, peer, lib, issuers, approved)
        )
    Path(f"{phase}.json").write_text(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
