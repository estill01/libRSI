"""Private development feedback, missed opportunities and a broad fallback."""

from dataclasses import replace

import pytest

from librsi.identity import digest
from librsi.intelligence.demand import Feedback, derive, fit_attention, preview, scan

from .test_intelligence_demand import LEAD, NEED, ROWS, TARGET, allow


def item(name, coverage, topic):
    return replace(
        LEAD,
        item=name,
        topics=("paging" if topic else "streams",),
        capabilities=LEAD.capabilities if coverage else (),
        revision=digest(name),
    )


def example(index, covered, topic, wanted):
    return Feedback(
        family=f"dev{index}",
        demand=NEED,
        lead=item(f"old{index}", covered, topic),
        role="development",
        evidence=digest(["review", index]),
        shown=topic,
        wanted=wanted,
    )


HISTORY = (
    example(0, True, False, True),
    example(1, True, True, True),
    example(2, False, False, False),
    example(3, False, True, False),
    example(4, True, True, None),
)
DECOY = item("topical", False, True)
ANALOGY = item("analogous", True, False)
NEW = replace(item("incomplete", False, False), capabilities=("seek",))
NEXT = [DECOY, NEW, ANALOGY]
GROUPS = {lead.root: lead.item for lead in NEXT}


def fit(history=HISTORY, cost=1, permit=allow):
    return fit_attention(TARGET, history, permit=permit, value=2, cost=cost, min_support=2)


def test_an_unshown_positive_and_an_exposed_negative_change_the_order_but_hide_nothing():
    policy = fit()
    assert policy.root == fit(HISTORY[::-1]).root
    assert (policy.unknown, policy.shown) == (1, 3)
    assert len(policy.policy.training["cases"]) == 4
    result = preview(NEED, NEXT + [DECOY], policy, families=GROUPS, now=10, permit=allow)
    assert result.inventory == scan(NEED, NEXT, broad=True, now=10, permit=allow)
    assert result.inventory.roots[0] == DECOY.root
    assert result.alerts == (ANALOGY.root,)
    assert result.abstained == (NEW.root,)
    assert result.deferred == (DECOY.root,)
    assert result.ranked == (ANALOGY.root, NEW.root, DECOY.root)
    assert set(result.ranked) == set(result.inventory.roots)
    flipped = tuple(replace(r, wanted=not r.wanted) for r in HISTORY[:4])
    assert preview(NEED, NEXT, fit(flipped), families=GROUPS, now=10, permit=allow).alerts == (
        DECOY.root,
    )
    costly = preview(NEED, NEXT, fit(cost=3), families=GROUPS, now=10, permit=allow)
    assert not costly.alerts and costly.deferred == (DECOY.root, ANALOGY.root)


def test_only_eligible_independent_feedback_for_this_target_can_train_a_rule():
    with pytest.raises(ValueError, match="development"):
        replace(HISTORY[0], role="test")
    with pytest.raises(ValueError, match="label"):
        replace(HISTORY[0], wanted=1)
    with pytest.raises(ValueError, match="insufficient"):
        fit(HISTORY[-1:])
    with pytest.raises(ValueError, match="value"):
        fit_attention(TARGET, HISTORY, value=0, cost=0, permit=allow)
    with pytest.raises(ValueError, match="independent"):
        fit((*HISTORY, replace(HISTORY[0], family="different")))
    with pytest.raises(ValueError, match="independent"):
        fit((*HISTORY, replace(HISTORY[0], lead=ANALOGY)))
    foreign = derive(replace(TARGET, owner="other"), ROWS)
    with pytest.raises(ValueError, match="target"):
        fit((*HISTORY, replace(HISTORY[0], demand=foreign)))
    with pytest.raises(ValueError, match="recipient"):
        preview(foreign, NEXT, fit(), families=GROUPS, now=10, permit=allow)
    new_question = derive(TARGET, explore=True)
    result = preview(new_question, NEXT, fit(), families=GROUPS, now=10, permit=allow)
    assert result.inventory.demand == new_question.root


def test_a_relisted_item_sibling_or_missing_family_cannot_enter_an_evaluation():
    old = replace(HISTORY[0].lead, revision=digest("repackaged"))
    for leads, groups in (
        ([old], {old.root: "new"}),
        (NEXT, {**GROUPS, NEW.root: "dev0"}),
        (NEXT, {}),
    ):
        with pytest.raises(ValueError, match="fresh family"):
            preview(NEED, leads, fit(), families=groups, now=10, permit=allow)


def test_changed_permission_cancels_advice_without_losing_independently_visible_inventory():
    policy = fit()

    def historical(check):
        return check.subject != HISTORY[0].root

    with pytest.raises(PermissionError):
        fit(permit=historical)
    for revoke in (historical, lambda c: c.action != "use-policy"):
        with pytest.raises(PermissionError):
            preview(NEED, NEXT, policy, families=GROUPS, now=10, permit=revoke)
        assert scan(NEED, NEXT, broad=True, now=10, permit=revoke).roots == tuple(GROUPS)

    def limited(check):
        return check.subject != ANALOGY.root

    result = preview(NEED, NEXT, policy, families=GROUPS, now=10, permit=limited)
    assert not result.alerts and ANALOGY.root not in result.ranked
    assert not preview(NEED, NEXT, policy, families=GROUPS, now=300, permit=allow).ranked

    seen = set()

    def once(check):
        if check in seen:
            raise OSError
        seen.add(check)
        return True

    with pytest.raises(PermissionError):
        preview(NEED, NEXT, policy, families=GROUPS, now=10, permit=once)
    seen.clear()
    with pytest.raises(PermissionError):
        fit(permit=once)
