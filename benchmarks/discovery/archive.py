"""A one-use local study runner and a provider-free replay path."""

from __future__ import annotations

import gzip
import hashlib
import importlib.metadata as metadata
import json
import os
import platform
import signal
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter_ns
from typing import Any

from librsi.identity import canonical_json, digest

from .controls import adverse
from .evidence import Record, RestrictedInput, View, checksum, manifest, record, verify, write
from .investigate import Investigation
from .measurements import MEASUREMENT_VERSION, match
from .protocol import (
    ARCHIVE,
    CAPS,
    DOMAINS,
    PANELS,
    REFERENCE,
    REGISTERED,
    assignment,
    freeze,
    read_protocol,
    reserve,
    stream_seed,
)
from .protocol import metadata as registration
from .research import DEFAULT_WHEEL, WHEEL
from .results import PRICE, SECONDARY, score
from .sources import LOADERS, Source, topics

ROOT = Path(__file__).resolve().parents[2]
# Deliberately independent of both the source directory and destination manifest.
PUBLIC_INPUTS = {
    "LICENSE.md": "f668208af306779b5a02edf16e60706b2f95419301ceeac1187a1f168a6f52c4",
    "README.md": "f0db87f82c61125fdb657a34ae147a0db87eed17574ec339005551f0c15a766d",
    "jobshop.json.gz": "bec705c49d7731cb5cd38b1f32c4ef5b43046244c2950f015b2d9533ed0dd386",
    "names.json": "d728e09a7198042dc72b2d84aaeeef6ed3f7f9cbca9259c03ee1ca62acb880ce",
}
PACKAGES = ("numpy", "scipy", "scikit-learn", "packaging")
THREADS = ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS")
PROCEDURE = {
    "version": 1,
    "independence": "SHA256 panel substreams of preregistered replicate identifiers",
    "interleaving": "arm order by increasing SHA256 of study, stage, entity, seed and arm. Seven warm timing batches per call.",
    "target": "Retained valid output meeting threshold. For streams require same fraction passing both qualification and downstream classification.",
    "controller": "Three proposals plus one optional diagnostic, fixed 0.95 ceiling. Positive probe gain with at least one repair and no breaks favors invention.",
    "transfer": "Full learner and masked-history control follow same gates. Masked fallback uses identity. Retain direct adaptive after rejection.",
    "timing": "Charge preparation, development, checks, controller, service and teardown. Common data, library imports, harness evidence and offline arithmetic excluded. All digit arms run through the same isolated interpreter protocol.",
    "unit": "One charged workload observation. Each digit stream contains three two-trial searches with independent checks. Historical classification attempts also counted.",
    "utility_per_second": PRICE,
    "local_model_call_cap": 2 * CAPS["calls"],
    "topics": "SciPy subject headings absent from every non-final partition. Descriptive only.",
    "secondary_comparisons": SECONDARY,
    "field": "not-run",
    "replay": "python -m benchmarks.discovery --check",
}


def _host() -> Record:
    processor = platform.processor()
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                processor = line.split(":", 1)[1].strip()
                break
    packages = {}
    for name in PACKAGES:
        package = metadata.distribution(name)
        packages[name] = dict(
            version=package.version, inventory=digest(package.read_text("RECORD") or "missing")
        )
    return dict(
        implementation=platform.python_implementation(),
        python=platform.python_version(),
        machine=platform.machine(),
        cpu=processor,
        os=platform.system(),
        kernel=platform.release(),
        packages=packages,
        threads={k: os.environ.get(k) for k in THREADS},
        byteorder=sys.byteorder,
    )


def snapshot() -> dict[str, str]:
    files = [ROOT / "pyproject.toml", ROOT / "uv.lock"]
    for component in ("src/librsi", "benchmarks/discovery"):
        files.extend(sorted((ROOT / component).rglob("*.py")))
    files.extend(sorted((ROOT / "src/librsi").rglob("*.json")))
    return {f.relative_to(ROOT).as_posix(): checksum(f) for f in files}


def _available(wheel: Path) -> bool:
    return wheel.is_file() and checksum(wheel) == WHEEL


def _public_inputs() -> dict[str, bytes]:
    """Copy only the exact bytes reviewed for publication, without walking local data."""
    bodies = {}
    source = ARCHIVE / "inputs"
    for name, expected in PUBLIC_INPUTS.items():
        file = source / name
        if source.is_symlink() or file.is_symlink() or not file.is_file():
            raise ValueError("missing or linked public input")
        body = file.read_bytes()
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("public input changed")
        bodies[name] = body
    return bodies


