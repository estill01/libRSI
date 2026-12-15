"""Generate fresh records through the exact offline producers under review.

Only this helper needs the development environment. The installed reader in
browser.py never imports a producer, test or model provider.
"""

from __future__ import annotations

import sys
from pathlib import Path


def reasoning(home: Path) -> None:
    from librsi.observatory import Observatory
    from librsi.observatory.goals import DEMO, Goals
    from librsi.observatory.service import Service
    from librsi.providers.connections import Completion
    from tests import test_observe_adaptive as learned
    from tests.test_observe_goals_models import _REPLY, _book

    for folder, generate in (
        (
            "debits",
            learned.test_followup_links_frozen_predecessor_and_separates_scoped_model_debits,
        ),
        ("unknown", learned.test_ambiguous_provider_charge_is_retained_but_never_declared_measured),
    ):
        path = home / folder
        path.mkdir()
        generate(path)

    def optional(disclose: bool) -> None:
        directory = home / ("optional" if disclose else "withheld")
        directory.mkdir()
        calls = []

        def answer(call):
            calls.append(call)
            if not disclose:
                book.update(
                    dict(action="disable", provider="fixture", revision=book.view()["revision"])
                )
            return Completion(_REPLY, model=call.model, tokens=42, cost_usd=0)

        book = _book(directory, answer)
        host = Goals(directory, connections=book)
        request = dict(
            target="classifier", goal=DEMO.objective, reflect=True, revision=book.view()["revision"]
        )
        preview = host.preview(request)
        assert preview["ready"] and not calls
        with Observatory(directory / "runs") as owner:
            reader = Service(owner, goals=host)
            spec = dict(submission="example", goal=dict(**request, root=preview["root"]))
            key = reader.submit(spec)
            result = owner.wait(key, timeout=45)
            assert result["outcome"]["decision"] == "qualified"
            assert bool(result["outcome"]["evidence"]["model_proposal"]) == disclose
            assert reader.submit(spec) == key and len(calls) == 1

    optional(True)
    optional(False)


def controllers(home: Path) -> None:
    from dataclasses import replace

    from librsi.sessions import Request, Sessions
    from tests import test_dsc_controller as dsc
    from tests.test_observe_recursion import _nested
    from tests.test_session_routes import _host

    dsc.test_dsc_048_integrate(home)
    _nested(home / "nested")

    def timeout(*args):
        raise TimeoutError("private-diagnostic")

    with Sessions(home / "pending", replace(_host((0.8, 0.95)), evaluate=timeout)) as session:
        session.start("private-key", Request())
        session.cancel("private-key")


if __name__ == "__main__":
    name, directory = sys.argv[1:]
    path = Path(directory)
    path.mkdir()
    {"reasoning": reasoning, "controllers": controllers}[name](path)
