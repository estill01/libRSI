"""Write a v1 pilot with an installed wheel, then verify it with a second installation."""

from __future__ import annotations

import argparse
import json
import platform
import runpy
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from docs.implementation.audit import review_pilot
from docs.implementation.audit.wheel_checks import build, observe, require

type Row = dict[str, Any]
WRITER = "61d6206"
FIXTURE = "tests/test_tuning_pilot_journal.py"
PIN = "cfcb949764eb77d8357a0b9cf6f5af38586799972ce8b734f048cf1f38bae390"
MEMBERS = ("stock", "quotes")
HOLD = "legacy-pilot-plan"


def archived() -> list[Row]:
    """Reconstruct all four decisions against the roots in the pinned archive."""
    from librsi.tuning import verify_pilot

    scenarios = review_pilot.read()["scenarios"]
    require([s["scenario"] for s in scenarios] == [0, 1, 2, 3], "missing pilot scenario")
    records = []
    for scenario in scenarios:
        plan, report = scenario["plan"], scenario["pilot"]
        verified = verify_pilot(plan, report, expected_root=report["root"])
        require(
            plan["schema"] == "librsi.pilot-plan/v1"
            and report["schema"] == "librsi.pilot-decision/v1"
            and verified.to_dict() == report,
            "different archived pilot decision",
        )
        records.append(
            dict(
                scenario=scenario["scenario"],
                plan=plan["root"],
                report=verified["root"],
                state=verified["state"],
                selected=verified["selected"],
                calls=verified["resource_usage"]["compute_units"],
            )
        )
    return records


def fixture(directory: Path) -> Row:
    # The filename contributes to the callable fingerprint. Both processes
    # execute the same checked bytes at the very same absolute path.
    path = directory.resolve() / FIXTURE
    require(build.sha(path) == PIN, "changed journal fixture")
    return runpy.run_path(str(path))


def completed(profile: Any, root: str, *, reader: bool) -> Row:
    from librsi.identity import digest
    from librsi.tuning import pilot_record, verify_pilot

    record = pilot_record(profile, "main-stock")
    if record is None or record != pilot_record(profile, "main-quotes"):
        raise ValueError("missing shared pilot record")
    prior = record.to_dict()
    if reader:
        require(prior.pop("review", None) == [HOLD], "missing legacy review")
    plan, report = prior["plan"], prior["report"]
    verified = verify_pilot(plan, report, expected_root=root)
    require(
        verified.to_dict() == report
        and plan["schema"] == "librsi.pilot-plan/v1"
        and report["schema"] == "librsi.pilot-decision/v1"
        and prior["state"] == report["state"] == "completed"
        and report["selected"] == "stock"
        and prior["issued"] == prior["confirmed"] == plan["pilot_calls"] == 16
        and prior["unresolved"] == 0
        and report["resource_usage"]["compute_units"] == 16
        and report["resource_usage"]["evaluations"] == 4
        and not profile.history(),
        "different pilot selection, charge or main history",
    )
    return dict(
        record=digest(prior),
        plan=plan["root"],
        report=report["root"],
        selected=report["selected"],
        issued=prior["issued"],
        confirmed=prior["confirmed"],
        unresolved=prior["unresolved"],
        usage=report["resource_usage"],
    )


def write(directory: Path) -> Row:
    from librsi.autonomous import RSI

    factory = fixture(directory)
    profile = RSI.open(directory / "profile")
    calls: list[int] = []
    offers = {name: factory["proposed"](profile, calls, name) for name in MEMBERS}
    implementations = {
        k: offer.estimate.trial.plan["implementation_root"] for k, offer in offers.items()
    }
    study = factory["plan"](*offers.values())
    decision = study.run()
    require(calls == [51, 51, 52, 52, 53, 53, 54, 54] * 2, "unexpected pilot dispatches")
    pilot = completed(RSI.open(profile.directory), decision.report["root"], reader=False)
    require(pilot["plan"] == study.plan["root"], "different persisted plan")
    return dict(
        pilot=pilot, implementations=implementations, callbacks=len(calls), archived=archived()
    )


