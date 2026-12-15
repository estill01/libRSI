"""An authorized static view, an optional activity window and independent runnable targets."""

from __future__ import annotations

import json
from contextlib import ExitStack
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from examples.observatory_batch import register
from librsi.cli.main import _parser, main
from librsi.cli.observe import _Configuration, _configured
from librsi.observatory import Observatory, application_map
from librsi.observatory.application_map import ProjectMap
from librsi.observatory.contracts import digest
from librsi.observatory.goals import Goals
from librsi.observatory.server import create_app
from librsi.observatory.service import Service
from librsi.tuning import Activity

URL = "/api/application-map"


def _client(service: Service) -> TestClient:
    return TestClient(create_app(service, port=7331), base_url="http://127.0.0.1:7331")


def _source(folder: Path) -> Path:
    code = folder / "staff-only"
    code.mkdir()
    (code / "purchases.py").write_text(
        """from pathlib import Path
Path(__file__).with_name('executed').touch()
raise RuntimeError('do not import')
def cheapest(items):
    return sorted(items)[0]
def search(items, keys):
    return [item for item in items for key in keys if key == item]
def run(items, keys):
    return cheapest(search(items, keys))
"""
    )
    (code / "test_purchases.py").write_text(
        """from purchases import run
def test_example():
    assert run([143789], [143789]) == 143789
"""
    )
    (code / "pyproject.toml").write_text(
        '[project.scripts]\nshop = "purchases:run"\nhiddencommand = "unknown:driver"'
    )
    (code / "package.json").write_text(
        '{"name":"company","scripts":{"bench:orders":"node hidden.js"}}'
    )
    return code


