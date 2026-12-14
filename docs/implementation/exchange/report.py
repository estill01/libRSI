"""Deterministic, self-contained reader for the integration review."""

from __future__ import annotations

import argparse
import base64
import json
import runpy
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / "evidence"
VIEWS = (
    ("01-registry", "Browse", "Sample package catalog and detail view"),
    ("02-fit", "Local fit", "Workload and price constraints for an assessment"),
    ("03-contrary", "Disagreement", "Priority triage with a contrary report"),
    ("04-phone", "Phone", "Narrow package details view"),
    ("05-review", "Review", "Curator deciding on a new package"),
)
type Row = dict[str, Any]


def payload(result: Row) -> Row:
    audit = result["matrix"]
    fields = (
        "block",
        "feature",
        "acceptance",
        "register_status",
        "register_ref",
        "implementation_ref",
        "evidence_class",
        "recorded_verification",
        "illustrative_executed_cases",
        "assessment",
        "experiment",
        "experimental_outcome",
        "candidate_ref",
        "changed_inputs",
        "priority",
        "owner",
        "line_status",
        "candidate_cases",
        "artifacts",
        "changes",
        "additional_regression_selectors",
    )
    rows = {key: {k: item[k] for k in fields if k in item} for key, item in audit["items"].items()}
    images = []
    for name, label, alt in VIEWS:
        encoded = base64.b64encode((EVIDENCE / f"{name}.png").read_bytes()).decode("ascii")
        images.append(dict(label=label, alt=alt, src="data:image/png;base64," + encoded))
    return {
        **{k: v for k, v in result.items() if k != "matrix"},
        "images": images,
        "requirements": rows,
        "blocks": audit["blocks"],
        "grades": audit["legend"],
        "counts": audit["counts"],
        "demo": json.loads((EVIDENCE / "pack-http.json").read_bytes()),
    }


def render(result: Row) -> bytes:
    # Keep the JSON inert, even if a recorded command contains HTML syntax.
    data = json.dumps(payload(result), allow_nan=False, sort_keys=True, separators=(",", ":"))
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = (HERE / "review.template.html").read_text(encoding="utf-8")
    for marker, body in (
        ("@STYLE@", (HERE / "review.css").read_text(encoding="utf-8")),
        ("@CODE@", (HERE / "review.js").read_text(encoding="utf-8")),
        ("@DATA@", data),
    ):
        if template.count(marker) != 1:
            raise ValueError(f"Missing or repeated template marker {marker}")
        template = template.replace(marker, body.rstrip())
    return template.encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=HERE / "review.html")
    parser.add_argument("--pending", action="store_true", help="Draft outside the repository")
    args = parser.parse_args()
    if args.pending and args.path.resolve().is_relative_to(HERE.parents[2]):
        parser.error("Choose a path outside the checkout for drafts.")
    review = runpy.run_path(str(HERE / "reconcile.py"))["review"]
    content = render(review(pending=args.pending))
    args.path.write_bytes(content)
    print("Wrote", args.path, len(content), "bytes")