def _check_inputs(destination: Path) -> None:
    directory = destination / "inputs"
    if directory.is_symlink() or {p.name for p in directory.iterdir()} != PUBLIC_INPUTS.keys():
        raise ValueError("unexpected evidence input inventory")
    match(manifest(directory), PUBLIC_INPUTS)


def prepare(
    destination: Path,
    *,
    seed: int = REFERENCE,
    wheel: Path = DEFAULT_WHEEL,
    restricted: Sequence[RestrictedInput] = (),
) -> Record:
    """Freeze inputs before a trial. Optional restricted references stay host-resolved."""
    if type(seed) is not int or seed < 0:
        raise ValueError("a nonnegative integer seed is required")
    references: dict[str, str] = {}
    canonical = destination.resolve() == ARCHIVE.resolve()
    if canonical:
        if (
            restricted
            or seed != REFERENCE
            or set(destination.iterdir())
            != {
                ARCHIVE / "inputs",
                ARCHIVE / "protocol.json",
            }
        ):
            raise ValueError("registered evidence is immutable")
        _check_inputs(destination)
    elif destination.resolve().is_relative_to(ARCHIVE.resolve()):
        raise ValueError("new results require a separate archive")
    else:
        public = _public_inputs()
        for source in restricted:
            if type(source) is not RestrictedInput or source.identifier in references:
                raise ValueError("supply distinct private host bindings")
            references[source.identifier] = source.commitment()
        destination.mkdir(parents=True, exist_ok=False)
        (destination / "inputs").mkdir()
        for name, body in public.items():
            with (destination / "inputs" / name).open("xb") as stream:
                stream.write(body)
    original = read_protocol()
    studies = {}
    unavailable = {}
    for name, loader in LOADERS.items():
        old = original["studies"][name]
        try:
            data = loader()
        except (ImportError, FileNotFoundError, ValueError) as exc:
            studies[name] = old
            unavailable[name] = f"source unavailable ({type(exc).__name__})"
            continue
        panels = data.panels(name, seed)
        studies[name] = freeze(
            DOMAINS[name], panels, inputs=data.root, seed=seed, original=old["root"]
        )
    if not _available(wheel):
        unavailable["self"] = "missing pinned 0.3.0 wheel"
    protocol = registration(studies)
    if canonical:
        match(protocol["root"], REGISTERED)
    else:
        write(destination / "protocol.json", protocol)
    read_protocol(destination)
    tree = snapshot()
    record = dict(
        schema=1,
        measurement_version=MEASUREMENT_VERSION,
        created=datetime.now(UTC).isoformat(),
        protocol=protocol["root"],
        release=digest(tree),
        sources=tree,
        inputs=manifest(destination / "inputs"),
        prior_wheel=WHEEL,
        prior_commit="8d0c0ab87867e1f2ef6771af6d8874c66f26814d",
        topic_root=digest(topics()) if "retrieval" not in unavailable else None,
        limits=CAPS,
        model="masked-method-multinomial-1",
        seed=seed,
        streams={p: {str(k): stream_seed(p, k) for k in (7, 43, 101)} for p in PANELS},
        host=_host(),
        procedure=PROCEDURE,
        unavailable=unavailable,
        scope="registered" if canonical else "public-regression",
        command=f"python -m benchmarks.discovery --run --seed {seed} --model-calls 0 --output DIRECTORY",
    )
    if references:
        record["restricted_inputs"] = references
    release = {**record, "root": digest(record)}
    write(destination / "frozen.json", release)
    return release


def _binding(path: Path) -> tuple[Record, Record]:
    protocol = read_protocol(path)
    release = json.loads((path / "frozen.json").read_bytes())
    match(release["root"], digest({k: v for k, v in release.items() if k != "root"}))
    if "measurement_version" in release:
        match(release["measurement_version"], MEASUREMENT_VERSION)
    match(release["limits"], CAPS)
    match(release["procedure"], PROCEDURE)
    match(release["inputs"], PUBLIC_INPUTS)
    _check_inputs(path)
    match(release["release"], digest(release["sources"]))
    match(release["protocol"], protocol["root"])
    match(release["prior_wheel"], WHEEL)
    if release["scope"] == "registered":
        match(protocol["root"], REGISTERED)
    return release, protocol


def resolve_input(path: Path, source: RestrictedInput, *, expected_root: str) -> bytes:
    """Resolve one source in memory after checking the independently retained release root."""
    if type(source) is not RestrictedInput:
        raise TypeError("supply a private host binding")
    verify(path)
    release, _ = _binding(path)
    match(release["root"], expected_root)
    return source.resolve(release.get("restricted_inputs", {}))


