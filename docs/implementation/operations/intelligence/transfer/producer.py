"""Issue the two original findings from distinct journals on a trusted local pipe."""

from __future__ import annotations

import json
import sys
from contextlib import ExitStack
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from librsi.discovery.issuer import Grant, respond
from librsi.discovery.knowledge import Catalog

sys.path.append(str(Path(__file__).resolve().parent))
from experiment import (  # noqa: E402
    EXPIRES,
    PEER,
    PURPOSE,
    SOURCES,
    capture,
    clock,
    deliver,
    measure,
)


def serve(phase: str) -> None:
    with ExitStack() as stack:
        owners = {
            name: stack.enter_context(Catalog(f"{name}.db", profile=name, clock=clock))
            for name in SOURCES
        }
        keys = {name: Ed25519PrivateKey.generate() for name in SOURCES}
        grants = {}
        public = {}
        for name, owner in owners.items():
            hello = {"verification_key": keys[name].public_key().public_bytes_raw().hex()}
            if phase == "investigate":
                trial = measure(name, forwarded=600, correct=960, size=8)
                product = capture(owner, trial)
                hello["body"] = deliver(owner, product).decode()
                hello["manifest"] = owner.export((product.finding.root,), destination=PEER)
            (record,) = owner.history(historical=True)
            grants[name] = Grant(
                issuer=name,
                destination=PEER,
                purpose=PURPOSE,
                revision="v1",
                expires_at=EXPIRES,
                roots=(record.root,),
            )
            if phase == "withdraw" and name == SOURCES[0]:
                owner.withdraw(record.root, reason="Source audit withdrawn")
            if phase == "revoke" and name == SOURCES[1]:
                owner.revoke(record.root, destination=PEER)
            public[name] = hello
        # The controller wires each recipient to this process. No user-supplied grant,
        # signing key, catalog address or administrative action travels on that pipe.
        print(json.dumps(public), flush=True)
        for line in sys.stdin:
            name, challenge = json.loads(line)
            try:
                reply = respond(
                    owners[name], challenge.encode(), grant=grants[name], sign=keys[name].sign
                )
            except PermissionError:
                print("null", flush=True)
            else:
                print(reply.decode(), flush=True)


if __name__ == "__main__":
    serve(sys.argv[1])
