"""Independent, bounded checks. No SciFact text, network or model required."""

import copy
import io
import json
import zipfile
from pathlib import Path

import pytest

from docs.implementation.operations.retrieval import build, guide_inputs, rerank


def test_guide_units_do_not_disclose_the_anchor_or_double_count_evidence():
    docs = {
        "README.md": "# Entry\n[quickStart](docs/quartz.md)\n[quick start](docs/quartz.md#usage)\n[Long title here](docs/box.md)\n[BOTH](docs/quartz.md)\n[Both](docs/box.md)\n"
        "~~~\n[concealed](docs/box.md)\n~~~\n[absent](missing.md) ![diagram](docs/quartz.md)",
        "docs/quartz.md": "# Quartz\n[Same doc](quartz.md) [up](../README.md)",
        "docs/box.md": "# Box\n[copy](https://example.invalid/README.md)",
    }
    pages, panels, metadata = guide_inputs.inputs(docs)
    assert pages["README.md"].strip() == "# Entry"
    assert panels[guide_inputs.PANELS[0]] == {"quick start": "docs/quartz.md", "up": "README.md"}
    assert panels[guide_inputs.PANELS[1]] == {"long title here": "docs/box.md"}
    assert metadata["ambiguous"] == 1 and metadata["eligible_links"] == 6
    assert guide_inputs.inputs(dict(reversed(docs.items())))[2] == metadata
    assert guide_inputs.inputs(dict(docs, additional="new"))[2] != metadata


@pytest.fixture(scope="module")
def measured():
    from pytest import MonkeyPatch

    with MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples"))
        from llm_search import FormulaIndex

    # Include mixed case, a repeated term, a title hit, an unseen term,
    # multiple relevant documents and a tie where string IDs govern the order.
    docs = {
        "2": ("Cobalt", "red " * 8),
        "10": ("cobalt", "silver"),
        "1": ("red", "gold"),
        "8": ("QuickStart", "blue"),
        "3": ("ruby", "quick start"),
        "4": ("small", "cobalt"),
        "7": ("guide", "red red red"),
        "9": ("New", "gold"),
    }
    cases = {
        "a": "cobalt red red",
        "b": "QuickStart",
        "c": "unseen",
        "d": "gold cobalt",
        "e": "red",
    }
    labels = {"a": ["2", "4"], "b": ["8"], "c": ["9"], "d": ["10", "1"], "e": ["1", "7"]}
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, rows in (
            ("corpus", [dict(_id=k, title=v[0], text=v[1]) for k, v in docs.items()]),
            ("queries", [dict(_id=k, text=v) for k, v in cases.items()]),
        ):
            archive.writestr(f"scifact/{name}.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
        archive.writestr(
            "scifact/qrels/test.tsv",
            "query-id\tcorpus-id\tscore\n"
            + "".join(f"{q}\t{doc}\t1\n" for q, ids in labels.items() for doc in ids)
            + "c\t1\t0\n",
        )
    observed = {}
    index = FormulaIndex(
        [dict(path=k, text=f"# {title}\n{body}") for k, (title, body) in docs.items()]
    )
    formulas = {s["id"]: s["formula"] for s in json.loads(build.OUTPUT.read_bytes())["systems"]}
    assert formulas == rerank.FORMULAS
    for name, rule in formulas.items():
        rows = []
        for q, text in cases.items():
            ranks = index.search({"formula": rule}, text)
            positions = [ranks.index(doc) + 1 for doc in labels[q] if doc in ranks]
            credit = 1 / min(positions) if positions else 0.0
            rows.append(dict(id=q, ranking=ranks, reciprocal_rank=credit))
        observed[name] = dict(per_query=rows)
    assert index.ranked_queries == 20
    return (
        data.getvalue(),
        dict(documents=len(docs), archive_sha256=build.sha(data.getvalue()), scores=observed),
        list(cases),
    )


def test_ranker_matches_all_positions_and_stable_ties(measured):
    raw, report, keys = measured
    result = rerank.compare(raw, report, keys)
    assert result["positions"] == 100 and result["rankings"] == 20 and result["test_queries"] == 5
    for arm in report["scores"].values():
        assert arm["per_query"][2] == dict(
            id="c", ranking=["1", "10", "2", "3", "4"], reciprocal_rank=0
        )
    assert set(report["scores"]) == set(result["top_one"])
    assert report["scores"]["baseline"]["per_query"][4]["ranking"][0] == "2"
    assert report["scores"]["fixed_bm25"]["per_query"][4]["ranking"][0] == "1"


def test_changes_to_trailing_ranks_judgments_order_and_corpus_must_fail(measured):
    raw, report, keys = measured
    replacement = copy.deepcopy(report)
    row = replacement["scores"]["ordinary"]["per_query"][2]
    row["ranking"][-2:] = reversed(row["ranking"][-2:])
    assert row["reciprocal_rank"] == 0.0
    with pytest.raises(ValueError, match="ordinary ranking mismatch"):
        rerank.compare(raw, replacement, keys)
    forged = copy.deepcopy(report)
    forged["scores"]["post_meta"]["per_query"][2]["reciprocal_rank"] = 0.2
    with pytest.raises(ValueError, match="post_meta relevance mismatch"):
        rerank.compare(raw, forged, keys)
    with pytest.raises(ValueError, match="order"):
        rerank.compare(raw, report, keys[::-1])
    with pytest.raises(ValueError, match="test or document set"):
        rerank.compare(raw, report, keys[:-1])
    with pytest.raises(ValueError, match="Wrong SciFact archive"):
        rerank.compare(raw + b"x", report, keys)


def test_fixture_never_counts_as_historical_reranking(tmp_path, measured):
    archive = tmp_path / "input.zip"
    archive.write_bytes(measured[0])
    with pytest.raises(ValueError, match="Wrong SciFact archive"):
        rerank.check(archive)
