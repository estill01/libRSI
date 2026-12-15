"""Tune durable checkpoint spacing on offline telemetry logs with replay after faults."""

from __future__ import annotations

import json
import random
import sqlite3
from collections.abc import Mapping, Sequence
from contextlib import closing
from typing import TYPE_CHECKING, Any

from librsi.autonomous import Objective
from librsi.identity import canonical_json, digest

if TYPE_CHECKING:
    from librsi.tuning import Case

type Row = dict[str, Any]
STUDY = "checkpoint-batching-v1"
BATCHES = (1, 4, 8, 16, 32, 64)
HORIZONS = (1, 2048)
OBJECTIVE = Objective(minimize="work", constraints=("errors <= 0", "peak_uncommitted <= 32"))


def _bytes(text: str) -> int:
    return len(text.encode("utf-8"))


def process(value: Mapping[str, Any], *, batch: int = 1) -> Row:
    """Fold JSON Lines, losing all uncommitted state on each injected interruption."""
    if type(batch) is not int or batch < 1:
        raise ValueError("provide a positive checkpoint interval")
    lines = value["lines"]
    faults = set(value["faults"])
    if len(faults) != len(value["faults"]) or any(
        type(i) is not int or not 1 <= i <= len(lines) for i in faults
    ):
        raise ValueError("use unique one-based fault offsets within the log")
    totals: dict[str, list[int]] = {}
    cursor = committed = peak = reads = restores = attempts = 0
    saved = canonical_json([0, totals])
    writes = _bytes(saved)
    while cursor < len(lines):
        line = lines[cursor]
        reads += _bytes(line)
        attempts += 1
        meter, delta = json.loads(line)
        if not isinstance(meter, str) or type(delta) is not int:
            raise ValueError("expected a meter name and signed integer reading")
        count, total, low, high = totals.get(meter, [0, 0, delta, delta])
        totals[meter] = [count + 1, total + delta, min(low, delta), max(high, delta)]
        cursor += 1
        peak = max(peak, cursor - committed)
        if cursor in faults:
            # The external fault injector fires once per offset, even if a
            # later failure forces the same part of the log to be read again.
            faults.remove(cursor)
            restores += _bytes(saved)
            cursor, totals = json.loads(saved)
            continue
        if cursor - committed == batch or cursor == len(lines):
            saved = canonical_json([cursor, totals])
            writes += _bytes(saved)
            committed = cursor
    return dict(
        batch=batch,
        checkpoint=saved,
        peak_uncommitted=peak,
        replayed_rows=attempts - len(lines),
        reads=reads,
        writes=writes,
        restores=restores,
        work=reads + writes + restores,
    )


