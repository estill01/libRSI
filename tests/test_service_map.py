"""Regression checks for tentative instance edges in the static application map."""

from __future__ import annotations

import json
from pathlib import Path
from textwrap import dedent

from librsi.discovery.understand import literal_examples, understand


def _write(root: Path, name: str, source: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dedent(source).lstrip(), encoding="utf-8")


def test_local_service_connects_entry_test_and_benchmark_to_real_work(tmp_path: Path) -> None:
    _write(tmp_path, "pyproject.toml", '[project.scripts]\ninvoice = "invoice.cli:main"')
    _write(tmp_path, "src/invoice/__init__.py", "from .service import Service as Invoices")
    _write(
        tmp_path,
        "src/invoice/service.py",
        """
        def amounts(rows):
            return sorted(rows)[-1]

        class Service:
            def __init__(self, scale):
                self.scale = scale
            def detail(self, rows):
                return self.scale * amounts(rows)
        """,
    )
    _write(
        tmp_path,
        "src/invoice/cli.py",
        """
        from . import Invoices as Billing
        def handle(work):
            service: Billing = Billing(scale=1)
            return [service.detail(row) for row in work]
        def main():
            return handle(load())
        """,
    )
    _write(
        tmp_path,
        "tests/test_invoice.py",
        """
        from invoice.cli import handle
        def test_request():
            assert handle([[2, 4]]) == [4]
        """,
    )
    _write(
        tmp_path,
        "benchmarks/invoices.py",
        """
        import invoice.service
        def bench_detail(rows):
            return invoice.service.Service(2).detail(rows)
        """,
    )
    result = understand(tmp_path)
    components = {row["id"]: row for row in result.components}
    leaf = components["invoice.service:amounts"]
    assert leaf["reachable_from"] == ("invoice.cli:main",)
    assert leaf["tested_by"] == ("tests.test_invoice:test_request",)
    assert leaf["benchmarked_by"] == ("benchmarks.invoices:bench_detail",)
    method = "invoice.service:Service.detail"
    assert components["invoice.cli:handle"]["calls"] == (method,)
    assert components["invoice.service:Service.__init__"]["reachable_from"] == ()
    assert result.tests[0]["direct"] == ("invoice.cli:handle",)
    assert result.benchmarks[0]["direct"] == (method,)
    assert result.opportunities[0]["evidence"] == {"entries": 1, "tests": 1, "benchmarks": 1}
    edges = [c for c in result.calls if c["kind"] == "instance"]
    assert {(c["caller"], c["callee"], c["loop_depth"]) for c in edges} == {
        ("invoice.cli:handle", method, 1),
        ("benchmarks.invoices:bench_detail", method, 0),
    }
    assert [c["target"] for c in result.cases] == ["invoice.cli:handle"]
    assert not literal_examples(tmp_path, method, expected_root=result.root)
    assert understand(tmp_path).root == result.root


def test_only_the_visible_instance_receives_links(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "service.py",
        """
        class Service:
            async def detail(self, value):
                return value
        async def run(values):
            ok = Service()
            other = Service()
            leak(other)
            await other.detail(0)
            await ok.detail(1)
            for value in values:
                await ok.detail(value)
        """,
    )
    result = understand(tmp_path)
    edges = [row for row in result.calls if row["caller"] == "service:run"]
    assert [(e["line"], e["loop_depth"]) for e in edges if e["kind"] == "instance"] == [
        (9, 0),
        (11, 1),
    ]
    assert all(e["callee"] == "service:Service.detail" for e in edges if e["kind"] == "instance")
    assert next(e for e in edges if e["line"] == 8)["callee"] is None


def test_ambiguous_receivers_and_nonlocal_control_flow_stay_unresolved(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "app.py",
        """
        class Service:
            def detail(self): return 1
        def rebound(other):
            svc = Service()
            svc = other
            return svc.detail()
        def later(other):
            svc = Service()
            svc.detail()
            svc = other
        def changed(other):
            svc = Service()
            svc.detail = other
            return svc.detail()
        def conditional(flag):
            if flag:
                svc = Service()
            return svc.detail()
        def conditional_use(flag):
            svc = Service()
            if flag:
                return svc.detail()
        def shadow(Service):
            svc = Service()
            return svc.detail()
        def generic[Service]():
            svc = Service()
            return svc.detail()
        class Host[Service]:
            def run(self):
                return Service().detail()
        def argument(svc):
            svc = Service()
            return svc.detail()
        def shadow_loop(values):
            svc = Service()
            return [svc.detail() for svc in values]
        def lexical():
            svc = Service()
            def replace():
                nonlocal svc
                svc = replacement()
            replace()
            return svc.detail()
        def dynamic():
            svc = Service()
            setattr(svc, "detail", replacement)
            return svc.detail()
        def dynamic_use():
            svc = Service()
            getattr(svc, hook)()
            return svc.detail()
        def alias():
            svc = Service()
            alias = svc
            return svc.detail()
        def factory():
            svc = build()
            return svc.detail()
        def receiver_before_constructor():
            svc.detail()
            svc = Service()
            return svc.detail()
        def public():
            global svc
            svc = Service()
            return svc.detail()
        def deferred(values):
            svc = Service()
            return (svc.detail() for value in values)
        """,
    )
    result = understand(tmp_path)
    assert result.calls and all(not row["callee"] for row in result.calls)


def test_reject_custom_dispatch_and_wrong_arguments_without_importing(tmp_path: Path) -> None:
    marker = tmp_path / "executed"
    _write(
        tmp_path,
        "app.py",
        f"""
        class Plain:
            def detail(self, value): return value
        class Indexed:
            def __init__(self, *, index): self.index = index
            def detail(self, /, value): return value
        class Intercepts:
            def __getattribute__(self, name): return unknown
            def detail(self): return 1
        class Replaces:
            def __init__(self): self.detail = other
            def detail(self): return 1
        class ReturnsOther:
            def __new__(cls): return unknown
            def detail(self): return 1
        class Duplicate:
            def detail(self): return 1
            def detail(self): return 2
        class Inherits(Plain):
            def detail(self): return 1
        class Decorated:
            @replace
            def detail(self): return 1
        @proxy
        class Wrapped:
            def detail(self): return 1
        def run(args):
            Plain("internal-only").detail(1)
            Plain().detail()
            Indexed().detail(1)
            Indexed(index=3).detail(*args)
            Intercepts().detail()
            Replaces().detail()
            ReturnsOther().detail()
            Duplicate().detail()
            Inherits().detail()
            Decorated().detail()
            Wrapped().detail()
        open({str(marker)!r}, "w")
        """,
    )
    _write(
        tmp_path,
        "test_app.py",
        """
        from app import Plain
        def test_inline():
            assert Plain().detail("private example") == "private example"
        """,
    )
    result = understand(tmp_path)
    calls = [c for c in result.calls if c["caller"] == "app:run"]
    assert calls and all(not c["callee"] for c in calls)
    assert result.tests[0]["direct"] == ("app:Plain.detail",)
    assert not result.cases and not marker.exists()
    public = json.dumps(result.to_dict())
    assert all(text not in public for text in ("internal-only", "private example", str(marker)))
