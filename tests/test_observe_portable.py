"""An interactive copy is a bounded public prefix, never a live workspace."""

import hashlib
import json
import stat
from dataclasses import replace

import pytest

from librsi.cli.main import main
from librsi.observatory import Observatory, portable, verify_export
from librsi.observatory.contracts import canonical
from librsi.observatory.journal import Conflict, Journal
from librsi.observatory.native import Native
from librsi.observatory.service import RequestError, Service
from librsi.sessions import Request, Sessions
from tests.test_observe_adaptive import _pass
from tests.test_observe_export import DEMO, _client, _files, _job
from tests.test_observe_polling import _checkpoint, _start
from tests.test_session_routes import _host


def _payload(html):
    marker = b'<script id="recordings" type="application/json">'
    assert html.count(marker) == 1
    assert b"Content-Security-Policy" in html and b"default-src 'none'" in html
    head = html.split(marker)[0]
    assert b'src="/assets/' not in head and b'href="/assets/' not in head
    embedded = html.split(marker)[1].split(b"</script>")[0]
    assert b"<" not in embedded
    content = json.loads(embedded)
    assert set(content) == {"application", "info", "runs"}
    assert not content["info"]["demos"] and content["info"]["readonly"]
    assert not any(content["info"]["features"].values())
    (run,) = content["runs"]
    assert content["application"] == run["id"]
    assert len(run["events"]) == len(run["frames"])
    return run


def _every_step(service, html, key, count):
    entry = _payload(html)
    assert entry["id"] == key
    assert len(entry["frames"]) == count
    expected = []
    for position, frame in enumerate(entry["frames"], 1):
        raw = ('{"events":[' + ",".join(entry["events"][:position]) + "]," + frame[1:]).encode()
        actual = service.read(key, through=position)
        assert canonical(actual) == raw
        assert verify_export(raw, source=service)["through"] == position
        expected.append(actual)
    return expected


def _copy(service, row):
    return service.viewer(row["id"], through=row["seq"], revision=row["revision"])


