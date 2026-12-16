"""Read-only event and report projections shared by the CLI, web app and agents."""

from __future__ import annotations

import hashlib
import json
from importlib.resources import files

from . import _report_evidence
from .contracts import Document, digest
from .journal import SCHEMA, CorruptHistory
from .lessons import for_record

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
    if evidence.get("identity_format") == "sha256":
        lines.append(
            "Identifiers are SHA-256 digests. Compare them with the owner's route records."
        )
    for label, key in (
        ("Request root", "request_root"),
        ("Routing policy", "policy"),
        ("Receipt root", "receipt_root"),
    ):
        if isinstance(evidence.get(key), str):
            lines.append(f"{label}  {evidence[key]}")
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
        if requested.get("provider_revision") or reported.get("provider_revision"):
            lines.append(
                f"Provider revision  requested {requested.get('provider_revision') or 'unknown'}"
                f" · reported {reported.get('provider_revision') or 'unknown'}"
            )
        if "unknown" in (attempt["token_source"], attempt["cost_source"]):
            lines.append("A retained allowance may differ from the final invoice.")
    return lines


def report(run: Document) -> str:
    """Format the same checked snapshot used by the web inspector and JSON export."""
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
    ]
    lesson = for_record(run)
    if lesson is None:
        lines.extend([meta["workload"], meta["method"], " · ".join(meta["constraints"])])
    else:
        lines.extend(
            [
                "",
                "Method · " + lesson.source,
                "Set by the host  " + lesson.supplied,
                "What libRSI can decide  " + lesson.decided,
                "What to inspect  " + lesson.inspect,
                "Scope  " + lesson.boundary,
                " · ".join(meta["constraints"]),
            ]
        )
    end = run.get("outcome")
    last = run["events"][-1]
    if end:
        lines.extend(["", "Decision", end["decision"], end["title"], end["summary"]])
        for k, text in (
            ("baseline", "Baseline"),
            ("observed", "Observed"),
            ("verified", "Verification"),
            ("approved", "Approved"),
            ("active", "Recorded state"),
        ):
            lines.append(f"{text}  {end[k] or 'Not recorded'}")
    else:
        lines.extend(
            ["", "No terminal decision in this snapshot.", last["title"], last.get("detail", "")]
        )
    if explanation := _report_evidence.decision(run):
        lines.extend(["", "Basis for this decision" if end else "Current checkpoint", *explanation])
    if end:
        lines.extend(["", "Limits", end["limitation"], "", "Next step", end["next_step"]])
        receipt = (end.get("evidence") or {}).get("model_receipt")
        if isinstance(receipt, dict) and not any(
            e["kind"] == "routing" and e.get("evidence") == receipt for e in run["events"]
        ):
            lines.extend(_model_receipt(receipt))
    if run.get("unconfirmed_model_use"):
        lines.extend(
            [
                "",
                "Model use unconfirmed. Totals below cover only previous work. Reconcile any outstanding charge with the host.",
            ]
        )
    if warning := last.get("cleanup"):
        lines.extend(["", warning])
    lines.extend(["", "Usage and ceilings"])
    if not run["usage"]:
        lines.append("No resource totals recorded. Missing amounts are unknown.")
    for key in dict.fromkeys([*meta["limits"], *run["usage"]]):
        units = run["usage"].get(key)
        cap = meta["limits"].get(key)
        if key == "candidate_limit" and units is None:
            lines.append(f"Candidate ceiling  {cap}")
            continue
        used = "unknown" if units is None else str(units)
        lines.append(f"{key}  {used}" + (f" of {cap}" if cap is not None else ""))
    if run["state"] != "completed":
        lines.append("Usage may be incomplete. Check outstanding operations before retrying.")
    source = meta["method"]
    lines.extend(["", "Evidence in order", "Use the same JSON snapshot for full precision."])
    for event in run["events"]:
        if event["kind"] in {"status", "result"}:
            continue
        if event is last and end and event.get("outcome") == end:
            # A native completion mirrors the last checkpoint. Its text
            # and decision are already present above.
            lines.extend(_report_evidence.event(run, event, example=lesson is not None))
            continue
        lines.extend(["", f"{event['seq']}. {event['title']}", event["detail"]])
        point = event.get("sample")
        if point:
            better = "lower" if point["direction"] == "min" else "higher"
            lines.append(
                f"Observation  {point['metric']} · {point['label']} · {point['phase']} · "
                f"{point['value']} {point['unit']} · {better} is better"
            )
        if event["kind"] == "routing":
            lines.extend(_model_receipt(event.get("evidence") or {}))
        lines.extend(_report_evidence.event(run, event, example=lesson is not None))
        if event.get("source") and event["source"] != source:
            source = event["source"]
            lines.append(f"Source  {source}")
        for field in ("limitation", "next_step"):
            if event.get(field) and event[field] != run.get(field):
                lines.append(event[field])
    if not end and run.get("limitation"):
        lines.extend(["", run["limitation"], run["next_step"]])
    lines.extend(
        ["", f"Snapshot {run['seq']} · {run['updated'] or 'No event time'}", run["revision"]]
    )
    return "\n".join(lines) + "\n"
