"""Static audit links must identify real checks without executing the test module."""

from pathlib import Path
from textwrap import indent

import pytest

from docs.implementation.audit.assertion_sites import inspect


def test_direct_ranges_aliases_methods_and_multiline_checks(tmp_path: Path) -> None:
    tests = tmp_path / "tests"
    tests.mkdir()
    ref = "tests/test_sample.py::TestApp::test_result"
    (tests / "test_sample.py").write_text(
        """import pytest as p
from pytest import warns as expected
raise AssertionError("do not import this file")
class TestApp:
    async def test_result(self):
        data = await result()
        assert (
            data.ok
        )
        assert data.size > 0
        with p.raises(KeyError):
            read(data)
        with expected(UserWarning):
            read_again(data)
        self.assertEqual(data.size, 2)
        sender.assert_called_once_with(data)
        def unused():
            assert data.ignored
        p.raises(ValueError, read, data)
        assert True
""",
        encoding="utf-8",
    )
    result = inspect(tmp_path, [ref, ref])
    assert list(result) == [ref]
    site = result[ref]
    assert site["path"] == "tests/test_sample.py"
    assert site["counts"] == {"assert": 2, "raises": 2, "warns": 1, "method": 2}
    assert site["ranges"] == [[7, 11], [13, 13], [15, 16], [19, 19]]
    assert any("line 20" in note for note in site["caveats"])
    assert any("by name" in note for note in site["caveats"])


def test_rechecks_current_bytes_and_rejects_bare_or_disappeared_tests(tmp_path: Path) -> None:
    file = tmp_path / "tests/test_result.py"
    file.parent.mkdir()
    ref = "tests/test_result.py::test_current"
    head = "import pytest\ndef test_current():\n"
    file.write_text(head + "    assert evaluate() == 2\n", encoding="utf-8")
    assert inspect(tmp_path, [ref])[ref]["ranges"] == [[3, 3]]
    for body in (
        "pass",
        "...",
        "'assert legacy()'",
        "assert True",
        "assert score == score",
        "if False:\n    assert result()",
        "while False:\n    assert result()",
        "return\nassert result()",
        "def nested():\n    assert result()",
        "exercise()",
        "pytest.raises(Exception)",
        "with pytest.raises(ValueError):\n    pass",
    ):
        file.write_text(head + indent(body, "    "), encoding="utf-8")
        with pytest.raises(ValueError, match="No direct static checks"):
            inspect(tmp_path, [ref])
    for source in (
        "def test_replaced(): assert result()",
        head + "    assert result()\ndef test_current(): pass",
    ):
        file.write_text(source, encoding="utf-8")
        with pytest.raises(ValueError, match="Missing or ambiguous"):
            inspect(tmp_path, [ref])
    file.write_text(head, encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid test file"):
        inspect(tmp_path, [ref])
    file.unlink()
    with pytest.raises(ValueError, match="Unknown test file"):
        inspect(tmp_path, [ref])


@pytest.mark.parametrize(("number", "name"), [("078", "project"), ("079", "math")])
def test_only_verified_scenario_helpers_supply_wrapper_ranges(
    tmp_path: Path, number: str, name: str
) -> None:
    wrapper = tmp_path / "tests/test_dsc_scenarios.py"
    wrapper.parent.mkdir()
    helper = tmp_path / f"tests/dsc_{name}.py"
    ref = f"tests/test_dsc_scenarios.py::test_dsc_{number}_{name}"
    source = (
        f"from tests.dsc_{name} import exercise as exercise_{name}\n"
        f"def test_dsc_{number}_{name}(tmp_path):\n"
        f"    exercise_{name}(tmp_path)\n"
    )
    helper.write_text("def exercise(tmp_path):\n    assert verify(tmp_path)", encoding="utf-8")
    wrapper.write_text(source, encoding="utf-8")
    site = inspect(tmp_path, [ref])[ref]
    assert site["path"] == f"tests/dsc_{name}.py" and site["ranges"] == [[2, 2]]
    assert "Line 3" in site["caveats"][0]
    for changed in (
        source.replace(f"exercise_{name}(tmp_path)", "pass"),
        source.replace("tests.dsc_", "tests.other_"),
        source.replace(
            f"from tests.dsc_{name} import exercise", f"import tests.dsc_{name}.exercise"
        ),
        source + f"exercise_{name} = lambda _: None",
    ):
        wrapper.write_text(changed, encoding="utf-8")
        with pytest.raises(ValueError, match="Unverified helper call"):
            inspect(tmp_path, [ref])
    wrapper.write_text(source, encoding="utf-8")
    helper.write_text("def exercise(tmp_path):\n    yield\n    assert result()", encoding="utf-8")
    with pytest.raises(ValueError, match="Unverified helper"):
        inspect(tmp_path, [ref])
    helper.write_text("def exercise(tmp_path): pass", encoding="utf-8")
    with pytest.raises(ValueError, match="No direct static checks"):
        inspect(tmp_path, [ref])


def test_only_an_immediately_run_local_coroutine_contributes_checks(tmp_path: Path) -> None:
    file = tmp_path / "tests/test_worker.py"
    file.parent.mkdir()
    ref = "tests/test_worker.py::test_reply"
    text = (
        "import asyncio\n"
        "def test_reply():\n"
        "    async def exercise():\n"
        "        reply = await send()\n"
        "        assert reply.ready\n"
        "    asyncio.run(exercise())\n"
    )
    file.write_text(text)
    site = inspect(tmp_path, [ref])[ref]
    assert site["path"] == "tests/test_worker.py" and site["ranges"] == [[5, 5]]
    assert site["caveats"] == ["Line 6 calls asyncio.run on exercise()."]
    for variant in (
        text.replace("asyncio.run(exercise())", "exercise()"),
        text.replace("asyncio.run(exercise())", "asyncio.run(another())"),
        text.replace("asyncio.run(exercise())", "if False: asyncio.run(exercise())"),
        text.replace("import asyncio", "import other as asyncio"),
        text.replace("test_reply()", "test_reply(asyncio)"),
        text.replace("async def", "@other\n    async def"),
        text.replace("exercise():", "exercise(value):"),
        text.replace("reply = await send()", "yield 1"),
        text.replace("async def", "def").replace("await ", ""),
        text.replace("    asyncio.run", "    return\n    asyncio.run"),
        text + "asyncio = others\n",
        text.replace("exercise", "asyncio"),
    ):
        file.write_text(variant)
        with pytest.raises(ValueError, match="No direct static checks"):
            inspect(tmp_path, [ref])
