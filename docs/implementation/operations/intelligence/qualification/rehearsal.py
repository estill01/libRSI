"""Exercise publication, reporting, correction and withdrawal on temporary loopback only."""

from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import uvicorn

from librsi.exchange import ExchangeError, Registry
from librsi.exchange.api import create_app
from librsi.exchange.portable import Publication
from librsi.identity import digest

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
sys.path.append(str(HERE))
from participant import clock, meter, require  # noqa: E402
from replay import SERVER_DISTRIBUTIONS  # noqa: E402
from transfer import run  # noqa: E402


def builds(producer: Path, recipient: Path, wheel: Path) -> dict:
    """Check both public clients plus a third server install including its optional dependencies."""
    clients = run.installed(producer, recipient, wheel)
    data = json.loads((HERE.parent / "transfer/build-v1.json").read_bytes())
    _, server = json.loads(
        subprocess.check_output(
            [sys.executable, "-IB", "-c", run.INSPECT, wheel],
            input=json.dumps(data["verification"]).encode(),
            timeout=30,
        )
    )
    require(
        server == {**data["installed"], "distributions": SERVER_DISTRIBUTIONS},
        "Registry installation differs from the server profile",
    )
    return dict(clients, server=server)


@contextmanager
def serve(registry: Registry) -> Iterator[str]:
    config = uvicorn.Config(
        create_app(registry),
        host="127.0.0.1",
        port=0,
        log_config=None,
        access_log=False,
        ws="none",
        lifespan="off",
        loop="asyncio",
        http="h11",
    )
    server = uvicorn.Server(config)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        worker = threading.Thread(target=server.run, args=([listener],), daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not worker.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Registry did not start")
                worker.join(0.01)
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            server.should_exit = True
            worker.join(timeout=10)
            if worker.is_alive():
                raise RuntimeError("Registry did not stop")


def exercise(directory: Path, producer: Path, recipient: Path) -> tuple[dict, dict]:
    """The controller owns the registry and curator. Subprocesses see only one grant at a time."""
    raw = (HERE.parent / "metered/publication-v1.json").read_bytes()
    require(sha256(raw).hexdigest() == meter.PUBLICATION_SHA256, "Changed metered reference")
    original = Publication.from_dict(json.loads(raw)["publication"])
    registry = Registry.create(directory / "store.db", name="Batch study", clock=clock)
    curator = registry.connect(registry.grant("curator", organization="review", role="curator"))
    # Trial reporters are private siblings. They never earn independent corroboration.
    keys = {
        actor: registry.grant(actor, organization="origin", role=role)
        for actor, role in (
            ("author", "contributor"),
            ("reader", "reader"),
            ("sibling", "contributor"),
        )
    }
    reader = registry.connect(keys["reader"])
    for sub in ("producer", "recipient"):
        (directory / sub).mkdir()
    chain: dict = {}
    with serve(registry) as origin:

        def invoke(actor: str, action: str, **params) -> dict:
            interpreter = producer if actor == "author" else recipient
            home = directory / ("producer" if actor == "author" else "recipient")
            command = dict(
                origin=origin,
                destination=registry.info.destination,
                actor=actor,
                action=action,
                grant=keys[actor],
                **params,
            )
            return json.loads(
                subprocess.check_output(
                    [interpreter, "-IB", HERE / "participant.py"],
                    input=json.dumps(command).encode(),
                    cwd=home,
                    timeout=90,
                )
            )

        def review(version: int) -> str:
            package = invoke("author", "contribute", version=version)
            root = package["package"]
            require(package["parents"] == 64, "Changed development cohort")
            try:
                reader.get(root)
            except ExchangeError as e:
                if e.status != 404:
                    raise
            else:
                raise ValueError("Unreviewed package was visible")
            pending = curator.get(root)
            expected = replace(
                original.release.package, destination=registry.info.destination, version=version
            )
            if version == 2:
                expected = replace(
                    expected,
                    limitations=(
                        "Generated data. A shifted trial breached the quality floor on "
                        "64 of 64 batches. Require a fresh local audit."
                    ),
                )
            require(
                pending.package == expected
                and pending.state == "pending"
                and pending.root == expected.root("author"),
                "Unexpected release",
            )
            curator.review(root, approve=True, reason="Matched aggregate, audience and limitations")
            graph = invoke("author", "attach", package=root)["graph"]
            registered = curator.knowledge(root, expected_root=graph, pending=True)
            require(
                registered.state == "pending"
                and registered.knowledge == replace(meter.graph(), package=root),
                "Unexpected attached knowledge",
            )
            curator.review_knowledge(
                root, graph, approve=True, reason="Checked attached tariff and floor"
            )
            return root

        def inspect(stage: str, root: str) -> dict:
            publication = reader.knowledge(
                root, expected_root=replace(meter.graph(), package=root).root
            )
            pins = meter.publication_checks(publication, adverse=stage != "original")
            chain[stage] = dict(
                pins,
                publication=publication.to_dict(),
                package_version=publication.release.package.version,
                comparison=publication.release.package.comparison(publication.release.organization),
            )
            return dict(package=root, snapshot=pins["publication_sha256"])

        first = review(1)
        accepted = invoke("reader", "receive", **inspect("original", first))
        notice = invoke("sibling", "report")
        warning = invoke("reader", "warning", **inspect("adverse", first))
        second = review(2)
        require(first != second, "Correction reused the original identity")
        updated = inspect("correction", second)
        correction = invoke("reader", "corrected", **updated)
        require(
            len({item["comparison"] for item in chain.values()}) == 1
            and chain["original"]["release_sha256"] != chain["adverse"]["release_sha256"],
            "Lost report or changed comparison",
        )
        outcome = invoke("author", "withdraw")
        final = invoke("reader", "withdrawn", **updated)
    return (
        dict(
            schema="librsi.exchange.rehearsal/v1",
            basis="generated",
            independent=False,
            field_effect="unmeasured",
            deployment=False,
            original=accepted,
            notice=notice,
            warning=warning,
            correction=correction,
            withdrawal=dict(outcome, **final),
        ),
        chain,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true")
    for name in ("producer", "recipient", "wheel", "bindings"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    options = (args.producer, args.recipient, args.wheel)
    if args.development:
        if any(options):
            parser.error("Separate local and installed checks")
        producer = recipient = Path(sys.executable)
        installed = {}
    else:
        if not all(options):
            parser.error("Supply both client interpreters and the wheel, or --development")
        producer, recipient = (path.absolute() for path in options[:2])
        installed = builds(producer, recipient, args.wheel)
    with tempfile.TemporaryDirectory() as tmp:
        report, chain = exercise(Path(tmp), producer, recipient)
    require(
        (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
        == (HERE / "rehearsal-v1.json").read_bytes(),
        "Changed decisions in the synthetic rehearsal",
    )
    if args.bindings is not None:
        with args.bindings.open("x") as stream:
            json.dump(
                dict(
                    schema="librsi.exchange.rehearsal.archive/v1",
                    builds=installed,
                    chain=chain,
                    report=digest(report),
                ),
                stream,
                indent=2,
                sort_keys=True,
            )
            print(file=stream)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
