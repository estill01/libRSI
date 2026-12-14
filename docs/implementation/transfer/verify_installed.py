"""Exercise only the transfer examples against an isolated installation of a local wheel."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPTS = ("portable_knowledge", "learn_transfer_conditions", "recipient_study")
PROBE = """
import runpy, sys
from pathlib import Path
root=Path.cwd()/"installed"
sys.path.insert(0,str(root))
from librsi.exchange import portable, conditions, recipient, watch
from librsi.exchange.portable import report, scoped
for module in (portable, conditions, recipient, report, scoped, watch):
    if not Path(module.__file__).resolve().is_relative_to(root):
        raise RuntimeError("Imported a different installation")
sys.argv=sys.argv[1:]
runpy.run_path(sys.argv[0],run_name="__main__")
"""


def check(wheel: Path) -> dict:
    """Check that the wheel carries exactly the runtime Python sources being tested."""
    wheel = wheel.resolve()
    root = REPO / "src"
    with zipfile.ZipFile(wheel) as archive:
        names = {n for n in archive.namelist() if n.endswith(".py")}
        expected = {path.relative_to(root).as_posix() for path in (root / "librsi").rglob("*.py")}
        if names != expected:
            raise ValueError("Unexpected package file list")
        for name in names:
            if archive.read(name) != (root / name).read_bytes():
                raise ValueError(f"Source mismatch for {name}")
    with tempfile.TemporaryDirectory() as tmp:
        destination = Path(tmp)
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "pip",
                "--disable-pip-version-check",
                "install",
                "--quiet",
                "--no-compile",
                "--no-deps",
                "--no-index",
                "--target",
                "installed",
                str(wheel),
            ],
            check=True,
            cwd=tmp,
            stdout=sys.stderr,
        )
        results = {}
        for example in SCRIPTS:
            file = example + ".py"
            shutil.copyfile(REPO / "examples" / file, destination / file)
            results[example] = subprocess.check_output(
                [sys.executable, "-IB", "-c", PROBE, file], text=True, cwd=tmp, timeout=90
            )
        recipient = json.loads(results["recipient_study"])
        if not (
            "Request routing clear" in results["portable_knowledge"]
            and "Page transcription violated" in results["portable_knowledge"]
            and "Checked condition queries upper" in results["learn_transfer_conditions"]
            and "16 queries inapplicable" in results["learn_transfer_conditions"]
            and recipient["trial"] == "eligible"
            and recipient["followup"]["status"] == "withdraw"
            and recipient["first_before"] != recipient["first_after"]
        ):
            raise ValueError("Unexpected transfer outcomes")
        return {
            "python": platform.python_version(),
            "wheel": wheel.name,
            "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
            "runtime_sources": len(names),
            "screens": results["portable_knowledge"].splitlines(),
            "validation": results["learn_transfer_conditions"].splitlines(),
            "advice": [recipient["first_before"], recipient["first_after"]],
            "trial": recipient["trial"],
            "monitor": recipient["followup"]["status"],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    print(json.dumps(check(parser.parse_args().wheel), indent=2))
