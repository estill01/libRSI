"""Keep the old-writer probe sensitive to lost evidence and forbidden dispatch."""

from pathlib import Path

import pytest

from docs.implementation.audit import pilot_upgrade as check


def test_archived_pilots_recompute_both_selections_and_both_holds() -> None:
    records = check.archived()
    assert [(r["scenario"], r["state"], r["selected"], r["calls"]) for r in records] == [
        (0, "completed", "trace", 16),
        (1, "completed", "summary", 16),
        (2, "completed", None, 16),
        (3, "held", None, 0),
    ]
    assert len({r["report"] for r in records}) == len({r["plan"] for r in records}) == 4


def test_missing_held_scenario_or_changed_measurement_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = check.review_pilot.read()
    monkeypatch.setattr(check.review_pilot, "read", lambda: document)
    scenarios = document["scenarios"]
    held = scenarios.pop()
    with pytest.raises(ValueError, match="missing pilot scenario"):
        check.archived()
    scenarios.append(held)
    scenarios[2]["pilot"]["observations"]["trace"]["baseline"][0]["work"] += 1
    with pytest.raises(ValueError, match="decision or evidence"):
        check.archived()


def test_only_the_pinned_fixture_can_run_at_the_shared_path(tmp_path: Path) -> None:
    path = tmp_path / check.FIXTURE
    path.parent.mkdir()
    path.write_bytes(Path(__file__).with_name(path.name).read_bytes())
    assert check.fixture(tmp_path)["proposed"].__code__.co_filename == str(path.resolve())
    path.write_text("raise AssertionError('executed changed fixture')")
    with pytest.raises(ValueError, match="changed journal fixture"):
        check.fixture(tmp_path)


def test_only_a_legacy_refusal_without_dispatch_counts() -> None:
    calls: list[int] = []

    def rejected() -> None:
        raise ValueError("pilot requires review (legacy-pilot-plan)")

    def mismatch() -> None:
        raise ValueError("target revision differs")

    def late() -> None:
        calls.append(1)
        rejected()

    assert check.HOLD in check.denied(rejected, calls)
    with pytest.raises(ValueError, match="authorized"):
        check.denied(lambda: None, calls)
    with pytest.raises(ValueError, match="wrong refusal"):
        check.denied(mismatch, calls)
    with pytest.raises(ValueError, match="dispatched"):
        check.denied(late, calls)
