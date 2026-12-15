"""AR1. Choose a reusable wire format for independently downloadable source files.

See docs/artifact-application.md. Only the exact public archive is eligible.
No archive member is executed, extracted to the filesystem or included in a report.
"""

from __future__ import annotations

import bz2
import gzip
import hashlib
import io
import json
import lzma
import platform
import subprocess
import tarfile
import zlib
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from typing import Any

from librsi.autonomous import Objective
from librsi.identity import digest
from librsi.tuning import Case, tune

_SOURCE = "f4c27da72e7bfb177953b83902404e85d9128690"
_ROSTER = "98db0ac53183a7694e55dfdf100161953b244083d1908344ef48eb19e6bc5983"
_STAGES = {
    "development": "4017f9c1f17f6a7d3a9b4fc58c0f694282662a28b1df2df8ed96e4335239b2a9",
    "qualification": "cee7b958a795e9d1ef39a1b46abd0dbf39088d7f3e525ed80fdff1c9f0f30248",
    "final": "828cf7d5a34fd4ad83c8a0db9237825699b79fa20cddad019407651a7337b36c",
}
# Each row also contributes its initializer. The other two columns are the
# lower median and largest immediate non-initializer .py files by size and name.
_PACKAGES = (
    ("application", "workflow.py", "records.py"),
    ("autonomous", "maintenance.py", "engine.py"),
    ("capabilities", "records.py", "registry.py"),
    ("cli", "autonomous.py", "main.py"),
    ("comparison", "search.py", "records.py"),
    ("discovery", "_spaces.py", "knowledge.py"),
    ("distributed", "contracts.py", "queue.py"),
    ("exchange", "_database.py", "registry.py"),
    ("experimental", "statistics.py", "design.py"),
    ("facade", "learning_reasoning.py", "client.py"),
    ("improvement", "actions.py", "records.py"),
    ("intake", "grounding.py", "comparison.py"),
    ("intent", "actions.py", "records.py"),
    ("interventions", "actions.py", "records.py"),
    ("investigation", "policy.py", "records.py"),
    ("lifecycle", "components.py", "controller.py"),
    ("protocol", "sqlite.py", "controller.py"),
    ("reasoning", "inference.py", "schemas.py"),
    ("representations", "expressions.py", "procedure.py"),
    ("resources", "allocation.py", "ledger.py"),
    ("runtime", "sqlite.py", "records.py"),
    ("search", "space.py", "engine.py"),
    ("service", "managed.py", "sessions.py"),
    ("sessions", "host.py", "rounds.py"),
    ("symbolic", "verification.py", "algebra.py"),
    ("tuning", "profiling.py", "study.py"),
    ("validation", "actions.py", "workflow.py"),
)
_STRATA = ("init", "median", "largest")
_POLICIES = ("gzip6", "gzip1", "gzip9", "bzip9", "xz0", "xz6", "page")
_CONTROLS = ("gzip6", "gzip9", "xz6")
_MIXES = {"balanced": (1, 1, 1), "init_hot": (10, 1, 1), "largest_hot": (1, 1, 10)}
_PASSES = 3
_OBJECTIVE = Objective(minimize="packet_bytes", minimum_effect=1, constraints=("verified == 1",))
_TIMES = ("encode_ns", "encode_cpu_ns", "receive_ns", "receive_cpu_ns")
type Row = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Source:
    path: str
    stage: str
    stratum: str
    data: bytes = field(repr=False)

    @property
    def group(self) -> str:
        return self.path.split("/")[-2]

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    def identity(self) -> list[Any]:
        blob = hashlib.sha1(f"blob {len(self.data)}\0".encode() + self.data, usedforsecurity=False)
        return [self.path, self.stage, self.stratum, len(self.data), blob.hexdigest()]


def _layout() -> dict[str, tuple[str, str]]:
    return {
        f"src/librsi/{package}/{name}": (tuple(_STAGES)[i % 3], stratum)
        for i, (package, middle, largest) in enumerate(_PACKAGES)
        for stratum, name in zip(_STRATA, ("__init__.py", middle, largest), strict=True)
    }


def _members(archive: bytes, roster: Mapping[str, tuple[str, str]]) -> list[Source]:
    bodies: dict[str, bytes] = {}
    with tarfile.open(mode="r:", fileobj=io.BytesIO(archive)) as stream:
        for item in stream:
            if item.isdir():
                continue
            if (
                item.name not in roster
                or item.name in bodies
                or not item.isfile()
                or not 0 < item.size <= 64 * 1024
            ):
                raise ValueError("unexpected, repeated or oversized archive member")
            member = stream.extractfile(item)
            if member is None:
                raise ValueError("missing source data")
            with member:
                bodies[item.name] = member.read()
    if bodies.keys() != roster.keys():
        raise ValueError("incomplete source archive")
    return [Source(path, stage, role, bodies[path]) for path, (stage, role) in roster.items()]