def denied(operation: Callable[[], object], calls: list[int]) -> str:
    try:
        operation()
    except ValueError as error:
        require(HOLD in str(error) and not calls, "wrong refusal or dispatched a callback")
        return str(error)
    raise ValueError("legacy pilot authorized new work")


def read(directory: Path, prior: Row) -> Row:
    from librsi.autonomous import RSI
    from librsi.tuning import resume_pilot

    factory = fixture(directory)
    profile = RSI.open(directory / "profile")
    root = prior["pilot"]["report"]
    pilot = completed(profile, root, reader=True)
    require(pilot == prior["pilot"] and prior["callbacks"] == 16, "changed writer evidence")
    calls: list[int] = []
    implementations = {}

    def trial(name: str) -> Any:
        item = factory["proposed"](RSI.open(profile.directory), calls, name).estimate.trial
        implementations[name] = item.plan["implementation_root"]
        require(
            item.plan["component"] == name
            and implementations[name] == prior["implementations"][name],
            "different trial implementation or fixture path",
        )
        return item

    selected = trial("stock")
    resume = denied(lambda: resume_pilot(selected, expected_root=root), calls)
    direct = {name: denied(trial(name).run, calls) for name in MEMBERS}
    require(
        not calls and completed(RSI.open(profile.directory), root, reader=True) == pilot,
        "refusal changed the journal or dispatched new work",
    )
    reports = archived()
    require(reports == prior["archived"], "changed archived decisions")
    return dict(
        pilot=pilot,
        implementations=implementations,
        review=[HOLD],
        resume=resume,
        direct=direct,
        callbacks=len(calls),
        archived=reports,
    )


def run(tree: Path, directory: Path, *, begin: bool) -> Row:
    revision = (tree / "head").read_text().strip()
    target = build.TARGETS.get(revision[:7])
    writer = build.TARGETS[WRITER]
    require(
        target
        and revision == target.revision
        and (target is writer) == begin
        and sys.flags.isolated
        and sys.flags.dont_write_bytecode
        and sys.prefix != sys.base_prefix,
        "use -IB with the registered writer and --begin, then a separate registered reader",
    )
    archive, wheel = tree / "source.tar", tree / "dist" / build.WHEEL
    require(
        build.sha(archive) == target.source and build.sha(wheel) == target.digests[build.WHEEL],
        "different distributions",
    )
    files = build.read_tar(archive, git=True, target=target)
    base = observe.installed(wheel, files)
    source = tree / "src" / FIXTURE
    require(files[FIXTURE] == PIN == build.sha(source), "different source fixture")
    inputs = dict(driver=build.sha(Path(__file__)), fixture=PIN, scenarios=review_pilot.PIN)
    receipt = directory / "writer.json"
    if begin:
        directory.mkdir()
        (directory / FIXTURE).parent.mkdir()
        (directory / FIXTURE).write_bytes(source.read_bytes())
        results = write(directory)
    else:
        prior = json.loads(receipt.read_bytes(), object_pairs_hook=observe.unique)
        require(
            prior["inputs"] == inputs
            and prior["revision"] == writer.revision
            and prior["archive"] == writer.source
            and prior["wheel"] == writer.digests[build.WHEEL]
            and prior["python"] == platform.python_version()
            and prior["modules"] > 0,
            "different writer, inputs or interpreter",
        )
        results = read(directory, prior)
    doc = dict(
        revision=revision,
        archive=target.source,
        wheel=build.sha(wheel),
        inputs=inputs,
        python=platform.python_version(),
        modules=observe.origins(base),
        **results,
    )
    if begin:
        receipt.write_text(json.dumps(doc, sort_keys=True, allow_nan=False) + "\n")
        return doc
    return dict(writer=prior, reader=doc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--begin", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.tree, args.directory, begin=args.begin), indent=2, sort_keys=True))
