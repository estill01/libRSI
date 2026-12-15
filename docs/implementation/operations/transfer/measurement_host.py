"""Disposable trusted host for the live Network browser check. No real accounts."""

from __future__ import annotations

import atexit
import json
import os
import time
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

from librsi.discovery.knowledge import Catalog
from librsi.exchange import Recipient, Registry
from librsi.observatory._packing import SETTINGS, _loopback, contribute, observe, panel, register
from librsi.observatory.network import Network, Submission, Verification
from librsi.resources import Budget, Ledger


def fixture() -> Network:
    mode = os.environ["LIBRSI_MEASUREMENT_CHECK"]
    if mode not in {"withdraw", "cancel", "settle"}:
        raise ValueError("Choose a measurement check")
    root = Path.cwd() / "fixture"
    root.mkdir(mode=0o700)
    stack = ExitStack()
    atexit.register(stack.close)
    registry = Registry.create(root / "registry.db", name="Local review")
    destination = registry.info.destination

    def grant(name, role):
        return registry.grant(name, organization="review", role=role)

    author = registry.connect(grant("origin", "contributor"))
    editor = registry.connect(grant("editor", "curator"))
    token = grant("north", "contributor")
    local = registry.connect(token)
    now = int(time.time())
    with Catalog(profile="origin") as source:
        lesson = contribute(source, author, now)
        package = lesson.submit(source, author, disclose=True).root
        editor.review(package, approve=True, reason="Local review fixture")
    # A separate outgoing package tests the disclosure boundary. Never submit it.
    catalog = stack.enter_context(Catalog(profile="north"))
    draft = contribute(catalog, local, now)
    profile = replace(SETTINGS, trial_cost=2.56)
    path = root / "recipient.db"
    owner = stack.enter_context(Recipient(path, profile="north"))
    ledger = Ledger(Budget(evaluations=512, max_cost_usd=profile.trial_cost))
    origin = stack.enter_context(_loopback(registry))
    calls = 0

    def credential():
        # Any unexpected credential lookup changes the file snapshot in the driver.
        with (root / "connections").open("a", encoding="ascii") as stream:
            print("lookup", file=stream)
        return token

    def measure(config, case):
        nonlocal calls
        calls += 1
        result = observe(config, case)
        if calls == 1:
            if mode == "withdraw":
                with Recipient(path, profile="north") as other:
                    other.revoke("trial", reason="private-withdrawal-note")
            (root / "entered").touch()
            end = time.monotonic() + 60
            while not (root / "release").exists():
                if time.monotonic() > end:
                    raise TimeoutError("Browser did not release the fixture")
                time.sleep(0.02)
        return result

    def audit():
        study = owner.history()["trial"]
        summary = dict(
            calls=calls,
            prepaid=ledger.usage["evaluations"],
            charged=ledger.usage["cost_usd"],
            revoked=study["revoked"],
            approved=bool(study["approval"]),
            result=bool(study["result"]),
            shared=bool(author.get(package).replications),
            submitted=bool(local.browse(view="mine", family="packing").items),
            verified=bool(registry.verify_log()),
        )
        (root / "audit.json").write_text(json.dumps(summary), encoding="ascii")

    stack.callback(audit)
    return Network(
        instance="Local dispatch",
        origin=origin,
        actor="north",
        credential=credential,
        destination=destination,
        family="packing",
        profile=profile,
        publication=Submission(catalog=catalog, contribution=draft),
        verification=Verification(
            root=package,
            recipient=owner,
            host=register(path, "north"),
            trial_id="trial",
            panel=panel("private-input", count=256),
            basis="generated",
            ledger=ledger,
            measure=measure,
            valid_until=now + 3600,
        ),
    )
