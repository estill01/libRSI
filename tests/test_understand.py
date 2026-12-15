"""A local source map never imports the inspected application's Python code."""

from __future__ import annotations

import json
import os
from pathlib import Path
from textwrap import dedent

import pytest

from librsi.discovery.onboarding import inspect_project
from librsi.discovery.understand import literal_examples, understand
from librsi.identity import digest


def _write(root: Path, name: str, source: str) -> None:
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(dedent(source).lstrip(), encoding="utf-8")


def _app(root: Path) -> None:
    _write(
        root,
        "pyproject.toml",
        """
        [project.scripts]
        run = "shop:calculate"
        worker = "shop.jobs:process"
        offline = "missing:main"
        """,
    )
    _write(root, "src/shop/__init__.py", "from .api import calculate")
    _write(
        root,
        "src/shop/api.py",
        """
        from .measure import choose as best
        def calculate(prices, *, tax=0):
            return best(prices) + tax
        """,
    )
    _write(
        root,
        "src/shop/measure.py",
        """
        def choose(values):
            return sorted(values)[-1]
        """,
    )
    _write(
        root,
        "src/shop/jobs.py",
        """
        from . import api
        async def process(queue):
            result = []
            for message in queue:
                rows = await message.fetch()
                result.append(api.calculate(rows))
            return result
        """,
    )
    _write(
        root,
        "tests/test_shop.py",
        """
        from shop import calculate as price
        import shop.measure as metrics
        def test_price():
            assert price([983954, 3], tax=3) == 983957
            assert 8 == price([7, 8])
            assert price([7, 8]) == 8
        def test_choice():
            assert metrics.choose([5, 6]) == 6
        def test_benchmark(benchmark):
            benchmark(metrics.choose, [5, 6])
        """,
    )
    _write(
        root,
        "benchmarks/run.py",
        """
        from time import perf_counter_ns as clock
        from shop.api import calculate
        def bench_cost(rows):
            before = clock()
            calculate(rows)
            return clock() - before
        """,
    )


def test_multiple_scripts_aliases_graph_and_measurement_priorities(tmp_path: Path) -> None:
    _app(tmp_path)
    mapping = understand(tmp_path)
    assert mapping.inspection.root == inspect_project(tmp_path).root
    assert mapping.entry_points == ("shop.api:calculate", "shop.jobs:process")
    assert {s["name"]: s["target"] for s in mapping.scripts} == {
        "run": "shop.api:calculate",
        "worker": "shop.jobs:process",
        "offline": None,
    }
    assert any("offline" in prompt for prompt in mapping.questions)
    items = {item["id"]: item for item in mapping.components}
    assert len(items) == 3
    assert items["shop.jobs:process"]["async"]
    assert items["shop.jobs:process"]["calls"] == ("shop.api:calculate",)
    assert items["shop.api:calculate"]["calls"] == ("shop.measure:choose",)
    leaf = items["shop.measure:choose"]
    assert leaf["reachable_from"] == mapping.entry_points
    assert "tests.test_shop:test_price" in leaf["tested_by"]
    assert set(leaf["benchmarked_by"]) == {
        "benchmarks.run:bench_cost",
        "tests.test_shop:test_benchmark",
    }
    assert any(c["callee"] is None and c["caller"] == "shop.jobs:process" for c in mapping.calls)
    assert any(c["callee"] == leaf["id"] and c["kind"] == "benchmark" for c in mapping.calls)
    bench = next(row for row in mapping.benchmarks if row["id"] == "benchmarks.run:bench_cost")
    assert bench["unit"] == "nanoseconds"
    assert bench["direct"] == ("shop.api:calculate",)
    assert bench["targets"] == ("shop.api:calculate", "shop.measure:choose")
    hints = {row["kind"]: row for row in mapping.opportunities}
    assert {"sort-extremum", "serial-await", "loop-io"} <= set(hints)
    sort = hints["sort-extremum"]
    assert sort["path"] == leaf["path"] and sort["line"] == 2
    assert sort["unit"] == "comparisons" and "scan" in sort["reason"]
    assert sort["evidence"] == {"entries": 2, "tests": 3, "benchmarks": 2}
    assert [row["rank"] for row in mapping.opportunities] == [1, 2, 3]
    assert mapping.opportunities[0]["kind"] == "sort-extremum"
    report = mapping.to_dict()
    assert digest(report) == mapping.root == understand(tmp_path).root
    assert str(tmp_path) not in json.dumps(report)
    assert "983954" not in json.dumps(report) and "983957" not in json.dumps(report)
    report["components"].clear()
    assert len(mapping.components) == 3 and mapping.root == understand(tmp_path).root


