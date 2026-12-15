"""Preserve a public accounting checkpoint before demo scratch files are removed."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .contracts import Context, Costs, Document

if TYPE_CHECKING:
    from ..sessions import Sessions


def interrupted(ctx: Context, session: Sessions, key: str, name: str, previous: Costs) -> None:
    """Stop a demo session without settling or releasing its dispatched work."""
    from ..discovery.journal import invoice
    from ..sessions.host import total

    try:
        token, receipts = session.store.snapshot(key)
    except KeyError as error:
        if error.args == (key,):
            return  # Admission failed before the session was created.
        raise
    if token["status"] in {"running", "paused"}:
        session.store.cancel(key)
        token, receipts = session.store.snapshot(key)
    bill = invoice(token, receipts)

    def project(row: Costs) -> Document:
        # The packing demo quotes simulated dollars. Neither demo spends money.
        values = {k: row[k] for k in ("evaluations", "compute_units") if k in row}
        if "dollars" in row:
            values["scenario_usd"] = row["dollars"]
        return values

    # A settled receipt also retains its minimum. Count that floor only on
    # dispatched work whose actual charge is still unknown.
    pending_minimum = project(
        total(*(r.get("minimum") or {} for r in receipts if r["status"] == "dispatched"))
    )
    settled = project(bill["spent"])
    ctx.emit(
        "checkpoint",
        f"{name} stopped before reporting a decision",
        "Usage includes settled work and the recorded minimum for unfinished work. "
        "The final charge is unknown. The full reservation includes that minimum."
        if not bill["complete"]
        else "All charges settled. No decision was issued.",
        source="SessionStore.snapshot · invoice",
        usage=total(previous, settled, pending_minimum),
        evidence=dict(
            settled=settled,
            pending_minimum=pending_minimum,
            reserved=project(bill["reserved"]),
            pending=len(bill["unknown"]),
            complete=bill["complete"],
        ),
        disposition="hold",
    )
