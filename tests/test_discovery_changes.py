"""Current issuer heads, complete catch-up and independently pinned scope."""

import hmac
import json
import secrets
from dataclasses import asdict, replace

import pytest

from librsi.discovery.changes import Cursor, Notice, Subscription, refresh, respond
from librsi.identity import canonical_json, digest

WATCH = Subscription(
    issuer="lab",
    destination="reader",
    purpose="explore",
    selection=digest("approved-watch"),
    authority=digest("approved-scope"),
    expires_at=200,
)
SUBJECT = digest("opaque")
FIRST = Notice(SUBJECT, "admit", None, digest("1"))
SECOND = Notice(SUBJECT, "correct", FIRST.after, digest("2"))
THIRD = Notice(SUBJECT, "withdraw", SECOND.after, None)


class Channel:
    def __init__(self):
        self.key = secrets.token_bytes(32)
        self.live = True
        self.entries: list[Notice] = []
        self.responses: list[bytes] = []
        self.grant = WATCH

    def sign(self, raw: bytes) -> bytes:
        return hmac.digest(self.key, raw, "sha256")

    def verify(self, raw: bytes, proof: bytes) -> bool:
        return hmac.compare_digest(self.sign(raw), proof)

    def current(self, watch: Subscription) -> bool:
        return self.live and watch == self.grant

    def exchange(self, request: bytes) -> bytes:
        raw = respond(
            request, scope=self.grant, history=self.entries, sign=self.sign, clock=lambda: 100
        )
        self.responses.append(raw)
        return raw

    def pull(self, after=None):
        return refresh(
            self.grant,
            after=after,
            current=self.current,
            exchange=self.exchange,
            verify=self.verify,
            clock=lambda: 100,
        )


def test_empty_first_match_then_correction_withdraw_revoke_and_rejoin(tmp_path):
    c = Channel()
    assert c.pull().head == Cursor.initial(WATCH)
    c.entries.append(FIRST)
    first = c.pull()
    assert first.events == ((first.head.tip, FIRST),)
    file = tmp_path / "checkpoint"
    file.write_text(canonical_json(asdict(first.head)))
    saved = Cursor(**json.loads(file.read_text()))
    c.entries.extend([SECOND, THIRD, FIRST, Notice(SUBJECT, "revoke", FIRST.after, None)])
    retry = c.pull(saved)
    assert [row.action for _, row in retry.events] == ["correct", "withdraw", "admit", "revoke"]
    assert retry.events == c.pull(saved).events == c.pull().events[1:]
    assert not c.pull(retry.head).events
    assert len({key for key, _ in c.pull().events}) == 5
    c.live = False
    with pytest.raises(PermissionError):
        c.pull(retry.head)
    c.live = True
    c.grant = replace(WATCH, authority=digest("fresh"))
    with pytest.raises(PermissionError):
        c.pull(retry.head)
    c.entries = [FIRST]
    assert c.pull().head.subscription == c.grant.root != first.head.subscription


def test_lost_page_does_not_advance_or_apply_and_a_moving_head_must_restart():
    channel = Channel()
    channel.entries = [Notice(digest(i), "admit", None, digest([i])) for i in range(130)]

    def offline(request: bytes) -> bytes:
        if len(channel.responses) == 1:
            raise OSError
        return channel.exchange(request)

    with pytest.raises(PermissionError):
        refresh(
            WATCH,
            current=channel.current,
            exchange=offline,
            verify=channel.verify,
            clock=lambda: 100,
        )
    assert len(channel.responses) == 1
    channel.responses.clear()
    complete = channel.pull()
    assert len(complete.events) == 130 and len(channel.responses) == 3
    assert complete == channel.pull()

    def moved(request: bytes) -> bytes:
        page = channel.exchange(request)
        if len(channel.entries) == 130:
            channel.entries.append(FIRST)
        return page

    with pytest.raises(PermissionError):
        refresh(
            WATCH, current=channel.current, exchange=moved, verify=channel.verify, clock=lambda: 100
        )
    assert channel.pull(complete.head).events[0][1] == FIRST