def test_opted_in_examples_reinspect_the_same_bounded_inputs(tmp_path: Path) -> None:
    _app(tmp_path)
    target = "shop.api:calculate"
    mapping = understand(tmp_path, exclude=["benchmarks"])
    assert [row["line"] for row in mapping.cases if row["target"] == target] == [4, 5]
    assert mapping.cases[0]["args"] == ("list",)
    assert mapping.cases[0]["kwargs"] == 1 and mapping.cases[0]["expected"] == "int"
    with pytest.raises(ValueError, match="changed"):
        literal_examples(tmp_path, target, expected_root=mapping.root)

    def local_examples(component: str):
        return literal_examples(
            tmp_path, component, expected_root=mapping.root, exclude=("benchmarks",)
        )

    assert local_examples(target) == (
        (([983954, 3],), {"tax": 3}, 983957),
        (([7, 8],), {}, 8),
    )
    assert local_examples("shop.jobs:process") == ()
    with pytest.raises(ValueError, match="unknown"):
        local_examples("missing:main")
    _write(tmp_path, "src/shop/measure.py", "def choose(values): return min(values)")
    with pytest.raises(ValueError, match="changed"):
        local_examples(target)


def test_scripts_routes_class_methods_cycles_and_unresolved_receivers(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "service.py",
        """
        import asyncio
        class Worker:
            def step(self, n):
                return self.repeat(n - 1) if n else n
            def repeat(self, n):
                return self.step(n)
        @router.post("/not-for-export")
        async def respond(body):
            return await body.lookup()
        async def handle():
            return await respond({})
        if __name__ == "__main__":
            asyncio.run(handle())
        """,
    )
    _write(
        tmp_path,
        "test_service.py",
        """
        from service import Worker
        def test_steps():
            assert Worker.step(None, 0) == 0
        """,
    )
    mapping = understand(tmp_path)
    assert mapping.entry_points == ("service:handle", "service:respond")
    assert mapping.tests[0]["targets"] == ("service:Worker.repeat", "service:Worker.step")
    assert not mapping.cases
    assert "not-for-export" not in json.dumps(mapping.to_dict())
    assert any(
        row["caller"] == "service:respond" and row["kind"] == "unresolved" and not row["callee"]
        for row in mapping.calls
    )


def test_nested_work_repeated_calculations_and_shadowed_builtin(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "app.py",
        """
        def scale(x):
            return x * x
        def scan(rows):
            return sum([scale(x) + scale(x) for x in rows])
        def run(groups):
            return [scan(rows) for rows in groups]
        def join(left, right):
            return [(a, b) for a in left for b in right if a in b]
        def unrelated(sorted, values):
            return sorted(values)[0]
        """,
    )
    mapping = understand(tmp_path)
    signals = {(row["component"], row["kind"]) for row in mapping.opportunities}
    assert ("app:run", "nested-call") in signals
    assert ("app:scan", "repeated-call") in signals
    assert ("app:scan", "materialized-reduction") in signals
    assert ("app:join", "nested-loop") in signals
    assert ("app:join", "loop-membership") in signals
    assert not any(key == "app:unrelated" for key, _ in signals)
    assert any("trusted test" in question for question in mapping.questions)