def _load(stage: str) -> list[Source]:
    roster = {path: item for path, item in _layout().items() if item[0] == stage}
    binary = subprocess.run(
        ["git", "--no-replace-objects", "archive", "--format=tar", _SOURCE, "--", *roster],
        cwd=Path(__file__).resolve().parents[2],
        stdout=subprocess.PIPE,
        check=True,
        timeout=30,
    ).stdout
    sources = _members(binary, roster)
    if digest([s.identity() for s in sources]) != _STAGES[stage]:
        raise ValueError("source panel differs from its pinned Git blob roster")
    return sources


def _disjoint(files: Sequence[Source]) -> None:
    if len({f.sha256 for f in files}) != len(files) or len({f.path for f in files}) != len(files):
        raise ValueError("duplicate source or path")
    groups: dict[str, str] = {}
    for f in files:
        if groups.setdefault(f.group, f.stage) != f.stage:
            raise ValueError("package crosses study stages")


@dataclass(frozen=True, slots=True)
class Packet:
    policy: str
    wire: bytes = field(repr=False)
    encode_ns: int
    encode_cpu_ns: int


def _method(policy: str, size: int) -> str:
    if policy not in _POLICIES:
        raise ValueError("unknown artifact policy")
    if policy == "page":
        return "gzip9" if size < 4096 else "xz6"
    return policy


def encode(data: bytes, *, policy: str = "gzip6") -> Packet:
    """One fresh, self-contained stream per file with a one-byte decoder tag."""
    wall, cpu = perf_counter_ns(), process_time_ns()
    method = _method(policy, len(data))
    level = int(method[-1])
    if method.startswith("gzip"):
        packet = b"G" + gzip.compress(data, compresslevel=level, mtime=0)
    elif method.startswith("bzip"):
        packet = b"B" + bz2.compress(data, compresslevel=level)
    else:
        packet = b"X" + lzma.compress(data, format=lzma.FORMAT_XZ, preset=level)
    return Packet(policy, packet, perf_counter_ns() - wall, process_time_ns() - cpu)


def verify(wire: bytes, source: Source, expected: str) -> str:
    """The receiver knows only the tag and reference, independent of encoder settings."""
    limit = len(source.data) + 1
    body = wire[1:]
    if wire[:1] == b"G":
        decoder: Any = zlib.decompressobj(wbits=31)
    elif wire[:1] == b"B":
        decoder = bz2.BZ2Decompressor()
    elif wire[:1] == b"X":
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=128 * 1024 * 1024)
    else:
        raise ValueError("missing or unrecognized decoder tag")
    restored = decoder.decompress(body, max_length=limit)
    actual = hashlib.sha256(restored).hexdigest()
    if not decoder.eof or decoder.unused_data or restored != source.data or actual != expected:
        raise ValueError("invalid stream or recovered file")
    return actual


def _observe(packet: Packet, source: Source) -> Row:
    expected = source.sha256
    wall, cpu = perf_counter_ns(), process_time_ns()
    recovered = verify(packet.wire, source, expected)
    elapsed, used = perf_counter_ns() - wall, process_time_ns() - cpu
    return {
        "path": source.path,
        "policy": packet.policy,
        "packet_bytes": len(packet.wire),
        "packet_sha256": hashlib.sha256(packet.wire).hexdigest(),
        "decoded_sha256": recovered,
        "encode_ns": packet.encode_ns,
        "encode_cpu_ns": packet.encode_cpu_ns,
        "receive_ns": elapsed,
        "receive_cpu_ns": used,
    }


def _tune(development: Sequence[Source], qualification: Sequence[Source]) -> Row:
    sources = {s.sha256: s for s in (*development, *qualification)}
    rows: list[Row] = []

    def judge(packet: Packet, case: Case) -> dict[str, float]:
        source = sources[hashlib.sha256(case.value).hexdigest()]
        if case.group != source.group:
            raise ValueError("incorrect package binding")
        observation = _observe(packet, source)
        rows.append(observation)
        return {"packet_bytes": observation["packet_bytes"], "verified": 1}

    study = tune(
        encode,
        [Case(s.data, group=s.group) for s in development],
        qualification=[Case(s.data, group=s.group) for s in qualification],
        space={"policy": _POLICIES},
        trials=len(_POLICIES) - 1,
        search="grid",
        seed=0,
        objective=_OBJECTIVE,
        measure=judge,
        name="independent-source-downloads",
        version="AR1",
    )
    native = study.result
    candidate = native.best_candidate["policy"] if native.best_candidate else None
    selected = study.config["policy"] if study.config is not None else None
    fallback = study.fallback["policy"]
    required = Counter((s.path, policy) for s in development for policy in _POLICIES)
    if "qualification" in native.improvements:
        if candidate is None or candidate == fallback:
            raise RuntimeError("invalid protected comparison")
        required.update((s.path, policy) for s in qualification for policy in (fallback, candidate))
    if (
        fallback != "gzip6"
        or Counter((r["path"], r["policy"]) for r in rows) != required
        or native.resource_usage["compute_units"] != len(rows)
    ):
        raise RuntimeError("application work differs from native accounting or the registered grid")
    return {
        "candidate": candidate,
        "selected": selected,
        "fallback": fallback,
        "disposition": native.disposition,
        "usage": native.resource_usage.to_dict(),
        "improvements": native.improvements.to_dict(),
        "observations": rows,
    }


