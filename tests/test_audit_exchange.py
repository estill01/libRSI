"""Exchange evidence remains tied to its original release and measurement scope."""

import gzip
import hashlib
import json
import runpy
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.exchange._database import record
from librsi.exchange.contracts import Release, Replication
from librsi.exchange.registry import ExchangeError
from librsi.exchange.scoring import assess
from librsi.identity import canonical_json, digest
from tests.exchange_fixtures import NOW, Network, evidence, profile, release


def test_exchange_crosswalk_resolves_the_archived_program_and_its_measured_cases() -> None:
    """Check the earlier program against its own receipts without running its suite."""
    root = Path(__file__).resolve().parents[1]
    docs = root / "docs/implementation"
    archive = runpy.run_path(str(docs / "verify_predecessor.py"))["inventory"]()
    gates = runpy.run_path(str(docs / "discovery_evidence.py"))
    raw = (docs / "exchange/evidence/traceability.json.gz").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == (
        "73affc30a5cbb1f21c1e29b18a67e0a2929add23df6299415f7649ce491aa1c2"
    )
    matrix = json.loads(gzip.decompress(raw))
    assert matrix["linked_source_sha256"].items() <= archive.items()
    program = (docs / "program.json").read_bytes()
    assert hashlib.sha256(program).hexdigest() == archive["docs/implementation/program.json"]
    specification = json.loads(program)
    tasks = {task["id"]: task for task in specification["tasks"]}
    assert tasks.keys() == matrix["items"].keys() and len(tasks) == 362
    assert specification["blocks"].keys() == matrix["blocks"].keys()
    assert len(matrix["blocks"]) == 51
    for block, entry in matrix["blocks"].items():
        assert entry["items"] == [key for key, task in tasks.items() if task["block"] == block]
        assert entry["depends_on"] == specification["blocks"][block]["depends_on"]

    history = matrix["junit"]
    report = (root / history["path"]).read_bytes()
    assert hashlib.sha256(report).hexdigest() == archive[history["path"]]
    passed, skipped = gates["measured"](gzip.decompress(report))
    assert len(passed) == 2034 and not skipped and history["cases"].keys() <= passed
    for selector, cases in matrix["selector_cases"].items():
        assert sorted(cases) == gates["select"](passed, selector)
    receipts = json.loads((docs / "discovery/qualification.json").read_bytes())["tasks"]
    assert receipts.keys() == {
        key for key, row in matrix["items"].items() if row["evidence_class"] == "R"
    }
    for key, row in matrix["items"].items():
        task = tasks[key]
        assert row["acceptance"] == task["acceptance"]
        assert row["implementation_ref"].rsplit(":", 1)[0] in matrix["linked_source_sha256"]
        assert set(row["illustrative_executed_cases"]) <= passed
        if key in receipts:
            assert receipts[key] == row["recorded_task_sha256"] == gates["task_digest"](task)
            assert row["executed_nodes"] == task["executed_nodes"]
            assert set(row["executed_nodes"]) <= passed
    assert matrix["items"]["E2E-009"]["register_status"] == "inconclusive"
    for study in matrix["historical_studies"]:
        folder = root / study["folder"]
        assert gates["sha"](folder / study["raw"]) == study["stored_sha256"]
        assert gates["sha"](folder / "summary.json") == study["summary_sha256"]


@pytest.fixture(scope="module")
def archived_exchange() -> dict[str, Any]:
    """Bind the archived 0.3.0 receipts to the specific builds that produced them."""
    folder = Path(__file__).resolve().parents[1] / "docs/implementation/exchange"
    raw = (folder / "qualification.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == (
        "0eacb0e5f41d178560c34ce3b9af84e9494bc2031517b65896e94c39d63b1fb0"
    )
    for name, expected in json.loads(raw)["files"].items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected, name
    return runpy.run_path(str(folder / "reconcile.py"))