def test_preserve_inflight_use_and_prefix_from_one_read(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    owner = Journal(workspace / "live", "live")
    key = _start(owner, "private-submission")
    _start(owner, "other-private-submission")
    owner.append(key, dict(_checkpoint("pending", tokens=13), title="π & <amount>"))
    earlier = owner.read(key)
    owner.append(key, _checkpoint("settled", cost_usd=0.125, tokens=19))
    owner.append(
        key,
        dict(kind="status", title="No more work", detail="later-only-observation"),
        state="failed",
    )
    before = _files(workspace)
    with Observatory(workspace, readonly=True) as observer:
        service = Service(observer, name="private-viewer-name")
        visits = []
        with monkeypatch.context() as scope:
            original = observer.read

            def read(*args, **kwargs):
                visits.append(args)
                return original(*args, **kwargs)

            scope.setattr(observer, "read", read)
            html = _copy(service, earlier)
        assert visits == [(key,)]
        assert b"private-" not in html and b"later-only-observation" not in html
        assert _every_step(service, html, key, 3)[-1]["unconfirmed_model_use"]
        final = service.read(key)
        steps = _every_step(service, _copy(service, final), key, 5)
        assert steps[2]["usage"]["tokens"] == 13
        assert steps[-1]["usage"]["tokens"] == 19 and "unconfirmed_model_use" not in steps[-1]
        with pytest.raises(Conflict):
            _copy(service, dict(earlier, revision=final["revision"]))
        monkeypatch.setattr(portable, "_MAX_DATA", 100)
        with pytest.raises(RequestError, match="download JSON"):
            _copy(service, final)
    assert _files(workspace) == before


def test_cli_and_http_are_bound_to_the_same_live_revision(tmp_path, capsys):
    workspace = tmp_path / "app"
    job = replace(DEMO, run=_job)
    with Observatory(workspace) as owner:
        key = owner.submit(job, mode="live", submission="private-request")
        final = owner.wait(key)
        other = owner.wait(owner.submit(job, mode="demo", submission="private-example"))
    before = _files(workspace)
    route = f"/api/runs/{key}/report?style=html"
    with Observatory(workspace, readonly=True) as reader:
        service = Service(reader)
        with _client(service) as api:
            pin = f"&through={final['seq']}&revision={final['revision']}"
            for suffix in ("", f"&through={final['seq']}", f"&revision={final['revision']}"):
                assert api.get(route + suffix).status_code == 400
            assert api.get(route + "&through=1&revision=expired").status_code == 409
            assert (
                api.get(
                    f"/api/runs/{other['id']}/report?style=html&through={other['seq']}&revision={other['revision']}"
                ).status_code
                == 400
            )
            response = api.get(route + pin)
            assert response.status_code == 200
            assert response.headers["Content-Type"].startswith("text/html")
            assert (
                response.headers["Content-Disposition"]
                == f'attachment; filename="{key}-{final["seq"]}.html"'
            )
            checksum = hashlib.sha256(response.content).hexdigest()
            assert response.headers["X-libRSI-Export-SHA256"] == checksum
            assert (
                b"private-request" not in response.content
                and other["id"].encode() not in response.content
            )
            assert _every_step(service, response.content, key, final["seq"])[0]["outcome"] is None
            raw = api.get(route.replace("style=html", "style=json") + pin).content
    source = tmp_path / "checkpoint.json"
    dest = tmp_path / "one.html"
    source.write_bytes(raw)
    command = ["verify-export", str(source), "--viewer", str(dest)]
    assert main(command) == 2
    command += ["--workspace", str(workspace)]
    source.write_bytes(raw + b"\n")
    assert main(command) == 2 and not dest.exists()
    source.write_bytes(raw)
    capsys.readouterr()
    assert main(command) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["viewer"] == {"sha256": checksum, "bytes": len(response.content)}
    assert dest.read_bytes() == response.content
    assert not stat.S_IMODE(dest.stat().st_mode) & 0o077
    dest.write_bytes(b"existing")
    assert main(command) == 2 and dest.read_bytes() == b"existing"
    assert _files(workspace) == before


def test_session_preserves_limits_and_pending_costs_across_changes(tmp_path):
    path = tmp_path / "session"
    calls = []

    def evaluate(config, cohort):
        calls.append(config)
        raise TimeoutError("private-evaluation-error")

    name = "private-investigation"
    with (
        Sessions(path, replace(_host((0.8, 0.95)), evaluate=evaluate)) as session,
        Observatory(tmp_path / "reader", readonly=True) as reader,
    ):
        session.start(name, Request())
        watch = Native(path)
        service = Service(reader, native=watch)
        (row,) = watch.view()["journals"]
        key = row["id"]
        pending = service.read(key)
        html = _copy(service, pending)
        assert b"private-evaluation-error" not in html and name.encode() not in html
        records = _every_step(service, html, key, pending["seq"])
        assert all(x["plan"]["limits"] == {} for x in records[:-1])
        assert records[-1]["plan"]["limits"]
        assert records[-1]["outcome"] is None
        assert records[-1]["events"][-1]["evidence"]["decision"]["invoice"]["pending"] == 1
        session.cancel(name)
        session.reconcile(name, "search:0", {"dollars": 2})
        with pytest.raises(Conflict):
            _copy(service, pending)
        settled = service.read(key)
        final = _every_step(service, _copy(service, settled), key, settled["seq"])
        assert final[-1]["usage"] == {"dollars": 2}
        assert final[-1]["events"][-1]["evidence"]["decision"]["invoice"]["complete"]
        assert len(calls) == 1


def test_learning_copy_uses_approved_labels_at_their_own_step(tmp_path, capsys):
    path = tmp_path / "learning"
    attempt = _pass(path)
    (item,) = (x for x in Native(path).view()["journals"] if x["kind"] == "learning")
    key = item["id"]
    labels = {key: "A named investigation"}
    captions = tmp_path / "labels.json"
    captions.write_text(json.dumps(labels))
    before = _files(path)
    with Observatory(tmp_path / "reader", readonly=True) as reader:
        service = Service(reader, native=Native(path, labels=labels))
        final = service.read(key)
        early = service.read(key, through=2)
        first = _copy(service, early)
        root = attempt.result.native.root
        assert root.encode() not in first
        assert _every_step(service, first, key, 2)[-1]["outcome"] is None
        full = _copy(service, final)
        assert root.encode() in full and b"private-workspace-marker" not in full
        assert _every_step(service, full, key, final["seq"])[-1]["plan"]["title"] == labels[key]
    data = canonical(early)
    source, dest = tmp_path / "early.json", tmp_path / "early.html"
    source.write_bytes(data)
    base = ["verify-export", str(source), "--watch", str(path), "--viewer", str(dest)]
    assert main(base) == 2
    base += ["--labels", str(captions)]
    assert main([*base, "--sha256", "0" * 64]) == 2 and not dest.exists()
    capsys.readouterr()
    assert main([*base, "--sha256", hashlib.sha256(data).hexdigest()]) == 0
    assert dest.read_bytes() == first
    assert _files(path) == before
