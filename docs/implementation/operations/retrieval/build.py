"""Compile a read-only, data-only view of the November SciFact evidence.

Only standard library readers run here. Historical Python, prompts, formulas
and learning stores never execute. Keep native metadata and query identifiers
out of the packaged result.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
import subprocess
import tarfile
import zipfile
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction
from pathlib import Path, PurePosixPath
from statistics import fmean, stdev

ROOT = Path(__file__).resolve().parents[4]
ARCHIVE = ROOT / "docs/benchmarks/llm-search"
OUTPUT = ROOT / "src/librsi/observatory/static/retrieval.json"
PIN = "29f37ce8ce9a0a73578dc75e30aba0c488e8c5e7816d7e0db3cc531fd9c7801b"
PUBLICATION = "e80034d34d6824f592460db1e21ddd4ef1c44a84"
STAGES = ("ordinary", "meta", "post_meta")
SYSTEMS = ("baseline", "ordinary", "fixed_bm25", "post_meta")
PAIRS = (
    ("ordinary", "baseline"),
    ("ordinary", "fixed_bm25"),
    ("post_meta", "ordinary"),
    ("post_meta", "fixed_bm25"),
)
SPLITS = {
    "meta_train": 200,
    "meta_shadow": 200,
    "meta_verification": 200,
    "ordinary_train": 60,
    "ordinary_shadow": 60,
    "ordinary_verification": 60,
    "unused_train": 29,
    "test": 300,
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(value):
    raw = json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    return sha(raw.encode())


def close(actual, expected):
    return math.isclose(actual, expected, rel_tol=0, abs_tol=1e-12)


def archive(path):
    manifest = (path / "evidence-manifest.json").read_bytes()
    require(sha(manifest) == PIN, "unrecognized evidence manifest")
    files = {}
    for key, receipt in json.loads(manifest)["files"].items():
        raw = (path / key).read_bytes()
        require(
            len(raw) == receipt["bytes"] and sha(raw) == receipt["sha256"], f"changed input {key}"
        )
        if key.endswith(".gz"):
            raw = gzip.decompress(raw)
        require(sha(raw) == receipt["uncompressed_sha256"], f"changed uncompressed input {key}")
        files[key.removesuffix(".gz").removesuffix(".json")] = raw
    return files


def runtime(provenance):
    """Optional check against an existing local Git object. No checkout or model access."""
    result = hashlib.sha256()
    payload = subprocess.check_output(
        ["git", "archive", provenance["checkout_revision"], "src/librsi"], cwd=ROOT
    )
    with tarfile.open(fileobj=io.BytesIO(payload)) as tree:
        paths = sorted(
            (p.name for p in tree if p.isfile() and p.name.endswith(".py")), key=PurePosixPath
        )
        for name in paths:
            result.update(name.encode() + b"\0" + tree.extractfile(name).read() + b"\0")
    require(result.hexdigest() == provenance["runtime_python_sha256"], "wrong historical runtime")
    return len(paths)


def official_labels(dataset, report):
    """Optionally verify each archived ranking against a local BEIR release."""
    raw = dataset.read_bytes()
    require(sha(raw) == report["archive_sha256"], "wrong SciFact archive")
    labels = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as data:
        lines = data.read("scifact/qrels/test.tsv").decode().splitlines()
        for line in lines[1:]:
            query, document, score = line.split("\t")
            if int(score) > 0:
                labels.setdefault(query, set()).add(document)
    for arm in report["scores"].values():
        rows = arm["per_query"]
        require({row["id"] for row in rows} == set(labels), "incomplete official judgments")
        for row in rows:
            relevant = labels[row["id"]]
            credit = next(
                (1 / i for i, doc in enumerate(row["ranking"], 1) if doc in relevant), 0.0
            )
            require(credit == row["reciprocal_rank"], "official relevance mismatch")


def inputs(files, protocol, report):
    source = json.loads(files["executed-sources"])
    provenance = protocol["provenance"]
    require(
        report["provenance"] == provenance
        and {k: sha(v.encode()) for k, v in source.items()} == provenance["files_sha256"],
        "source snapshot mismatch",
    )
    split_path = "examples/data/scifact-split.json"
    require(source[split_path].encode() == (ROOT / split_path).read_bytes(), "split file changed")
    split = json.loads(source[split_path])
    require(
        split["splits"] == protocol["splits"]
        and split["archive_sha256"] == report["archive_sha256"],
        "wrong split or corpus commitment",
    )
    require(
        {k: len(v) for k, v in split["splits"].items()} == report["split_counts"] == SPLITS
        and len(set().union(*split["splits"].values())) == sum(SPLITS.values()),
        "split overlap",
    )
    require(
        'BASE_FORMULA = {"formula": "tf"}' in source["examples/llm_search.py"]
        and protocol["base_formula"] == {"formula": "tf"}
        and report["fixed_control"]["formula"] in source["examples/benchmark_llm_search.py"],
        "unbound controls",
    )
    require(report["stages"] == json.loads(files["frozen-strategies"]), "strategy drift")


# Only the v1 compatibility omissions encountered in the archived records.
# Each child record contributes a reference to its parent's identity. A
# serialized map instead contributes its literal contents, including any
# record-shaped dictionaries carried by the application as data.
OMIT = {
    "target": {"components": []},
    "experiment_spec": {
        "metrics": [],
        "decision_rules": [],
        "repetitions": 1,
        "seeds": [],
        "budget": {},
        "validity_requirements": {},
        "baseline_snapshot": None,
        "candidate_snapshot": None,
    },
    "trial": {"role": "subject", "seed": None},
    "measurement": {"metric_ref": None},
}


def identity(item, *, literal=False):
    if isinstance(item, list):
        return [identity(x, literal=literal) for x in item]
    if not isinstance(item, dict):
        return item
    schema = item.get("$schema")
    if schema == "librsi.map/v1":
        return {k: identity(v, literal=True) for k, v in item["items"].items()}
    if literal or schema != "librsi.record/v1":
        return {k: identity(v, literal=literal) for k, v in item.items()}
    kind = item["record_type"]
    data = identity(item["data"])
    for key, default in OMIT.get(kind, {}).items():
        if data.get(key) == default:
            data.pop(key, None)
    if data.get("terminal_status") == "completed":
        for key in ("terminal_status", "terminal_state", "terminal_result", "terminal_failure"):
            data.pop(key, None)
    for key in ("governance_authority", "governance_requirement", "target_transition_authority"):
        if data.get(key) is None:
            data.pop(key, None)
    require(
        item["schema_version"] == 1
        and digest({"record_type": kind, "schema_version": 1, "data": data}) == item["root"],
        f"invalid {kind} root",
    )
    return {"$schema": "librsi.ref/v1", "record_type": kind, "root": item["root"]}


def unwrap(value):
    if isinstance(value, list):
        return [unwrap(x) for x in value]
    if not isinstance(value, dict):
        return value
    if value.get("$schema") == "librsi.map/v1":
        return unwrap(value["items"])
    return {k: unwrap(v) for k, v in value.items()}


def usage(receipts):
    total = Counter()
    for receipt in receipts:
        require(len(receipt["usage"]) == 1, "unexpected completion count")
        total.update(receipt["usage"][0])
    return dict(total)


def turns(protocol, report, receipts, transcripts):
    require(
        len(transcripts) == len(receipts) == 9 and receipts == report["model_receipts"],
        "incomplete model evidence",
    )
    roles = (
        "ordinary",
        *["meta-inner-formula-proposer"] * 2,
        "meta-instruction-proposer",
        *["meta-inner-formula-proposer"] * 4,
        "post_meta",
    )
    proposals = []
    for i, (row, turn) in enumerate(zip(receipts, transcripts, strict=True)):
        require(
            row == turn["receipt"]
            and row["number"] == i + 1
            and row["role"] == roles[i]
            and row["model"] == protocol["model"]
            and row["reasoning_effort"] == protocol["reasoning_effort"]
            and row["cli_version"] == report["model"]["cli_version"]
            and row["tool_items"] == 0
            and row["returncode"] == 0
            and row["provider_cost_usd"] is None,
            "invalid model receipt",
        )
        require(digest(turn["prompt"]) == row["prompt_sha256"], "changed prompt")
        candidates = [r["configuration"] for r in turn["response"]["candidates"]]
        require(
            len(candidates) == protocol["candidates_per_generation"] == 2, "wrong proposal budget"
        )
        proposals.append(candidates)
    for i, turn in enumerate(transcripts):
        instructions = proposals[3][(i - 4) // 2] if 4 <= i < 8 else protocol["base_instructions"]
        require(instructions["instruction"] in turn["prompt"], "instruction not bound to prompt")
    totals = report["effort"]
    require(
        usage(receipts) == totals["model_usage"]
        and totals["model_calls"] == 9
        and totals["provider_cost_usd"] is None,
        "usage mismatch",
    )
    for name, subset in zip(STAGES, (receipts[:1], receipts[1:8], receipts[8:]), strict=True):
        stage = report["stages"][name]
        require(
            len(subset) == stage["model_calls"] and usage(subset) == stage["model_usage"],
            "wrong phase usage",
        )
    require(
        sum(stage["ranked_queries"] for stage in report["stages"].values())
        == totals["adaptation_ranked_queries"]
        == totals["total_ranked_queries"] - 8 * SPLITS["test"],
        "wrong execution totals",
    )
    return proposals


def score_rows(scores, expected):
    """Recover reciprocal-rank credits and reject contradictory first-relevant labels."""
    judgments = {}
    vectors = {}
    allowed = {0.0: Fraction(), **{1 / n: Fraction(1, n) for n in range(1, 6)}}
    require(
        set(scores) == set(SYSTEMS) and len(expected) == len(set(expected)) == 300, "wrong test set"
    )
    for name in SYSTEMS:
        arm = scores[name]
        rows = arm["per_query"]
        require(
            [r["id"] for r in rows] == expected and arm["queries"] == len(rows),
            "test order changed",
        )
        values = []
        for row in rows:
            ranking = row["ranking"]
            raw = row["reciprocal_rank"]
            require(
                len(ranking) == len(set(ranking)) == 5 and type(raw) is float and raw in allowed,
                "invalid ranking or reciprocal credit",
            )
            credit = allowed[raw]
            for j, doc in enumerate(ranking, 1):
                relevant = credit > 0 and j == credit.denominator
                key = (row["id"], doc)
                require(judgments.setdefault(key, relevant) == relevant, "contradictory judgments")
                if relevant:
                    break
            values.append(credit)
        require(
            close(float(sum(values) / len(values)), arm["mrr_at_5"])
            and values.count(1) == arm["top_1"],
            "wrong test score",
        )
        vectors[name] = values
    return vectors


def comparison(vectors, left, right):
    def summarize(a, b):
        d = [x - y for x, y in zip(a, b, strict=True)]
        return dict(
            queries=len(d),
            delta=float(sum(d) / len(d)),
            wins=sum(x > 0 for x in d),
            ties=d.count(0),
            losses=sum(x < 0 for x in d),
        )

    a, b = vectors[left], vectors[right]
    return dict(
        left=left,
        right=right,
        **summarize(a, b),
        groups=[
            dict(group=1 + i // 75, **summarize(a[i : i + 75], b[i : i + 75]))
            for i in range(0, 300, 75)
        ],
    )


def native_test(name, tests, stage, scores):
    identity(tests)
    require(len(tests) == 4, "missing native test batch")
    for i, record in enumerate(tests):
        data = record["data"]
        actual = unwrap(data["value"])
        batch = actual["case"]["data"]["value"]
        section = slice(75 * i, 75 * i + 75)
        rows = scores[name]["per_query"][section]
        output = actual["output"]
        require(
            data["valid"]
            and data["target_snapshot"]["root"] == stage["strategy_root"]
            and batch["case_id"] == actual["task_id"] == f"final-test-{i}"
            and batch["payload"]["queries"] == [r["id"] for r in rows]
            and output["query_count"] == 75,
            "incorrect test strategy or assignment",
        )
        require(
            digest(dict(configuration=stage["configuration"], queries=rows))
            == output["ranking_digest"],
            "ranking digest mismatch",
        )
        score = fmean(r["reciprocal_rank"] for r in rows)
        reference = fmean(r["reciprocal_rank"] for r in scores["baseline"]["per_query"][section])
        require(
            close(output["mrr_at_5"], score)
            and close(reference, output["reference_mrr_at_5"])
            and close(actual["value"], score - reference),
            "wrong native batch score",
        )


def branches(investigation, proposals, cases):
    checked = []
    require(len(investigation["branches"]) == 2, "missing proposal branch")
    for branch, candidate in zip(investigation["branches"], proposals, strict=True):
        branch = branch["data"]
        actual = unwrap(branch["hypothesis"]["data"]["causal_model"])["configuration"]
        require(actual == candidate, "model response does not match native hypothesis")
        readings = [unwrap(r["data"]["data"]) for r in branch["evidence"]]
        values = {r["case"]: r["candidate"] for r in readings}
        require(
            len(values) == len(readings) == cases and all(r["baseline"] == 0 for r in readings),
            "missing paired training data",
        )
        checked.append((branch, [values[f"train-{i}"] for i in range(cases)]))
    return checked


def panel(label, assessment, stage, minimum):
    """Recompute the archived one-standard-error decision margin."""
    data = assessment["data"]
    batch = data["batch"]["data"]
    require(
        batch["candidate"]["data"]["snapshot"]["root"] == stage["strategy_root"]
        and data["disposition"] == "accepted"
        and data["valid_trials"] == 8
        and data["invalid_trials"] == 0
        and data["risk_policy"]["data"]["confidence_multiplier"] == 1,
        "wrong evaluation",
    )
    values = []
    for i, trial in enumerate(batch["results"]):
        row = trial["data"]
        role = row["trial"]["data"]["role"]
        score = row["measurements"][0]["data"]["value"]
        task = row["observations"][0]["data"]
        require(
            task["valid"] and row["disposition"] == "valid" and score == task["value"],
            "disconnected native measurement",
        )
        if i < 4:
            require(role == "baseline" and score == 0, "invalid reference")
        else:
            require(
                role == "candidate" and task["target_snapshot"]["root"] == stage["strategy_root"],
                "wrong trial strategy",
            )
            values.append(score)
    criterion = data["criteria"][0]["data"]
    interval = criterion["favorable_effect"]["data"]
    require(
        len(values) == interval["sample_count"] == 4
        and criterion["disposition"] == "passed"
        and interval["lower"] >= minimum,
        "failed assessment",
    )
    mean = fmean(values)
    margin = stdev(values) / 2
    require(
        close(mean, interval["estimate"])
        and close(mean - margin, interval["lower"])
        and close(mean + margin, interval["upper"]),
        "incorrect native interval",
    )
    return dict(label=label, queries=60, delta=mean, lower=mean - margin, upper=mean + margin)


def ordinary(records, stage, responses, minimum):
    native = records["native_result"]["data"]
    approval = native["application"]["data"]["verification"]["data"]
    require(
        stage["adopted"]
        and stage["disposition"] == native["disposition"] == approval["disposition"] == "verified"
        and approval["observed_snapshot"]["root"]
        == native["authoritative_snapshot"]["root"]
        == stage["strategy_root"],
        "unverified formula",
    )
    iteration = native["request"]["data"]["improvement"]["data"]["iterations"][0]["data"]
    results = branches(iteration["proposal"]["data"]["investigation"]["data"], responses, 4)
    require(stage["configuration"] in responses, "formula missing from transcript")
    governance = native["governance"]["data"]
    require(
        governance["disposition"]
        == governance["independent_review"]["data"]["disposition"]
        == "accepted",
        "missing deterministic review",
    )
    panels = [
        panel("Training", iteration["selection"]["data"]["assessments"][0], stage, minimum),
        panel("Shadow", governance["forward_shadow"]["data"]["assessment"], stage, minimum),
        panel("Verification", approval["assessment"], stage, minimum),
    ]
    candidates = [
        dict(
            formula=response["formula"],
            training_delta=fmean(values),
            training_lower=fmean(values) - stdev(values) / 2,
            selected=response == stage["configuration"],
        )
        for response, (_, values) in zip(responses, results, strict=True)
    ]
    # The preselection table was not archived. Reconstruct it using the
    # four branch deltas and the selection policy of the measured revision.
    strongest = max(candidates, key=lambda row: row["training_lower"])
    require(
        strongest["selected"] and close(strongest["training_lower"], panels[0]["lower"]),
        "selected formula or ranking disagrees with replay",
    )
    return candidates, panels


def meta(records, stage, proposals, protocol):
    native = records["native_result"]["data"]
    require(
        not stage["adopted"]
        and stage["disposition"] == "no-supported-revision"
        and stage["configuration"] == protocol["base_instructions"]
        and native["disposition"] == "exhausted"
        and native["stop_reason"] == "experiment-budget",
        "invalid instruction outcome",
    )
    original = []
    require(len(records["feedback"]) == 2, "missing meta task")
    for i, item in enumerate(records["feedback"]):
        feedback = unwrap(item["data"]["value"])
        case = feedback["case"]["data"]["value"]["payload"]
        split = protocol["splits"]["meta_train"][i * 100 : i * 100 + 100]
        output = feedback["output"]["measurement"]
        require(
            case["tuning"] == split[:50]
            and case["scoring"] == split[50:]
            and output["sample_key"]
            == digest(dict(configuration=stage["configuration"], tuning=split[:50]))
            and output == feedback["output"]["reference"]
            and output["candidate_formulas"] == [protocol["base_formula"], *proposals[i + 1]],
            "wrong meta sample or split",
        )
        scores = output["tuning_mrr"]
        top = max(range(len(scores)), key=scores.__getitem__)
        winner = top if scores[top] - scores[0] >= protocol["minimum_effect"] else 0
        require(output["selected"] == output["candidate_formulas"][winner], "wrong inner selection")
        original.append(output["scoring_mrr"])
    entries = [dict(label="Original instructions", scores=original, delta=0.0, outcome="retained")]
    labels = (
        "Controlled refinement and a distinct alternative",
        "Competing explanations for errors",
    )
    for label, (branch, values) in zip(labels, branches(native, proposals[3], 2), strict=True):
        measured = [a + b for a, b in zip(original, values, strict=True)]
        entries.append(
            dict(label=label, scores=measured, delta=fmean(values), outcome=branch["status"])
        )
    require(
        [entry["outcome"] for entry in entries] == ["retained", "rejected", "retired"],
        "instruction outcome changed",
    )
    return entries


def stages(files, report, proposals, protocol):
    labels = (
        "Generate a ranking formula",
        "Revise the proposer instructions",
        "Generate again with unchanged instructions",
    )
    rows = []
    for label, name in zip(labels, STAGES, strict=True):
        stage = report["stages"][name]
        evidence = json.loads(files[name + "-evidence"])
        identity(evidence)
        require(
            evidence["strategy"]["root"] == stage["strategy_root"]
            and unwrap(evidence["strategy"]["data"]["state"]) == stage["configuration"]
            and evidence["native_result"]["root"] == stage["native_result_root"]
            and stage["proposer_instructions"] == protocol["base_instructions"],
            "wrong strategy, result or instructions",
        )
        candidates = []
        checks = []
        if name == "meta":
            instructions = meta(evidence, stage, proposals, protocol)
        else:
            candidates, checks = ordinary(
                evidence,
                stage,
                proposals[0 if name == "ordinary" else 8],
                protocol["minimum_effect"],
            )
            native_test(name, json.loads(files[name + "-test-evidence"]), stage, report["scores"])
        rows.append(
            dict(
                id=name,
                label=label,
                adopted=stage["adopted"],
                disposition=stage["disposition"],
                calls=stage["model_calls"],
                input_tokens=stage["model_usage"]["input_tokens"],
                output_tokens=stage["model_usage"]["output_tokens"],
                seconds=stage["wall_seconds"],
                query_executions=stage["ranked_queries"],
                strategy_root=stage["strategy_root"],
                result_root=stage["native_result_root"],
                proposals=candidates,
                checks=checks,
            )
        )
    return rows, instructions


def compile_archive(path=ARCHIVE, *, verify_runtime=False, dataset=None):
    files = archive(path)
    protocol, report, receipts, transcripts = [
        json.loads(files[key])
        for key in ("protocol", "report", "model-receipts", "model-transcripts")
    ]
    inputs(files, protocol, report)
    if verify_runtime:
        runtime(report["provenance"])
    if dataset is not None:
        official_labels(dataset, report)
    proposals = turns(protocol, report, receipts, transcripts)
    vectors = score_rows(report["scores"], protocol["splits"]["test"])
    phases, instructions = stages(files, report, proposals, protocol)
    systems = []
    labels = (
        "Original term counts",
        "Generated formula",
        "BM25 with title bonus",
        "After the meta attempt",
    )
    sources = (
        "Fixed starting rule in llm_search.py",
        "Model turn 1, first proposal",
        "Fixed comparison in benchmark_llm_search.py",
        "Model turn 9, second proposal",
    )
    for name, label, source in zip(SYSTEMS, labels, sources, strict=True):
        if name == "baseline":
            config = protocol["base_formula"]
        elif name == "fixed_bm25":
            config = report["fixed_control"]
        else:
            config = report["stages"][name]["configuration"]
            require(
                config == proposals[0 if name == "ordinary" else 8][0 if name == "ordinary" else 1],
                "incorrect formula attribution",
            )
        scores = vectors[name]
        systems.append(
            dict(
                id=name,
                label=label,
                formula=config["formula"],
                source=source,
                mrr=float(sum(scores) / len(scores)),
                top1=scores.count(1),
                rank_counts=[scores.count(Fraction(1, i)) for i in range(1, 6)] + [scores.count(0)],
            )
        )
    effort = report["effort"]
    tokens = effort["model_usage"]
    model = dict(
        name=protocol["model"],
        provider=receipts[0]["provider"],
        reasoning=protocol["reasoning_effort"],
        calls=len(receipts),
        input_tokens=tokens["input_tokens"],
        output_tokens=tokens["output_tokens"],
        reasoning_tokens=tokens["reasoning_output_tokens"],
        provider_cost_usd=effort["provider_cost_usd"],
        query_executions=effort["total_ranked_queries"],
        seconds=effort["total_wall_seconds"],
    )
    provenance = report["provenance"]
    return dict(
        schema="librsi.observatory.retrieval/v1",
        title="Improve a scientific search engine",
        summary=(
            f"A model proposed ranking formulas from training feedback. The winning formula put "
            f"relevant evidence first for {vectors['ordinary'].count(1)} of {SPLITS['test']} queries. "
            "Neither revision to the model’s instructions qualified."
        ),
        date=report["created_at_utc"][:10],
        queries=SPLITS["test"],
        documents=report["documents"],
        metric="MRR@5 averages the reciprocal of the first relevant rank. First place earns 1, second earns ½, and a miss in the first five earns 0. A paired win means a higher score on the same query.",
        group_note="Four consecutive batches of 75 in the official test order. These descriptive groups share a corpus, a model run and a selection decision.",
        systems=systems,
        comparisons=[comparison(vectors, *pair) for pair in PAIRS],
        stages=phases,
        meta=instructions,
        model=model,
        guidance=[
            dict(
                label="What was fixed",
                text="The host supplied SciFact relevance judgments, an arithmetic grammar, a two-proposal budget and fixed review rules. The original rule counts matches. The separate control adds a title bonus to BM25.",
            ),
            dict(
                label="What the model supplied",
                text="The model saw training scores and eight diagnostic examples, then wrote two formulas. The winning expression is BM25 up to a constant factor. The model generated it without selecting from a menu.",
            ),
            dict(
                label="How to read the formula",
                text="The ranker sums contributions from query terms. tf counts matches in the title and abstract, while title_tf counts title matches alone. idf favors rarer terms. length divides document length by the corpus mean. Repeated matches contribute progressively less.",
            ),
            dict(
                label="How libRSI decided",
                text="The loop ranked proposals by mean training gain minus one standard error across four batches. This rewarded consistency. The chosen formula passed separate shadow and verification checks. Retrieval and review used no model calls. Test scores came after selection.",
            ),
            dict(
                label="Why the instructions stayed the same",
                text="Two replacement instructions each generated formulas on two tasks. Each task used 50 queries to select a formula and 50 more to score it. Neither revision advanced. The last pass sampled new formulas under the original instructions.",
            ),
            dict(
                label="What the costs cover",
                text="Two model turns generated the main formulas. One proposed new instructions. Six tested instructions by generating more formulas. The separate authentication check is excluded. Reasoning tokens are part of output tokens. The provider did not report billed cost.",
            ),
        ],
        limitations=[
            "One recorded run on one public corpus. The model alias does not identify immutable weights.",
            "This archive checks recorded rankings and reciprocal credits. The corpus and complete relevance labels are unavailable for an independent reranking.",
            "The final sample used unchanged instructions. Its score difference cannot establish a benefit from recursive improvement.",
        ],
        source=dict(
            revision=PUBLICATION,
            manifest_sha256=PIN,
            report_sha256=sha(files["report"]),
            archive_sha256=report["archive_sha256"],
            runtime_sha256=provenance["runtime_python_sha256"],
            runtime_revision=provenance["checkout_revision"],
            protocol_sha256=sha(files["protocol"]),
            transcripts_sha256=sha((path / "model-transcripts.json.gz").read_bytes()),
            transcripts_uncompressed_sha256=sha(files["model-transcripts"]),
        ),
    )


def render(product):
    return (json.dumps(product, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="Fail on a missing or stale projection")
    cli.add_argument(
        "--verify-runtime",
        action="store_true",
        help="Hash the archived runtime from local Git history",
    )
    cli.add_argument(
        "--dataset", type=Path, help="Cross-check a local, hash-pinned BEIR SciFact ZIP"
    )
    args = cli.parse_args()
    content = render(compile_archive(verify_runtime=args.verify_runtime, dataset=args.dataset))
    if args.check:
        require(content == OUTPUT.read_bytes(), "stale retrieval projection")
    else:
        OUTPUT.write_bytes(content)
    print(OUTPUT.relative_to(ROOT), sha(content))
