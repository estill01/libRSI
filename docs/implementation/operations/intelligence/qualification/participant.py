"""One local participant in the private synthetic Exchange rehearsal."""

from __future__ import annotations

import json
import math
import sys
from dataclasses import replace
from pathlib import Path

from librsi.discovery.knowledge import Catalog
from librsi.exchange import Client, Contribution, Evidence, ExchangeError
from librsi.exchange.portable import Publication
from librsi.exchange.recipient import Agent, Grant
from librsi.identity import canonical_json, digest

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "metered"))
import reference as meter  # noqa: E402

SOURCE = Path("origin.db")
ORIGINAL = Path("original.json")
TRIAL = Path("fresh.sqlite")
SHIFT = Path("shift.sqlite")
# Before admission, budget the three initial comparisons and one corrected release.
SCREENS = 4


def clock() -> int:
    return meter.NOW


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def saved(version: int) -> Contribution:
    return Contribution.from_dict(json.loads(Path(f"contribution-{version}.json").read_bytes()))


def submit(client: Client, version: int) -> dict:
    """Version two narrows the claim. It makes no new measurement claim."""
    with Catalog(SOURCE, profile="origin", clock=clock) as catalog:
        if version == 1:
            contribution = meter.prepare(catalog, client.destination)
        else:
            first = saved(1)
            release = client.get(first.package.root("author"))
            (notice,) = release.replications
            evidence = notice.evidence
            require(
                release.package == first.package
                and notice.organization == release.organization
                and evidence.breaches == evidence.groups == 64
                and evidence.basis == "generated",
                "Missing sibling warning",
            )
            scope = (
                f"Generated data. A shifted trial breached the quality floor on "
                f"{evidence.breaches} of {evidence.groups} batches. Require a fresh local audit."
            )
            contribution = replace(
                first, package=replace(first.package, version=version, limitations=scope)
            )
        response = contribution.submit(catalog, client, disclose=True)
        require(
            response.state == "pending" and response.root == contribution.package.root("author"),
            "Unreviewed submission",
        )
        Path(f"contribution-{version}.json").write_text(canonical_json(contribution.to_dict()))
        return {"package": response.root, "parents": len(contribution.roots)}


def attach(client: Client, package: str) -> dict:
    graph = replace(meter.graph(), package=package)
    posted = client.submit_knowledge(graph, disclose=True)
    require(posted.root == graph.root and posted.state == "pending", "Unexpected graph submission")
    return {"graph": graph.root}


def withdraw(client: Client) -> dict:
    with Catalog(SOURCE, profile="origin", clock=clock) as catalog:
        first, second = saved(1), saved(2)
        require(first.roots == second.roots, "Changed source cohorts")
        catalog.revoke(first.roots[0], destination=client.destination)
        states = []
        for contribution in (first, second):
            root = contribution.package.root("author")
            receipt = contribution.reconcile(catalog, client, root=root)
            if receipt is None or receipt.root != root:
                raise ValueError("Missing retraction")
            states.append(receipt.state)
        require(states == ["withdrawn", "withdrawn"], "Incomplete reconciliation")
        return {"versions": states}


def current(client: Client, package: str, expected: str, *, adverse: bool = False) -> Publication:
    release = client.get(package)
    pin = replace(meter.graph(), package=package).root
    publication = client.knowledge(package, expected_root=pin)
    require(
        publication.matches(release, pin) and digest(publication.to_dict()) == expected,
        "Wrong snapshot",
    )
    meter.publication_checks(publication, adverse=adverse)
    return publication


def authorize(client: Client, original: Publication, *, allowed: bool) -> dict:
    """Try the same advice grant on a reopened journal. No target change or purchase."""
    profile, _, candidate = meter.terms(original, max_screens=SCREENS)
    agent = Agent(TRIAL, profile="recipient", clock=clock)
    selected = agent.history()["local"]
    grant = Grant(decision=selected.root, action="advise", expires_at=clock() + 60)
    with Catalog(TRIAL, profile="recipient", clock=clock) as catalog:
        try:
            host = agent.bind(
                client,
                meter.local_host(catalog),
                profile,
                study_id="local",
                current=lambda: candidate,
                grant=grant,
            )
        except PermissionError:
            if allowed:
                raise
            state = "refused"
        else:
            if not allowed or host.discovery is None or host.discovery.advice is None:
                raise ValueError("Unexpected advice lease")
            require(host.discovery.advice.permitted(), "Invalid lease")
            state = "leased"
    audit = agent.audit("local")
    negative = Agent(SHIFT, profile="shift", clock=clock).audit("local")
    require(
        audit["impact"]["status"] == "eligible"
        and negative["impact"]["status"] == "hold"
        and negative["impact"]["observed"]["breaches"] == 64,
        "Lost trial history",
    )
    return dict(
        advice=state,
        fresh=audit["impact"]["status"],
        shift=negative["impact"]["status"],
        approvals=len(audit["approvals"]),
        invalidations=len(audit["invalidations"]),
    )


