"""Generate private forecasts and response policies, without any outcome draws."""

from __future__ import annotations

import json
import runpy
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

from librsi.autonomous import Objective
from librsi.identity import digest
from librsi.intelligence.demand import (
    Alternative,
    Assessment,
    Check,
    Evidence,
    Lead,
    Request,
    Scenario,
    Target,
    commission,
    compare,
    derive,
    information,
)
from librsi.intelligence.opportunities import Signal
from librsi.intelligence.selection import Offer

C = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("catalog.py"))))


def objective(owner, t):
    return derive(
        Target(
            owner=owner,
            purpose="investigation",
            revision=digest([owner, t.family]),
            baseline=digest(C.ORDERS["stop"]),
            objective=Objective(minimize="comparisons"),
            desired=1,
            unit="items",
            horizon=8,
            currency="ticks",
            topic="lookup",
        ),
        explore=True,
    )


def listing(name, intent, terms):
    return Lead(
        issuer="independent",
        item=name,
        revision=digest([name, 1]),
        terms=digest(terms),
        intent=intent,
        topics=("lookup",),
        capabilities=("search",),
        expires_at=200,
    )


def willing(role, t, gross, cost, consent):
    need = objective(role, t)
    lead = listing("measurement", role, (t.family, cost))
    work = Alternative(
        demand=need.root,
        offer=Offer("work", role, (lead.root,), gross, cost),
        expires_at=180,
        leads=(lead,),
    )
    other = Alternative(
        demand=need.root,
        offer=Offer("other", "local", ("own",), 1, 0),
        expires_at=180,
    )
    rights = {Check(need.root, "inspect", lead.root)}
    if consent:
        rights.add(Check(need.root, "appraise", work.root))
    result = compare(need, [other, work], now=10, available=10, permit=rights.__contains__)
    return result.choice == "work"


def proof(need, leads):
    # Synthetic evidence of functional behavior. No prediction about traffic.
    orders = [C.ORDERS["buy" if len(leads) == 1 else "pair"]]
    assert all(sorted(order) == list(range(16)) for order in orders)
    request = Request(
        request_id=digest([need.root, len(leads)]),
        destination="reader",
        operation="permutation",
        build=digest("checker-v1"),
        context=digest("finite"),
        inputs=digest(orders),
        sources=tuple(lead.root for lead in leads),
        issued_at=1,
        expires_at=180,
    )
    evidence = Evidence(
        request=request.root,
        build=request.build,
        operation=request.operation,
        receipt=digest(["found", orders]),
        assumptions=digest("keys 0 to 15"),
        uncertainty=digest("exact permutation only"),
        status="supported",
        verification="verified",
        gaps=(),
        issued_at=2,
        expires_at=100,
    )
    return Assessment(need.root, request, evidence)


def gain(action, state):
    keys = C.KEYS[state]
    delta = sum(C.ORDERS["stop"].index(k) - C.ORDERS[action].index(k) for k in keys)
    return delta * 8 // len(keys)


def responses(need, t, name, price, allowed):
    # Check total worst-case cash per branch, including the test itself.
    actions = [a for a in C.ACTIONS if allowed[a] and price[a][0] + price[name][0] <= t.cash]
    basis = digest([name, asdict(t), price, allowed])
    if not actions:
        # No feasible change after paying the fee. Every reply leads to stop.
        labels = ["head", "tail"] + (["none"] if C.MODEL[name][2] else [])
        return SimpleNamespace(
            informed=0, responses=dict.fromkeys(labels, "stop"), root=digest(["stop-only", basis])
        )
    rows = []
    for state, other, weight in (("head", "tail", 8 - t.tail), ("tail", "head", t.tail)):
        net = {a: gain(a, state) - price[a][0] for a in actions}
        for label, probability in zip((state, other, "none"), C.MODEL[name], strict=True):
            if probability:
                rows.append(
                    Scenario(
                        case=state + "-" + label,
                        answer=label,
                        weight=weight * probability,
                        net=net,
                    )
                )
    return information(need, rows, basis=basis)


def forecast(t):
    sponsor = willing("sponsor", t, t.sponsor_gain, 2, True)
    worker = willing("contribute", t, t.price, t.labor, t.family % 13 != 0)
    price = t.charges(sponsor)
    allowed = t.authority(worker)
    need = objective("reader", t)
    menu = []
    rights = set()
    rules = {}
    first = listing("reorder", "acquire", price["buy"])
    components = {
        "own": (),
        "buy": (first,),
        "pair": (first, listing("partition", "acquire", price["pair"])),
        "sample": (),
        "test": (listing("screen", "evaluate", price["test"]),),
        "lab": (listing("measurement", "commission", price["lab"]),),
    }
    kinds = {
        "own": "local",
        "buy": "license",
        "pair": "combined",
        "sample": "experiment",
        "test": "evaluate",
        "lab": "research",
    }
    for name, leads in components.items():
        view = None
        if name in C.REPORTS:
            view = responses(need, t, name, price, allowed)
            benefit = view.informed
            rules[name] = dict(view.responses)
        else:
            benefit = Fraction(gain(name, "head") * (8 - t.tail) + gain(name, "tail") * t.tail, 8)
        assert Fraction(float(benefit)) == benefit
        sources = tuple(lead.root for lead in leads) or (name,)
        cash, wait = price[name]
        record = proof(need, leads) if name in ("buy", "pair") else None
        item = Alternative(
            demand=need.root,
            expires_at=180,
            leads=leads,
            offer=Offer(name, kinds[name], sources, float(benefit), cash, delay=wait),
            assessment=record,
            downside=0 if record else None,
            forecast=view.root if view else digest([name, t.tail, price]),
        )
        menu.append(item)
        rights.update(Check(need.root, "inspect", lead.root) for lead in leads)
        if allowed[name]:
            rights.add(Check(need.root, "appraise", item.root))
            if record:
                rights.add(Check(need.root, "use-evidence", record.root))

    decision = compare(
        need,
        menu,
        now=10,
        available=t.cash,
        delay_price=t.rate,
        permit=rights.__contains__,
    )
    decision.validate()
    if decision.choice == "lab":
        signal = Signal("customer", str(t.family), "commission", "lookup", digest("brief"), 10, 60)
        rights.update(
            {
                Check(need.root, "disclose", signal.root, "independent"),
                Check(need.root, "commission", digest([decision.root, signal.root]), "independent"),
            }
        )
        assert (
            commission(
                need,
                menu,
                decision,
                signal,
                now=11,
                available=t.cash,
                permit=rights.__contains__,
            )
            == signal
        )
    return dict(
        family=t.family,
        sponsor=sponsor,
        worker=worker,
        rules=rules,
        choice=decision.choice or "stop",
        rank=list(decision.ranking),
        estimates={k: r["net"] for k, r in decision.estimates.items()},
    )


if __name__ == "__main__":
    assert __debug__
    print(json.dumps([forecast(C.Terms(i)) for i in range(C.FAMILIES)], sort_keys=True))