class _Deadline(RuntimeError):
    pass


@contextmanager
def _deadline(remaining: float) -> Iterator[None]:
    """Linux standalone job. Guard the whole evaluation, including native calls."""
    if remaining <= 0:
        raise _Deadline("charged arm ceiling")

    def expired(signum: int, frame: object) -> None:
        raise _Deadline("charged arm ceiling")

    handler = signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, remaining)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, handler)


def _order(study: str, stage: str, entity: str, seed: int, arms: View) -> list[str]:
    return sorted(arms, key=lambda arm: digest([study, stage, entity, seed, arm]))


def _write_domain(path: Path, data: View) -> None:
    with path.open("xb") as f:
        f.write(gzip.compress(canonical_json(data).encode(), compresslevel=6, mtime=0))


def raw(path: Path, domain: str) -> Record:
    if domain not in DOMAINS:
        raise ValueError("unregistered workload")
    return json.loads(gzip.decompress((path / f"{domain}.json.gz").read_bytes()))


def _collect(
    name: str, source: Source, study: View, release: View, wheel: Path, output: Path
) -> Record:
    panels = source.panels(name, study["seed"])
    design = DOMAINS[name]
    match(freeze(design, panels, inputs=source.root, seed=study["seed"])["root"], study["root"])
    actors: dict[str, Investigation] = {}
    data: Record = dict(
        domain=name,
        measurement_version=release.get("measurement_version", 1),
        study=study["root"],
        execution=release["root"],
        strata=source.strata,
        inputs=source.root,
        scope=release["scope"],
    )

    if name == "retrieval":
        data["topics"] = topics()
        match(digest(data["topics"]), release["topic_root"])

    def charge(arm: str) -> int:
        return sum(r["ns"] for r in actors[arm].attempts) if arm in actors else 0

    @contextmanager
    def operation(
        arm: str, phase: str, method: str, entity: str = "", seed: int = 0
    ) -> Iterator[None]:
        spent = charge(arm)
        remaining = CAPS["seconds"] - spent * 1e-9
        started = perf_counter_ns()
        try:
            with _deadline(remaining):
                yield
            if perf_counter_ns() - started > remaining * 1e9:
                raise _Deadline("call exceeded accepted invoice")
        except Exception as exc:
            residual = max(1, perf_counter_ns() - started - (charge(arm) - spent))
            data["failure"] = record(
                arm,
                phase,
                method,
                residual,
                entity=entity,
                seed=seed,
                status="timeout" if isinstance(exc, (TimeoutError, _Deadline)) else "failed",
                details={"error": type(exc).__name__},
            )
            raise

    try:
        for arm in design.arms:
            with operation(arm, "setup", "prepare"):
                actors[arm] = Investigation(name, arm, source, panels, wheel=wheel)
            with operation(arm, "selection", "controller"):
                actors[arm].select()
        # Seal all choices, prices and qualification outcomes before either
        # panel. No callback after this point can request further training.
        locked = {key: v.selection["root"] for key, v in actors.items()}
        data["locked"] = digest(locked)
        write(output / f"{name}.lock.json", locked)
        if release["scope"] == "registered":
            reserve(ROOT / ".librsi" / "exposures" / name, panels)
        order = []
        for stage in PANELS:
            for entity in panels[stage]:
                for seed in design.seeds:
                    sequence = _order(study["root"], stage, entity, seed, actors)
                    order.append(sequence)
                    for arm in sequence:
                        actor = actors[arm]
                        with operation(arm, stage, actor.selected, entity, seed):
                            actor.observe(stage, entity, actor.selected, seed)
        data["order"] = digest(order)
    except Exception as exc:
        data["blocked"] = type(exc).__name__
    finally:
        # Close every worker even if another process has failed or timed out.
        for key, actor in actors.items():
            start = perf_counter_ns()
            error: Record = {}
            try:
                actor.close()
            except Exception as exc:
                data.setdefault("blocked", type(exc).__name__)
                error["error"] = type(exc).__name__
            actor.attempts.append(
                record(
                    key,
                    "teardown",
                    "release",
                    perf_counter_ns() - start,
                    status="failed" if error else "ok",
                    details=error,
                )
            )
    if "blocked" not in data:
        try:
            data["arms"] = {k: actor.export() for k, actor in actors.items()}
        except Exception as exc:
            data["blocked"] = type(exc).__name__
    if "blocked" in data:
        # Preserve partial records without resampling any revealed panel.
        data["partial"] = {k: actor.attempts for k, actor in actors.items()}
    return data


def _blocked(reason: str, attempts: int) -> Record:
    return dict(status="blocked", reason=reason, evidence="blocked", attempts=attempts, panels={})


