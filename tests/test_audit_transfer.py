"""Recipient and publisher must agree on the complete audience and graph."""

from pathlib import Path

import pytest

from examples.portable_knowledge import screen
from librsi.exchange import Client, Unavailable
from tests.exchange_fixtures import Network


def test_crossed_audience_and_added_flags_fail_before_local_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    network = Network(tmp_path)
    graph = screen(network.publish())
    network.author.submit_knowledge(graph, disclose=True)
    network.editor.review_knowledge(network.root, graph.root, approve=True, reason="Review")
    publication = network.other.knowledge(network.root)
    valid = publication.to_dict()
    wire = valid.copy()

    def read(path, *, query):
        assert set(query) == {"pending"} and not query["pending"]
        return wire

    destination = network.db.info.destination
    client = Client("https://example.invalid", destination=destination)
    monkeypatch.setattr(client, "_request", read)
    assert client.knowledge(network.root, expected_root=graph.root) == publication
    other = Client("https://example.invalid", destination="exchange.public." + "1" * 64)
    monkeypatch.setattr(other, "_request", read)
    with pytest.raises(Unavailable):
        other.knowledge(network.root, expected_root=graph.root)
    for field in (None, "release", "knowledge", "registry"):
        wire = valid.copy()
        if field is None:
            wire["approved"] = True
        else:
            wire[field] = {**wire[field], "approved": True}
        with pytest.raises(Unavailable):
            client.knowledge(network.root, expected_root=graph.root)


def test_seven_recipient_projects_keep_the_equal_ceilings_and_failed_trial_costs() -> None:
    """Recompute the three policy totals directly from the installed consumer run."""
    import json
    from decimal import Decimal

    path = Path(__file__).resolve().parents[1] / "docs/implementation/audit/evidence"
    result = json.loads((path / "consumer-8dea86f.json").read_bytes(), parse_float=Decimal)
    assert result["commit"].startswith("8dea86f")
    for transport in ("cli", "http", "mcp"):
        assert (
            result["checks"][
                f"test_consumer_programs_run_and_replay_on_every_transport[{transport}]"
            ]
            == "passed"
        )
    exercise = result["routing"]
    assert len(exercise["projects"]) == 7 and not exercise["exploratory"]
    assert (exercise["study_groups"], exercise["groups_per_project"]) == (384, 512)
    for name in ("blanket", "context", "local"):
        cost = Decimal(0)
        net = Decimal(0)
        trials = 0
        for arms in exercise["projects"].values():
            row = arms[name]
            assert row["cap_usd"] == arms["local"]["cap_usd"]
            assert row["spent_usd"] <= row["cap_usd"] and row["evaluations"] <= 1536
            assert row["method"] == arms["local"]["method"]
            assert row["wins"] == row["losses"] == 0
            if row["action"] == "trial":
                trials += 1
                assert row["trial"] == "hold" and row["increment_lower_usd"] <= 0
            else:
                assert row["trial"] is None
            cost += row["spent_usd"]
            net += arms["local"]["spent_usd"] - row["spent_usd"]
        summary = exercise["summary"][name]
        assert summary["trials"] == summary["held"] == trials
        assert summary["spent_usd"] == cost
        assert summary["net_vs_local_usd"] == net == -trials * Decimal("3.84")
    shift = exercise["projects"]["shift"]["context"]
    assert shift["forecast_increment_usd"] > 0 > shift["increment_lower_usd"]
    assert shift["trial_interval"][0] > 0 and shift["comparator"] == "keyword"