def test_unconfigured_http_never_infers_a_directory_or_opens_a_map(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _source(tmp_path)
    monkeypatch.chdir(source)
    monkeypatch.setattr(application_map, "workspace", lambda _: pytest.fail("unexpected scan"))
    with Observatory(tmp_path / "history") as owner, _client(Service(owner)) as client:
        status = client.get("/api/status").json()
        assert not status["features"]["application_map"]
        assert client.get(URL).status_code == 404
        assert client.get(URL, params={"path": str(source)}).status_code == 400
        assert client.request("GET", URL, json={"directory": str(source)}).status_code == 400
        client.headers["X-Observatory"] = status["action_key"]
        assert client.post(URL, json={"path": str(source)}).status_code == 404
        assert not owner.history()


def test_cli_readonly_inspects_one_snapshot_and_releases_no_unreviewed_labels(
    tmp_path: Path,
) -> None:
    source = _source(tmp_path)
    captions = tmp_path / "labels.json"
    captions.write_text('{"purchases:search":"Match stock records"}')
    history = tmp_path / "history"
    args = _parser().parse_args(
        [
            "--data-dir",
            str(tmp_path / "absent"),
            "observe",
            "--read-only",
            "--map-project",
            str(source),
            "--map-labels",
            str(captions),
        ]
    )
    with ExitStack() as stack, Observatory(history, readonly=True) as owner:
        service = _configured(owner, args, stack)
        assert not (source / "executed").exists()
        source.rename(tmp_path / "retired")
        captions.unlink()
        with _client(service) as client:
            status = client.get("/api/status").json()
            assert status["features"]["application_map"] and not status["features"]["goals"]
            assert status["application"] == {"project": False, "targets": 0}
            assert status["readonly"] and status["action_key"] is None
            response = client.get(URL)
            assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
            result = response.json()
            assert result["schema"] == "librsi.application-map/v1"
            assert result["scope"] == "startup" and not result["execution_authorized"]
            assert result["measured"] is None and not result["truncated"]
            assert result["counts"] == dict(
                components=4, entries=1, manifests=1, benchmarks=1, tests=1, leads=3
            )
            assert result["components"][1]["entry"] and result["components"][1]["callees"] == 2
            first, loop, bench = result["leads"]
            assert loop["label"] == "Match stock records" and loop["kind"] == "nested-loop"
            assert loop["unit"] == "iterations" and loop["sites"] == loop["tests"] == 1
            assert first["label"] == "Python function 1" and first["kind"] == "sort-extremum"
            assert bench["source"] == "node" and bench["tests"] is None
            assert result.pop("root") == digest(result)
            assert not any(
                word in response.text
                for word in (
                    "purchases",
                    "company",
                    "staff-only",
                    "hidden",
                    "143789",
                    "orders",
                    "sorted(items)",
                    str(tmp_path),
                    "cheapest",
                    "unknown:driver",
                )
            )
            local = service.resources("application-map")
            local["leads"].clear()
            assert client.get(URL).json() == response.json()
            assert client.post(URL, json={}).status_code == 403
            assert client.get("/api/goals").status_code == 404
    assert not history.exists()


def test_activity_shares_include_unmapped_demand_and_never_create_an_execution_grant(
    tmp_path: Path,
) -> None:
    source = _source(tmp_path)
    window = Activity(limit=4)
    window.record_total("purchases:cheapest", calls=5, recursive_calls=2, elapsed_ns=5, work=60)
    window.record_total("purchases:search", calls=6, elapsed_ns=60, work=20)
    window.record_total("purchases:run", calls=2, elapsed_ns=5, work=10)
    window.record_total("outside", calls=3, elapsed_ns=30, work=10)
    assert not window.record_total("dropped-name", calls=9, elapsed_ns=10)
    mapping = ProjectMap(source, activity=window)
    assert window.snapshot(reset=True)["dropped"] == 9
    target = register()
    history = tmp_path / "history"
    with Observatory(history) as owner:
        service = Service(owner, goals=Goals(history, targets=[target]), application_map=mapping)
        with _client(service) as client:
            status = client.get("/api/status").json()
            assert status["application"] == {"project": False, "targets": 1}
            client.headers["X-Observatory"] = status["action_key"]
            record = client.get(URL).json()
            data = record["measured"]
            assert data["ranked"] == 2 and data["dropped"] == 9 and data["minimum_calls"] == 3
            loop, first = data["rows"]
            assert loop["ordinal"] == record["leads"][1]["ordinal"] == 3
            assert loop["focus"] == "time" and first["focus"] == "work"
            assert loop["share"] == first["share"] == 0.6
            assert first["calls"] == 3 and first["recorded_calls"] == 5
            assert first["signal_total"] == loop["signal_total"] == 100
            assert all(
                text not in json.dumps(record) for text in ("purchases", "outside", "dropped-name")
            )
            catalog = client.get("/api/goals").json()["targets"]
            assert [t["id"] for t in catalog if t["mode"] == "live"] == [target.id]
            request = {"target": first["label"], "goal": target.example}
            assert not client.post("/api/goals/preview", json=request).json()["ready"]
            assert not owner.history() and not (source / "executed").exists()
            assert not (history / "goals").exists()


def test_boundaries_omit_links_and_bound_all_three_lists(tmp_path: Path) -> None:
    source = tmp_path / "code"
    source.mkdir()
    (source / "operations.py").write_text(
        "".join(f"def f{i:02d}(xs): return sorted(xs)[0]\n" for i in range(40))
    )
    other = tmp_path / "elsewhere.py"
    other.write_text("def hidden(): return 0")
    (source / "linked.py").symlink_to(other)
    activity = Activity()
    for value in range(40):
        activity.record_total(f"operations:f{value:02d}", calls=3, elapsed_ns=value + 1)
    saved = ProjectMap(source, activity=activity).view()
    assert saved["truncated"] and saved["counts"]["components"] == saved["counts"]["leads"] == 40
    assert len(saved["leads"]) == len(saved["components"]) == len(saved["measured"]["rows"]) == 32
    assert saved["measured"]["ranked"] == 40 and saved["measured"]["rows"][0]["ordinal"] == 40
    assert saved["measured"]["rows"][0]["label"] == "Python function 40"
    assert ProjectMap(source, activity=Activity()).view()["measured"]["rows"] == []
    redirected = tmp_path / "alias"
    redirected.symlink_to(source)
    with pytest.raises(ValueError):
        ProjectMap(redirected)


def test_readonly_rejects_an_extra_execution_registration_before_inspection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _source(tmp_path)
    monkeypatch.setattr(
        application_map, "workspace", lambda *a, **k: pytest.fail("unexpected scan")
    )
    args = _parser().parse_args(
        ["observe", "--read-only", "--map-project", str(source), "--project", str(source)]
    )
    with (
        ExitStack() as stack,
        Observatory(tmp_path / "history", readonly=True) as owner,
        pytest.raises(_Configuration, match="Read-only"),
    ):
        _configured(owner, args, stack)
    assert not (tmp_path / "history").exists() and not (source / "executed").exists()


def test_explicit_invalid_caption_file_fails_closed(tmp_path: Path) -> None:
    source = _source(tmp_path)
    captions = tmp_path / "review.json"
    base = ["observe", "--read-only", "--map-labels", str(captions)]
    with ExitStack() as stack, Observatory(tmp_path / "history", readonly=True) as owner:
        with pytest.raises(_Configuration, match="Supply --map-project"):
            _configured(owner, _parser().parse_args(base), stack)
        args = _parser().parse_args([*base, "--map-project", str(source)])
        for content in (
            '{"purchases:search":"shown","purchases:search":"duplicate"}',
            '{"missing":"unexpected"}',
            '{"purchases:search":"../unreviewed"}',
            '{"purchases:search":"<markup>"}',
            '{"purchases:search":123}',
            "[]" + " " * 1024**2,
        ):
            captions.write_text(content)
            with pytest.raises(_Configuration, match="map-labels"):
                _configured(owner, args, stack)
        captions.rename(tmp_path / "rejected")
        (tmp_path / "captions").write_text("{}")
        captions.symlink_to(tmp_path / "captions")
        with pytest.raises(_Configuration, match="map-labels"):
            _configured(owner, args, stack)


def test_cli_rejects_history_inside_project_before_opening_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _source(tmp_path)
    history = source / "state"
    monkeypatch.setattr("uvicorn.Server.run", lambda *a, **k: pytest.fail("unexpected launch"))
    assert (
        main(["observe", "--map-project", str(source), "--workspace", str(history), "--port", "0"])
        == 2
    )
    assert "outside --map-project" in capsys.readouterr().err and not history.exists()