def test_conflicting_cases_stale_scripts_and_rebound_imports_fail_closed(tmp_path: Path) -> None:
    _write(tmp_path, "real.py", "def run(x): return x")
    _write(tmp_path, "other.py", "def run(x): return -x")
    _write(
        tmp_path,
        "test_real.py",
        """
        from real import run
        from other import run
        def test_mixed():
            assert run(1) == 1
        """,
    )
    _write(
        tmp_path,
        "test_fixture.py",
        """
        from real import run
        def test_provider(run):
            assert run(2) == 2
        def test_rebound():
            run = lambda x: x
            assert run(3) == 3
        """,
    )
    mapping = understand(tmp_path)
    assert not mapping.cases and all(not row["targets"] for row in mapping.tests)
    _write(
        tmp_path,
        "test_direct.py",
        """
        import real
        def test_disagree():
            assert real.run(5) == 5
            assert real.run(5) == -5
        """,
    )
    mapping = understand(tmp_path)
    assert not mapping.cases and any("conflicting" in q for q in mapping.questions)
    with pytest.raises(ValueError, match="conflicting"):
        literal_examples(tmp_path, "real:run", expected_root=mapping.root)
    _write(tmp_path, "src/real.py", "def run(x): return -x")
    _write(tmp_path, "pyproject.toml", '[project.scripts]\ncli="real:run"\n')
    mapping = understand(tmp_path)
    assert not mapping.entry_points and mapping.scripts[0]["target"] is None
    assert not mapping.cases and any("ambiguous module" in q for q in mapping.questions)
    with pytest.raises(ValueError, match="ambiguous"):
        literal_examples(tmp_path, "real:run", expected_root=mapping.root)


def test_untrusted_sources_never_execute_or_leak_values(tmp_path: Path) -> None:
    directory = tmp_path / "source"
    sentinel = tmp_path / "executed"
    _write(
        directory,
        "calculate.py",
        f"""
        from pathlib import Path
        Path({str(sentinel)!r}).write_text('side-effect')
        def run(x, /, *, scale=1):
            return x * scale
        """,
    )
    _write(
        directory,
        "test_calculate.py",
        f"""
        from calculate import run
        def test_literals():
            assert run("redacted customer", scale=1) == "redacted result"
            assert run(3, scale=2) == 6
            assert run(-4) == -4
            assert run(1 + 1) == 2
            assert run(*[1]) == 1
            assert run(**{{"x": 2}}) == 2
            assert run(x=3) == 3
            assert run(3, 2) == 6
            assert run(1e999) == 1
            assert run({{"password": "sensitive"}}) == 0
            assert run(__import__("pathlib").Path({str(sentinel)!r}).touch()) == 1
            assert run(0) == __import__("pathlib").Path({str(sentinel)!r}).touch()
        """,
    )
    _write(directory, "config.py", "api_key = 'sensitive'")
    _write(directory, "secret.py", "def reveal(): pass")
    _write(directory, "malformed.py", "break * 'sensitive'")
    _write(directory, "excluded.py", "def forbidden(): pass")
    _write(directory, "holdout.py", "def labels(): pass")
    _write(tmp_path, "other.py", "def linked(): pass")
    (directory / "alias.py").symlink_to(tmp_path / "other.py")
    os.link(tmp_path / "other.py", directory / "hard_link.py")
    os.mkfifo(directory / "fifo.py")
    exclude = ("excluded*",)
    mapping = understand(directory, exclude=exclude)
    assert set(mapping.inspection.files) == {"test_calculate.py", "calculate.py", "malformed.py"}
    assert not sentinel.exists() and not (directory / "__pycache__").exists()
    assert len(mapping.cases) == 3 and any("malformed" in prompt for prompt in mapping.questions)
    text = json.dumps(mapping.to_dict()) + repr(mapping)
    for private in ("side-effect", "redacted", "sensitive", "forbidden", "linked", str(tmp_path)):
        assert private not in text
    assert literal_examples(
        directory, "calculate:run", expected_root=mapping.root, exclude=exclude
    ) == (
        (("redacted customer",), {"scale": 1}, "redacted result"),
        ((3,), {"scale": 2}, 6),
        ((-4,), {}, -4),
    )
    assert not sentinel.exists()
    alias = tmp_path / "linked"
    alias.symlink_to(directory, target_is_directory=True)
    with pytest.raises(ValueError, match="symlinks"):
        understand(alias)
    (directory / "child").mkdir()
    with pytest.raises(ValueError, match="symlinks"):
        understand(alias / "child")