def test_earlier_exchange_corrections_and_timings_keep_distinct_builds(
    archived_exchange: dict[str, Any],
) -> None:
    records = archived_exchange
    fix = records["FIX"]
    for prefix, inputs, wheel in (
        ("integrated-", fix["OLD"], fix["PILOT_WHEEL"]),
        ("preparation-", fix["MIDDLE"], fix["MIDDLE_WHEEL"]),
        ("", fix["NEW"], fix["FINAL_WHEEL"]),
    ):
        builds = records["read"](prefix + "builds.json")
        assert builds["inputs"] == inputs and builds["first"] == builds["second"]
        assert builds["first"]["librsi-0.3.0-py3-none-any.whl"] == wheel
    initial, _ = fix["first_run"]()
    combined, repeats = fix["add_passes"](initial, records["_nodes"])
    assert len(initial) == 2216 and len(combined) == 2226
    assert set(repeats["initial_failed"]) == combined - initial - {
        case for case in combined if case.startswith(fix["NEW_TESTS"] + "::")
    }
    prior = records["PAST"]["inventory"]()
    final = records["DSC"]["manifest"](records["STORE"] / "inputs.sha256")
    first = records["times"](prior, fix["version"](final))
    corrected = records["times"](prior, final, correction=True)
    assert len(first["samples"]) == 24 and len(corrected["samples"]) == 2
    assert first["checks"]["improvement"] == corrected["checks"]["improvement"]
    assert first["checks"]["sessions"]["spent"] == {"dollars": 49}


def test_earlier_exchange_pilots_keep_losses_and_the_cost_of_local_screening(
    archived_exchange: dict[str, Any],
) -> None:
    records = archived_exchange
    pilot = records["FIX"]["pilot"]()["comparisons"]
    assert pilot["packing_stable"]["exchange_minus_local"] == 0
    assert pilot["packing_shifted"]["exchange_minus_local"] == 0
    assert pilot["scheduling_stable"]["exchange_minus_local"] < 0
    assert pilot["scheduling_shifted"]["exchange_minus_local"] == pytest.approx(-0.22359855)
    mixed = records["FIX"]["reserve_study"]()["populations"]["mixed"]["reserve_minus"]
    assert mixed["local"]["quality_delta"] == 0 and mixed["local"]["additional_usd"] == 9.9
    assert mixed["unreserved"]["quality_delta"] == pytest.approx(0.230957)
    lower, upper = mixed["unreserved"]["campaign_interval"]
    assert lower < 0 < upper
    assert [run["http"]["warmed_requests"] for run in records["selection"]()] == [2, 20]


def test_restored_server_and_public_exercise_used_the_earlier_exchange_kit(
    archived_exchange: dict[str, Any],
) -> None:
    records = archived_exchange
    host = records["read"]("certified-host.json")
    assert host["archive"] == records["read"]("server-kit.json")["librsi-exchange.pyz"]
    assert host["browser"] == records["read"]("browser.json") and not host["browser"]["errors"]
    assert [v["python"] for v in host["measurements"]] == ["3.12.14", "3.13.5", "3.14.10"]
    assert all(row["restored"] and len(row["packages"]) == 14 for row in host["measurements"])
    publication = records["read"]("public.json")
    assert publication["kit"] == host["archive"]
    assert publication["wheel"] == records["FIX"]["FINAL_WHEEL"]
    runpy.run_path(str(records["HERE"] / "public_check.py"))["validate"](publication)


