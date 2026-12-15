"""Challenge the public scoped reader or compare a peer's complete vector answers."""

from __future__ import annotations

import argparse
import hashlib
import json
from functools import cache
from itertools import zip_longest
from pathlib import Path
from typing import Any

from .panels import PUBLISHED, panel
from .reference import Row, canonical, pin, reference

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
EVIDENCE = HERE.parent / "evidence" / "compatibility.json"
INPUT_ID = "fe7c4115fd857bb5fae1d4054035820feb97599660abff086935f0baeff98a7b"
REFERENCE_ID = "dd10c7b5d22d58005779a362d77c2f1bebb9b5fe6b248fa458c8026619b329bc"
MISSING = object()
READER = ROOT / "src/librsi/exchange/portable/scoped.py"


@cache
def checked_source(path: Path) -> None:
    if path.read_bytes() != READER.read_bytes():
        raise ValueError("The loaded reader differs from the source identified in this review")


def reader(request: Row) -> Row:
    """This adapter alone imports the product under test."""
    from librsi.exchange.portable import scoped

    checked_source(Path(scoped.__file__))
    ns = request["namespace"]
    try:
        claim = scoped.Claim.from_json(canonical(request["claim"]), namespace=ns)
        mapping = scoped.Mapping.from_json(canonical(request["mapping"]), namespace=ns)
        evaluation = scoped.evaluate(claim, mapping)
    except scoped.Refusal as exc:
        return {"refused": exc.code}
    objects = dict(claim=claim, mapping=mapping, evaluation=evaluation)
    answer: Row = {k: v.to_dict() for k, v in objects.items()}
    answer["ids"] = {k: v.id for k, v in objects.items()}
    for key, value in objects.items():
        if value.to_bytes() != canonical(answer[key]):
            answer["noncanonical_" + key] = value.to_bytes().hex()
    if not scoped.replay(claim, mapping, evaluation.to_bytes()):
        answer["replay_failed"] = True
    return answer


def differences(expected: Any, observed: Any, path: str = "") -> list[Row]:
    """Compare JSON types, order and members. Report RFC 6901 paths for disagreements."""
    if type(expected) is type(observed):
        if isinstance(expected, dict):
            changed = []
            for key in sorted(expected.keys() | observed.keys()):
                field = key.replace("~", "~0").replace("/", "~1")
                changed.extend(
                    differences(
                        expected.get(key, MISSING), observed.get(key, MISSING), path + "/" + field
                    )
                )
            return changed
        if isinstance(expected, list):
            changed = []
            for index, (a, b) in enumerate(zip_longest(expected, observed, fillvalue=MISSING)):
                changed.extend(differences(a, b, f"{path}/{index}"))
            return changed
        if canonical(expected) == canonical(observed):
            return []
    row: Row = {"path": path}
    for key, value in (("expected", expected), ("observed", observed)):
        if value is MISSING:
            row["missing"] = key
        else:
            row[key] = value
    return [row]


def reference_answers(inputs: Row) -> Row:
    answers = {key: reference(request) for key, request in inputs.items()}
    if (
        pin(inputs) != INPUT_ID
        or pin(answers) != REFERENCE_ID
        or answers["published-cooling"]["ids"] != PUBLISHED
    ):
        raise ValueError("Review changes to the frozen vectors or reference calculation")
    return answers


def compare(answers: Row, observed: Row) -> Row:
    mismatches = differences(answers, observed)
    return dict(
        expected_sha256=pin(answers),
        observed_sha256=pin(observed),
        matches=sum(
            key in observed and canonical(value) == canonical(observed[key])
            for key, value in answers.items()
        ),
        differences=mismatches,
        refused={
            k: v["refused"] for k, v in observed.items() if isinstance(v, dict) and "refused" in v
        },
        unsupported={
            k: v["unsupported"]
            for k, v in observed.items()
            if isinstance(v, dict) and "unsupported" in v
        },
    )


def recheck() -> Row:
    inputs = panel()
    answers = reference_answers(inputs)
    comparison = compare(answers, {name: reader(request) for name, request in inputs.items()})
    # Deduplicate only identical claim documents. A vector's ids.claim recovers
    # the exact document, including the original order of nodes and conditions.
    claims = {a["ids"]["claim"]: a["claim"] for a in answers.values() if "claim" in a}
    vectors = {
        name: {
            "input_sha256": pin(inputs[name]),
            **{k: v for k, v in answer.items() if k != "claim"},
        }
        for name, answer in answers.items()
    }
    files = [
        ROOT / "docs/exchange-scoped.md",
        ROOT / "docs/implementation/transfer/fixtures/panels.json",
        READER,
        HERE / "reference.py",
        HERE / "panels.py",
    ]
    return dict(
        criterion="T-14",
        status="external",
        scope="Synthetic scoped v1 controls and subgroup guarantee translations. Independent source review and third-party confirmation remain open.",
        sources={
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files
        },
        input_sha256=pin(inputs),
        count=len(inputs),
        normalized=sum("ids" in a for a in answers.values()),
        comparison=comparison,
        claims=claims,
        vectors=vectors,
    )


def unique(items: list[tuple[str, Any]]) -> Row:
    record = dict(items)
    if len(record) != len(items):
        raise ValueError("Repeated answer field")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--inputs", action="store_true", help="Export only the challenge cases")
    actions.add_argument("--answers", type=Path, help="Compare another reader's JSON responses")
    actions.add_argument(
        "--check", action="store_true", help="Check the public reader and retained vectors"
    )
    args = parser.parse_args()
    if args.inputs:
        result = panel()
    elif args.answers:
        external = json.loads(args.answers.read_bytes(), object_pairs_hook=unique)
        if not isinstance(external, dict):
            raise ValueError("Expected a map from case names to answers")
        result = compare(reference_answers(panel()), external)
    else:
        result = recheck()
        if args.check:
            drift = differences(json.loads(EVIDENCE.read_bytes(), object_pairs_hook=unique), result)
            discrepancies = result["comparison"]["differences"]
            if drift or discrepancies:
                print(
                    json.dumps(
                        dict(retained_drift=drift, reader_differences=discrepancies),
                        ensure_ascii=False,
                    )
                )
                raise SystemExit(1)
            print(
                f"Verified {result['normalized']} normalized vectors and {len(result['comparison']['refused'])} refusals. Independent review remains open."
            )
            return
    print(json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2))
    if args.answers and result["differences"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