def test_literal_shapes_async_binding_and_unsupported_assertions(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "app.py",
        """
        async def send(value, *, enabled):
            return value if enabled else None
        def sync(value):
            return value
        """,
    )
    _write(
        tmp_path,
        "tests/test_await.py",
        """
        import app
        async def test_async():
            assert await app.send({"x": [True, -1.25]}, enabled=False) == None
            assert app.send(2, enabled=True) == 2
            assert await app.send(3) == 3
            assert await app.sync(4) == 4
        def test_values():
            from app import sync
            assert sync(("item", 42)) == ("item", 42)
            assert sync({"x": 1, "x": 2}) == 1
            assert sync({1: 2}) == 2
            assert sync({1, 2}) == 1
            assert sync(b"bytes") == "bytes"
            assert sync(99) != 1
            assert sync(99) == 99 == 99
            assert sync(0) == float("nan")
        @pytest.mark.skip
        def test_ignored():
            assert app.sync(5) == 5
        """,
    )
    mapping = understand(tmp_path)
    assert {case["target"] for case in mapping.cases} == {"app:sync", "app:send"}
    assert literal_examples(tmp_path, "app:send", expected_root=mapping.root) == (
        (({"x": [True, -1.25]},), {"enabled": False}, None),
    )
    assert literal_examples(tmp_path, "app:sync", expected_root=mapping.root) == (
        ((("item", 42),), {}, ("item", 42)),
    )


def test_reachability_and_ranked_results_have_explicit_limits(tmp_path: Path) -> None:
    chain = [f"def entry{i}(x): return entry{i + 1}(x)" for i in range(14)]
    chain.append("def entry14(x): return x")
    choices = [f"def choose{i}(x): return sorted(x)[0]" for i in range(130)]
    _write(tmp_path, "app.py", "\n".join([*chain, *choices]))
    _write(tmp_path, "test_app.py", "from app import entry0\ndef test_one(): assert entry0(1) == 1")
    mapping = understand(tmp_path)
    assert len(mapping.opportunities) == 128
    assert mapping.opportunities[-1]["rank"] == 128
    assert "app:entry0" in mapping.tests[0]["targets"]
    assert "app:entry14" not in mapping.tests[0]["targets"]
    assert any("transitive" in note for note in mapping.limits)
    assert any("128" in note for note in mapping.limits)


def test_import_paths_require_clear_bindings_and_package_ownership(tmp_path: Path) -> None:
    _write(tmp_path, "src/box/__init__.py", "")
    _write(tmp_path, "src/box/math.py", "def plus(x): return x + 1")
    _write(
        tmp_path,
        "test_mappings.py",
        """
        def test_missing():
            import box
            assert box.math.plus(1) == 2
        def test_qualified():
            import box.math
            assert box.math.plus(2) == 3
        def test_relative():
            from box import math
            assert math.plus(3) == 4
        def test_direct():
            from box.math import plus
            assert plus(4) == 5
        """,
    )
    mapping = understand(tmp_path)
    assert literal_examples(tmp_path, "box.math:plus", expected_root=mapping.root) == (
        ((2,), {}, 3),
        ((3,), {}, 4),
        ((4,), {}, 5),
    )
    _write(tmp_path, "box.py", "def main(): return 0")
    conflict = understand(tmp_path)
    assert not conflict.cases and all(not row["targets"] for row in conflict.tests)
    assert any("ambiguous module" in prompt for prompt in conflict.questions)
    with pytest.raises(ValueError, match="ambiguous"):
        literal_examples(tmp_path, "box.math:plus", expected_root=conflict.root)


def test_conflicts_use_parameter_binding_and_reject_invalid_calls(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "calc.py",
        """
        def run(benchmark, extra=0, *, bonus=0):
            return benchmark + extra + bonus
        def positional(x, /, **kwargs):
            return x
        """,
    )
    _write(
        tmp_path,
        "test_calc.py",
        """
        from calc import run, positional
        def test_wrong():
            assert positional(x=1) == 1
            assert run(5, 6, bonus=4) == 15
            assert run(bonus=4, extra=6, benchmark=5) == 16
        """,
    )
    mapping = understand(tmp_path)
    assert {row["id"] for row in mapping.components} == {"calc:run", "calc:positional"}
    assert not mapping.cases
    with pytest.raises(ValueError, match="conflicting"):
        literal_examples(tmp_path, "calc:run", expected_root=mapping.root)


