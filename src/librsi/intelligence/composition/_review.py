"""Check a joint hypothesis without pooling incompatible measurements."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from itertools import combinations
from typing import ClassVar

from ...exchange.contracts import Row, Workload, integer
from ...identity import FrozenMap, digest
from ..understanding import Understanding
from ._pack import Pack

ACTIONS = (
    "inspect",
    "evaluate",
    "compose",
    "adapt",
    "derive",
    "disclose",
    "deliver",
    "contribute",
    "enrich",
    "train",
)
RETIRED = ("withdrawn", "corrected", "superseded")


def _clusters(names: set[str], edges: set[tuple[str, str]]) -> dict[str, int]:
    """Transitive components for up to 32 sources, including connecting intermediates."""
    labels = {n: n for n in names}
    for a, b in sorted(edges):
        if a in labels and b in labels and labels[a] != labels[b]:
            old, new = max(labels[a], labels[b]), min(labels[a], labels[b])
            labels = {n: (new if label == old else label) for n, label in labels.items()}
    ranks = {root: i + 1 for i, root in enumerate(sorted(set(labels.values())))}
    return {n: ranks[label] for n, label in labels.items()}


def _groups(pack: Pack) -> tuple[dict[str, int], int]:
    """A renamed result or several children of one parent are one evidence group."""
    links = {(r.left, r.right) for r in pack.relations if r.kind == "overlap"}
    marks = {m.root: {m.root, *m.parents, *m.evidence} for m in pack.members}
    for a, b in combinations(sorted(marks), 2):
        if not marks[a].isdisjoint(marks[b]):
            links.add((a, b))
    clusters = _clusters(set(marks), links)
    measured = {m.root for m in pack.members if m.measured != "none"}
    ranks = {g: i + 1 for i, g in enumerate(sorted({clusters[k] for k in measured}))}
    return {k: ranks[clusters[k]] for k in measured}, len(links)


@dataclass(frozen=True, slots=True)
class PackReview:
    """Owner snapshot. Only a fresh authorization can support an effect."""

    schema: ClassVar[str] = "librsi.intelligence.pack-review/v1"
    _record: FrozenMap = field(repr=False)
    _bindings: FrozenMap = field(repr=False)

    @property
    def root(self) -> str:
        return digest([self._record, self._bindings])

    @property
    def pack_root(self) -> str:
        return str(self._record["pack_root"])

    @property
    def state(self) -> str:
        return str(self._record["state"])

    @property
    def reasons(self) -> tuple[str, ...]:
        return tuple(self._record["reasons"])

    @property
    def ready(self) -> bool:
        return self.state == "ready_to_test"

    def summary(self) -> Row:
        """Safe fields for a host-approved reader. Opaque pins can still be sensitive."""
        return dict(root=self.root, **self._record.to_dict())

    def to_dict(self) -> Row:
        """Keep the authority, rationale and local review commitments with the owner."""
        return dict(**self.summary(), bindings=self._bindings.to_dict())


def assess(
    pack: Pack,
    *,
    action: str,
    purpose: str,
    actor: str,
    destination: str,
    target: str | None,
    access: Mapping[str, str],
    grants: Mapping[str, tuple[str, ...]],
    reviews: Mapping[str, Understanding | Workload],
    bases: tuple[str, ...],
    minimum: int,
    now: int,
    max_age: int,
    previous: PackReview | None,
) -> PackReview:
    integer(minimum, 0, 32)
    if previous is not None and (
        type(previous) is not PackReview
        or previous.pack_root != pack.root
        or previous._bindings["actor"] != actor
        or previous._bindings["purpose"] != purpose
        or previous._bindings["time"] > now
    ):
        raise ValueError("recheck the same investigation in order")
    measured, overlaps = _groups(pack)
    keys = {m.root for m in pack.members}
    if not reviews.keys() <= keys:
        raise ValueError("unregistered member review")
    reasons = set(access.values()) - {"permitted"}
    statuses = {}
    missing = len(pack.missing)
    if missing:
        reasons.add("missing_dependency")
    if overlaps:
        reasons.add("overlap")
    omissions = 0
    contradictions = 0
    usable = set()
    checks = {}
    items = []
    evaluating = action in ("evaluate", "compose")
    positive = {m.root for m in pack.members if m.measured == "positive"}
    adverse = {m.root for m in pack.members if m.measured in ("negative", "mixed")}
    applicable = {"supported", "matched"}
    for m in pack.members:
        r = reviews.get(m.root)
        status = "missing"
        if m.kind == "external":
            reasons.add("opaque")
        if isinstance(r, Workload):
            if m.kind != "observation":
                raise ValueError("a workload alone cannot replace a computational representation")
            checks[m.root] = digest(r.to_dict())
            # A matching observation can justify a trial, never a verified implication.
            status = "matched" if checks[m.root] == m.workload else "out_of_scope"
            if status != "matched":
                reasons.add(status)
        elif r is not None:
            if not m.matches(r):
                raise ValueError("local review differs from the selected representation")
            checks[m.root] = r.root
            status = r.verdict
            if (
                r.now > now
                or now - r.now > max_age
                or (r.valid_until is not None and now >= r.valid_until)
            ):
                status = "stale"
            omissions += len(r.omissions)
            missing += len(r.missing)
            if r.omissions:
                reasons.add("lossy")
            if r.missing or status == "unresolved":
                reasons.add("missing_premise")
            if status == "conflict":
                contradictions += 1
            if status == "refuted":
                reasons.add("counterexample")
            if status == "stale":
                reasons.add("not_current")
            if status in ("forecast", "out_of_scope"):
                reasons.add(status)
        elif evaluating:
            reasons.add("missing_review")
            missing += 1
        if m.basis != "none" and m.basis not in bases:
            reasons.add("excluded_basis")
        elif m.root in positive and status in applicable and access[m.root] == "permitted":
            usable.add(m.root)
        if m.measured in ("negative", "mixed"):
            reasons.add("negative")
        if m.measured in ("failed", "inconclusive"):
            reasons.add("unmeasured")
        statuses[m.root] = status
        items.append(
            dict(
                root=m.root,
                kind=m.kind,
                measured=m.measured,
                basis=m.basis,
                check=status,
                access=access[m.root],
                group=measured.get(m.root, 0),
                parents=m.parents,
            )
        )

    # Equivalence is a separate, explicit owner assertion. Two unrelated
    # successful techniques do not corroborate the same proposition.
    matches = {(r.left, r.right) for r in pack.relations if r.kind == "equivalent"}
    eq = _clusters(keys, matches)
    incompatible = {(r.left, r.right) for r in pack.relations if r.kind == "incompatible"}
    for a, b in combinations(sorted(keys), 2):
        applicable_pair = statuses[a] in applicable and statuses[b] in applicable
        opposing = (a in positive and b in adverse) or (b in positive and a in adverse)
        counter = (statuses[a] in applicable and statuses[b] == "refuted") or (
            statuses[b] in applicable and statuses[a] == "refuted"
        )
        if (eq[a] == eq[b] and (counter or (opposing and applicable_pair))) or (
            (a, b) in incompatible and (eq[a] == eq[b] or applicable_pair)
        ):
            contradictions += 1
    # A favorable observation never cancels a conflicting outcome from the
    # same family and proposition, even if the adverse case is renamed.
    disputed = {(eq[x], measured[x]) for x in adverse if statuses[x] in applicable}
    usable = {x for x in usable if (eq[x], measured[x]) not in disputed}
    support = max(
        (len({measured[x] for x in usable if eq[x] == group}) for group in set(eq.values())),
        default=0,
    )
    if contradictions:
        reasons.add("conflict")
    if support < minimum:
        reasons.add("insufficient_support")
    if set(reasons).intersection((*RETIRED, "expired", "not_current")):
        state = "stale"
    elif "no_permission" in reasons:
        state = "denied"
    elif pack.missing:
        state = "incomplete"
    elif not evaluating:
        state = "permitted"
    elif contradictions:
        state = "conflict"
    elif reasons.intersection(
        {"missing_review", "missing_premise", "lossy", "opaque", "forecast", "out_of_scope"}
    ):
        state = "incomplete"
    elif "counterexample" in reasons:
        state = "refuted"
    elif support < minimum:
        state = "incomplete"
    else:
        state = "ready_to_test"
    return PackReview(
        FrozenMap(
            dict(
                schema=PackReview.schema,
                pack_root=pack.root,
                previous=previous.root if previous else None,
                target=target,
                action=action,
                state=state,
                reasons=sorted(reasons),
                sources=len({m.owner for m in pack.members}),
                groups=len(set(measured.values())),
                support=support,
                minimum=minimum,
                overlaps=overlaps,
                contradictions=contradictions,
                missing=missing,
                omissions=omissions,
                blocked=sum(a != "permitted" for a in access.values()),
                members=items,
            )
        ),
        FrozenMap(
            dict(
                purpose=purpose,
                actor=actor,
                destination=destination,
                time=now,
                max_age=max_age,
                bases=bases,
                reviews=checks,
                grants=grants,
            )
        ),
    )
