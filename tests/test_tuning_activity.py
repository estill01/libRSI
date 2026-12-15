"""Prioritize observed use without collecting inputs, responses or exception payloads."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from librsi.discovery.understand import understand
from librsi.tuning import Activity


def test_observed_bottlenecks_support_automatic_and_targeted_discovery(tmp_path):
    (tmp_path / "ranking.py").write_text("def best(values):\n    return sorted(values)[-1]\n")
    app = understand(tmp_path)
    activity = Activity()
    assert not activity.rank(application=app)
    for _ in range(5):
        activity.record("ranking:best", elapsed_ns=90, work=1)
        activity.record("index:load", elapsed_ns=10, work=5)
    lead, other = activity.rank(application=app)
    assert (lead.component, lead.focus, lead.share) == ("ranking:best", "time", 0.9)
    assert (other.component, other.focus) == ("index:load", "work")
    assert lead.leads[0]["path"] == "ranking.py" and not other.leads
    assert lead.application_root == app.root and lead.evidence_root == other.evidence_root
    focused = activity.rank(focus="work", application=app)
    assert focused[0].component == "index:load"
    assert focused[0].share == pytest.approx(5 / 6)
    assert focused[0].evidence_root != lead.evidence_root
    assert activity.rank(focus="time", components=["index:load"])[0].share == 0.1
    assert not activity.rank(focus="errors")
    assert not activity.rank(minimum_calls=6)
    activity.record("index:load", elapsed_ns=0, failed=True)
    assert activity.rank()[0].component == "ranking:best"
    activity.record("index:load", elapsed_ns=0, failed=True)
    assert activity.rank()[0].focus == "errors"


def test_decorators_count_awaited_time_and_propagate_the_original_private_failure():
    activity = Activity(clock=iter([1, 6, 6, 16, 16, 22, 22, 29]).__next__)

    @activity.track("retrieve")
    def sync(x):
        return x

    @activity.track("notify")
    async def send(x):
        await asyncio.sleep(0)
        return x

    error = LookupError("secret error")
    assert sync("secret parameter") == "secret parameter"
    assert asyncio.run(send("secret reply")) == "secret reply"
    with pytest.raises(LookupError) as caught, activity.observe("notify", work=4):
        raise error
    assert caught.value is error
    with activity.observe("retrieve"):
        pass
    window = activity.snapshot(reset=True)
    assert not activity.snapshot()["operations"]
    assert "secret" not in str(window.to_dict())
    assert window["operations"]["notify"] == dict(
        calls=2, failed=1, elapsed_ns=16, work=4, p95_floor_ns=8
    )
    assert window["operations"]["retrieve"]["elapsed_ns"] == 12
    with pytest.raises(TypeError, match="generator"):
        activity.track("gen")(lambda: (yield 1))


def test_rotation_concurrency_and_tail_rank_are_bounded():
    activity = Activity(limit=2)
    with ThreadPoolExecutor(4) as pool:
        assert all(pool.map(lambda n: activity.record("serve", elapsed_ns=n), range(1, 101)))
    assert activity.record_total("batch", calls=20, elapsed_ns=18211)
    assert not activity.record_total("third", calls=7, elapsed_ns=10)
    (lead,) = activity.rank(focus="tail")
    assert lead.observed["calls"] == 100
    assert lead.observed["elapsed_ns"] == 5050 and lead.dropped == 7
    assert lead.observed["p95_floor_ns"] == 64
    assert activity.snapshot()["operations"]["batch"]["p95_floor_ns"] is None
    assert activity.rank()[0].component == "batch"
    # One aggregate row invalidates individual tail estimates for this window.
    activity.record_total("serve", calls=5, elapsed_ns=5050)
    assert not activity.rank(focus="tail")
    assert activity.snapshot(reset=True)["dropped"] == 7
    assert not activity.snapshot()["dropped"]
    assert activity.record("third", elapsed_ns=0)


def test_failed_clock_cannot_replace_an_application_failure_or_contaminate_rankings():
    activity = Activity(clock=iter([18, 15]).__next__)
    with pytest.raises(RuntimeError, match="host"), activity.observe("bad"):
        raise RuntimeError("host")
    with activity.observe("dead-clock"):
        pass
    assert activity.snapshot()["dropped"] == 2
    assert not activity.rank()
    activity.record("maximum", elapsed_ns=2**63 - 1)
    assert not activity.record("maximum", elapsed_ns=1)
    assert activity.snapshot()["operations"]["maximum"]["calls"] == 1
    assert activity.snapshot()["dropped"] == 3


@pytest.mark.parametrize(
    "invalid", [dict(calls=0), dict(calls=True), dict(calls=1, failures=2), dict(calls=1, work=-1)]
)
def test_invalid_observations_leave_the_window_empty(invalid):
    activity = Activity()
    with pytest.raises(ValueError):
        activity.record_total("op", elapsed_ns=1, **invalid)
    assert not activity.snapshot()["operations"]