def test_reassigned_receivers_and_duplicate_benchmark_calls(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "app.py",
        """
        def choose(items):
            return min(items)
        class Worker:
            def step(self):
                return 1
            def handle(self, other):
                self = other
                return self.step()
            @staticmethod
            def unknown(self):
                return self.step()
        """,
    )
    _write(
        tmp_path,
        "tests/test_bench.py",
        """
        from app import choose
        def test_time(benchmark):
            benchmark(choose, [1, 2])
        """,
    )
    mapping = understand(tmp_path)
    assert len(mapping.calls) == 3
    assert [row["callee"] for row in mapping.calls if row["kind"] == "benchmark"] == ["app:choose"]
    assert all(row["callee"] is None for row in mapping.calls if "Worker" in row["caller"])


def test_control_characters_and_oversized_identifiers_never_reach_shared_maps(
    tmp_path: Path,
) -> None:
    _write(tmp_path, "misleading\npath.py", "def run(x): return x")
    with pytest.raises(ValueError, match="relative paths"):
        understand(tmp_path)
    _write(tmp_path, "app.py", f"def {'a' * 2048}(): return 0")
    with pytest.raises(ValueError, match="identifiers"):
        understand(tmp_path, exclude=("misleading*",))


def test_readme_example_relocates_without_exposing_local_data(tmp_path: Path) -> None:
    for directory in (tmp_path / "original", tmp_path / "duplicate"):
        _write(directory, "selection.py", "def highest(values):\n    return sorted(values)[-1]")
        _write(
            directory,
            "test_selection.py",
            "from selection import highest\ndef test_highest():\n    assert highest([3,8,2]) == 8",
        )
    exclude = ("customer_data", "tests/confidential_*")
    app = understand(tmp_path / "original", exclude=exclude)
    copy = understand(tmp_path / "duplicate", exclude=exclude)
    assert copy.root == app.root
    assert app.entry_points == ("selection:highest",)
    assert app.opportunities[0]["kind"] == "sort-extremum"
    assert app.opportunities[0]["unit"] == "comparisons"
    assert app.tests[0]["direct"] == app.entry_points
    assert literal_examples(
        tmp_path / "original", "selection:highest", expected_root=app.root, exclude=exclude
    ) == ((([3, 8, 2],), {}, 8),)


def test_cli_offers_read_only_json_and_measurement_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from librsi.cli.main import main
    from librsi.identity import digest

    _write(
        tmp_path,
        "app.py",
        """
        raise RuntimeError("must not import")
        def peak(values):
            return sorted(values)[-1]
    """,
    )
    _write(
        tmp_path,
        "test_app.py",
        """
        from app import peak
        def test_peak():
            assert peak([8, 2, 127879]) == 127879
    """,
    )
    _write(tmp_path, "skip.py", "def ignored(): return 1")
    argv = ["--data-dir", str(tmp_path / "state"), "inspect", str(tmp_path), "--exclude", "skip.py"]
    assert main(argv) == 0
    output = capsys.readouterr()
    data = json.loads(output.out)
    assert not output.err and "127879" not in output.out and "ignored" not in output.out
    assert data["root"] == digest(data["map"])
    assert data["map"]["opportunities"][0]["component"] == "app:peak"
    assert data["map"]["components"][0]["tested_by"] == ["test_app:test_peak"]
    assert main([*argv, "--human"]) == 0
    summary = capsys.readouterr().out
    assert "app:peak" in summary and "Static analysis only" in summary
    assert data["root"] in summary and "127879" not in summary
    assert not (tmp_path / "state").exists()
    assert main(["inspect", str(tmp_path / "missing")]) == 2
    failure = capsys.readouterr()
    assert not failure.out and json.loads(failure.err)["error_type"] == "ValueError"
