"""Build the offline decision report from the release kit and the implementation archive."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="Implementation root with docs/benchmarks/discovery"
    )
    parser.add_argument("output", type=Path, help="New HTML output")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    files = {}

    def load(p):
        raw = p.read_bytes()
        files[p.name if p.parent == here else str(p.relative_to(args.source))] = hashlib.sha256(
            raw
        ).hexdigest()
        return json.loads(raw)

    study = load(args.source / "docs/benchmarks/discovery/summary.json")
    regression = load(args.source / "docs/implementation/discovery-regression/summary.json")
    compare = load(args.source / "docs/implementation/discovery-regression-comparison.json")
    assert study["release"] == compare["previous"] and regression["release"] == compare["current"]
    assert len(compare["changes"]) == 18 and not compare["regressions"]
    assert sum(r["delta"] < 0 for r in compare["changes"].values()) == 4
    for version, seconds in ((study, 30.282), (regression, 34.458)):
        arms = [arm for d in version["domains"].values() for arm in d["invoices"].values()]
        assert len(arms) == 49 and round(sum(a["total_seconds"] for a in arms), 3) == seconds
        assert version["domains"]["self"]["invoices"]["learner"]["declined"]
    actual = {
        k: load(here / ("installed-" + k + ".json"))
        for k in ("support", "project", "math", "learning")
    }
    assert study["complete"] and study["field"] == "not-run" and study["scope"] == "registered"
    assert sum(d["attempts"] for d in study["domains"].values()) == 9987
    metrics = {
        "retrieval": ("Retrieval", "Binary nDCG at 10"),
        "llm": ("Local completion", "Exact call and successful compile"),
        "math": ("Kernels", "Vector latency score"),
        "software": ("Software", "Warm normalization speed score"),
        "operations": ("Scheduling", "Lower bound ÷ feasible makespan"),
        "ml": ("Prediction", "1 minus half squared probability error"),
        "self": ("Research", "Verified quality on digit streams"),
    }
    panels = {}
    counts = Counter()
    for phase in ("qualification", "replication"):
        rows = []
        for key, (label, metric) in metrics.items():
            samples = study["domains"][key]["panels"][phase]
            for group in ("stable", "novel", "reversal") if key == "self" else ("all",):
                sample = samples[group]
                title = label if group == "all" else label + " · " + group
                row = dict(title=title, metric=metric, n=sample["n"], target=sample["target"])
                counts[sample["primary"]["outcome"]] += 1
                for mode, arm in (("primary", sample["control"]), ("adaptive", "adaptive")):
                    trial = sample["comparisons"][arm]
                    if mode == "primary":
                        assert trial["effect"] == sample["primary"]
                    alt, control = [sample["arms"][k] for k in (sample["target"], arm)]
                    assert (
                        abs((alt["quality"] - control["quality"]) - trial["effect"]["mean"]) < 1e-10
                    )
                    for horizon in ("1", "32", "512"):
                        assert (
                            abs(
                                alt["net"][horizon]
                                - control["net"][horizon]
                                - trial["net"][horizon]["mean"]
                            )
                            < 1e-10
                        )
                    row[mode] = dict(
                        arm=arm,
                        effect=trial["effect"],
                        net=trial["net"],
                        scores=[alt["quality"], control["quality"]],
                        hits=[alt["hit_count"], control["hit_count"]],
                        setup=trial["setup_delta_seconds"],
                    )
                rows.append(row)
        assert len(rows) == 9
        panels[phase] = rows
    assert counts == {"benefit": 4, "practical equivalence": 6, "insufficient evidence": 8}
    s = actual["support"]
    base = s["audit"]["accuracy"]["baseline"]
    current = base
    total = 0
    line = [dict(method="Original system", score=base, best=base, price=0, verified=False)]
    for attempt in s["attempts"]:
        total += attempt["cost"]
        score = round(base + attempt["gain"], 8)
        if attempt["qualified"]:
            current = max(current, score)
        line.append(
            dict(
                method=attempt["method"],
                score=score,
                best=current,
                price=total,
                verified=attempt["qualified"],
            )
        )
    assert len(line) == 21 and line[8]["price"] == s["milestone"]["cost"] == 18
    assert (
        line[7]["best"] == base and line[8]["best"] == 0.88 and line[9]["best"] == current == 0.90
    )
    assert line[9]["price"] == 22 and s["audit"]["accuracy"]["candidate"] == current
    assert (
        total + s["invoice"]["by_stage"]["audit"]["dollars"]
        == s["invoice"]["spent"]["dollars"]
        == 67
    )
    for key, val in {"behavior": 1.0, "operating_cost": 0.01, "p95_latency": 23.0}.items():
        assert s["audit"][key]["candidate"] == s["audit"][key]["baseline"] == val
    assert s["publication"]["withdrawn"]["status"] == "rolled_back" and s["continuation"][
        "spent"
    ] == {"dollars": 72}
    assert (
        s["decline"] == "cancelled"
        and s["reason"] == "diminishing_returns"
        and s["active"] == s["original"]
    )
    assert s["recommended"]["index"] == "expanded" and s["recommended"]["reason"] == "context"
    assert not s["analysis"]["next"][0]["authorized"] and s["analysis"]["next"][0]["cost"] == {
        "dollars": 5.0
    }
    assert s["analysis"]["ceilings"]["forecast"]["ceiling"] is None
    forecast = s["analysis"]["ceilings"]["forecast"]
    assert (
        forecast["status"] == "estimated" and forecast["increment"] == 4 and forecast["lower"] == 0
    )
    assert round(100 * forecast["gain"], 2) == 0.20 and round(100 * forecast["upper"], 2) == 0.76
    p = actual["project"]
    assert (
        p["baseline"] == 81.6 and p["recommended"] == 23 and p["rollback"]["status"] == "restored"
    )
    m = actual["math"]["audit"]
    assert (
        m["matched"] == m["eligible"] == 20
        and m["fallbacks"] == 1
        and (m["direct_units"], m["routed_units"]) == (97.8, 73.05)
    )
    a = actual["learning"]
    assert a["accounting"]["total"] == 1829 and a["reversal"]["transfer"]["status"] == "rejected"
    assert (
        a["fresh"]["transfer"]["status"] == "supported"
        and a["initial"]["transfer"]["status"] == "supported"
    )
    review = dict(
        panels=panels,
        line=line,
        files=files,
        revision=study["release"],
        candidate=regression["release"],
    )
    encoded = json.dumps(review, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )
    template = (here / "template.html").read_text(encoding="utf-8")
    assert template.count("REPORT_DATA") == 1
    with args.output.open("x", encoding="utf-8", newline="\n") as file:
        file.write(template.replace("REPORT_DATA", encoded))
    print(args.output, hashlib.sha256(args.output.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
