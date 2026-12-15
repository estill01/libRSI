"""Read-only event and report projections shared by the CLI, web app and agents."""

from __future__ import annotations

import hashlib
import json
from importlib.resources import files

from .contracts import Document, digest
from .journal import SCHEMA, CorruptHistory

RECORDING = "example-archive"


def recording(through: int | None = None) -> Document:
    raw = files(__package__).joinpath("static", "example.json").read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != "89072c119108868c706cf212a531308ba8ddf2f7c5fa8293b5bb0d567a8ed688"
    ):
        raise CorruptHistory("Incomplete recording")
    data = json.loads(raw)
    events = data["events"]
    if data["schema"] != SCHEMA or not events or data["mode"] != "demo":
        raise CorruptHistory("Missing example")
    for seq, event in enumerate(events, 1):
        head = {k: v for k, v in event.items() if k != "revision"}
        if (
            seq != event["seq"]
            or digest(head) != event["revision"]
            or (seq > 1 and event["previous"] != events[seq - 2]["revision"])
        ):
            raise CorruptHistory("Invalid example")
    n = len(events) if through is None else through
    if type(n) is not int or not 1 <= n <= len(events):
        raise ValueError("Invalid playback position")
    visible = events[:n]
    last = visible[-1]
    usage = {}
    for item in visible:
        usage.update(item.get("usage", {}))
    return dict(
        schema=SCHEMA,
        mode="example",
        id=RECORDING,
        recorded_run=data["id"],
        started=data["started"],
        plan=data["plan"],
        seq=n,
        updated=last["at"],
        revision=last["revision"],
        state=last["state"],
        events=visible,
        outcome=last.get("outcome"),
        usage=usage,
    )


def _model_receipt(evidence: Document) -> list[str]:
    if evidence.get("schema") != "librsi.model-use/v1":
        return []
    lines = [
        f"Model role  {evidence['role']} · selection  {evidence['selection']} · {evidence['status']}",
        f"Eligible choices  {evidence['eligibility']['eligible']}",
    ]
    for index, attempt in enumerate(evidence["attempts"], start=1):
        requested = attempt["requested"]
        reported = attempt["reported"] or {}
        lines.extend(
            [
                f"Attempt {index}  {attempt['status']}",
                f"Requested  {requested['provider']} / {requested['model']} · revision {requested['revision'] or 'unpinned'} · effort {requested['effort']}",
                f"Reported  {reported.get('provider') or 'unknown'} / {reported.get('model') or 'unknown'} · revision {reported.get('revision') or 'unknown'} · effort {reported.get('effort') or 'unknown'}",
                f"Token debit  {attempt['charged_tokens']} · usage {attempt['token_source']}",
                f"USD debit  {attempt['charged_usd']} · cost {attempt['cost_source']}",
            ]
        )
        if attempt.get("output_tokens") is not None:
            lines.append(f"Reported output tokens  {attempt['output_tokens']}")
        if "unknown" in (attempt["token_source"], attempt["cost_source"]):
            lines.append("A retained allowance may differ from the final invoice.")
    return lines


def report(run: Document) -> str:
    meta = run["plan"]
    scope = {
        "example": "Recorded example",
        "demo": "Local demonstration",
        "live": "Registered investigation",
        "native": "Observed local workspace",
    }[run["mode"]]
    lines = [
        meta["title"],
        "=" * len(meta["title"]),
        "",
        f"{scope} · {run['id']} · {run['state']}",
        run["started"] or "Original event time unavailable",
        "",
        meta["objective"],
        meta["workload"],
        meta["method"],
        " · ".join(meta["constraints"]),
    ]
    end = run.get("outcome")
    if end:
        lines.extend(["", "Decision", end["decision"], end["title"], end["summary"]])
        for k, text in (
            ("baseline", "Baseline"),
            ("observed", "Best observed"),
            ("verified", "Independent check"),
            ("approved", "Approved"),
            ("active", "In use"),
        ):
            lines.append(f"{text}  {end[k] or 'Not recorded'}")
        lines.extend(["", "Limits", end["limitation"], "", "Next step", end["next_step"]])
    else:
        lines.extend(
            [
                "",
                "No terminal decision in this snapshot.",
                run["events"][-1]["title"],
                run["events"][-1].get("detail", ""),
            ]
        )
    if run.get("unconfirmed_model_use"):
        lines.extend(
            [
                "",
                "Model use unconfirmed. Totals below cover only previous work. Reconcile any outstanding charge with the host.",
            ]
        )
    if warning := run["events"][-1].get("cleanup"):
        lines.extend(["", warning])
    lines.extend(["", "Usage and ceilings"])
    for key in dict.fromkeys([*meta["limits"], *run["usage"]]):
        units = run["usage"].get(key)
        cap = meta["limits"].get(key)
        used = "unknown" if units is None else str(units)
        lines.append(f"{key}  {used}" + (f" of {cap}" if cap is not None else ""))
    if run["state"] != "completed":
        lines.append("Usage may be incomplete. Check outstanding operations before retrying.")
    for event in run["events"]:
        if event["kind"] in {
            "finding",
            "decision",
            "experiment",
            "network",
            "routing",
            "checkpoint",
        }:
            lines.extend(["", f"{event['seq']}. {event['title']}", event["detail"]])
            if event["kind"] == "routing":
                lines.extend(_model_receipt(event.get("evidence") or {}))
            for field in ("limitation", "next_step", "source"):
                if event.get(field):
                    lines.append(event[field])
    if not end and run.get("limitation"):
        lines.extend(["", run["limitation"], run["next_step"]])
    lines.extend(
        ["", f"Snapshot {run['seq']} · {run['updated'] or 'No event time'}", run["revision"]]
    )
    return "\n".join(lines) + "\n"
