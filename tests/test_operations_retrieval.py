"""Recompute the archived investigation without model calls or historical stores."""

import json
import shutil
from collections import Counter
from fractions import Fraction

import pytest

from docs.implementation.operations.retrieval import build


@pytest.fixture(scope="module")
def files():
    return build.archive(build.ARCHIVE)


@pytest.fixture(scope="module")
def product():
    data = build.compile_archive()
    assert build.render(data) == build.OUTPUT.read_bytes()
    return data


def test_all_rank_histograms_and_paired_losses_reconcile(product):
    assert product["schema"] == "librsi.observatory.retrieval/v1"
    assert (product["queries"], product["documents"]) == (300, 5183)
    expected = {
        "baseline": [9, 9, 5, 7, 10, 260],
        "ordinary": [162, 35, 14, 3, 8, 78],
        "post_meta": [158, 32, 19, 9, 8, 74],
        "fixed_bm25": [151, 27, 11, 9, 9, 93],
    }
    assert {s["id"]: s["rank_counts"] for s in product["systems"]} == expected
    for s in product["systems"]:
        counts = expected[s["id"]]
        assert sum(counts) == 300 and counts[0] == s["top1"]
        assert s["mrr"] == float(sum(Fraction(n, i) for i, n in enumerate(counts[:5], 1)) / 300)
    pairs = {
        ("ordinary", "baseline"): (214, 82, 4),
        ("ordinary", "fixed_bm25"): (51, 219, 30),
        ("post_meta", "ordinary"): (19, 254, 27),
        ("post_meta", "fixed_bm25"): (53, 217, 30),
    }
    names = ("wins", "ties", "losses")
    assert {
        (p["left"], p["right"]): tuple(p[n] for n in names) for p in product["comparisons"]
    } == pairs
    for p in product["comparisons"]:
        groups = p["groups"]
        assert [g["queries"] for g in groups] == [75] * 4
        assert all(sum(g[key] for g in groups) == p[key] for key in names)
        assert sum(g["delta"] for g in groups) / 4 == pytest.approx(p["delta"])


def test_native_selection_uses_conservative_gain_and_preserves_rejection(product):
    ordinary, meta, rerun = product["stages"]
    assert [s["calls"] for s in (ordinary, meta, rerun)] == [1, 7, 1]
    assert [s["adopted"] for s in (ordinary, meta, rerun)] == [True, False, True]
    assert meta["disposition"] == "no-supported-revision" and not meta["checks"]
    assert [r["outcome"] for r in product["meta"]] == ["retained", "rejected", "retired"]
    assert [r["delta"] for r in product["meta"]] == pytest.approx([0, -0.0055, -1 / 120])
    for stage in (ordinary, rerun):
        assert stage["disposition"] == "verified"
        assert [c["label"] for c in stage["checks"]] == ["Training", "Shadow", "Verification"]
        assert all(c["lower"] > 0.01 and c["queries"] == 60 for c in stage["checks"])
        winner = max(stage["proposals"], key=lambda r: r["training_lower"])
        assert winner["selected"] and winner["training_lower"] == pytest.approx(
            stage["checks"][0]["lower"]
        )
    assert ordinary["proposals"][0]["formula"] == "idf*tf/(tf+0.3+0.9*length)"
    first, second = rerun["proposals"]
    assert first["training_delta"] > second["training_delta"] and second["selected"]
    assert product["model"]["provider_cost_usd"] is None and product["model"]["calls"] == 9
    assert product["model"]["query_executions"] == 8420
    assert [product["model"][k] for k in ("input_tokens", "output_tokens", "reasoning_tokens")] == [
        95222,
        5662,
        3147,
    ]


def test_compact_projection_omits_query_identifiers_prompts_and_raw_evidence(product):
    def walk(value):
        if isinstance(value, dict):
            yield from value
            for item in value.values():
                yield from walk(item)
        if isinstance(value, list):
            for item in value:
                yield from walk(item)

    keys = Counter(walk(product))
    assert not set(keys).intersection(
        {
            "prompt",
            "response",
            "queries_by_id",
            "query",
            "ranking",
            "per_query",
            "case_id",
            "instruction",
            "feedback",
            "target_snapshot",
        }
    )
    assert keys["id"] == 7
    assert len(build.render(product)) < 20000


