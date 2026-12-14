"""Restore the three nested sdists, then check the original handoff inventory."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent / "handoffs"
SDIST = "librsi-0.3.0.tar.gz"
SOURCES = {
    SDIST: ("libRSI-implementation.zip", SDIST),
    f"libRSI-discovery-release/{SDIST}": (
        "libRSI-discovery-implementation.zip",
        f"libRSI-discovery-implementation/release-kit/{SDIST}",
    ),
    f"libRSI-exchange-release/{SDIST}": (
        "libRSI-exchange-implementation.zip",
        f"libRSI-exchange-implementation/dist/{SDIST}",
    ),
}


def main():
    lines = (ROOT / "SHA256SUMS").read_text(encoding="utf8").splitlines()
    hashes = {line[66:]: line[:64] for line in lines}
    if len(hashes) != 79 or len(lines) != 79:
        raise SystemExit("Incomplete inventory")
    for name in sorted(hashes, key=lambda item: item in SOURCES):
        path = (ROOT / name).resolve()
        if ROOT not in path.parents:
            raise SystemExit(f"Unexpected path {name}")
        if name in SOURCES and not path.exists():
            bundle, member = SOURCES[name]
            with ZipFile(ROOT / bundle) as archive:
                data = archive.read(member)
            if sha256(data).hexdigest() != hashes[name]:
                raise SystemExit(f"Unexpected contents for {member}")
            with path.open("xb") as output:
                output.write(data)
        if sha256(path.read_bytes()).hexdigest() != hashes[name]:
            raise SystemExit(f"Checksum mismatch for {name}")
    print(f"Verified {len(hashes)} files")


if __name__ == "__main__":
    main()
