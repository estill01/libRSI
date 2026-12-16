"""Every party decides privately. Appraisal is independent of settlement."""

from dataclasses import replace

import pytest

from librsi.identity import digest
from librsi.intelligence.demand import (
    Alternative,
    Check,
    commission,
    compare,
    derive,
    price_limit,
    scan,
)
from librsi.intelligence.dispatch import Route
from librsi.intelligence.opportunities import Signal
from librsi.intelligence.selection import Offer

from .test_intelligence_demand import LEAD, NEED, ROWS, TARGET, allow
from .test_intelligence_demand_menu import BUY, LOCAL

ROLES = ("evaluate", "sponsor", "contribute")


def participation(need, kind, *, benefit=12, cost=3, delay=1):
    lead = replace(LEAD, intent=kind, terms=digest([kind, "work-order"]))
    return Alternative(
        demand=need.root,
        leads=(lead,),
        expires_at=55,
        offer=Offer("participate", kind, (lead.root,), benefit, cost, delay=delay, uncertainty=1),
    )


@pytest.mark.parametrize("kind", ROLES)
def test_participation_has_no_dispatch_order_or_purchase_path(kind):
    item = participation(NEED, kind)
    (lead,) = item.leads
    assert scan(NEED, [lead], permit=allow, now=21).roots == ()
    assert scan(NEED, [lead], permit=allow, intents=(kind,), now=21).roots == (lead.root,)
    menu = [LOCAL, item]
    decision = compare(NEED, menu, now=21, available=6, permit=allow)
    assert decision.ranking == ("participate", "try", "stop")
    decision.validate()
    signal = Signal("buyer", "job", "commission", TARGET.topic, digest("brief"), 20, 50)
    with pytest.raises(PermissionError, match="another route"):
        commission(NEED, menu, decision, signal, now=21, available=6, permit=allow)
    for wrong in ("research", "license", *ROLES):
        if wrong != kind:
            with pytest.raises(ValueError, match="intent"):
                replace(item, offer=replace(item.offer, kind=wrong))
    with pytest.raises(ValueError, match="appraisal only"):
        Route(
            offer=item.offer,
            send=None,
            contract="job",
            stages=("retrieval",),
            fields=(),
            terms=lead.terms,
            expires_at=26,
        )
    with pytest.raises(ValueError, match="component"):
        Route(
            offer=Offer("pair", "combined", (lead.root, "extra"), 3, 1),
            send=None,
            contract="job",
            stages=("retrieval",),
            components=(kind, "advice"),
            fields=(),
            terms=lead.terms,
            expires_at=26,
        )


@pytest.mark.parametrize("kind", ROLES)
def test_participation_depends_on_current_terms_and_affordability(kind):
    item = participation(NEED, kind)
    (lead,) = item.leads
    scope = {Check(NEED.root, "inspect", lead.root), Check(NEED.root, "appraise", item.root)}

    def review(when=21, available=10):
        return compare(
            NEED,
            [LOCAL, item],
            now=when,
            available=available,
            delay_price=1,
            permit=scope.__contains__,
        )

    assert review().choice == "participate"
    assert review(55).choice == "try" and review(available=2).choice == "try"
    assert (
        price_limit(
            NEED,
            [LOCAL, item],
            "participate",
            quantum=1,
            now=21,
            available=10,
            delay_price=1,
            permit=scope.__contains__,
        ).maximum
        == 5
    )
    scope.remove(Check(NEED.root, "appraise", item.root))
    assert "unapproved_terms" in review().estimates["participate"]["reasons"]
    assert review().choice == "try"
    scope.clear()
    assert "lead_unavailable" in review().estimates["participate"]["reasons"]
    assert review(available=1).choice is None


def test_three_owners_can_disagree_at_the_same_price_without_losing_the_direct_option():
    # One payment of seven is forecast as income only by the party doing the work.
    sponsor = derive(replace(TARGET, owner="funder"), ROWS)
    worker = derive(replace(TARGET, owner="team"), ROWS)
    fund = participation(sponsor, "sponsor", benefit=14, cost=7)
    work = participation(worker, "contribute", benefit=7, cost=3)

    def choose(need, item):
        other = replace(LOCAL, demand=need.root)
        return compare(need, [other, item], now=21, available=10, delay_price=1, permit=allow)

    assert choose(sponsor, fund).choice == "participate"
    assert choose(worker, work).choice == "try"
    assert choose(worker, participation(worker, "contribute", benefit=10)).choice == "participate"
    assert choose(sponsor, participation(sponsor, "sponsor", benefit=14, cost=10)).choice == "try"
    assert (
        choose(sponsor, participation(sponsor, "sponsor", benefit=14, cost=7, delay=4)).choice
        == "try"
    )
    assert choose(sponsor, participation(sponsor, "sponsor", benefit=None)).choice == "try"
    with pytest.raises(ValueError, match="share one"):
        choose(worker, fund)
    cheap = choose(NEED, BUY)
    dear = choose(NEED, replace(BUY, offer=replace(BUY.offer, cost=7)))
    assert cheap.choice == "buy" and dear.choice == "try"