def test_live_package_responses_match_their_advertised_schema(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

    from librsi.exchange.api import create_app

    net = Network(tmp_path, public=True)
    package = "/v1/packages/{root}"
    with TestClient(create_app(net.db)) as http:
        spec = http.get("/openapi.json").json()

        def request(
            path: str,
            actor: str | None = None,
            body: dict[str, Any] | None = None,
            status: int = 200,
        ) -> dict[str, Any]:
            headers = {"X-LibRSI-Destination": net.db.info.destination}
            if actor:
                headers["Authorization"] = "Bearer " + actor
            method = "post" if body is not None else "get"
            url = path.format(root=net.root, publisher="north", name=net.item.name)
            response = http.request(method, url, headers=headers, json=body)
            assert response.status_code == status
            operation = spec["paths"][path.partition("?")[0]][method]
            content = operation["responses"][str(status)]["content"]
            shape = content["application/json"]["schema"]
            validator = Draft202012Validator({**shape, "components": spec["components"]})
            data = response.json()
            validator.validate(data)
            return data

        assert request("/v1/registry") == net.db.connect().identity().to_dict()
        submission = {"package": net.item.to_dict(), "disclose": True}
        assert request("/v1/packages", net.publisher, submission)["state"] == "pending"
        request(package, status=404)
        review = {"approve": True, "reason": "Reviewed"}
        assert request(package + "/review", net.curator, review)["state"] == "published"
        report = {"evidence": evidence("outside").to_dict(), "disclose": True}
        request(package + "/replications", net.peer, report)
        published = net.other.get(net.root)
        assert request(package) == published.to_dict()
        assert request("/v1/packages") == net.other.browse().to_dict()
        assert request("/v1/evidence?family=routing") == net.other.evidence("routing").to_dict()
        versions = request("/v1/versions/{publisher}/{name}")
        assert versions["items"] == net.author.versions("north", net.item.name)
        check = request(package + "/assess", body={"profile": profile().to_dict()})
        assert check == assess(published, profile(), now=NOW).to_dict()
        request(package + "/retract", net.peer, {"actor": "south", "reason": "Correction"})
        assert request(package)["retracted"] == 1
        request(package + "/withdraw", net.publisher, {"reason": "Withdrawn"})
        request(package, status=410)


@pytest.mark.parametrize("state", ["withdrawn", "rejected", "expired"])
def test_inactive_publisher_cohort_cannot_reappear_as_outside_evidence(
    tmp_path: Path, state: str
) -> None:
    network = Network(tmp_path)
    old = replace(network.item, expires_at=NOW + 1)
    row = network.author.submit(old, disclose=True)
    if state == "withdrawn":
        network.editor.review(row.root, approve=True, reason="approved")
        network.author.withdraw(row.root, reason="study withdrawn")
    elif state == "rejected":
        network.editor.review(row.root, approve=False, reason="study rejected")
    network.now += 2
    replacement = replace(
        network.item, version=2, evidence=evidence("new publisher cohort", measured_at=network.now)
    )
    root = network.publish(replacement)
    assert network.author.versions("north", old.name)[-1]["state"] == state
    checkpoint = network.db.verify_log()
    repeated = replace(old.evidence, measured_at=network.now)
    with pytest.raises(ExchangeError, match="Cohort") as denied:
        network.other.replicate(root, repeated, disclose=True)
    assert denied.value.status == 409 and network.db.verify_log() == checkpoint
    policy = profile(min_replications=1)
    assert assess(network.author.get(root), policy, now=network.now).decision == "hold"
    fresh = evidence("new outside cohort", measured_at=network.now)
    network.other.replicate(root, fresh, disclose=True)
    assert assess(network.author.get(root), policy, now=network.now).decision == "trial"


@pytest.mark.parametrize("attributed", [False, True])
def test_direct_replication_must_be_measured_after_submission(attributed: bool) -> None:
    published = release()
    report = Replication(
        actor="south",
        organization="valley",
        evidence=evidence("outside"),
        submitted_at=NOW + 1,
        origin=published.root if attributed else None,
        terms=published.package.terms if attributed else None,
        expires_at=published.package.expires_at if attributed else None,
    )
    accepted = replace(published, replications=(report,))
    assert Release.from_dict(accepted.to_dict()) == accepted
    body = accepted.to_dict()
    body["replications"][0]["evidence"]["measured_at"] = NOW - 1
    with pytest.raises(ValueError, match="replication"):
        Release.from_dict(body)


def test_metadata_revision_preserves_earlier_report_without_resetting_its_age(
    tmp_path: Path,
) -> None:
    network = Network(tmp_path)
    origin = network.publish()
    network.other.replicate(origin, evidence("outside"), disclose=True)
    network.now += 86401
    current = network.publish(
        replace(
            network.item,
            version=2,
            title="Updated description",
            evidence=evidence("fresh publisher", measured_at=network.now),
        )
    )
    item = network.author.get(current)
    (report,) = item.replications
    assert report.origin == origin and report.evidence.measured_at == NOW < item.submitted_at
    assert Release.from_dict(item.to_dict()) == item
    old = assess(item, profile(max_age_days=1), now=network.now)
    assert old.decision == "hold" and old.reasons == ("age",)


@pytest.mark.parametrize("field", ["terms", "expires_at"])
def test_attributed_direct_report_matches_origin_contract(tmp_path: Path, field: str) -> None:
    network = Network(tmp_path)
    root = network.publish()
    network.other.replicate(root, evidence("outside"), disclose=True)
    body = network.author.get(root).to_dict()
    assert body["replications"][0]["origin"] == root
    body["replications"][0][field] = "CC0-1.0" if field == "terms" else network.item.expires_at + 1
    with pytest.raises(ValueError, match="replication"):
        Release.from_dict(body)


@pytest.mark.parametrize("public", [False, True])
def test_inherited_report_retains_original_distribution_scope(tmp_path: Path, public: bool) -> None:
    network = Network(tmp_path, public=public)
    earlier = replace(network.item, expires_at=NOW + 100, terms="CC0-1.0" if public else "internal")
    root = network.publish(earlier)
    network.other.replicate(root, evidence("outside"), disclose=True)
    current = network.publish(replace(network.item, version=2))
    revised = network.author.get(current)
    (inherited,) = revised.replications
    assert inherited.origin == root and inherited.terms == earlier.terms
    assert inherited.expires_at == earlier.expires_at < revised.package.expires_at
    assert Release.from_dict(revised.to_dict()) == revised
    assert assess(revised, profile(), now=NOW).reasons == ("terms",)
    accepted = profile(terms=(earlier.terms, revised.package.terms))
    assert assess(revised, accepted, now=NOW).decision == "trial"
    assert assess(revised, accepted, now=NOW + 100).reasons == ("expired",)
    if public:
        body = revised.to_dict()
        body["replications"][0]["terms"] = "internal"
        with pytest.raises(ValueError, match="replication"):
            Release.from_dict(body)


def test_preexisting_duplicate_report_becomes_a_blocking_gap_on_read(tmp_path: Path) -> None:
    network = Network(tmp_path)
    old = network.publish()
    network.author.withdraw(old, reason="invalid publisher cohort")
    item = replace(network.item, version=2, evidence=evidence("new original"))
    root = network.publish(item)
    # Recreate a report accepted by the earlier registry once its matching
    # original was withdrawn. Reading history must not rewrite the report.
    repeated = network.item.evidence
    with closing(sqlite3.connect(network.db.path)) as db, db:
        db.execute(
            """INSERT INTO replications
            (root,comparison,author,organization,cohort,document,submitted,adverse,internal)
            VALUES(?,?,'south','valley',?,?,?,0,0)""",
            (
                root,
                item.comparison("upland"),
                repeated.cohort,
                canonical_json(repeated.to_dict()),
                NOW,
            ),
        )
        record(db, NOW, "south", "replicate", root, digest(repeated.to_dict()))
    head = network.db.verify_log()
    restored = network.author.get(root)
    assert restored == network.other.evidence("routing").items[0]
    assert restored.external_reports == 0 and restored.retracted == 1
    blocked = assess(restored, profile(), now=NOW)
    assert blocked.decision == "hold" and blocked.reasons == ("retracted_report",)
    page = network.other.browse()
    assert page.replications == page.items[0].reports == 0 and page.items[0].retracted == 1
    assert network.db.verify_log() == head
    assert network.other.retract(root, actor="south", reason="duplicate").state == "retracted"
