"""Call paths and repeat hypotheses for a small retail package with guarded entry points."""

from pathlib import Path
from textwrap import dedent

from librsi.discovery.understand import understand


def _write(root: Path, path: str, source: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(dedent(source).lstrip(), encoding="utf-8")


def _shop(root: Path) -> None:
    _write(root, "pyproject.toml", '[project.scripts]\norders = "shop.cli:main"')
    _write(root, "src/shop/__init__.py", "from .pricing import Invoice")
    _write(
        root,
        "src/shop/pricing.py",
        """
        def highest(costs, *, method="sort"):
            visits = len(costs) ** 2 if method == "sort" else len(costs)
            price = sorted(costs)[-1] if method == "sort" else max(costs)
            return price, visits

        class Invoice:
            def total(self, rows):
                return [highest(costs) for costs in rows]
        """,
    )


def test_terminal_guards_preserve_entry_test_and_benchmark_paths(tmp_path: Path) -> None:
    _shop(tmp_path)
    _write(
        tmp_path,
        "src/shop/cli.py",
        '''
        from . import Invoice
        def handle(rows):
            """Price one batch."""
            if rows is None:
                raise ValueError("missing batch")
            if not rows:
                return []
            service = Invoice()
            return service.total(rows)
        def main():
            return handle([[3, 4]])
        ''',
    )
    _write(
        tmp_path,
        "tests/test_orders.py",
        """
        from shop.cli import handle
        def test_prices():
            assert handle([[3, 4]]) == [(4, 4)]
        """,
    )
    _write(
        tmp_path,
        "benchmarks/orders.py",
        """
        from shop import Invoice
        def bench_price(rows):
            if not rows: return []
            return Invoice().total(rows)
        """,
    )
    app = understand(tmp_path)
    leaf = next(row for row in app.components if row["id"] == "shop.pricing:highest")
    assert leaf["reachable_from"] == ("shop.cli:main",)
    assert leaf["tested_by"] == ("tests.test_orders:test_prices",)
    assert leaf["benchmarked_by"] == ("benchmarks.orders:bench_price",)
    assert {(row["caller"], row["callee"]) for row in app.calls if row["kind"] == "instance"} == {
        ("shop.cli:handle", "shop.pricing:Invoice.total"),
        ("benchmarks.orders:bench_price", "shop.pricing:Invoice.total"),
    }
    assert [row["target"] for row in app.cases] == ["shop.cli:handle"]
    leads = [row for row in app.opportunities if row["component"] == leaf["id"]]
    assert [row["kind"] for row in leads] == ["sort-extremum"]
    assert leads[0]["evidence"] == {"entries": 1, "tests": 1, "benchmarks": 1}


def test_guards_do_not_authorize_conditional_or_ambiguous_dispatch(tmp_path: Path) -> None:
    _shop(tmp_path)
    _write(
        tmp_path,
        "src/shop/cli.py",
        """
        from . import Invoice
        def inside(rows):
            if rows: return Invoice().total(rows)
            return []
        def conditional(rows):
            if not rows: return []
            if len(rows) > 1: service = Invoice()
            return service.total(rows)
        def later(rows):
            service = Invoice()
            if not rows: return []
            return service.total(rows)
        def ambiguous(rows):
            if not rows: return []
            service = Invoice()
            remember(service)
            return service.total(rows)
        def hidden(rows):
            if getattr(rows, "empty"): return []
            return Invoice().total(rows)
        def shadow(rows):
            if (Invoice := lookup(rows)) is None: return []
            return Invoice().total(rows)
        """,
    )
    app = understand(tmp_path)
    calls = [row for row in app.calls if row["caller"].startswith("shop.cli:")]
    assert len({row["caller"] for row in calls}) == 6
    assert all(row["callee"] is None for row in calls)


def test_only_compatible_repeat_sites_contribute_to_priority(tmp_path: Path) -> None:
    _shop(tmp_path)
    _write(
        tmp_path,
        "src/shop/charges.py",
        """
        def fee(price):
            return price * 2
        def exclusive(price, bulk, domestic):
            return (fee(price) if domestic else 0) if bulk else fee(price)
        def discounted(price, bulk):
            return (
                fee(price)
                if bulk else
                fee(price) + fee(price)
            )
        def threshold(price):
            return fee(price) if fee(price) > 10 else fee(price) + 1
        def combined(price, bulk):
            amount = fee(price) if bulk else fee(price) + 1
            return amount + fee(price)
        def separate(price, bulk):
            if bulk: return fee(price)
            return fee(price) + 1
        def after(price, bulk):
            if bulk:
                amount = fee(price)
            else:
                amount = fee(price) + 1
            return amount + fee(price)
        """,
    )
    app = understand(tmp_path)
    repeats = {
        row["component"]: (row["sites"], row["line"])
        for row in app.opportunities
        if row["kind"] == "repeated-call"
    }
    assert repeats == {
        "shop.charges:discounted": (2, 9),
        "shop.charges:threshold": (3, 12),
        "shop.charges:combined": (3, 14),
        "shop.charges:after": (3, 21),
    }
    # Both arms remain possible call sites even where neither suggests reuse.
    calls = [row for row in app.calls if row["caller"] == "shop.charges:exclusive"]
    assert [row["callee"] for row in calls] == ["shop.charges:fee", "shop.charges:fee"]
