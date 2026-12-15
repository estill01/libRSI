"""Local-only browser protocol fixtures. Requires the checkout's test helpers."""

import atexit
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from librsi.observatory._packing import _loopback
from librsi.observatory.network import Network
from tests.test_observe_network import Lab


def _start() -> Lab:
    resources = ExitStack()
    atexit.register(resources.close)
    app = Lab(Path(resources.enter_context(TemporaryDirectory())))
    app.origin = resources.enter_context(_loopback(app.registry))
    return app


def reader() -> Network:
    app = _start()
    app.publish()
    return app.network(verification=app.trial)


def writer() -> Network:
    app = _start()
    return app.network(
        instance="Packing lab",
        actor="origin",
        credential=lambda: app.writer,
        publication=app.draft(),
    )