def test_stale_challenge_wrong_audience_or_revocation_after_reply_refuse_the_batch():
    channel = Channel()
    channel.entries = [FIRST]
    channel.pull()
    old = channel.responses[0]

    def revoke(q: bytes) -> bytes:
        result = channel.exchange(q)
        channel.live = False
        return result

    for exchange in (lambda _: old, revoke):
        with pytest.raises(PermissionError):
            refresh(
                WATCH,
                current=channel.current,
                exchange=exchange,
                verify=channel.verify,
                clock=lambda: 100,
            )
    with pytest.raises(PermissionError):
        refresh(
            replace(WATCH, destination="other"),
            current=lambda _: True,
            exchange=channel.exchange,
            verify=channel.verify,
            clock=lambda: 100,
        )
    channel.live = True
    with pytest.raises(PermissionError):
        refresh(
            WATCH,
            current=channel.current,
            exchange=channel.exchange,
            verify=lambda *_: False,
            clock=lambda: 100,
        )
    with pytest.raises(PermissionError):
        refresh(
            WATCH,
            current=channel.current,
            exchange=channel.exchange,
            verify=channel.verify,
            clock=iter((100, 130)).__next__,
        )


def test_even_authenticated_wrong_head_gap_and_fork_are_refused():
    c = Channel()
    c.entries = [FIRST, SECOND]
    saved = c.pull().head

    def edited(q: bytes) -> bytes:
        envelope = json.loads(c.exchange(q))
        body = envelope["body"]
        body["entries"].pop(0)
        envelope["proof"] = c.sign(canonical_json(body).encode()).hex()
        return canonical_json(envelope).encode()

    with pytest.raises(PermissionError):
        refresh(WATCH, current=c.current, exchange=edited, verify=c.verify, clock=lambda: 100)
    c.entries = [FIRST, replace(SECOND, after=digest("another history"))]
    with pytest.raises(PermissionError):
        c.pull(saved)
    c.entries = [FIRST]
    with pytest.raises(PermissionError):
        c.pull(saved)
    c.entries = [FIRST, THIRD]
    with pytest.raises(PermissionError):
        c.pull()
    with pytest.raises(ValueError):
        replace(THIRD, after=digest("not removed"))


def test_reconcile_requires_consistent_cursor_prior_and_fresh_complete_map():
    channel = Channel()
    empty = Cursor.initial(WATCH)
    channel.pull().reconcile(empty, {}, {})
    channel.entries = [FIRST]
    first = channel.pull()
    old = {SUBJECT: FIRST.after}
    first.reconcile(empty, {}, old)
    channel.entries.extend([SECOND, THIRD])
    changes = channel.pull(first.head)
    changes.reconcile(first.head, old, {})
    for cursor, prior, latest in (
        (first.head, {}, {}),
        (first.head, old, old),
        (empty, old, {}),
        (replace(first.head, tip=digest("fork")), old, {}),
    ):
        with pytest.raises(ValueError):
            changes.reconcile(cursor, prior, latest)
    assert old == {SUBJECT: FIRST.after}
    with pytest.raises(ValueError):
        channel.pull(changes.head).reconcile(changes.head, {}, old)
    with pytest.raises(ValueError):
        first.reconcile(replace(empty, tip=digest("other")), {}, old)


def test_replay_needs_the_exact_accepted_prefix_and_no_extra_fields():
    source = Channel()
    source.entries = [FIRST]
    saved = source.pull().head
    # The publisher now advertises a longer history on a conflicting prefix.
    fork = replace(FIRST, after=digest("replaced"))
    source.entries = [fork, replace(SECOND, before=fork.after)]
    with pytest.raises(PermissionError):
        source.pull(saved)
    source.entries = [FIRST]
    page = source.pull()
    with pytest.raises(ValueError, match="more revisions"):
        page.reconcile(
            Cursor.initial(WATCH), {}, {SUBJECT: digest("1"), digest("new"): digest("2")}
        )
    query = json.loads(source.responses[-1])["body"]["request"]
    query["unexpected"] = "another argument"
    with pytest.raises(PermissionError):
        source.exchange(canonical_json(query).encode())
    with pytest.raises(ValueError):
        replace(saved, position=True)
    with pytest.raises(ValueError):
        replace(WATCH, destination=WATCH.issuer)
    with pytest.raises(ValueError):
        replace(WATCH, purpose="x" * 257)


@pytest.mark.parametrize("problem", ["different tip", "extra envelope"])
def test_verified_page_must_recompute_the_claimed_terminal_tip(problem):
    channel = Channel()
    channel.entries = [FIRST]

    def contradictory(request):
        reply = json.loads(channel.exchange(request))
        if problem == "different tip":
            reply["body"]["head"]["tip"] = digest("wrong")
            reply["proof"] = channel.sign(canonical_json(reply["body"]).encode()).hex()
        else:
            reply["extra"] = "shadow"
        return canonical_json(reply).encode()

    with pytest.raises(PermissionError):
        refresh(
            WATCH,
            current=channel.current,
            verify=channel.verify,
            exchange=contradictory,
            clock=lambda: 100,
        )
    # The preceding failure does not move the next valid reader's head.
    assert channel.pull().head == Cursor.initial(WATCH).advance(FIRST)