def _final(files: Sequence[Source]) -> list[Row]:
    observations = []
    for repeat in range(_PASSES):
        for i, source in enumerate(files):
            shift = (i + repeat) % len(_POLICIES)
            order = _POLICIES[shift:] + _POLICIES[:shift]
            for policy in order if repeat % 2 == 0 else order[::-1]:
                row = _observe(encode(source.data, policy=policy), source)
                observations.append({"pass": repeat, **row})
    return observations


def _match(files: Sequence[Source], observations: Sequence[Row]) -> dict[tuple[str, str], Row]:
    """Require complete, repeatable packets before using median time per file and policy."""
    expected = {(s.path, p, i) for s in files for p in _POLICIES for i in range(_PASSES)}
    actual = {(r["path"], r["policy"], r["pass"]): r for r in observations}
    if len(observations) != len(expected) or actual.keys() != expected:
        raise ValueError("missing or repeated delivery observations")
    table: dict[tuple[str, str], Row] = {}
    for source in files:
        for policy in _POLICIES:
            rows = [actual[source.path, policy, i] for i in range(_PASSES)]
            packets = {(r["packet_bytes"], r["packet_sha256"]) for r in rows}
            if len(packets) != 1 or any(
                r["decoded_sha256"] != source.sha256
                or type(r["packet_bytes"]) is not int
                or r["packet_bytes"] <= 1
                or any(type(r[key]) is not int or r[key] < 0 for key in _TIMES)
                for r in rows
            ):
                raise ValueError("invalid timing, inconsistent stream or failed reference")
            table[source.path, policy] = {
                **{key: rows[0][key] for key in ("packet_bytes", "packet_sha256")},
                **{key: median(r[key] for r in rows) for key in _TIMES},
            }
        fixed = _method("page", len(source.data))
        if (
            table[source.path, "page"]["packet_sha256"]
            != table[source.path, fixed]["packet_sha256"]
        ):
            raise ValueError("size-based policy did not deliver the promised stream")
    return table


def _frontier(costs: Mapping[str, Row], *, cpu: bool) -> list[str]:
    suffix = "cpu_ns" if cpu else "ns"
    keys = ("packet_bytes", f"publish_{suffix}", f"receive_{suffix}")
    return [
        policy
        for policy, row in costs.items()
        if not any(
            all(other[k] <= row[k] for k in keys) and any(other[k] < row[k] for k in keys)
            for other in costs.values()
        )
    ]


def _savings(deltas: Mapping[str, int]) -> Row:
    worst = min(deltas, key=lambda key: (deltas[key], key))
    return {
        "wins": sum(d > 0 for d in deltas.values()),
        "ties": sum(d == 0 for d in deltas.values()),
        "losses": sum(d < 0 for d in deltas.values()),
        "worst": worst,
        "worst_bytes": deltas[worst],
    }