def _recompute(path: Path) -> Record:
    release, protocol = _binding(path)
    jobs = json.loads(gzip.decompress((path / "inputs/jobshop.json.gz").read_bytes()))
    controls = json.loads((path / "controls.json").read_bytes())
    match(controls, adverse())
    results = {}
    for name, design in DOMAINS.items():
        study = protocol["studies"][name]
        data = raw(path, name)
        match(data["domain"], name)
        match(data["execution"], release["root"])
        if name in release["unavailable"]:
            match(data["blocked"], release["unavailable"][name])
        if "blocked" in data:
            completed = sum(len(x) for x in data.get("partial", {}).values()) + int(
                "failure" in data
            )
            results[name] = _blocked(data["blocked"], completed)
            continue
        match(data["scope"], release["scope"])
        match(data.get("measurement_version", 1), release.get("measurement_version", 1))
        if name == "retrieval":
            match(digest(data["topics"]), release["topic_root"])
        locked = json.loads((path / f"{name}.lock.json").read_bytes())
        match(data["locked"], digest(locked))
        panels = assignment(design, data["strata"], study["seed"])
        order = [
            _order(study["root"], stage, entity, seed, data["arms"])
            for stage in PANELS
            for entity in panels[stage]
            for seed in design.seeds
        ]
        match(data["order"], digest(order))
        results[name] = score(data, study, jobs)
    return dict(
        schema=1,
        **(
            {"measurement_version": release["measurement_version"]}
            if "measurement_version" in release
            else {}
        ),
        protocol=protocol["root"],
        release=release["release"],
        execution=release["root"],
        scope=release["scope"],
        domains=results,
        field="not-run",
        complete=all(v["status"] == "completed" for v in results.values()),
    )


def run(destination: Path, *, seed: int = REFERENCE, wheel: Path = DEFAULT_WHEEL) -> Record:
    if not (destination / "frozen.json").exists():
        prepare(destination, seed=seed, wheel=wheel)
    release, protocol = _binding(destination)
    if set(destination.iterdir()) != {
        destination / k for k in ("frozen.json", "protocol.json", "inputs")
    }:
        raise ValueError("refusing to overwrite or repeat an exposed study")
    match(release["seed"], seed)
    match(snapshot(), release["sources"])
    match(_host(), release["host"])
    from importlib import import_module

    for package in (
        "sklearn.feature_extraction.text",
        "sklearn.ensemble",
        "sklearn.linear_model",
        "sklearn.naive_bayes",
        "sklearn.pipeline",
        "sklearn.preprocessing",
    ):
        import_module(package)
    write(destination / "controls.json", adverse())
    for name, loader in LOADERS.items():
        study = protocol["studies"][name]
        if name in release["unavailable"]:
            result = dict(
                domain=name, execution=release["root"], blocked=release["unavailable"][name]
            )
        else:
            result = _collect(name, loader(), study, release, wheel, destination)
        _write_domain(destination / f"{name}.json.gz", result)
        print(name, result.get("blocked", "recorded"), flush=True)
    summary = _recompute(destination)
    write(destination / "summary.json", summary)
    write(destination / "manifest.json", manifest(destination))
    return summary


def _equal(actual: Any, expected: Any) -> None:
    if isinstance(expected, dict) and isinstance(actual, dict) and set(actual) == set(expected):
        for key, value in expected.items():
            _equal(actual[key], value)
    else:
        match(actual, expected)


def check(path: Path = ARCHIVE) -> Record:
    verify(path)
    rebuilt = _recompute(path)
    _equal(json.loads((path / "summary.json").read_bytes()), rebuilt)
    return rebuilt


def compare(previous: View, current: View) -> Record:
    if (
        not (previous["complete"] and current["complete"])
        or previous["protocol"] != current["protocol"]
    ):
        raise ValueError("need complete results on the same benchmark")
    rows = {}
    for domain, design in DOMAINS.items():
        left = previous["domains"][domain]
        right = current["domains"][domain]
        for stage, panel in left["panels"].items():
            for regime, r in panel.items():
                new = right["panels"][stage][regime]["arms"][r["target"]]
                old = r["arms"][r["target"]]
                delta = new["quality"] - old["quality"]
                rows[f"{domain}/{stage}/{regime}"] = dict(
                    delta=delta,
                    change_in_failures=new["failed"] - old["failed"],
                    regression=delta < -design.margin or new["failed"] > old["failed"],
                )
    return dict(
        previous=previous["release"],
        current=current["release"],
        changes=rows,
        regressions=[k for k, v in rows.items() if v["regression"]],
    )
