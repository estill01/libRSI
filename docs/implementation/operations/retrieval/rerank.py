"""Independently score four *fixed* study expressions using a local pinned corpus.

This checker contains the scalar arithmetic. It never imports the measured
index, runs a model, evaluates source from the archive or writes the dataset.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
import sys
import zipfile
from collections import Counter, defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from docs.implementation.operations.retrieval import build

FORMULAS = {
    "baseline": "tf",
    "ordinary": "idf*tf/(tf+0.3+0.9*length)",
    "fixed_bm25": "idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length)) + 2 * idf * minimum(title_tf, 1)",
    "post_meta": "idf*sqrt(idf)*(tf/(tf+0.5+0.5*sqrt(length))+0.35*title_tf/(title_tf+1))",
}
type Rankings = dict[str, dict[str, list[str]]]


def _counts(text: str) -> Counter[str]:
    words = re.split(r"(?<=[a-z])(?=[A-Z])", text)
    return Counter(re.findall(r"[a-z0-9]+", " ".join(words).lower()))


def rank(documents: Mapping[str, str], queries: Mapping[str, str]) -> Rankings:
    """Fixed lexical tie order. Count query repetitions and title hits separately."""
    if len(documents) < 5 or not queries:
        raise ValueError("Expected at least five documents and a query")
    query_terms = {key: _counts(q) for key, q in queries.items()}
    wanted = set().union(*(terms.keys() for terms in query_terms.values()))
    # Retain only terms in a query, but count document length over every token.
    names = sorted(documents)
    lengths = []
    hits: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
    for number, name in enumerate(names):
        text = documents[name]
        terms = _counts(text)
        heading = _counts((text.splitlines() or [""])[0])
        lengths.append(terms.total())
        for word, count in terms.items():
            if word in wanted:
                hits[word].append((number, count, heading[word]))
    mean = sum(lengths) / len(lengths)
    if not mean:
        raise ValueError("Empty corpus")
    result: Rankings = {name: {} for name in FORMULAS}
    for query, counts in query_terms.items():
        scores = [[0.0] * len(names) for _ in FORMULAS]
        for word, repeats in counts.items():
            postings = hits.get(word, [])
            df = len(postings)
            inverse = math.log(1 + (len(names) - df + 0.5) / (df + 0.5))
            for i, tf, title in postings:
                length = lengths[i] / mean
                scores[0][i] += repeats * tf
                scores[1][i] += repeats * (inverse * tf / (tf + 0.3 + 0.9 * length))
                scores[2][i] += repeats * (
                    inverse * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length))
                    + 2 * inverse * min(title, 1)
                )
                scores[3][i] += repeats * (
                    inverse
                    * math.sqrt(inverse)
                    * (tf / (tf + 0.5 + 0.5 * math.sqrt(length)) + 0.35 * title / (title + 1))
                )
        for system, values in zip(FORMULAS, scores, strict=True):
            order = sorted(range(len(names)), key=values.__getitem__, reverse=True)
            result[system][query] = [names[i] for i in order[:5]]
    return result


def _records(data: zipfile.ZipFile, name: str) -> dict[str, dict[str, str]]:
    result = {}
    for row in data.read(f"scifact/{name}.jsonl").splitlines():
        value = json.loads(row)
        key = value["_id"]
        if not isinstance(key, str) or key in result or not isinstance(value["text"], str):
            raise ValueError("Invalid record or duplicate identity")
        result[key] = value
    return result


def compare(raw: bytes, report: dict[str, Any], order: list[str]) -> dict[str, object]:
    """Use one immutable buffer for the content check, corpus, queries and labels."""
    if hashlib.sha256(raw).hexdigest() != report["archive_sha256"]:
        raise ValueError("Wrong SciFact archive")
    with zipfile.ZipFile(io.BytesIO(raw)) as data:
        corpus = _records(data, "corpus")
        pages = {k: f"# {v['title']}\n{v['text']}" for k, v in corpus.items()}
        questions = _records(data, "queries")
        relevant: dict[str, set[str]] = defaultdict(set)
        labels = data.read("scifact/qrels/test.tsv").decode().splitlines()
        for row in labels[1:]:
            query, doc, score = row.split("\t")
            if int(score) > 0:
                if doc not in pages or query not in questions:
                    raise ValueError("Missing relevant document or query")
                relevant[query].add(doc)
    if (
        len(pages) != report["documents"]
        or len(set(order)) != len(order)
        or set(order) != set(relevant)
        or set(report["scores"]) != FORMULAS.keys()
    ):
        raise ValueError("Changed test or document set")
    ranked = rank(pages, {k: questions[k]["text"] for k in order})
    totals = {}
    for arm, actual in ranked.items():
        expected = report["scores"][arm]["per_query"]
        if [r["id"] for r in expected] != order:
            raise ValueError(f"{arm} changed query order")
        first = 0
        for i, item in enumerate(expected, 1):
            key = item["id"]
            result = actual[key]
            if result != item["ranking"]:
                raise ValueError(f"{arm} ranking mismatch at query {i}")
            pos = next((p for p, d in enumerate(result, 1) if d in relevant[key]), None)
            if (1 / pos if pos else 0.0) != item["reciprocal_rank"]:
                raise ValueError(f"{arm} relevance mismatch at query {i}")
            first += int(pos == 1)
        totals[arm] = first
    return dict(
        archive_sha256=report["archive_sha256"],
        documents=len(pages),
        test_queries=len(order),
        rankings=len(order) * len(ranked),
        positions=5 * len(order) * len(ranked),
        top_one=totals,
    )


def check(archive: Path) -> dict[str, object]:
    data = build.compile_archive()
    if {s["id"]: s["formula"] for s in data["systems"]} != FORMULAS:
        raise ValueError("This independent calculation requires the four unchanged formulas")
    files = build.archive(build.ARCHIVE)
    official = json.loads(files["report"])
    order = json.loads(files["protocol"])["splits"]["test"]
    with archive.open("rb") as handle:
        raw = handle.read(4 * 1024**2 + 1)
    return compare(raw, official, order)


if __name__ == "__main__":
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("--dataset", type=Path, required=True)
    print(json.dumps(check(command.parse_args().dataset), indent=2, sort_keys=True))
