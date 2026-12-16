"""Recover every decision, charge, receipt and paired contrast without importing libRSI."""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent

PINS = {
    "design-v1.json": "91fac6abdbb034d11d421eddcef9f84c122da8bd7da0d6830a24e3c73c1c39ca",
    "protocol.md": "76eb85fad5927d4dcd3ee165ff7851e89f99168867d11d3346b18dfb304ac689",
    "model-v1.json": "74d31402673e25e7c1935c746f716aa3068cb6cb8fe4162f3a8f1926c4b3b663",
}


SCHEMA = "intelligence.selection.v1"


def encode(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def root(value: object) -> str:
    return sha256(encode(value)).hexdigest()


def document(design: dict, row: dict, host: dict, ranking: list[str]) -> dict:
    """Recover the proposed menu, including unselected quotes and the reason for stopping."""
    estimates = {}
    for name, quote in row["quotes"].items():
        source = design["routes"][name]
        width = quote["width"]
        delay = source["seconds"] * design["delay_price"]
        offer = dict(
            name=name,
            kind=source["kind"],
            sources=[f"metered/{name}/v1"],
            benefit=quote["benefit"],
            cost=source["fee"],
            verification=design["verification_cost"],
            implementation=host["setup"] + design["overhead"] * design["uses"],
            uncertainty=width,
            delay=source["seconds"],
            risk=0,
            blocked=[s for s in quote["reasons"] if s == "disclosure"],
        )
        estimates[name] = dict(
            offer=offer,
            offer_root=root(offer),
            evidence=None,
            total=float(quote["cash"]),
            delay_cost=float(delay),
            benefit=float(quote["benefit"] - width),
            net=float(quote["net"]),
            eligible=not quote["reasons"],
            reasons=quote["reasons"],
        )
    winner = ranking[0] if ranking else None
    plan = dict(
        schema=SCHEMA,
        choice=winner,
        default=winner,
        ranking=[*ranking, "stop"],
        reason=row["reason"],
        estimates=estimates,
        context=host,
        available=design["cash_limit"],
        delay_price=design["delay_price"],
        margin=0,
        max_delay=None,
        policy={"status": "unconfigured", "changed": False},
    )
    if row["training"] is not None:
        plan["binding"] = row["training"]
    return plan


def episode(row: dict, plan: dict) -> str:
    """Independent commitment to one observed, fixed-arm development pair."""
    name = row["arm"]
    key = row["task"] + "/" + name
    quote = plan["estimates"][name]
    method = quote["offer"]
    params = {k: method[k] for k in ("kind", "sources", "risk", "delay", "uncertainty")}
    menu = root([{name: params}, plan["delay_price"], 0, None])
    regime = root(plan["context"])
    signal = dict(kind=root([method["kind"], method["sources"]]), gain=quote["net"], width=0)
    seal = root(
        dict(
            schema=1,
            checkpoint=root([key, 0]),
            family=SCHEMA,
            regime=regime,
            horizon=1,
            chosen=name,
            predictions={name: signal},
        )
    )
    pair = dict(
        run_id=key,
        step=0,
        family=SCHEMA,
        stage="generation",
        features=dict(menu=menu, protocol=SCHEMA, regime=regime),
        alternatives={name: quote["total"], "stop": 0.0},
        choice=name,
        reward=float(row["gross"] - row["delay_cost"]),
        cost=float(row["cash"]),
        status="observed",
        probability=None,
        delay=0,
        failure=None,
        lineage=[row["task"]],
        source="development",
        uncertainty=0.0,
        observation=dict(
            before=0,
            after=row["gross"],
            elapsed=row["seconds"],
            late=False,
            overrun=False,
            offer=quote["offer_root"],
            selection=root(plan),
            forecast=seal,
        ),
        usage={},
        reason=plan["reason"],
        components=method["sources"],
        proxy=None,
        direct=None,
    )
    return root(["research.episode.v1", pair])


def inputs() -> dict:
    for name, expected in PINS.items():
        if sha256((HERE / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Changed frozen input {name}")
    design = json.loads((HERE / "design-v1.json").read_bytes())
    model = json.loads((HERE / "model-v1.json").read_bytes())
    if model["source"] != "predeclared-stand-in" or model["forwarded"] != design["fallback_model"]:
        raise ValueError("Wrong proposal basis")
    return design


def appraise(d: dict, host: dict, arm: str, past: dict) -> tuple[dict, list[str], str]:
    bids = {}
    candidates = []
    reason = "no_eligible_offer"
    for name, route in d["routes"].items():
        if arm not in (name, "automatic"):
            continue
        fixed = host["setup"] + d["verification_cost"] + route["fee"]
        price = fixed + d["overhead"] * d["uses"]
        limit = (host["direct"] - (3 * 1000 + 12 * d["cutoffs"][0])) * d["uses"]
        value, width = limit, 0
        if arm == "automatic":
            gains = sorted(past[host["hint"], name])
            if len(gains) != 4:
                raise ValueError("Expected four separate development families")
            value = min(limit, int(Fraction(sum(gains), 4)) - d["uses"] * (12000 - host["direct"]))
            width = int(Fraction(gains[-1] - gains[0], 4))
        net = value - width - price - route["seconds"] * d["delay_price"]
        reasons = []
        if name in {"delegate", "model"} and not host["share"]:
            reasons.append("disclosure")
        if price > d["cash_limit"]:
            reasons.append("cap:dollars")
        if net <= 0:
            if not reasons:
                reason = "low_value"
            reasons.append("low_value")
        if not reasons:
            candidates.append((-net, price, route["seconds"], name != "local", name))
        bids[name] = dict(benefit=value, width=width, cash=price, net=net, reasons=reasons)
    ranked = [item[-1] for item in sorted(candidates)]
    return bids, ranked, "expected_net_benefit" if ranked else reason


def score(d: dict, host: dict, name: str, key: str, center: int) -> dict:
    """Derive search choices from the minimum feasible correction, using independent panels."""

    def misses(panel: str, n: int) -> list[int]:
        messages = ["/".join((d["seed"], key, panel, str(j))) for j in range(n)]
        return [center - 20 + int(sha256(s.encode()).hexdigest()[:2], 16) % 41 for s in messages]

    hint = host["hint"]
    tolerate = 1000 - d["floor"]
    samples = misses("probe", {"delegate": 8, "local": 1}.get(name, 0))
    menu = d["cutoffs"]
    actions = 0
    cutoff = None
    if name in ("local", "delegate", "compute"):
        required = max(samples, default=hint + 10) - tolerate
        actions = sum(k < required for k in menu)
        if actions < len(menu):
            cutoff = menu[actions]
            actions += 1
        elif name == "local":
            cutoff = menu[-1]
        if name == "delegate":
            actions = len(menu) * 8
    elif name == "model":
        cutoff = d["fallback_model"][d["hints"].index(hint)]
        actions = 1
    elif name == "retrieve":
        # The original eight-batch product forwards 600. Check its nominal premise.
        cutoff = 600 if hint <= 600 + tolerate else None
        actions = 1
    source = d["routes"].get(name, {"fee": 0, "seconds": 0})
    delay = source["seconds"] * d["delay_price"]
    fee = source["fee"]
    setup = cost = horizon = gross = 0
    before, after = [], []
    status = "stop" if name == "stop" else "withheld"
    if cutoff is not None:
        cost = d["verification_cost"]
        before = [min(1000, 1000 + cutoff - v) for v in misses("verify", d["verification_batches"])]
        change = host["setup"] + d["overhead"] * d["uses"]
        savings = d["uses"] * (host["direct"] - 3000 - 12 * cutoff)
        if any(n < d["floor"] for n in before):
            status = "quality_veto"
        elif savings - change <= cost + fee + delay:
            status = "cost_veto"
        else:
            setup = change
            horizon = d["uses"]
            after = [min(1000, 1000 + cutoff - v) for v in misses("outcome", d["outcome_batches"])]
            status = "breach" if any(n < d["floor"] for n in after) else "saved"
            gross = -d["breach_loss"] if status == "breach" else savings
    cash = fee + cost + setup
    return dict(
        choice=name,
        cutoff=cutoff,
        probes=samples,
        evaluations=actions,
        verify=before,
        outcome=after,
        status=status,
        seconds=source["seconds"],
        fee=fee,
        verification=cost,
        implementation=setup,
        uses=horizon,
        gross=gross,
        cash=cash,
        delay_cost=delay,
        net=gross - cash - delay,
    )


def expected(d: dict) -> list[dict]:
    ledger: list[dict] = []
    trained: dict[tuple[int, str], list[int]] = defaultdict(list)
    binding = None
    for window in ("development", "assessment", "later"):
        fit = window == "development"
        if window == "assessment":
            binding = root(sorted(r["episode"] for r in ledger))
        shifts = d["later_shift"] if window == "later" else [0] * d["families"]
        biases = [-23, -5, 5, 14] if fit else d["biases"]
        for hint in d["hints"]:
            for index, bias in enumerate(biases):
                host = dict(
                    hint=hint,
                    direct=10000 if not fit and index in d["volume_rate"] else 12000,
                    share=fit or index not in d["no_disclosure"],
                    setup=d["costly_setup"]
                    if not fit and index in d["high_setup"]
                    else d["ordinary_setup"],
                )
                key = f"{window}/{hint}/{index}"
                for arm in list(d["routes"]) + ([] if fit else ["automatic"]):
                    quotes, order, why = appraise(d, host, arm, trained)
                    name = order[0] if order else "stop"
                    result = score(d, host, name, key, hint + bias + shifts[index])
                    row = dict(
                        task=key,
                        arm=arm,
                        reason=why,
                        quotes=quotes,
                        training=binding if arm == "automatic" else None,
                        **result,
                    )
                    plan = document(d, row, host, order)
                    row["selection"] = root(plan)
                    if fit:
                        row["episode"] = episode(row, plan)
                        trained[hint, arm].append(row["gross"])
                    ledger.append(row)
    return ledger


def verify(raw: bytes, design: dict) -> list[dict]:
    entries = expected(design)
    lines = raw.splitlines(keepends=True)
    if len(lines) != len(entries):
        raise ValueError("Incomplete or duplicated ledger")
    for line, row in zip(lines, entries, strict=True):
        if line != encode(row) + b"\n":
            raise ValueError(f"Ledger disagrees at {row['task']}/{row['arm']}")
    return entries


def paired(d: dict, cases: dict[str, dict[str, int]], training: int) -> dict:
    """Subtract the full learning bill once per replicate. Both windows travel together."""
    rng = random.Random(d["bootstrap"]["seed"])
    groups = [
        [cases[f"{w}/{h}/{i}"] for w in ("assessment", "later")]
        for h in d["hints"]
        for i in range(d["families"])
    ]
    n = len(groups)
    draws = [[rng.randrange(n) for _ in range(n)] for _ in range(d["bootstrap"]["draws"])]
    comparisons = {}

    def per_task(delta: int) -> float:
        return float(round(Fraction(delta, 2 * n), 2))

    for arm in (*d["routes"], "stop"):
        differences = [sum(w["automatic"] - w[arm] for w in pair) for pair in groups]
        total = sum(differences)
        estimates = sorted(sum(differences[j] for j in draw) - training for draw in draws)
        comparisons[arm] = dict(
            total_before_training=total,
            total=total - training,
            mean=per_task(total - training),
            low=per_task(estimates[100]),
            high=per_task(estimates[3899]),
            families_ahead=sum(value * n > training for value in differences),
            families_behind=sum(value * n < training for value in differences),
        )
    return comparisons


def summarize(d: dict, rows: list[dict]) -> dict:
    development = [r for r in rows if "episode" in r]
    protected = [r for r in rows if "episode" not in r]
    costs = (
        "fee",
        "verification",
        "implementation",
        "cash",
        "delay_cost",
        "seconds",
        "evaluations",
        "uses",
    )

    def work(records: list[dict]) -> dict:
        amounts = {k: sum(r[k] for r in records) for k in costs}
        for key in ("probes", "verify", "outcome"):
            amounts[key] = sum(len(r[key]) for r in records)
        return amounts

    training = work(development)
    training["expense"] = training["cash"] + training["delay_cost"]
    training["episodes"] = len(development)
    training["root"] = root(sorted(row["episode"] for row in development))
    cases: dict[str, dict[str, int]] = defaultdict(lambda: {"stop": 0})
    for row in protected:
        cases[row["task"]][row["arm"]] = row["net"]
    results: dict[str, dict] = {}
    for window in ("assessment", "later", "both"):
        results[window] = {}
        for arm in (*d["routes"], "automatic"):
            subset = [
                r
                for r in protected
                if r["arm"] == arm and (window == "both" or r["task"].startswith(window + "/"))
            ]
            charge = training["expense"] if arm == "automatic" else 0
            allocated = Fraction(charge * len(subset), len(cases))
            if allocated.denominator != 1:
                raise ValueError("Nonintegral total")
            before = sum(r["net"] for r in subset)
            net = before - int(allocated)
            best = sum(max(cases[r["task"]].values()) for r in subset)
            results[window][arm] = dict(
                work(subset),
                tasks=len(subset),
                statuses=dict(Counter(r["status"] for r in subset)),
                choices=dict(Counter(r["choice"] for r in subset)),
                gross=sum(r["gross"] for r in subset),
                expense=sum(r["cash"] + r["delay_cost"] for r in subset) + int(allocated),
                before_training=before,
                training=int(allocated),
                net=net,
                missed=best - net,
                losses=sum(r["net"] * len(cases) < charge for r in subset),
            )
    return dict(
        schema="librsi.metered.comparison/v1",
        basis="synthetic",
        provider="predeclared-stand-in",
        currency="microUSD",
        field_effect="unmeasured",
        inputs=PINS,
        ledger_sha256=sha256(b"".join(encode(row) + b"\n" for row in rows)).hexdigest(),
        training=training,
        windows=results,
        automatic_minus=paired(d, cases, training["expense"]),
    )


if __name__ == "__main__":
    config = inputs()
    records = verify((HERE / "ledger-v1.jsonl").read_bytes(), config)
    print(json.dumps(summarize(config, records), indent=2, sort_keys=True))
