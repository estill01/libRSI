"""Exercise a real public-read registry on loopback, with fresh client processes.

Run with the installed full wheel, passing the extracted server kit and the path
to a Python with its web dependencies. No public origin or external data is used.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import runpy
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

HERE = Path(__file__).resolve().parent
type Row = dict[str, Any]
TERMS = "CC0-1.0"


def require(check: object, reason: str) -> None:
    if not check:
        raise ValueError(reason)


def application(actor: str, phase: str, origin: str, destination: str, root: str) -> Row:
    from librsi.exchange import Client, Evidence, Package, Recipient, assess, shortlist
    from librsi.resources import Budget, Ledger

    ex = SimpleNamespace(**runpy.run_path(str(HERE.parents[2] / "examples/shared_learning.py")))
    guest = Client(origin, destination=destination)
    profile = replace(ex.SETTINGS, terms=(TERMS,), min_replications=int(actor == "owner"))
    if actor == "visitor":
        page = guest.browse()
        return dict(
            total=page.total, reports=page.replications, adverse=sum(x.adverse for x in page.items)
        )
    path = Path("membership")
    client = (
        guest
        if actor == "owner"
        else Client(origin, token=path.read_text().strip(), destination=destination)
    )
    now = int(time.time())
    if actor == "origin":
        if phase == "close":
            return dict(state=client.withdraw(root, reason="Packing demonstration complete").state)
        pairs = []
        times = []
        for row in ex.panel("outside-origin").cases:
            old = ex.observe({"rule": "value"}, row)
            new = ex.observe({"rule": "density"}, row)
            require(not old.breach and not new.breach, "invalid packing")
            pairs.append((row.group, old.value, new.value))
            times.append(new.latency_ms - old.latency_ms)
        evidence = Evidence.from_pairs(
            ex.TASK,
            pairs,
            measured_at=now,
            basis="generated",
            cost=profile.trial_cost,
            extra_cost=0,
            latency_ms=statistics.mean(times),
            failures=0,
            breaches=0,
        )
        package = Package(
            destination=destination,
            name="density",
            version=1,
            title="Value per weight",
            summary="Pack in order of descending value per unit weight.",
            limitations="Can displace one high-value item. Generated problems only.",
            terms=TERMS,
            method="density",
            stage="generation",
            workload=ex.TASK,
            evidence=evidence,
            expires_at=now + 7200,
        )
        receipt = client.submit(package, disclose=True)
        return dict(
            root=receipt.root, state=receipt.state, gain=evidence.gain, groups=evidence.groups
        )
    if actor == "editor":
        item = client.get(root)
        require(
            item.state == "pending"
            and item.package.terms == TERMS
            and item.package.workload == profile.workload
            and item.package.evidence.groups == ex.GROUPS
            and item.package.evidence.basis == "generated"
            and item.package.method == "density",
            "Unexpected example package",
        )
        receipt = client.review(root, approve=True, reason="Demonstration aggregate checked")
        return dict(state=receipt.state)
    db = Path("local.db")
    host = ex.register(db, actor)
    with Recipient(db, profile=actor) as buyer:
        if phase in ("before_dispute", "refresh"):
            bound = buyer.bind(client, host, profile, trial_id="decision")
            if not bound.discovery or not bound.discovery.advice:
                raise ValueError("Missing binding")
            return dict(permitted=bound.discovery.advice.permitted(), history=len(buyer.history()))
        item = client.get(root)
        decision = assess(item, profile)
        if phase in ("wait", "estimate", "estimate_after"):
            require(shortlist(client, profile)[0] == decision, "Different local calculation")
            return dict(
                decision=decision.decision,
                external=decision.external_reports,
                reasons=decision.reasons,
                groups=len(decision.estimates),
            )
        require(decision.decision == "trial", "Public trial ineligible")
        ledger = Ledger(Budget(evaluations=2 * ex.GROUPS, max_cost_usd=profile.trial_cost))
        local = buyer.trial(
            client,
            root,
            host,
            profile,
            trial_id="decision",
            basis="generated",
            panel=ex.panel("outside-" + actor, skew=actor == "east"),
            measure=ex.observe,
            ledger=ledger,
        )
        decision = buyer.review(client, host, profile, trial_id="decision")
        result: Row = dict(
            gain=local.gain,
            decision=decision.decision,
            evaluations=ledger.usage["evaluations"],
            spent=ledger.usage["cost_usd"],
        )
        if actor != "owner":
            client.replicate(root, local, disclose=True)
            result["own_external_count"] = buyer.review(
                client, host, profile, trial_id="decision"
            ).external_reports
            return result
        require(decision.decision == "eligible", "Direct measurement did not support local use")
        buyer.approve(client, host, profile, trial_id="decision", expires_at=now + 3600)
        bound = buyer.bind(client, host, profile, trial_id="decision")
        result["outcome"] = ex.run(Path("investigation"), bound)
        return result


def run(directory: Path, bundle: Path, python: Path) -> Row:
    host = runpy.run_path(str(HERE / "host_check.py"))["Kit"](bundle)
    store = directory / "registry.db"
    snapshot = directory / "snapshot.db"
    info = host.control(python, "init", store, "--public-read", "--name", "Packing research")
    require(info["visibility"] == "public" and not info["sample"], "Unexpected registry")
    destination = info["destination"]
    root = ""
    checks: Row = {}
    for actor in ("origin", "editor", "north", "east", "visitor", "owner"):
        home = directory / actor
        home.mkdir()
        if actor not in {"visitor", "owner"}:
            role = "curator" if actor == "editor" else "contributor"
            host.control(
                python,
                "grant",
                store,
                actor,
                "--role",
                role,
                "--organization",
                "lab-" + actor,
                "--output",
                home / "membership",
            )

    def step(phase: str, actor: str) -> Row:
        raw = subprocess.check_output(
            [
                sys.executable,
                "-IB",
                str(Path(__file__).resolve()),
                "--app",
                actor,
                phase,
                origin,
                destination,
                root,
            ],
            cwd=directory / actor,
            timeout=45,
        )
        result: Row = json.loads(raw)
        checks[phase] = result
        return result

    with host.server(python, store) as origin:
        root = step("offer", "origin").pop("root")
        step("before", "visitor")
        step("publish", "editor")
        step("wait", "owner")
        step("corroborate", "north")
        step("estimate", "owner")
        step("use", "owner")
        checkpoint = host.control(python, "verify-log", store)
        host.control(python, "backup", store, snapshot)
    require(
        host.control(python, "verify-log", snapshot, "--expected", checkpoint["head"])
        == checkpoint,
        "Snapshot lost history",
    )
    # The original server has stopped. Use the restored copy for every subsequent write.
    with host.server(python, snapshot) as origin:
        step("restored", "visitor")
        step("before_dispute", "owner")
        step("dispute", "east")
        step("contrary", "visitor")
        step("estimate_after", "owner")
        # Rebind under the original local identity, after both applications have exited.
        step("refresh", "owner")
        step("close", "origin")
        step("retired", "visitor")
    head = host.control(python, "verify-log", snapshot, "--expected", checkpoint["head"])
    events = host.control(python, "events", snapshot)
    require(head["head"] == events[-1]["root"], "Latest activity is missing")
    dist = importlib.metadata.distribution("librsi")
    meta = dist.read_text("direct_url.json")
    wheel = json.loads(meta)["archive_info"]["hashes"]["sha256"] if meta else None
    return dict(
        scope="Loopback processes. Generated problems, simulated prices and affiliations.",
        kit=hashlib.sha256(host.application.read_bytes()).hexdigest(),
        wheel=wheel,
        actions=[row["action"] for row in events],
        steps=checks,
    )


def validate(record: Row) -> None:
    stages = record["steps"]
    require(
        stages["offer"]["state"] == "pending"
        and stages["offer"]["groups"] == 512
        and stages["offer"]["gain"] > 0
        and stages["before"]["total"] == 0
        and stages["publish"]["state"] == "published"
        and stages["wait"]["decision"] == "hold"
        and stages["wait"]["reasons"] == ["replications"]
        and stages["corroborate"]["decision"] == "eligible"
        and stages["corroborate"]["own_external_count"] == 0
        and stages["estimate"]["decision"] == "trial"
        and stages["estimate"]["external"] == 1
        and stages["use"]["decision"] == "eligible"
        and stages["use"]["outcome"]["first"] == "density"
        and stages["use"]["outcome"]["exchange_attribution"]
        and stages["use"]["outcome"]["spent"] == {"dollars": 4},
        "Permission, external evidence or local attribution failed",
    )
    require(
        stages["restored"] == dict(total=1, reports=1, adverse=0)
        and stages["before_dispute"] == dict(permitted=True, history=1)
        and stages["dispute"]["decision"] == "hold"
        and stages["dispute"]["gain"] < 0
        and stages["contrary"] == dict(total=1, reports=2, adverse=1)
        and stages["estimate_after"]["external"] == 2
        and stages["estimate_after"]["decision"] == "hold"
        and stages["refresh"] == dict(permitted=False, history=1)
        and stages["close"]["state"] == "withdrawn"
        and stages["retired"]["total"] == 0
        and record["actions"].count("replicate") == 2
        and record["actions"][-1] == "withdraw",
        "Restore, adverse report or withdrawal did not take effect",
    )
    for key in ("use", "corroborate", "dispute"):
        require(
            stages[key]["evaluations"] == 1024 and math.isclose(stages[key]["spent"], 5.12),
            "Changed public trial cost",
        )


if __name__ == "__main__":
    if sys.argv[1:2] == ["--app"]:
        print(json.dumps(application(*sys.argv[2:])))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("kit", type=Path)
        parser.add_argument("python", type=Path)
        args = parser.parse_args()
        with tempfile.TemporaryDirectory(prefix="rsix-public-") as base:
            result = run(Path(base), args.kit.absolute(), args.python.absolute())
        validate(result)
        print(json.dumps(result, indent=2))
