"""One publisher or recipient process. No account, network or shared journal."""

from __future__ import annotations

import json
import secrets
import sys
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from librsi.autonomous import Objective
from librsi.discovery.changes import Cursor, Notice, Subscription, refresh, respond
from librsi.identity import canonical_json, digest
from librsi.intelligence.demand import (
    Alternative,
    Check,
    Evidence,
    Lead,
    Request,
    Target,
    assess,
    compare,
    derive,
    scan,
)
from librsi.intelligence.selection import Offer

CODE = sha256(Path(__file__).read_bytes()).hexdigest()
CLOCK = 100
TERMS = digest("synthetic-review-only")
SUBJECT = digest("released-slot")
KEY = Path("private")
SAVED = Path("checkpoint.json")


def send(obj):
    print(canonical_json(obj), flush=True)


def read():
    line = sys.stdin.buffer.readline(524289)
    if not line:
        raise EOFError
    if len(line) > 524288 or not line.endswith(b"\n"):
        raise ValueError("invalid message")
    return json.loads(line)


def subscription(alias, grant):
    return Subscription(
        issuer="methods",
        destination=alias,
        purpose="evaluation",
        selection=digest(["all-open", alias]),
        authority=digest(["permission", grant, alias]),
        expires_at=200,
    )


def release(bound):
    return Lead(
        issuer="methods",
        item="conversion",
        intent="acquire",
        terms=TERMS,
        topics=("tables",),
        revision=digest(["supported-columns", bound]),
        capabilities=("preserve",),
        expires_at=200,
    )


def publish(alias, stage, grant):
    signer = Ed25519PrivateKey.from_private_bytes(KEY.read_bytes())
    scope = subscription(alias, grant)
    first, second = release(8), release(16)
    history = [
        Notice(SUBJECT, "admit", None, first.root),
        Notice(SUBJECT, "correct", first.root, second.root),
        Notice(SUBJECT, "withdraw", second.root, None),
    ]
    position = {
        "empty": 0,
        "drop": 1,
        "new": 1,
        "change": 2,
        "interrupt": 2,
        "denied": 2,
        "removed": 3,
    }[stage]
    history = history[:position]
    if grant == "renewed":
        # New authorization covers only the current state and subsequent removal.
        assert position >= 2
        history = [Notice(SUBJECT, "admit", None, second.root), *history[2:]]
    cursor = Cursor.initial(scope)
    for event in history:
        cursor = cursor.advance(event)
    listing = {1: first, 2: second}.get(position)
    live = stage != "denied"
    requests = set()
    while True:
        try:
            message = read()
        except EOFError:
            return
        assert (
            message.keys() == {"method", "nonce", "payload", "scope"}
            and message["scope"] == scope.root
        )
        assert len(bytes.fromhex(message["nonce"])) == 32
        op = message["method"]
        data = message["payload"]
        if op == "current":
            assert data is None
            value = live
        elif not live:
            value = None
        elif op == "changes":
            wire = respond(
                bytes.fromhex(data),
                scope=scope,
                history=history,
                sign=signer.sign,
                clock=lambda: CLOCK,
            )
            # Lose a fully computed page at the transport boundary.
            value = None if stage == "drop" else wire.hex()
        elif op == "catalog":
            assert data == asdict(cursor)
            value = [] if listing is None else [listing.to_dict()]
        elif op == "capacity":
            assert listing is not None
            query = Request.from_json(canonical_json(data).encode())
            assert query.sources == (listing.root,) and query.destination == "methods"
            assert (
                query.build == CODE and query.operation == "capacity" and query.issued_at == CLOCK
            )
            assert query.expires_at == scope.expires_at and query.request_id not in requests
            requests.add(query.request_id)
            value = dict(
                request=query.root, capacity=8 if position == 1 else 16, revision=listing.revision
            )
            if stage == "interrupt":
                live = False
        else:
            raise ValueError("no other recipient traffic is authorized")
        body = dict(challenge=digest(message), value=value)
        send(dict(body=body, signature=signer.sign(canonical_json(body).encode()).hex()))


