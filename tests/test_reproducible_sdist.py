"""Tiny, offline setuptools-shaped archives exercise the release normalizer."""

import gzip
import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

import pytest

from tools import reproducible_sdist as sdist

ROOT = "example_lib-1.0"
FILENAME = ROOT + ".tar.gz"
EPOCH = 1_700_000_000
INFO = b"Metadata-Version: 2.4\nName: Example-Lib\nVersion: 1.0\n\n"
PROJECT = b"""[build-system]
requires = ["setuptools"]
build-backend = "setuptools.build_meta"
[project]
name = "Example-Lib"
version = "1.0"
"""
LONG = "src/" + "a" * 112
FILES: dict[str, bytes | None] = {
    "": None,
    "PKG-INFO": INFO,
    "pyproject.toml": PROJECT,
    "src": None,
    "src/demo.py": b"print('example')\n",
    "src/empty": b"",
    LONG: bytes(range(256)),
    "src/example_lib.egg-info": None,
    "src/example_lib.egg-info/PKG-INFO": INFO,
}


def _build(
    path: Path,
    *,
    second: bool = False,
    files: dict[str, bytes | None] = FILES,
    extra: tarfile.TarInfo | None = None,
) -> bytes:
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:", format=tarfile.PAX_FORMAT) as archive:
        for name in sorted(files, reverse=second):
            body = files[name]
            item = tarfile.TarInfo(f"{ROOT}/{name}" if name else ROOT)
            item.uid = item.gid = 15 if second else 500
            item.uname = item.gname = "other" if second else "builder"
            item.mtime = 888.875 if second else 22.125
            item.pax_headers = {"atime": str(item.mtime)}
            item.mode = 0o644 if second else 0o600
            if body is None:
                item.type = tarfile.DIRTYPE
                archive.addfile(item)
            else:
                if name.endswith(".py"):
                    item.mode |= 0o111 if second else 0o100
                item.size = len(body)
                archive.addfile(item, io.BytesIO(body))
        if extra is not None:
            archive.addfile(extra)
    data = gzip.compress(payload.getvalue(), mtime=900 if second else 12)
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    return data


def test_independent_archive_builds_have_identical_bytes_and_preserve_payloads(
    tmp_path: Path,
) -> None:
    results = []
    for i in range(2):
        source = tmp_path / f"build{i}" / FILENAME
        raw = _build(source, second=bool(i))
        target = tmp_path / f"normalized{i}"
        result = sdist.normalize(source, target, epoch=EPOCH)
        assert source.read_bytes() == raw
        assert result["input_sha256"] == hashlib.sha256(raw).hexdigest()
        data = (target / FILENAME).read_bytes()
        assert result["output_sha256"] == hashlib.sha256(data).hexdigest()
        results.append(result)
    assert results[0]["input_sha256"] != results[1]["input_sha256"]
    assert results[0]["output_sha256"] == results[1]["output_sha256"]
    expected = {k: b for k, b in FILES.items() if b is not None}
    inventory = "".join(
        f"{hashlib.sha256(b).hexdigest()}  {k}\n" for k, b in sorted(expected.items())
    )
    assert results[0]["payload_sha256"] == hashlib.sha256(inventory.encode()).hexdigest()
    assert results[0]["files"] == len(expected)
    assert int.from_bytes(data[4:8], "little") == EPOCH and data[3] == 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        assert archive.getnames() == sorted(archive.getnames())
        seen = {}
        for item in archive:
            assert item.pax_headers.keys() <= {"path"}
            assert item.mtime == EPOCH and item.uid == item.gid == 0
            assert item.uname == item.gname == ""
            assert item.mode == (0o755 if item.isdir() or item.name.endswith(".py") else 0o644)
            if item.isfile():
                stream = archive.extractfile(item)
                assert stream
                seen[item.name.removeprefix(ROOT + "/")] = stream.read()
        assert seen == expected
    repeated = sdist.normalize(target / FILENAME, tmp_path / "again", epoch=EPOCH)
    assert repeated["input_sha256"] == repeated["output_sha256"]