def _economics(costs: Mapping[str, Row], *, selected: str | None, setup_ns: int, rate: int) -> Row:
    """Price a serial download cycle in nanoseconds at a stated decimal MB/s."""
    chosen = selected or "gzip6"
    ns_per_byte = 1000 // rate
    cycle = {
        key: row["packet_bytes"] * ns_per_byte + row["receive_ns"] for key, row in costs.items()
    }
    controls = {}
    for control in _CONTROLS:
        extra = setup_ns + costs[chosen]["publish_ns"] - costs[control]["publish_ns"]
        gain = cycle[control] - cycle[chosen]
        controls[control] = {
            "extra_setup_ns": extra,
            "saved_per_cycle_ns": gain,
            "first_profitable_cycle": max(1, extra // gain + 1) if gain > 0 else None,
        }
    horizons: dict[str, Row] = {}
    for volume in (1, 100):
        direct = {key: row["publish_ns"] + volume * cycle[key] for key, row in costs.items()}
        best = min(direct, key=lambda key: (direct[key], key))
        with_study = setup_ns + direct[chosen]
        net = {key: direct[key] - with_study for key in _CONTROLS}
        horizons[str(volume)] = {
            "tuned_ns": with_study,
            "net_vs_direct_ns": net,
            "best_direct_in_hindsight": best,
            "opportunity_cost_ns": with_study - direct[best],
            "decision": "conditional" if selected is not None and min(net.values()) > 0 else "hold",
        }
    return {"controls": controls, "horizons": horizons}


def _mix(
    files: Sequence[Source],
    table: Mapping[tuple[str, str], Row],
    weights: Sequence[int],
    *,
    selected: str | None,
    setup_ns: int,
) -> Row:
    weight = dict(zip(_STRATA, weights, strict=True))
    choice = selected or "gzip6"
    costs: dict[str, Row] = {}
    for policy in _POLICIES:
        values = [table[f.path, policy] for f in files]
        totals = {
            key: sum(row[key] * weight[f.stratum] for row, f in zip(values, files, strict=True))
            for key in ("packet_bytes", "receive_ns", "receive_cpu_ns")
        }
        # A fresh publication encodes and validates each independent object once.
        for suffix in ("ns", "cpu_ns"):
            totals[f"publish_{suffix}"] = sum(
                r[f"encode_{suffix}"] + r[f"receive_{suffix}"] for r in values
            )
        costs[policy] = totals
    effects = {}
    for control in _CONTROLS:
        deltas = {
            f.path: table[f.path, control]["packet_bytes"] - table[f.path, choice]["packet_bytes"]
            for f in files
        }
        by_package: Counter[str] = Counter()
        for f in files:
            by_package[f.group] += weight[f.stratum] * deltas[f.path]
        effects[control] = {
            "cycle_bytes_saved": sum(by_package.values()),
            "files": _savings(deltas),
            "packages": _savings(by_package),
            "by_package": dict(by_package),
        }
    return {
        "weights": weight,
        "downloads": sum(weight[f.stratum] for f in files),
        "source_bytes": sum(len(f.data) * weight[f.stratum] for f in files),
        "costs": costs,
        "comparisons": effects,
        "cpu_frontier": _frontier(costs, cpu=True),
        "wall_frontier": _frontier(costs, cpu=False),
        "link_MB_per_second": {
            str(rate): _economics(costs, selected=selected, setup_ns=setup_ns, rate=rate)
            for rate in (1, 10, 100)
        },
    }


def _clock() -> tuple[int, int, int]:
    from resource import RUSAGE_CHILDREN, getrusage

    children = getrusage(RUSAGE_CHILDREN)
    return (
        perf_counter_ns(),
        process_time_ns(),
        round(1e9 * (children.ru_utime + children.ru_stime)),
    )


def _spent(start: tuple[int, int, int], end: tuple[int, int, int]) -> Row:
    return {
        "wall_ns": end[0] - start[0],
        "python_cpu_ns": end[1] - start[1],
        "child_cpu_ns": end[2] - start[2],
    }


def run() -> Row:
    """Execute the registered AR1 comparison, with no policy revision on the final panel."""
    start = _clock()
    development, qualification = _load("development"), _load("qualification")
    _disjoint([*development, *qualification])
    loaded = _clock()
    tuning = _tune(development, qualification)
    choice = tuning["selected"] or tuning["fallback"]
    sealed = _clock()
    final = _load("final")
    all_files = [*development, *qualification, *final]
    _disjoint(all_files)
    by_path = {s.path: s for s in all_files}
    ordered = [by_path[path] for path in _layout()]
    if digest([s.identity() for s in ordered]) != _ROSTER:
        raise ValueError("incorrect source roster")
    roster = [
        {
            "path": s.path,
            "stage": s.stage,
            "stratum": s.stratum,
            "source_bytes": len(s.data),
            "git_blob": s.identity()[-1],
            "sha256": s.sha256,
        }
        for s in ordered
    ]
    ready = _clock()
    rows = _final(final)
    matrix = _match(final, rows)
    checked = _clock()
    setup = _spent(start, checked)
    panels = {
        name: _mix(final, matrix, weights, selected=tuning["selected"], setup_ns=setup["wall_ns"])
        for name, weights in _MIXES.items()
    }
    return {
        "protocol": "AR1",
        "source": _SOURCE,
        "roster_root": _ROSTER,
        "roster": roster,
        "python": platform.python_version(),
        "system": platform.system(),
        "architecture": platform.machine(),
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "tuning": tuning,
        "chosen": choice,
        "final": rows,
        "mixes": panels,
        "setup": setup,
        "phases": {
            "initial_archives": _spent(start, loaded),
            "tune_and_qualify": _spent(loaded, sealed),
            "final_archive_and_roster": _spent(sealed, ready),
            "final_checks": _spent(ready, checked),
        },
        "all_encodes_and_receives": len(tuning["observations"]) + len(rows),
    }


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, separators=(",", ":"), allow_nan=False))