def consume():
    settings = json.loads(Path("local.json").read_bytes())
    verifier = Ed25519PublicKey.from_public_bytes(bytes.fromhex(settings["pin"]))
    alias = settings["alias"]
    scope = subscription(alias, settings["grant"])
    width = settings["private"]
    target = Target(
        owner=alias,
        purpose="columns",
        revision=digest(["private", alias, width]),
        baseline=digest("manual"),
        objective=Objective(maximize="columns"),
        desired=width,
        unit="columns",
        horizon=1,
        currency="USD",
        topic="tables",
        requires=("preserve",),
    )
    demand = derive(target, explore=True)

    def verify(raw, signature):
        verifier.verify(signature, raw)
        return True

    def ask(method, payload=None):
        message = dict(
            method=method, nonce=secrets.token_hex(32), payload=payload, scope=scope.root
        )
        send(message)
        answer = read()
        body = answer["body"]
        verify(canonical_json(body).encode(), bytes.fromhex(answer["signature"]))
        if body["challenge"] != digest(message) or body["value"] is None:
            raise PermissionError("no authorized response")
        return body["value"]

    def current(s):
        return s == scope and ask("current") is True

    direct = Alternative(
        demand=demand.root, expires_at=180, offer=Offer("measure", "experiment", ("local",), 2, 1)
    )
    local = compare(demand, [direct], now=CLOCK, available=5)
    assert local.choice == "measure"
    original = SAVED.read_bytes() if SAVED.exists() else None
    old = json.loads(original) if original else {"seen": [], "inventory": {}, "scope": None}
    resumed = old["scope"] == scope.root
    before = Cursor(**old["head"]) if resumed else Cursor.initial(scope)
    previous = old["inventory"] if resumed else {}
    seen = set(old["seen"])
    checks = set()

    def permit(check):
        return check in checks and current(scope)

    try:
        page = refresh(
            scope,
            after=before,
            current=current,
            verify=verify,
            exchange=lambda raw: bytes.fromhex(ask("changes", raw.hex())),
            clock=lambda: CLOCK,
        )
        entries = [
            Lead.from_json(canonical_json(data).encode())
            for data in ask("catalog", asdict(page.head))
        ]
        assert len(entries) <= 1
        snapshot = {SUBJECT: entries[0].root} if entries else {}
        page.reconcile(before, previous, snapshot)
        checks.update(Check(demand.root, "inspect", lead.root) for lead in entries)
        found = scan(demand, entries, now=CLOCK, permit=permit)
        if found.roots != tuple(snapshot.values()):
            raise PermissionError("not current")
        status = "empty"
        decision = local
        if found.matches:
            lead = found.matches[0].lead
            request = Request(
                request_id=secrets.token_hex(32),
                destination="methods",
                operation="capacity",
                build=CODE,
                context=secrets.token_hex(32),
                inputs=secrets.token_hex(32),
                sources=(lead.root,),
                issued_at=CLOCK,
                expires_at=scope.expires_at,
            )
            checks.update(
                Check(demand.root, k, request.root, request.destination)
                for k in ("assess", "disclose")
            )
            verified = {}

            def exchange(raw):
                assert Request.from_json(raw) == request
                answer = ask("capacity", json.loads(raw))
                # Only the released bound crosses the authenticated pipe.
                # Interpret against this reader's requirements on the client.
                bound = answer["capacity"]
                assert type(bound) is int and release(bound) == lead
                assert answer["request"] == request.root and answer["revision"] == lead.revision
                evidence = Evidence(
                    request=request.root,
                    operation=request.operation,
                    build=request.build,
                    assumptions=lead.revision,
                    uncertainty=digest("operator allowance"),
                    receipt=digest(answer),
                    status="supported" if width <= bound else "refuted",
                    verification="conditional",
                    gaps=(),
                    issued_at=CLOCK,
                    expires_at=200,
                )
                verified[request.root] = evidence.root
                return evidence.encode()

            result = assess(
                demand,
                [lead],
                request,
                permit=permit,
                exchange=exchange,
                clock=lambda: CLOCK,
                verify=lambda q, e: verified.get(q.root) == e.root,
            )
            status = result.evidence.status
            route = Alternative(
                demand=demand.root,
                offer=Offer("reuse", "license", (lead.root,), 8, 3, uncertainty=1),
                expires_at=180,
                leads=(lead,),
                assessment=result,
                downside=1,
            )
            checks.update(
                (
                    Check(demand.root, "appraise", route.root),
                    Check(demand.root, "use-evidence", result.root),
                )
            )
            decision = compare(demand, [direct, route], now=CLOCK, permit=permit, available=5)
        if not current(scope):
            raise PermissionError("permission changed")
        seen.update(snapshot.values())
        checkpoint = dict(
            scope=scope.root, head=asdict(page.head), inventory=snapshot, seen=sorted(seen)
        )
        pending = SAVED.with_suffix(".tmp")
        pending.write_text(canonical_json(checkpoint))
        pending.replace(SAVED)
        result = dict(
            status=status,
            choice=decision.choice,
            events=len(page.events),
            position=page.head.position,
            observations=len(seen),
            visible=len(found.matches),
        )
    except PermissionError:
        # A lost page or an in-flight revocation never applies a partial cursor.
        assert (SAVED.read_bytes() if SAVED.exists() else None) == original
        result = dict(
            status="deferred", choice=local.choice, position=before.position, observations=len(seen)
        )
    Path("result.json").write_text(canonical_json(result))


if __name__ == "__main__":
    assert __debug__
    command = sys.argv[1]
    if command == "enroll":
        seed = Ed25519PrivateKey.generate()
        with KEY.open("xb") as handle:
            handle.write(seed.private_bytes_raw())
        print(seed.public_key().public_bytes_raw().hex())
    elif command == "source":
        publish(*sys.argv[2:])
    elif command == "recipient":
        consume()
    else:
        raise ValueError("unknown actor")