def test_tamper_protection_checks_archive_and_not_only_scores(tmp_path):
    copy = tmp_path / "archive"
    shutil.copytree(build.ARCHIVE, copy)
    with (copy / "model-transcripts.json.gz").open("ab") as f:
        f.write(b"changed")
    with pytest.raises(ValueError, match="changed input model-transcripts"):
        build.archive(copy)
    manifest = copy / "evidence-manifest.json"
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="manifest"):
        build.archive(copy)


def test_changed_prompt_and_instruction_binding_fail_after_read(files):
    p, r, receipts, transcripts = (
        json.loads(files[k]) for k in ("protocol", "report", "model-receipts", "model-transcripts")
    )
    transcripts[0]["prompt"] += " "
    with pytest.raises(ValueError, match="changed prompt"):
        build.turns(p, r, receipts, transcripts)
    transcripts[0]["prompt"] = transcripts[0]["prompt"][:-1]
    transcripts[3]["response"]["candidates"].reverse()
    with pytest.raises(ValueError, match="instruction"):
        build.turns(p, r, receipts, transcripts)


def test_per_query_rewrite_with_unchanged_means_must_fail(files):
    report = json.loads(files["report"])
    scores = report["scores"]
    tests = json.loads(files["ordinary-test-evidence"])
    stage = report["stages"]["ordinary"]
    rows = scores["ordinary"]["per_query"]
    # Rearranging results behind the first relevant hit preserves credit.
    listing = rows[1]["ranking"]
    listing[3], listing[4] = listing[4], listing[3]
    with pytest.raises(ValueError, match="ranking digest"):
        build.native_test("ordinary", tests, stage, scores)
    tests[0]["data"]["valid"] = False
    with pytest.raises(ValueError, match="observation root"):
        build.native_test("ordinary", tests, stage, scores)


def test_invalid_credits_split_overlap_and_cross_arm_contradictions_fail(files):
    protocol = json.loads(files["protocol"])
    report = json.loads(files["report"])
    expected = protocol["splits"]["test"]
    scores = report["scores"]
    row = scores["ordinary"]["per_query"][1]
    assert row["reciprocal_rank"] == 1
    row["reciprocal_rank"] = 0.7
    with pytest.raises(ValueError, match="reciprocal credit"):
        build.score_rows(scores, expected)
    row["reciprocal_rank"] = 1.0
    base = scores["baseline"]["per_query"][1]
    assert base["reciprocal_rank"] != 1
    row["ranking"][0] = base["ranking"][0]
    with pytest.raises(ValueError, match="contradictory"):
        build.score_rows(scores, expected)
    with pytest.raises(ValueError, match="order"):
        build.score_rows(scores, expected[::-1])
    protocol["splits"]["meta_train"][0] = expected[0]
    with pytest.raises(ValueError, match="split"):
        build.inputs(files, protocol, report)


def test_local_judgments_require_pinned_bytes_and_earliest_relevant_rank(tmp_path):
    import zipfile

    fixture = tmp_path / "example.zip"
    with zipfile.ZipFile(fixture, "w") as f:
        f.writestr(
            "scifact/qrels/test.tsv",
            "query-id\tcorpus-id\tscore\nx\ta\t0\nx\tb\t1\nx\tc\t1\ny\td\t1\n",
        )
    rows = [
        dict(id="x", ranking=["a", "b", "c"], reciprocal_rank=0.5),
        dict(id="y", ranking=["a", "b", "c"], reciprocal_rank=0.0),
    ]
    report = dict(
        archive_sha256=build.sha(fixture.read_bytes()), scores={"control": {"per_query": rows}}
    )
    build.official_labels(fixture, report)
    rows[0]["reciprocal_rank"] = 1 / 3
    with pytest.raises(ValueError, match="official relevance mismatch"):
        build.official_labels(fixture, report)
    fixture.write_bytes(b"wrong archive")
    with pytest.raises(ValueError, match="wrong SciFact archive"):
        build.official_labels(fixture, report)