def receive(client: Client, package: str, snapshot: str) -> dict:
    original = current(client, package, snapshot)
    ORIGINAL.write_text(canonical_json(original.to_dict()))
    results = {
        "fresh": meter.trial(TRIAL, client, original, drift=False, max_screens=SCREENS),
        "shift": meter.trial(SHIFT, client, original, drift=True),
    }
    expected = json.loads((HERE.parent / "metered/publication-v1.json").read_bytes())["recipient"]
    # Two looks (source and trial) at four screens widen the simultaneous
    # interval. The earlier three-screen control keeps its original values.
    radius = 3000 * math.sqrt(2 * math.log(2 * 2 * SCREENS / 0.05) / 64)
    for key, gain in (("forecast", 1800), ("conditional", 1560)):
        expected["fresh"][f"{key}_net_microUSD"] = round(
            1000 * (gain - radius - 100) - 50000 - 64000
        )
    require(results == expected, "Live comparisons differ from the priced controls")
    return dict(authority=authorize(client, original, allowed=True), trials=results)


def report(client: Client) -> dict:
    original = Publication.from_dict(json.loads(ORIGINAL.read_bytes()))
    adverse = Agent(SHIFT, profile="shift", clock=clock).audit("local")["impact"]
    evidence = Evidence.from_dict(adverse["observed"])
    require(
        evidence.breaches == 64 and evidence.basis == "generated", "Missing adverse observations"
    )
    try:
        client.replicate(original.release.root, evidence, disclose=False)
    except ValueError:
        pass
    else:
        raise ValueError("Report published without consent")
    # A synthetic sibling grant permits this generated aggregate only.
    recorded = client.replicate(original.release.root, evidence, disclose=True)
    require(recorded.state == "replicated", "No warning recorded")
    return {"shared": digest(evidence.to_dict()), "without_consent": "refused"}


def recheck(client: Client, stage: str, package: str, snapshot: str) -> dict:
    original = Publication.from_dict(json.loads(ORIGINAL.read_bytes()))
    history = authorize(client, original, allowed=False)
    if stage == "withdrawn":
        for key in (original.release.root, package):
            try:
                client.knowledge(key, expected_root=replace(meter.graph(), package=key).root)
            except ExchangeError as exc:
                if exc.status != 410:
                    raise
            else:
                raise ValueError("Publication available after withdrawal")
        return dict(authority=history, unavailable=2)
    active = current(client, package, snapshot, adverse=True)
    (warning,) = active.release.replications
    negative = Agent(SHIFT, profile="shift", clock=clock).audit("local")["impact"]["observed"]
    require(
        warning.evidence.to_dict() == negative
        and warning.organization == active.release.organization,
        "Lost or misattributed sibling report",
    )
    result: dict = dict(
        authority=history,
        carried_breaches=warning.evidence.breaches,
        review="unresolved",
        release_issues=["adverse"],
    )
    if stage == "corrected":
        require(
            client.get(original.release.root).state == "superseded"
            and active.release.package.version == 2
            and warning.origin == original.release.root,
            "Lost original comparison",
        )
        profile, policy, candidate = meter.terms(active, max_screens=SCREENS)
        with Catalog(TRIAL, profile="recipient", clock=clock) as catalog:
            agent = Agent(TRIAL, profile="recipient", clock=clock)
            screen = agent.screen(
                client,
                meter.local_host(catalog),
                profile,
                study_id="correction",
                candidates=[candidate],
                policy=policy,
            )
            require(screen.action == "unchanged", "New description bypassed the adverse trial")
            result.update(action=screen.action, reasons=list(screen.options[-1].reasons))
    return result


def participate(request: dict) -> dict:
    client = Client(request["origin"], token=request["grant"], destination=request["destination"])
    member = client.identity().member
    require(member is not None and member.actor == request["actor"], "Unexpected participant")
    match request["action"]:
        case "contribute":
            return submit(client, request["version"])
        case "attach":
            return attach(client, request["package"])
        case "withdraw":
            return withdraw(client)
        case "receive":
            return receive(client, request["package"], request["snapshot"])
        case "report":
            return report(client)
        case "warning" | "corrected" | "withdrawn":
            return recheck(client, request["action"], request["package"], request["snapshot"])
        case _:
            raise ValueError("Unknown rehearsal action")


if __name__ == "__main__":
    print(canonical_json(participate(json.load(sys.stdin))))
