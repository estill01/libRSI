"""An interface probe and an exact installation approval are different checks."""

import hashlib
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from librsi.conformance import build


def _read(directory: Path, suffix: str) -> str:
    table = {
        f.relative_to(directory).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in directory.rglob(suffix)
        if f.is_file()
    }
    return hashlib.sha256(
        json.dumps(table, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def test_installed_build_needs_both_pins_and_the_whole_payload(tmp_path, monkeypatch):
    site = tmp_path / "site"
    root = site / "librsi"
    portable = root / "exchange/portable"
    portable.mkdir(parents=True)
    init = root / "__init__.py"
    init.write_text("# ordinary source")
    evaluator = portable / "__init__.py"
    evaluator.write_text("# evaluator")
    asset = root / "data.json"
    asset.write_text("{}")
    wheel = tmp_path / "distribution.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for file in (init, evaluator, asset):
            archive.write(file, file.relative_to(site))
    monkeypatch.setattr(build, "librsi", SimpleNamespace(__file__=str(init), __version__="0.3.0"))
    monkeypatch.setattr(
        build,
        "metadata",
        SimpleNamespace(
            distribution=lambda _: SimpleNamespace(locate_file=site.joinpath, version="0.3.0")
        ),
    )
    monkeypatch.setattr(build, "sys", SimpleNamespace(prefix=tmp_path))
    approved = dict(
        wheel_sha256=hashlib.sha256(wheel.read_bytes()).hexdigest(),
        python_sha256=_read(root, "*.py"),
        portable_sha256=_read(portable, "*.py"),
    )
    original = build.verify_installation(wheel, **approved)
    assert original == build.identify() and original.files == 3 and original.python_files == 2
    for key in approved:
        with pytest.raises(ValueError, match="unapproved"):
            build.verify_installation(wheel, **(approved | {key: "a" * 64}))

    asset.write_text('{"modified":true}')
    assert build.identify().python_sha256 == original.python_sha256
    with pytest.raises(ValueError, match="payload"):
        build.verify_installation(wheel, **approved)
    asset.write_text("{}")
    init.write_text("# different runtime")
    assert build.identify().portable_sha256 == original.portable_sha256
    assert build.identify().python_sha256 != original.python_sha256
    with pytest.raises(ValueError, match="payload"):
        build.verify_installation(wheel, **approved)
    init.write_text("# ordinary source")
    evaluator.write_text("# different evaluator")
    assert build.identify().portable_sha256 != original.portable_sha256
    with pytest.raises(ValueError, match="payload"):
        build.verify_installation(wheel, **approved)
    evaluator.write_text("# evaluator")
    cache = root / "__pycache__"
    cache.mkdir()
    (cache / "regular.cpython-312.pyc").write_bytes(b"cached")
    assert build.verify_installation(wheel, **approved) == original
    (cache / "extra.py").write_text("# extra source")
    with pytest.raises(ValueError, match="payload"):
        build.verify_installation(wheel, **approved)


def test_non_regular_source_never_counts_as_a_match(tmp_path):
    (tmp_path / "link.py").symlink_to(tmp_path / "absent")
    with pytest.raises(ValueError, match="regular package"):
        build._contents(tmp_path)