def test_reject_unsafe_or_ambiguous_members_before_publishing(tmp_path: Path) -> None:
    source, out = tmp_path / FILENAME, tmp_path / "out"
    for name in (
        "elsewhere/file",
        "/tmp/path",
        f"{ROOT}/../other",
        f"{ROOT}/src//other",
        f"{ROOT}/src\\bad",
        f"{ROOT}/NUL.txt",
        f"{ROOT}/PKG-INFO",
        f"{ROOT}/pkg-info",
        f"{ROOT}/src/demo.py/child",
    ):
        _build(source, extra=tarfile.TarInfo(name))
        with pytest.raises(ValueError, match="path|directory"):
            sdist.normalize(source, out, epoch=EPOCH)
    for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.CHRTYPE):
        item = tarfile.TarInfo(f"{ROOT}/unexpected")
        item.type = kind
        _build(source, extra=item)
        with pytest.raises(ValueError, match="Unsupported"):
            sdist.normalize(source, out, epoch=EPOCH)
    unsafe = tarfile.TarInfo(f"{ROOT}/admin")
    unsafe.mode = 0o4755
    _build(source, extra=unsafe)
    with pytest.raises(ValueError, match="Unsupported"):
        sdist.normalize(source, out, epoch=EPOCH)
    assert not out.exists()


def test_require_consistent_filename_project_and_package_identities(tmp_path: Path) -> None:
    source, out = tmp_path / FILENAME, tmp_path / "out"
    for name, data in (
        ("PKG-INFO", b"Name: X\n" + INFO),
        ("PKG-INFO", INFO.replace(b"1.0", b"1.1")),
        ("src/example_lib.egg-info/PKG-INFO", INFO.replace(b"Example", b"Unrelated")),
        ("pyproject.toml", PROJECT.replace(b"1.0", b"2.0")),
        ("pyproject.toml", PROJECT.replace(b"setuptools.build_meta", b"unknown")),
        ("pyproject.toml", None),
    ):
        _build(source, files={**FILES, name: data})
        with pytest.raises(ValueError):
            sdist.normalize(source, out, epoch=EPOCH)
    for name in (FILENAME.upper(), "example_lib-1.1.tar.gz", "example_lib-1.0.zip"):
        _build(tmp_path / name)
        with pytest.raises(ValueError):
            sdist.normalize(tmp_path / name, out, epoch=EPOCH)
    assert not out.exists()


def test_check_gzip_footer_and_trailing_tar_data_and_refuse_overwrite(tmp_path: Path) -> None:
    source, out = tmp_path / FILENAME, tmp_path / "out"
    original = _build(source)
    for broken in (
        original[:-4],
        original + original,
        gzip.compress(gzip.decompress(original)[:-1]),
    ):
        source.write_bytes(broken)
        with pytest.raises((EOFError, ValueError, OSError)):
            sdist.normalize(source, out, epoch=EPOCH)
        assert not out.exists()
    source.write_bytes(original)
    with pytest.raises(ValueError, match="separate"):
        sdist.normalize(source, tmp_path, epoch=EPOCH)
    out.mkdir()
    (out / FILENAME).write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        sdist.normalize(source, out, epoch=EPOCH)
    assert (out / FILENAME).read_bytes() == b"preserve"


def test_require_one_explicit_epoch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source, out = tmp_path / FILENAME, tmp_path / "out"
    _build(source)
    cli = ["normalize", str(source), "--out-dir", str(out)]
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    for args in ([], ["--epoch", "-1"], ["--epoch", "1.2"], ["--epoch", str(2**32)]):
        monkeypatch.setattr(sys, "argv", cli + args)
        with pytest.raises(SystemExit, match="2"):
            sdist.main()
    monkeypatch.setenv("SOURCE_DATE_EPOCH", str(EPOCH))
    monkeypatch.setattr(sys, "argv", cli + ["--epoch", "12"])
    with pytest.raises(SystemExit, match="2"):
        sdist.main()
    assert not out.exists()
    monkeypatch.setattr(sys, "argv", cli)
    sdist.main()
    assert json.loads(capsys.readouterr().out)["epoch"] == EPOCH
