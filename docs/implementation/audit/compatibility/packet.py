"""Export a blind scoped v1 review packet or compare its frozen reply locally."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

from .compare import HERE, INPUT_ID, ROOT, compare, reference_answers, unique
from .panels import panel
from .reference import Row, canonical, pin

MAX_REPLY = 4 << 20
START = "## Read and identify records"
END = "Keep `result.trace` local."


def opaque(inputs: Row) -> Row:
    challenges = {pin(value): value for value in inputs.values()}
    if len(challenges) != len(inputs) or pin(inputs) != INPUT_ID:
        raise ValueError("Review changes to the frozen input cases")
    return challenges


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def contract() -> bytes:
    source = (ROOT / "docs/exchange-scoped.md").read_text(encoding="utf-8")
    if (
        source.count(START) != 1
        or source.count(END) != 1
        or source.index(START) >= source.index(END)
    ):
        raise ValueError("Review the boundaries of the wire contract")
    return (
        "# Scoped v1 wire format\n\n"
        "Names of methods below illustrate operations. No specific language is required.\n"
        "Use `schema_version` for each version. `claim` and `mapping` in the evaluation\n"
        "are the digests of the corresponding normalized documents. Condition values\n"
        "are the strings `true`, `false`, `unknown` or `contradictory`. Conflict takes\n"
        "precedence over unknown within an operation. Omit the entire private trace.\n\n"
        + source[source.index(START) : source.index(END)].rstrip()
        + "\n"
    ).encode("utf-8")


def packet() -> bytes:
    """Allowlist specific resources. Never ship code, answer keys or case names."""
    inputs = opaque(panel())
    files = {
        "README.md": (HERE / "instructions.md").read_bytes(),
        "source-notes.md": (HERE / "source-notes.md").read_bytes(),
        "contract.md": contract(),
        "inputs.json": canonical(inputs) + b"\n",
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
    }
    return bundle(files)


def bundle(files: dict[str, bytes]) -> bytes:
    files = files.copy()
    files["SHA256SUMS"] = "".join(
        f"{digest(data)}  {name}\n" for name, data in sorted(files.items())
    ).encode("ascii")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return output.getvalue()


def invalid_number(value: str) -> NoReturn:
    raise ValueError(f"Unsupported number {value[:32]}")


def decode(raw: bytes, current: str) -> Row:
    if len(raw) > MAX_REPLY:
        raise ValueError("Response exceeds 4 MiB")
    reply = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=invalid_number,
        parse_float=invalid_number,
    )
    if (
        not isinstance(reply, dict)
        or set(reply) != {"packet_sha256", "answers"}
        or not isinstance(reply["answers"], dict)
    ):
        raise ValueError("Supply a packet_sha256 and an answers object")
    if reply["packet_sha256"] != current:
        raise ValueError("Different packet. Compare against the revision actually sent")
    return reply


def review(raw: bytes) -> Row:
    current = digest(packet())
    reply = decode(raw, current)
    inputs = panel()
    answers = reference_answers(inputs)
    expected = {pin(value): answers[name] for name, value in inputs.items()}
    return dict(
        criterion="T-14",
        status="external",
        scope=[],
        packet_sha256=current,
        named_inputs_sha256=INPUT_ID,
        submission_sha256=digest(raw),
        comparison=compare(expected, reply["answers"]),
    )


def run(
    description: str | None, export: Callable[[], bytes], score: Callable[[bytes], Row]
) -> None:
    parser = argparse.ArgumentParser(description=description)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--export", type=Path, help="Write a new self-contained ZIP")
    actions.add_argument("--answers", type=Path, help="Read the frozen reviewer response")
    args = parser.parse_args()
    try:
        if args.export:
            data = export()
            with args.export.open("xb") as stream:
                stream.write(data)
            print(f"{digest(data)}  {args.export.name}")
            return
        with args.answers.open("rb") as stream:
            report = score(stream.read(MAX_REPLY + 1))
        print(json.dumps(report, sort_keys=True, allow_nan=False, indent=2))
        if report["comparison"]["differences"]:
            raise SystemExit(1)
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    run(__doc__, packet, review)
