"""A small independent release tree exercises the seal without a live Git index."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from docs.implementation.audit import verify_release as release

REQ = "docs/implementation/program.json"
STUDY = f"{release.AUDIT}/evidence/study.json"
STATUS = f"{release.AUDIT}/register.json"
GRAPH = f"{release.AUDIT}/graph.html"
TEST = "tests/test_claim.py"
FILES = {
    REQ: b'{"acceptance":"prove every observation"}',
    STUDY: b'{"result":"no benefit"}',
    STATUS: b'{"state":"inconclusive"}',
    GRAPH: b"registered graph\n",
    TEST: b"def test_observation(): pass\n",
    "src/librsi/claim.py": b"answer = 4\n",
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def stage(files: dict[str, bytes]) -> bytes:
    result = bytearray()
    for name, contents in files.items():
        oid = sha(f"blob {len(contents)}\0".encode() + contents)
        result.extend(f"100644 {oid} 0\t{name}\0".encode())
    return bytes(result)


@pytest.fixture
def tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name, contents in FILES.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
    raw = b"".join(f"{sha(FILES[k])}  {k}\n".encode() for k in sorted(FILES))
    (tmp_path / release.MANIFEST).write_bytes(raw)
    monkeypatch.setattr(release, "PIN", sha(raw))
    return tmp_path


@pytest.mark.parametrize(
    ("name", "replacement"),
    [
        (REQ, b'{"acceptance":"weakened"}'),
        (STUDY, None),
        (STATUS, b'{"state":"passed"}'),
        (GRAPH, b"fabricated result"),
        (TEST, b""),
        ("src/librsi/claim.py", b"answer = 5"),
    ],
)
def test_changed_requirement_missing_study_or_fabricated_pass_stops_before_import(
    tree: Path, monkeypatch: pytest.MonkeyPatch, name: str, replacement: bytes | None
) -> None:
    target = tree / name
    if replacement is None:
        target.unlink()
    else:
        target.write_bytes(replacement)
    monkeypatch.setattr(release, "helper", lambda *_: pytest.fail("loaded an unchecked module"))
    with pytest.raises(ValueError, match="missing file|changed file"):
        release.verify(tree)


def test_editing_expected_digest_cannot_reseal_the_manifest(tree: Path) -> None:
    manifest = tree / release.MANIFEST
    forged = b'{"state":"passed"}'
    manifest.write_bytes(
        manifest.read_bytes().replace(sha(FILES[STATUS]).encode(), sha(forged).encode())
    )
    for value in (FILES[STATUS], forged):
        (tree / STATUS).write_bytes(value)
        with pytest.raises(ValueError, match="unreviewed qualification manifest"):
            release.verify_hashes(tree)


@pytest.mark.parametrize("name", [TEST, "tests", release.MANIFEST])
def test_identical_bytes_through_a_symlink_are_rejected(tree: Path, name: str) -> None:
    target = tree / name
    original = target.rename(target.with_name("untouched"))
    target.symlink_to(original, target_is_directory=original.is_dir())
    with pytest.raises(ValueError, match="unsafe parent|not a regular file"):
        release.verify_hashes(tree)


def test_noncanonical_inventories_fail_even_when_the_pin_matches(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = f"{sha(b'')}  a\n".encode()
    malformed = [
        b"",
        line[:-1],
        line + line,
        line + line.replace(b"a\n", b"A\n"),
        line.replace(b"a\n", b"z\n") + line,
        line.replace(b"  ", b" "),
        line.upper(),
        line.replace(b"\n", b"\r\n"),
        b"0  a\n",
    ]
    for bad in (
        "../x",
        "/x",
        "x/../y",
        "x/./y",
        "//server",
        "x//y",
        ".git/index",
        "C:/x",
        "a\\b",
        *release.EXCLUDED,
    ):
        malformed.append(f"{sha(b'')}  {bad}\n".encode())
    for raw in malformed:
        (tree / release.MANIFEST).write_bytes(raw)
        monkeypatch.setattr(release, "PIN", sha(raw))
        with pytest.raises(ValueError, match="manifest|unsafe|reserved"):
            release.verify_hashes(tree)


def test_generation_requires_matching_staged_bytes_and_complete_inventory(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValueError, match="populated Git index"):
        release.generate(tree)
    index = release.parse_index(stage({**FILES, **dict.fromkeys(release.EXCLUDED, b"")}))
    monkeypatch.setattr(release, "git_index", lambda _: index)
    assert release.generate(tree) == (tree / release.MANIFEST).read_bytes()
    assert release.verify_hashes(tree)["checked_git_index"]
    index["unreviewed.py"] = sha(b"new")
    with pytest.raises(ValueError, match="unreviewed.py"):
        release.verify_hashes(tree)
    index.pop("unreviewed.py")
    index.pop(TEST)
    with pytest.raises(ValueError, match="test_claim.py"):
        release.verify_hashes(tree)
    index[TEST] = sha(b"different index")
    with pytest.raises(ValueError, match="differs from index"):
        release.generate(tree)
    with pytest.raises(ValueError, match="differs from index"):
        release.verify_hashes(tree)


def test_unmerged_duplicate_and_nonregular_index_entries_fail() -> None:
    one = stage({TEST: b"file"})
    for invalid in (
        one * 2,
        one.replace(b" 0\t", b" 2\t"),
        one.replace(b"100644", b"120000"),
        one[:-1],
    ):
        with pytest.raises(ValueError):
            release.parse_index(invalid)


def test_detached_tree_reconciles_views_execution_and_criterion_trace(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reports = [{"revision": "rev", "changes": []}]
    inputs = {"src/librsi/claim.py": sha(FILES["src/librsi/claim.py"])}

    def compile_plan(*, complete: bool) -> release.Row:
        assert complete
        return dict(
            installed={"candidate": "rev", "reports": reports},
            counts={"partial": 1},
            items={"DSC-090": {}},
        )

    views = {"graph.html": FILES[GRAPH].decode()}
    modules = {
        "plan": SimpleNamespace(compile_plan=compile_plan, render=lambda _: views),
        "execution": SimpleNamespace(
            reconcile=lambda _: {"summary": {"criteria": 1}},
            trace=lambda _, index, key: (index["summary"]["criteria"], key),
        ),
        "candidate": SimpleNamespace(
            LATEST="rev",
            reviewed=lambda revision: {"revision": revision, "artifacts": {}, "inputs": inputs},
        ),
    }
    monkeypatch.setattr(release, "helper", lambda _, name: modules[name])
    result = release.verify(tree, "DSC-090")
    assert not result["checked_git_index"] and result["files"] == len(FILES)
    assert result["trace"] == (1, "DSC-090") and result["verdicts"] == {"partial": 1}
    with pytest.raises(ValueError, match="unknown criterion"):
        release.verify(tree, "invented")
    reports[0]["changes"] = ["tests/test_claim.py"]
    with pytest.raises(ValueError, match="changed installed checks"):
        release.verify(tree)
    reports[0]["changes"] = []
    inputs[TEST] = sha(b"wrong test")
    with pytest.raises(ValueError, match="changed build input"):
        release.verify(tree)
    inputs.clear()
    with pytest.raises(ValueError, match="runtime inventory"):
        release.verify(tree)
    modules["candidate"].LATEST = "unreviewed"
    with pytest.raises(ValueError, match="different candidate"):
        release.verify(tree)
    views["graph.html"] = "passing"
    with pytest.raises(ValueError, match="stale audit view"):
        release.verify(tree)


def test_detached_cli_uses_only_the_verified_fixture_and_standard_library(tmp_path: Path) -> None:
    """Exercise the real entry point on a tiny synthetic release with no repository."""
    audit = tmp_path / release.AUDIT
    audit.mkdir(parents=True)
    helpers = {
        "plan.py": (
            "def compile_plan(*, complete):\n"
            "    assert complete\n"
            "    return dict(items={'DSC-090': {}}, counts={}, installed={'candidate': 'fixture', 'reports':[dict(revision='fixture', changes=[])]})\n"
            "def render(data): return {'graph.html': 'test view'}\n"
        ),
        "graph.html": "test view",
        "execution.py": (
            "def reconcile(data): return {'summary': {'criteria': len(data['items'])}}\n"
            "def trace(data, index, key): return {'criterion': key}\n"
        ),
        "candidate.py": (
            "LATEST = 'fixture'\ndef reviewed(build): return dict(revision=build, artifacts={},inputs={})\n"
        ),
    }
    for name, text in helpers.items():
        (audit / name).write_bytes(text.encode())
    raw = b"".join(
        f"{sha(helpers[k].encode())}  {release.AUDIT}/{k}\n".encode() for k in sorted(helpers)
    )
    (tmp_path / release.MANIFEST).write_bytes(raw)
    script = audit / "verify_release.py"
    source = Path(release.__file__).read_text()
    script.write_text(source.replace(f'PIN = "{release.PIN}"', f'PIN = "{sha(raw)}"'))
    result = json.loads(
        subprocess.check_output([sys.executable, "-ISB", str(script), "--id", "DSC-090"])
    )
    assert result["files"] == len(helpers) and not result["checked_git_index"]
    assert result["manifest_sha256"] == sha(raw)
    assert result["execution"] == {"criteria": 1}
    assert result["trace"] == {"criterion": "DSC-090"}
    assert not list(tmp_path.rglob("*.pyc"))
