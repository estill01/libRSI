"""Evidence a recipient can check with and without a trusted original."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from librsi import Action, Goal, Run, RunBudget, RuntimeEngine, SQLiteRuntimeStore
from librsi.cli.main import main
from librsi.observatory import Context, Observatory, Outcome, verify_export
from librsi.observatory._archive_demo import DEMO
from librsi.observatory.contracts import canonical, digest
from librsi.observatory.journal import Journal
from librsi.observatory.native import Native
from librsi.observatory.reports import RECORDING, recording
from librsi.observatory.server import create_app
from librsi.observatory.service import Service


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _files(folder):
    return {p: _sha(p.read_bytes()) for p in folder.rglob("*") if p.is_file()}


def _job(ctx: Context):
    ctx.emit("checkpoint", "Observation", usage={"compute_units": 1.5})
    return Outcome(
        "Measured", "Insufficient", "hold", "One case.", "Gather more.", usage={"compute_units": 2}
    )


def _client(service):
    return TestClient(create_app(service, port=7331), base_url="http://127.0.0.1:7331")


@pytest.mark.parametrize("mode", ["live", "demo"])
def test_exact_download_and_current_source_agree_through_each_step(tmp_path, mode, capsys):
    workspace = tmp_path / "history"
    job = replace(DEMO, run=_job)
    with Observatory(workspace) as writer:
        rid = writer.submit(job, mode=mode, submission="my-private-request")
        row = writer.wait(rid)
        assert row["state"] == "completed"
    before = _files(workspace)
    with Observatory(workspace, readonly=True) as reader:
        service = Service(reader)
        with _client(service) as api:
            for n in range(1, row["seq"] + 1):
                page = api.get(f"/api/runs/{rid}?through={n}&include_count=true")
                assert page.json()["event_count"] == row["seq"]
                downloaded = api.get(
                    f"/api/runs/{rid}/report?style=json&through={n}&revision={page.json()['revision']}"
                )
                assert downloaded.status_code == page.status_code == 200
                content = downloaded.content
                assert (
                    page.headers["X-libRSI-Export-SHA256"]
                    == downloaded.headers["X-libRSI-Export-SHA256"]
                    == _sha(content)
                )
                assert "event_count" not in downloaded.json()
                assert b"my-private-request" not in content
                assert downloaded.json()["events"] == row["events"][:n]
                result = verify_export(content, source=service, expected_sha256=_sha(content))
                assert result["matched_source"] == "workspace" and result["matched_sha256"]
                assert result["through"] == result["event_hashes"] == n
                assert result["revision"] == page.json()["revision"]
    path = tmp_path / "export.json"
    path.write_bytes(content)
    assert (
        main(["verify-export", str(path), "--sha256", _sha(content), "--workspace", str(workspace)])
        == 0
    )
    assert json.loads(capsys.readouterr().out) == result
    assert _files(workspace) == before
    absent = tmp_path / "missing"
    assert main(["verify-export", str(path), "--workspace", str(absent)]) == 2
    assert not absent.exists()
    assert main(["verify-export", str(path), "--sha256", "0" * 64]) == 2
    assert main(["verify-export", str(path), "--labels", str(path)]) == 2


def test_untrusted_measurements_and_rehashed_decisions_require_an_anchor(tmp_path):
    with Observatory(tmp_path) as station:
        r = station.wait(station.submit(replace(DEMO, run=_job), submission="host"))
        raw = canonical(r)
        assert verify_export(raw)["matched_source"] is None
        assert not verify_export(raw)["matched_sha256"]
        # An independently serialized file can match the source content but
        # its exact bytes cannot match the original file fingerprint.
        assert verify_export(raw + b"\n", source=station)["matched_source"] == "workspace"
        with pytest.raises(ValueError, match="SHA-256"):
            verify_export(raw + b"\n", expected_sha256=_sha(raw))
        for changed in (
            raw.replace(b"Observation", b"Replacement"),
            raw.replace(b"1.5", b"1.50000000000000001"),
            raw.replace(b'"seq":1,', b'"seq":true,'),
            raw.replace(b'"seq":1,', b'"seq":1,"seq":1,'),
            raw.replace(b'"seq":1,', b'"seq":NaN,'),
            raw.replace(b'"compute_units":1.5', b'"compute_units":-1'),
            canonical(dict(r, updated=None)),
            canonical(dict(r, usage={"compute_units": 0})),
            canonical(dict(r, outcome=None)),
            canonical(dict(r, seq=r["seq"] - 1)),
            canonical(dict(r, revision="a" * 64)),
            canonical(dict(r, unconfirmed_model_use=True)),
        ):
            assert changed != raw
            with pytest.raises(ValueError):
                verify_export(changed)

        spoof = json.loads(raw)
        last = spoof["events"][-1]
        last["outcome"]["title"] = spoof["outcome"]["title"] = "Unmeasured claim"
        spoof["revision"] = last["revision"] = digest(
            {k: v for k, v in last.items() if k != "revision"}
        )
        for altered in (spoof, dict(r, plan=dict(r["plan"], title="Unrelated work"))):
            blob = canonical(altered)
            assert "Internal event consistency only" in verify_export(blob)["scope"]
            with pytest.raises(ValueError, match="source"):
                verify_export(blob, source=station)
            with pytest.raises(ValueError, match="SHA-256"):
                verify_export(blob, expected_sha256=_sha(raw))


def test_unsettled_work_is_part_of_the_export(tmp_path):
    def failed(ctx):
        ctx.emit(
            "routing",
            "Attempt",
            source="Connections",
            evidence={"schema": "librsi.model-request/v1", "status": "pending"},
        )
        raise RuntimeError("no public details")

    with Observatory(tmp_path) as station:
        row = station.wait(station.submit(replace(DEMO, run=failed), submission="lost"))
        assert row["state"] == "failed" and row.pop("unconfirmed_model_use")
        with pytest.raises(ValueError):
            verify_export(canonical(row))
        row["unconfirmed_model_use"] = True
        assert verify_export(canonical(row), source=station)["through"] == row["seq"]


def test_packaged_example_uses_bundled_pin():
    view = recording(4)
    assert view["id"] == RECORDING and view["outcome"] is None
    assert verify_export(canonical(view))["matched_source"] == "packaged-example"
    with pytest.raises(ValueError, match="example"):
        verify_export(canonical(dict(view, recorded_run="another")))


def test_native_checks_captions_revision_and_exact_projected_bytes(tmp_path: Path, capsys):
    root = tmp_path / "host"
    root.mkdir()
    start = RuntimeEngine.start(
        Run(
            run_id="private",
            intent=Goal(statement="private").ref,
            budget=RunBudget(resource_limits={"tokens": 5}),
        )
    )
    assert start.transition
    with SQLiteRuntimeStore(root / "runtime.sqlite") as writer:
        writer.append(start.transition)
        [journal] = Native(root).view()["journals"]
        key = journal["id"]
        labels = {key: "Permitted caption"}
        captions = tmp_path / "labels.json"
        captions.write_bytes(canonical(labels))
        watched = Native(root, labels=labels)
        with (
            Observatory(tmp_path / "viewer", readonly=True) as reader,
            _client(Service(reader, native=watched)) as api,
        ):
            response = api.get("/api/runs/" + key)
            data = response.content
            assert b"Permitted caption" in data and b"private" not in data
            sha = response.headers["X-libRSI-Export-SHA256"]
        assert not (tmp_path / "viewer").exists()
        assert _sha(data) == sha
        before = _files(root)
        with pytest.raises(ValueError, match="--watch"):
            verify_export(data)
        assert verify_export(data, expected_sha256=sha)["event_hashes"] == 0
        result = verify_export(data, source=watched)
        assert result["matched_source"] == "native"
        with pytest.raises(ValueError, match="source"):
            verify_export(data, source=Native(root))
        with pytest.raises(ValueError, match="source"):
            verify_export(data.replace(b"Permitted caption", b"Another"), source=watched)
        path = tmp_path / "view.json"
        path.write_bytes(data)
        check = ["verify-export", str(path), "--watch", str(root), "--labels", str(captions)]
        assert main(check) == 0
        assert json.loads(capsys.readouterr().out) == result
        assert before == _files(root)
        action = Action(
            run=start.state.run.ref,
            action_id="call",
            kind="measure",
            budget_reservation={"tokens": 1},
        )
        sent = RuntimeEngine.request(start.state, action)
        assert sent.transition
        writer.append(sent.transition)
        assert main(check) == 2 and "revision" in capsys.readouterr().err
        assert verify_export(data, expected_sha256=sha)["matched_source"] is None


def test_read_only_comparison_does_not_recover_a_lost_dispatch(tmp_path):
    plan = DEMO.describe()
    journal = Journal(tmp_path / "live", "live")
    key, _ = journal.submit(plan, "stopped", digest([plan, None]))
    journal.append(
        key,
        dict(kind="status", title="Started", detail="No receipt", usage={"compute_units": 4}),
        state="running",
    )
    before = _files(tmp_path)
    with Observatory(tmp_path, readonly=True) as source:
        prefix = source.read(key)
        assert prefix["state"] == "running"
        assert verify_export(canonical(prefix), source=source)["event_hashes"] == 2
    assert before == _files(tmp_path)
    with Observatory(tmp_path) as owner:
        stop = owner.read(key)
        assert stop["state"] == "interrupted" and stop["usage"] == {"compute_units": 4}
        assert verify_export(canonical(stop), source=owner)["through"] == 3
        assert verify_export(canonical(prefix), source=owner)["through"] == 2
        with pytest.raises(ValueError):
            verify_export(canonical(dict(stop, usage={})), source=owner)
