"""Frozen artificial reader workloads. Only the released columns go to a rule."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESIGN = json.loads((HERE / "design-v1.json").read_text())
QUERY = ("lookup", "batch", "seek")
TYPES = ("direct", "decoy", "analogy", "warning", "left", "right", "unknown", "noise")


def pin(*values):
    return hashlib.sha256(
        json.dumps(values, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def draw(*values):
    return int(pin(DESIGN["seed"], *values)[:12], 16)


def case(window, index, kind):
    """Separate published capacity and tags from a later independent pilot."""
    family = f"{window}-{index:02d}"
    shifted = window == "shift"
    tail = index % 4 == 1
    empty = window != "development" and index % 6 == 0
    role = "acquire"
    topic, features, words, capacity = ("lookup", ("batch", "seek"), "lookup batch seek", 16)
    compatible = True
    match kind:
        case "direct":
            compatible = not tail and (not shifted or index % 3 == 2)
            if tail:
                capacity = 8
        case "decoy":
            compatible = False
            capacity = 8
            if not shifted:
                features = ("seek",)
        case "analogy":
            topic = "storage"
            words = "range scan"
            if shifted:
                features = ("batch",)
        case "warning":
            role = "commission"
            topic = "maintenance"
            features = ("seek",)
            words = "lookup limits"
            capacity = 7
            compatible = False
        case "left" | "right":
            topic = "storage"
            features = ("batch",) if kind == "left" else ("seek",)
            words = "segment " + features[0]
        case "unknown":
            role = "sponsor" if shifted else "commission"
            topic = "replication"
            features = ()
            words = "lookup risk"
            capacity = None
            compatible = False
        case "noise":
            role = "contribute"
            topic = "layout"
            features = ()
            words = "text alignment"
            capacity = 6
            compatible = False
        case _:
            raise ValueError("unknown generator case")
    # A declared size limit is one necessary condition. Other constraints
    # can still fail. A negative result can be worth a notification.
    compatible = compatible and not empty and draw(family, kind, "installation") % 9 != 0
    wanted = compatible and draw(family, kind, "pilot") % 7 != 0
    if kind == "warning":
        wanted = not empty and (shifted or index % 3 == 0)
    if kind in ("left", "right"):
        wanted = not empty and (tail or shifted or index % 3 == 0)
        compatible = wanted
    if kind == "unknown":
        wanted = not empty and shifted and index % 3 == 0
    if tail and not empty and kind == "analogy":
        wanted = compatible = True
    item = pin("listing", family, kind)
    metadata = dict(
        item=item,
        issuer=pin("publisher", family, kind),
        role=role,
        topic=topic,
        features=features,
        words=words,
        capacity=capacity,
        together=pin("complement", family) if kind in ("left", "right") else None,
    )
    return metadata, dict(kind=kind, wanted=wanted, compatible=compatible)


def development():
    for i in range(DESIGN["development"]):
        family = f"development-{i:02d}"
        kind = TYPES[draw("training", i) % len(TYPES)]
        card, label = case("development", i, kind)
        shown = card["topic"] == "lookup"
        reviewed = shown or draw("audit", family) % 5 != 0
        yield family, card, shown, label["wanted"] if reviewed else None


def panel(window):
    for index in range(DESIGN["families"]):
        family = f"{window}-{index:02d}"
        kinds = sorted(TYPES, key=lambda k: draw("arrival", family, k))
        batch = [case(window, index, k) for k in kinds]
        cards = [c for c, _ in batch]
        labels = [lab for _, lab in batch]
        for j, label in enumerate(labels):
            label["shown"] = j < DESIGN["results"]
            label["audited"] = label["shown"] or draw("audit", family, j) % 4 != 0
        yield family, index % 4 == 1, cards, labels
