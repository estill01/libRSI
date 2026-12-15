"""Small synthetic wheels exercise R-25 without installing any utilities."""

import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from docs.implementation.audit import utility_artifacts as audit


def _record(files: dict[str, bytes], record: str) -> bytes:
    rows = []
    for name, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        rows.append(f"{name},sha256={digest},{len(data)}\n")
    return ("".join(rows) + f"{record},,\n").encode()


@pytest.fixture
def installation(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    site = tmp_path / "fixture"
    installer = tmp_path / "pins.py"
    source = audit.INSTALLER.read_text()
    pins = audit.read_pins(source.encode())
    for name, expected in pins.checksums.items():
        package = name.replace("-", "_")
        metadata = f"{package}-{pins.version}.dist-info"
        record = f"{metadata}/RECORD"
        files = {
            f"{package}/data.txt": b"sample",
            f"{metadata}/METADATA": f"Name: {name}\nVersion: {pins.version}\n".encode(),
            f"{metadata}/WHEEL": f"Generator: {pins.generator}\n".encode(),
        }
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as wheel:
            for path, data in {**files, record: _record(files, record)}.items():
                member = zipfile.ZipInfo(path, date_time=(2020, 2, 2, 0, 0, 0))
                member.create_system = 3
                member.external_attr = (0o100644 if path.endswith(".txt") else 0o644) << 16
                wheel.writestr(member, data, compress_type=zipfile.ZIP_DEFLATED)
        pin = hashlib.sha256(stream.getvalue()).hexdigest()
        source = source.replace(expected, pin)
        direct = {
            "url": f"file:///synthetic/{package}-{pins.version}-py3-none-any.whl",
            "archive_info": {"hashes": {"sha256": pin}},
        }
        files[f"{metadata}/direct_url.json"] = json.dumps(direct).encode()
        files[record] = _record(files, record)
        for path, data in files.items():
            target = site / path
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(data)
    installer.write_text(source + '\nraise RuntimeError("installer was executed")\n')
    return site, installer, site / package / "data.txt", site / metadata


def test_reconstructs_all_three_wheels_without_executing_installer(installation):
    site, installer, _, _ = installation
    result = audit.verify(site, installer)
    wheels = result["reconstructed_wheels"]
    assert len(wheels) == 3 and all(row["verified_payload_files"] == 3 for row in wheels)
    assert not result["revision_checked"] and not result["source_rebuilt"] and not result["ci_run"]
    assert "synthetic" not in json.dumps(result) and str(site) not in json.dumps(result)


@pytest.mark.parametrize(
    "event,reason",
    [
        ("missing", "missing RECORD member"),
        ("changed", "differs from RECORD"),
        ("duplicate", "duplicate"),
        ("extra", "unrecorded"),
        ("rehashed", "reconstructed wheel differs"),
        ("receipt", "installation receipt differs"),
        ("missing-receipt", "missing or malformed installation"),
        ("backend", "generator"),
        ("pins", "installer pins"),
        ("uninstalled", "distribution version"),
    ],
)
def test_incomplete_or_changed_installation_cannot_qualify(installation, event, reason):
    site, installer, payload, info = installation
    record = info / "RECORD"
    if event == "missing":
        payload.unlink()
    elif event == "duplicate":
        record.write_bytes(record.read_bytes() * 2)
    elif event == "extra":
        payload.with_name("extra.txt").write_bytes(b"extra")
    elif event == "receipt":
        path = info / "direct_url.json"
        data = json.loads(path.read_bytes())
        data["archive_info"]["hashes"]["sha256"] = "0" * 64
        path.write_text(json.dumps(data))
    elif event == "missing-receipt":
        (info / "direct_url.json").unlink()
    elif event == "backend":
        installer.write_text(installer.read_text().replace("hatchling==", "hatchling==9"))
    elif event == "pins":
        installer.write_text(installer.read_text() + "\nCHECKSUMS = {}\n")
    elif event == "uninstalled":
        info.rename(site / "removed")
    else:
        payload.write_bytes(b"edited")
    if event in {"rehashed", "receipt", "missing-receipt"}:
        # A consistent local manifest alone cannot attest to the archive.
        files = {
            path.relative_to(site).as_posix(): path.read_bytes()
            for path in [payload, *info.iterdir()]
            if path != record
        }
        record.write_bytes(_record(files, record.relative_to(site).as_posix()))
    with pytest.raises(audit.VerificationError, match=reason) as failure:
        audit.verify(site, installer)
    assert str(site) not in str(failure.value)