def oracle(lines: Sequence[str]) -> list[Any]:
    """A whole-log SQL reference without checkpointing or recovery logic."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE events (meter TEXT, delta INTEGER)")
        db.executemany("INSERT INTO events VALUES (?, ?)", (json.loads(line) for line in lines))
        rows = db.execute(
            "SELECT meter, count(*), sum(delta), min(delta), max(delta) FROM events GROUP BY meter"
        )
        return [len(lines), {meter: fields for meter, *fields in rows}]


def score(output: Row, case: Case) -> dict[str, float]:
    expected = oracle(case.value["lines"])
    return dict(
        work=output["work"],
        peak_uncommitted=output["peak_uncommitted"],
        errors=int(output["checkpoint"] != canonical_json(expected)),
    )


def _case(study: str, split: str, index: int) -> Case:
    from librsi.tuning import Case

    group = digest([study, split, index])
    generator = random.Random(int(group, 16))
    size = generator.randint(128, 192)
    meters = [f"{group[:8]}-{i:02}" for i in range(generator.randint(6, 12))]
    lines = [
        canonical_json([generator.choice(meters), generator.randint(-500, 500)]) + "\n"
        for _ in range(size)
    ]
    if split == "interruptions":
        faults = []
        position = generator.randint(3, 9)
        while position <= size:
            faults.append(position)
            position += generator.randint(3, 9)
    else:
        faults = sorted(generator.sample(range(1, size + 1), generator.randint(1, 3)))
    return Case({"lines": lines, "faults": faults}, group=group)


def _receipt(output: Row, case: Case) -> Row:
    metrics = score(output, case)
    checkpoint = output["checkpoint"]
    return dict(
        group=case.group,
        batch=output["batch"],
        checkpoint_root=digest(checkpoint),
        replayed_rows=output["replayed_rows"],
        reads=output["reads"],
        writes=output["writes"],
        restores=output["restores"],
        verification=sum(map(_bytes, case.value["lines"])) + _bytes(checkpoint),
        **metrics,
    )


def _measure(case: Case, batch: int) -> Row:
    runs = {
        key: _receipt(process(case.value, batch=size), case)
        for key, size in (("default", 1), ("fixed", 8), ("selected", batch))
    }
    local = min(runs["default"]["work"], runs["fixed"]["work"])
    return dict(
        group=case.group,
        input_root=digest(case.value),
        faults=len(case.value["faults"]),
        runs=runs,
        saved=local - runs["selected"]["work"],
        valid=all(not OBJECTIVE.violations(run) for run in runs.values()),
    )


def _report(rows: list[Row], *, seed: str, setup: int, qualified: bool) -> Row:
    """Resample complete, independent tenants. Both use horizons share one interval."""
    gains = [row["saved"] for row in rows]
    n = len(gains)
    if n < 2 or len({row["group"] for row in rows}) != n:
        raise ValueError("use distinct measurement families")
    generator = random.Random(int(seed, 16))
    samples = sorted(sum(generator.choices(gains, k=n)) for _ in range(4000))
    # Central 97.5% per population, with two prespecified populations.
    lower, upper = samples[49], samples[-50]
    valid = all(row["valid"] for row in rows)
    horizons = []
    for count in HORIZONS:
        use = qualified and valid and count * lower > n * setup
        horizons.append(
            dict(
                streams=count,
                net=count * sum(gains) / n - setup,
                lower=count * lower / n - setup,
                upper=count * upper / n - setup,
                decision="consider" if use else "hold",
            )
        )
    return dict(
        families=rows,
        valid=valid,
        losses=sum(x < 0 for x in gains),
        ties=gains.count(0),
        wins=sum(x > 0 for x in gains),
        mean_saved=sum(gains) / n,
        horizons=horizons,
    )


def _study(study: str, training: int, measurement: int) -> Row:
    from librsi.tuning import tune

    seen: set[str] = set()
    materialization = 0

    def cohort(split: str, n: int) -> list[Case]:
        nonlocal materialization
        families = [_case(study, split, index) for index in range(n)]
        for case in families:
            if not case.group or case.group[:8] in seen or digest(case.value) in seen:
                raise ValueError("repeated tenant or trace across partitions")
            seen.update((case.group[:8], digest(case.value)))
            materialization += _bytes(canonical_json(case.value))
        return families

    development = cohort("development", training)
    qualification = cohort("qualification", training)
    roles = {
        case.group: split
        for split, cases in (("development", development), ("qualification", qualification))
        for case in cases
    }
    attempts: list[Row] = []

    def measure(output: Row, case: Case) -> dict[str, float]:
        bill = _receipt(output, case)
        attempts.append(dict(stage=roles[case.group], input_root=digest(case.value), **bill))
        return {name: bill[name] for name in ("work", "peak_uncommitted", "errors")}

    recommendation = tune(
        process,
        development,
        qualification=qualification,
        name=study,
        space={"batch": list(BATCHES)},
        objective=OBJECTIVE,
        measure=measure,
        trials=len(BATCHES) - 1,
        search="grid",
    )
    resource = recommendation.result.resource_usage
    if len(attempts) != resource["compute_units"]:
        raise ValueError("an evaluation is missing from the investigation bill")
    config = recommendation.config
    batch = 1 if config is None else config["batch"]
    if config is not None:
        expected = {(c.group, b) for c in development for b in BATCHES}
        expected.update((c.group, b) for c in qualification for b in (1, batch))
        if (
            batch not in BATCHES[1:]
            or resource["evaluations"] != len(BATCHES) + 2
            or len(attempts) != len(expected)
            or {(r["group"], r["batch"]) for r in attempts} != expected
        ):
            raise ValueError("incomplete or repeated investigation panel")
    install = 0 if config is None else 2 * _bytes(canonical_json(config))

    # These tenants and their outcomes never enter search or qualification.
    panels = {
        split: [_measure(case, batch) for case in cohort(split, measurement)]
        for split in ("ordinary", "interruptions")
    }
    audit = [run for rows in panels.values() for row in rows for run in row["runs"].values()]
    payments = dict(
        inputs=materialization,
        investigation=sum(r["work"] for r in attempts),
        investigation_checks=sum(r["verification"] for r in attempts),
        install=install,
        measurement=sum(r["work"] for r in audit),
        measurement_checks=sum(r["verification"] for r in audit),
    )
    setup = sum(payments.values())
    qualified = (
        config is not None
        and all(r["errors"] == 0 for r in attempts)
        and all(not OBJECTIVE.violations(r) for r in attempts if r["batch"] == batch)
    )
    return dict(
        study=study,
        trials=len(BATCHES) - 1,
        evaluations=resource["evaluations"],
        disposition=recommendation.result.disposition,
        selected=batch if config else None,
        qualified=qualified,
        attempts=attempts,
        payments=payments,
        setup=setup,
        populations={
            split: _report(
                rows, seed=digest([study, "bootstrap", split]), setup=setup, qualified=qualified
            )
            for split, rows in panels.items()
        },
    )


def execute() -> Row:
    return _study(STUDY, training=6, measurement=24)


if __name__ == "__main__":
    print(json.dumps(execute(), indent=2, sort_keys=True))
