"""Reproduce a versioned assessment from native Exchange inputs, without a registry.

The sender's clock defines the historical question. A replay does not attest
the origin, completeness, current availability or suitability of that evidence.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from typing import Self

from ...identity import canonical_json, digest
from ..contracts import Evidence, Release, Row, decode, timestamp
from ..scoring import Assessment, Profile, assess

MAX_BYTES = 1_048_576


@dataclass(frozen=True, slots=True, kw_only=True)
class Report:
    """A fully materialized comparison. Keep profiles and observations private."""

    release: Release
    profile: Profile
    now: int
    local: Evidence | None = None
    namespace: str = "librsi"
    assessment: Assessment = field(init=False)

    def __post_init__(self) -> None:
        if (
            not isinstance(self.release, Release)
            or not isinstance(self.profile, Profile)
            or (self.local is not None and not isinstance(self.local, Evidence))
            or not isinstance(self.namespace, str)
            or not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", self.namespace)
        ):
            raise ValueError("Invalid comparison inputs")
        result = assess(self.release, self.profile, local=self.local, now=timestamp(self.now))
        object.__setattr__(self, "assessment", result)
        if len(self.to_bytes()) > MAX_BYTES:
            raise ValueError("Report too large")

    def to_dict(self) -> Row:
        return {
            "schema_version": f"{self.namespace}.exchange-report.v1",
            "release": self.release.to_dict(),
            "profile": self.profile.to_dict(),
            "local": None if self.local is None else self.local.to_dict(),
            "now": self.now,
            "assessment": self.assessment.to_dict(),
        }

    @property
    def id(self) -> str:
        return digest(self.to_dict())

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict()).encode("utf-8")

    @classmethod
    def from_json(
        cls, raw: bytes, *, namespace: str = "librsi", expected_id: str | None = None
    ) -> Self:
        """Require the full typed envelope. A matching negative result is a valid replay."""
        if type(raw) is not bytes or len(raw) > MAX_BYTES:
            raise ValueError("Expected bounded UTF-8 JSON")
        try:
            source = decode(raw)
            if source["schema_version"] != f"{namespace}.exchange-report.v1":
                raise ValueError("Unexpected version")
            report = cls(
                release=Release.from_dict(source["release"]),
                profile=Profile.from_dict(source["profile"]),
                local=None if source["local"] is None else Evidence.from_dict(source["local"]),
                now=source["now"],
                namespace=namespace,
            )
            # Python equality alone treats 0, False and 0.0 as the same.
            if report.id != digest(source) or (
                expected_id is not None and report.id != expected_id
            ):
                raise ValueError("Different assessment or identity")
            return report
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            raise ValueError("Unreproducible comparison report") from None


def main() -> int:
    """Read a single local record. The caller chooses the acceptable namespace."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", default="librsi")
    parser.add_argument("--expected-id")
    options = parser.parse_args()
    try:
        verified = Report.from_json(
            sys.stdin.buffer.read(MAX_BYTES + 1),
            namespace=options.namespace,
            expected_id=options.expected_id,
        )
    except ValueError:
        print("No reproducible comparison", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(verified.to_bytes() + b"\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
