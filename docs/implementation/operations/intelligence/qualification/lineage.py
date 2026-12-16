"""Recheck a two-generation derivative with independently scoped upstream grants."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from librsi.discovery import issuer
from librsi.discovery.knowledge import Catalog
from librsi.intelligence.composition import Grant, Library, Member, Pack, Request
from librsi.intelligence.production import Product

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from transfer import run  # noqa: E402
from transfer.experiment import (  # noqa: E402
    EXPIRES,
    NOW,
    PEER,
    PURPOSE,
    SOURCES,
    assess,
    capture,
    check,
    clock,
    combine,
    connect,
    deliver,
    measure,
    policy,
)

READER = "downstream"
AUTHORS = (*SOURCES, PEER)
PINS = json.loads((HERE / "lineage-pins-v1.json").read_bytes())
PHASES = ("receive", "reopen", "narrow", "correct", "withdraw")


def pack_of(products: dict[str, Product]) -> Pack:
    pack = combine(products)
    for actor in (PEER, READER):
        if actor in products:
            pack = Pack(
                members=(*pack.members, Member.product(actor, products[actor])),
                relations=pack.relations,
            )
    return pack


def register(lib: Library, products: dict[str, Product], last: str) -> Pack:
    pack = pack_of(products)
    lib.register(
        pack,
        expected_root=PINS[last]["pack"],
        purpose=PURPOSE,
        products={p.root: p for p in products.values()},
    )
    return pack


def record(owner: Catalog, inputs: dict[str, Product]) -> Product:
    name = owner.profile
    original = name in SOURCES
    trial = measure(
        name if original else name + "-replication",
        forwarded=600 if original else 620,
        correct=960 if original else 955,
        size=8,
    )
    audience = (PEER, READER) if original else ((READER,) if name == PEER else ())
    parents = () if original else tuple(p.root for p in inputs.values())
    product = capture(owner, trial, parents=parents, audience=audience)
    check(
        product.root == PINS[name]["product"] and product.finding.root == PINS[name]["finding"],
        "Unexpected product",
    )
    Path(name + ".json").write_bytes(product.to_bytes())
    return product


def stored(name: str) -> Product:
    return Product.from_bytes(
        Path(name + ".json").read_bytes(), expected_root=PINS[name]["product"]
    )


def permit(q: Request) -> Grant | None:
    """Each synthetic holder approves just the pinned first derivative for the named reader."""
    if (
        q.actor != PEER
        or q.purpose != PURPOSE
        or q.origin not in AUTHORS
        or q.member != PINS[q.origin]["product"]
        or q.pack not in (PINS[SOURCES[-1]]["pack"], PINS[PEER]["pack"])
    ):
        return None
    local = q.destination == PEER and q.action in ("inspect", "compose", "evaluate")
    transfer = (
        q.destination == READER
        and q.target == PINS[PEER]["product"]
        and q.action
        in ("inspect", "evaluate", "compose", "adapt", "derive", "disclose", "contribute")
    )
    return Grant(q.root, "chain-v1", NOW - 1, EXPIRES) if local or transfer else None


def review(lib: Library, pack: Pack, products: dict[str, Product]):
    local = assess("recipient")
    result = lib.check(
        pack.root,
        action="compose",
        purpose=PURPOSE,
        minimum=1 if PEER in products else 2,
        reviews={p.root: local for p in products.values()},
        retain=True,
    )
    check(
        result.ready and result.summary()["support"] == (1 if PEER in products else 2),
        "Unavailable parent support",
    )
    return result


def issue(phase: str) -> None:
    """One installation with three owner stores. Each new challenge goes to its own signer."""
    with ExitStack() as stack:
        owners = {
            name: stack.enter_context(Catalog(name + ".db", profile=name, clock=clock))
            for name in AUTHORS
        }
        lib = stack.enter_context(
            Library(
                "author.db",
                profile=PEER,
                catalogs=tuple(owners.values()),
                owner=permit,
                sources={n: permit for n in AUTHORS},
                clock=clock,
            )
        )
        public: dict = {name: {} for name in AUTHORS}
        base = PINS[SOURCES[-1]]["pack"]
        if phase == "receive":
            originals = {name: record(owners[name], {}) for name in SOURCES}
            inputs = register(lib, originals, SOURCES[-1])
            review(lib, inputs, originals)
            child = record(owners[PEER], originals)
            register(lib, {**originals, PEER: child}, PEER)
            for name, product in originals.items():
                public[name]["body"] = deliver(owners[name], product, destination=READER).decode()
            public[PEER]["body"] = lib.contribute(
                base, child, catalog=owners[PEER], purpose=PURPOSE, destination=READER
            ).decode()
        else:
            child = stored(PEER)
        first = SOURCES[0]
        if phase == "narrow":
            # The final reader keeps direct access to the first original.
            owners[first].revoke(PINS[first]["finding"], destination=PEER)
        if phase == "correct":
            new = capture(
                owners[first],
                measure("corrected", forwarded=600, correct=960, size=12),
                audience=(READER,),
            )
            check(new.root == PINS["correction"]["product"], "Wrong replacement")
            public[first]["replacement"] = deliver(owners[first], new, destination=READER).decode()
        if phase == "withdraw":
            owners[first].withdraw(PINS[first]["finding"], reason="Audit withdrawn")
        keys = {n: Ed25519PrivateKey.generate() for n in AUTHORS}
        scopes = {}
        for name in AUTHORS:
            public[name]["verification_key"] = keys[name].public_key().public_bytes_raw().hex()
            scopes[name] = issuer.Grant(
                issuer=name,
                destination=READER,
                purpose=PURPOSE,
                revision="v1",
                expires_at=EXPIRES,
                roots=(PINS[name]["finding"],),
            )
        print(json.dumps(public), flush=True)
        for line in sys.stdin:
            name, request = json.loads(line)
            try:
                if name == PEER:
                    reply = lib.respond_derivative(
                        base,
                        child,
                        request.encode(),
                        catalog=owners[name],
                        grant=scopes[name],
                        sign=keys[name].sign,
                    )
                else:
                    reply = issuer.respond(
                        owners[name], request.encode(), grant=scopes[name], sign=keys[name].sign
                    )
            except PermissionError:
                print("null", flush=True)
            else:
                print(reply.decode(), flush=True)


def consume(phase: str) -> None:
    hello = json.loads(sys.stdin.buffer.readline())
    links = tuple(
        connect(n, hello[n], destination=READER, finding=PINS[n]["finding"]) for n in AUTHORS
    )
    prior = PINS[PEER]["pack"]
    outer = PINS[READER]["pack"]
    resolve = policy(READER, {PINS[SOURCES[-1]]["pack"], prior, outer})
    with (
        Catalog("local.db", profile=READER, clock=clock) as local,
        Library(
            "reader.db",
            profile=READER,
            catalogs=(*links, local),
            owner=resolve,
            sources={n: resolve for n in (*AUTHORS, READER)},
            clock=clock,
        ) as lib,
    ):
        if phase == "receive":
            products = {
                n: Product.from_bytes(hello[n]["body"].encode(), expected_root=PINS[n]["product"])
                for n in AUTHORS
            }
            originals = {actor: products[actor] for actor in SOURCES}
            base = register(lib, originals, SOURCES[-1])
            parents = review(lib, base, originals)
            pack = register(lib, products, PEER)
            # Adding a common descendant links both groups. Require the independent
            # support on the originals and validate the connected manifest separately.
            full = review(lib, pack, products)
            local_result = record(local, products)
            register(lib, {**products, READER: local_result}, READER)
        else:
            local_result = stored(READER)
        if phase == "correct":
            # The trusted controller carries a correction notice. A fresh product
            # identity does not renew any grant or make the old derivative valid.
            replacement = Product.from_bytes(
                hello[SOURCES[0]]["replacement"].encode(),
                expected_root=PINS["correction"]["product"],
            )
            check(
                replacement.finding.root == PINS["correction"]["finding"] and replacement.replay(),
                "Changed replacement",
            )
            lib.retire(
                PINS[SOURCES[0]]["product"], reason="corrected", replacement=replacement.root
            )
        active = []
        for link in links:
            try:
                approved = link.admitted(link.grant.roots, destination=READER)
            except PermissionError:
                if phase not in ("narrow", "correct", "withdraw") or link.profile != PEER:
                    raise
            else:
                if approved:
                    active.append(link.profile)
        access = lib.check(outer, action="inspect", purpose=PURPOSE)
        direct = lib.check(prior, action="inspect", purpose=PURPOSE)
        affected = lib.affected(PINS[SOURCES[0]]["finding"])
        check(
            {prior, outer}.issubset(affected) and local_result.replay(),
            "Lost a dependency or history",
        )
        check(
            not local.admitted((local_result.finding.root,), destination="other"),
            "Unauthorized local export",
        )
        result = dict(
            active=active,
            state=access.state,
            reasons=list(access.summary()["reasons"]),
            blocked=access.summary()["blocked"],
            incoming_blocked=direct.summary()["blocked"],
            affected=sorted(affected),
            history=local_result.comparison.root,
            retained_gain=local_result.comparison.gain,
        )
        if phase == "receive":
            result["source_groups"] = parents.summary()["support"]
            result["connected_groups"] = full.summary()["support"]
    Path(phase + ".json").write_text(json.dumps(result))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("producer", "recipient", "wheel"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    producer = recipient = Path(sys.executable)
    if any(vars(args).values()):
        if not all(vars(args).values()):
            parser.error("Supply both interpreters and the pinned wheel")
        producer, recipient = args.producer.absolute(), args.recipient.absolute()
        run.installed(producer, recipient, args.wheel)
    with tempfile.TemporaryDirectory() as tmp:
        results = run.run(
            producer,
            recipient,
            Path(tmp),
            phases=PHASES,
            writer=(HERE / "lineage.py", "issue"),
            reader=(HERE / "lineage.py", "consume"),
        )
    report = json.dumps(
        dict(schema="librsi.lineage.rehearsal/v1", basis="generated", phases=results),
        indent=2,
        sort_keys=True,
    )
    check(
        (report + "\n").encode() == (HERE / "lineage-v1.json").read_bytes(),
        "Changed lineage results",
    )
    print(report)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "issue" and sys.argv[2] in PHASES:
        issue(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "consume" and sys.argv[2] in PHASES:
        consume(sys.argv[2])
    else:
        main()
